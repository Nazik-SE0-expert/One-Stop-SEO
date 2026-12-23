from contextlib import asynccontextmanager

import logging

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError

from .agents import orchestrator
from .agents.monitoring import start_scheduler
from .ceo.db import init_ceo_db
from .ceo.jobs import start_embedded as start_ceo_worker
from .config import settings
from .db import Base, describe_database, engine, is_connection_error, wait_for_database
from .migrations import run_migrations
from .security import request_method
from .routers import (audit_extra, auth, connections, content_editor, extras, hunter, keyword_lists, leads, library, local_audits, orgs, page_optimizer,
                      keyword_studio, projects, ceo)

logging.basicConfig(level=logging.INFO)
wait_for_database()  # PostgreSQL may still be starting or recovering after a restart: wait, then say clearly
from .ceo.db import ceo_engine, same_database  # noqa: E402
if not same_database():
    wait_for_database(ceo_engine)
Base.metadata.create_all(bind=engine)
run_migrations(engine)
init_ceo_db()  # the AI CEO's own intelligence database


@asynccontextmanager
async def lifespan(_app: FastAPI):
    orchestrator.recover_interrupted()  # jobs cut off by a restart are marked, not left 'running'
    start_scheduler()  # Monitoring Agent schedules (no-op if disabled in settings)
    if settings.ceo_worker_embedded:
        start_ceo_worker()  # AI CEO research/monitoring loop (read-only towards the platform)
    yield


app = FastAPI(title=settings.app_name, version="0.2.0", lifespan=lifespan,
              description="Human-supervised multi-agent platform for website creation and SEO.")
app.add_middleware(
    CORSMiddleware,
    allow_origins=[o.strip() for o in settings.cors_origins.split(",") if o.strip()],
    allow_credentials=True, allow_methods=["*"], allow_headers=["*"],
)


@app.middleware("http")
async def remember_method(request, call_next):
    """Lets permission checks know whether the current request reads or writes (viewer roles are read-only)."""
    token = request_method.set(request.method)
    try:
        return await call_next(request)
    finally:
        request_method.reset(token)


app.include_router(auth.router)
app.include_router(orgs.router)
app.include_router(projects.router)
app.include_router(leads.router)
app.include_router(extras.router)
app.include_router(library.router)
app.include_router(content_editor.router)
app.include_router(page_optimizer.router)
app.include_router(keyword_lists.router)
app.include_router(audit_extra.router)
app.include_router(local_audits.router)
app.include_router(hunter.router)
app.include_router(connections.router)
app.include_router(keyword_studio.router)
app.include_router(ceo.router)


DB_DOWN = ("The database is not reachable right now ({where}). It may be restarting; try again in a minute. "
           "If it persists, start PostgreSQL (start.ps1 does this).")


@app.exception_handler(DBAPIError)
async def database_error(_request: Request, exc: DBAPIError):
    """A lost database connection is a 503 with a clear message, not a bare 500. Other database errors are bugs:
    re-raised so they are logged with a traceback."""
    if is_connection_error(exc):
        logging.getLogger("onestopseo.db").warning("Database unreachable: %s", str(exc).splitlines()[0][:300])
        return JSONResponse(status_code=503, content={"detail": DB_DOWN.format(where=describe_database())},
                            headers={"Retry-After": "30"})
    raise exc


@app.get("/api/health")
def health():
    """Liveness plus a real check of each database (used by Docker, start scripts and monitoring)."""
    from .ceo.db import ceo_engine, same_database
    checks = {}
    for name, eng in (("database", engine), *(() if same_database() else (("ceo_database", ceo_engine),))):
        try:
            with eng.connect() as c:
                c.execute(text("SELECT 1"))
            checks[name] = "ok"
        except Exception as e:  # noqa: BLE001
            checks[name] = "unreachable" if is_connection_error(e) else f"error: {type(e).__name__}"
    ok = all(v == "ok" for v in checks.values())
    body = {"status": "ok" if ok else "degraded", **checks}
    return body if ok else JSONResponse(status_code=503, content=body)
