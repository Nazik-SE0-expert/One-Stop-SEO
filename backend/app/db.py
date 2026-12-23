from sqlalchemy import create_engine, event
from sqlalchemy.orm import DeclarativeBase, sessionmaker

from .config import settings
from .dberrors import is_connection_error  # noqa: F401 - re-exported for the app

IS_SQLITE = settings.database_url.startswith("sqlite")
# timeout: wait up to 30 s for another writer instead of failing with "database is locked" (several audits and
# agents can save results at the same moment).
connect_args = {"check_same_thread": False, "timeout": 30} if IS_SQLITE else {}
engine = create_engine(settings.database_url, connect_args=connect_args,
                       **({} if IS_SQLITE else {"pool_pre_ping": True, "pool_size": 10, "max_overflow": 20}))

if IS_SQLITE:
    @event.listens_for(engine, "connect")
    def _sqlite_pragmas(dbapi_conn, _record):
        cur = dbapi_conn.cursor()
        if ":memory:" not in settings.database_url:
            cur.execute("PRAGMA journal_mode=WAL")  # readers never block the writer, and the writer never blocks them
        cur.execute("PRAGMA busy_timeout=30000")
        cur.execute("PRAGMA synchronous=NORMAL")
        cur.close()
SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


class Base(DeclarativeBase):
    pass


def describe_database() -> str:
    """Where the app's database is, without the password (for messages and logs)."""
    from sqlalchemy.engine import make_url
    u = make_url(settings.database_url)
    return "SQLite file " + str(u.database) if IS_SQLITE else f"PostgreSQL at {u.host}:{u.port or 5432}/{u.database}"


def wait_for_database(eng=None, seconds: float | None = None, log=None) -> None:
    """Block until the database answers, up to `seconds` (DB_STARTUP_WAIT_SECONDS). PostgreSQL may still be
    starting or recovering after an unclean shutdown. Raises a clear RuntimeError instead of a raw traceback."""
    import logging
    import os
    import time as _t
    from sqlalchemy import text
    eng = eng or engine
    log = log or logging.getLogger("onestopseo.db")
    seconds = float(os.environ.get("DB_STARTUP_WAIT_SECONDS", "90")) if seconds is None else seconds
    deadline, last, said = _t.monotonic() + seconds, None, False
    while True:
        try:
            with eng.connect() as c:
                c.execute(text("SELECT 1"))
            if said:
                log.warning("Database is reachable again: %s", describe_database())
            return
        except Exception as e:  # noqa: BLE001
            if not is_connection_error(e):
                raise
            last = e
            if not said:
                log.warning("Waiting for the database (%s) - it may still be starting or recovering ...", describe_database())
                said = True
        if _t.monotonic() >= deadline:
            raise RuntimeError(
                f"The database is not reachable: {describe_database()}. Start PostgreSQL (start.ps1 does this, or "
                f"deploy/windows/start-postgres.ps1) and start the backend again. Last error: {last}") from last
        _t.sleep(2)


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


if IS_SQLITE:
    import logging
    import time as _time
    import traceback as _tb

    _log = logging.getLogger("onestopseo.db")
    _WRITES = ("INSERT", "UPDATE", "DELETE", "REPLACE")

    @event.listens_for(engine, "after_cursor_execute")
    def _note_first_write(conn, cursor, statement, params, context, executemany):
        if "w_start" not in conn.info and statement.lstrip()[:7].upper().startswith(_WRITES):
            conn.info["w_start"] = _time.monotonic()
            conn.info["w_where"] = "".join(_tb.format_stack(limit=12)[:-3])

    def _end(conn):
        start = conn.info.pop("w_start", None)
        where = conn.info.pop("w_where", "")
        if start is not None and _time.monotonic() - start > 10:
            # A long write transaction blocks every other writer; report where it was opened.
            _log.warning("Write transaction held for %.0f s, opened at:\n%s", _time.monotonic() - start, where)

    event.listen(engine, "commit", _end)
    event.listen(engine, "rollback", _end)
