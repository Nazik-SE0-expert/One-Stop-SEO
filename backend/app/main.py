from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from .agents import orchestrator
from .agents.monitoring import start_scheduler
from .config import settings
from .db import Base, engine
from .migrations import run_migrations
from .security import request_method
from .routers import (audit_extra, auth, connections, content_editor, extras, hunter, keyword_lists, leads, library, local_audits, orgs,
                      keyword_studio, projects)

Base.metadata.create_all(bind=engine)
run_migrations(engine)


@asynccontextmanager
async def lifespan(_app: FastAPI):
    orchestrator.recover_interrupted()  # jobs cut off by a restart are marked, not left 'running'
    start_scheduler()  # Monitoring Agent schedules (no-op if disabled in settings)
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
app.include_router(keyword_lists.router)
app.include_router(audit_extra.router)
app.include_router(local_audits.router)
app.include_router(hunter.router)
app.include_router(connections.router)
app.include_router(keyword_studio.router)


@app.get("/api/health")
def health():
    return {"status": "ok"}
