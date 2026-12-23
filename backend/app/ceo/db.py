"""Two connections: the CEO's own intelligence database (read/write) and the platform database (read-only).

Read-only is enforced three ways, so one mistake cannot write to the platform:
1. SQLite is opened with `mode=ro`; PostgreSQL sessions start with `default_transaction_read_only = on`.
2. Every statement on the platform engine is checked: anything but SELECT / WITH / SHOW / EXPLAIN / PRAGMA reads
   raises `ReadOnlyViolation` before it reaches the database.
3. Sessions on the platform engine refuse to flush (no ORM inserts, updates or deletes).
For production, point CEO_PLATFORM_READ_URL at a PostgreSQL role that only has SELECT (docs/AI_CEO.md).
"""
from __future__ import annotations

import os
import re
from pathlib import Path

from sqlalchemy import create_engine, event
from sqlalchemy.engine import make_url
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from ..config import settings


class ReadOnlyViolation(RuntimeError):
    pass


_READ = re.compile(r"^\s*(\(\s*)*(SELECT|WITH|SHOW|EXPLAIN|VALUES)\b", re.I)
_PRAGMA_READ = re.compile(r"^\s*PRAGMA\s+\w+\s*(\(\s*[\w\".]*\s*\))?\s*;?\s*$", re.I)  # pragma reads, never "= value"
_WRITE_IN_CTE = re.compile(r"\b(INSERT|UPDATE|DELETE|MERGE|TRUNCATE|DROP|ALTER|CREATE|GRANT|REVOKE|COPY|CALL)\b", re.I)
_STRINGS = re.compile(r"'(?:[^']|'')*'")


def is_read_statement(sql: str) -> bool:
    s = _STRINGS.sub("''", sql or "")  # words inside string literals do not count
    if _PRAGMA_READ.match(s):
        return True
    if not _READ.match(s):
        return False
    # "WITH x AS (DELETE ...)" and "SELECT ... INTO" write; refuse them
    return not _WRITE_IN_CTE.search(s) and not re.search(r"\bINTO\b", s, re.I)


def _ro_url(url: str) -> tuple[str, dict]:
    u = make_url(url)
    if u.drivername.startswith("sqlite"):
        db = u.database or ""
        if not db or db == ":memory:":
            return url, {"check_same_thread": False}
        path = Path(db).resolve().as_posix()
        return f"sqlite:///file:{path}?mode=ro&uri=true", {"check_same_thread": False}
    return url, {}


def make_platform_engine(url: str):
    ro, args = _ro_url(url)
    is_pg = ro.startswith("postgresql")
    eng = create_engine(ro, connect_args=args, **({"pool_pre_ping": True, "pool_size": 3, "max_overflow": 2} if is_pg else {}))

    if is_pg:
        @event.listens_for(eng, "connect")
        def _pg_read_only(dbapi_conn, _rec):
            cur = dbapi_conn.cursor()
            cur.execute("SET SESSION CHARACTERISTICS AS TRANSACTION READ ONLY")
            cur.close()
            dbapi_conn.commit()

    @event.listens_for(eng, "before_cursor_execute", retval=True)
    def _only_reads(conn, cursor, statement, params, context, executemany):
        if not is_read_statement(statement):
            raise ReadOnlyViolation("The AI CEO has read-only access to the platform; refused: " + statement[:80])
        return statement, params

    return eng


class _ReadOnlySession(Session):
    def flush(self, objects=None):  # noqa: D401 - nothing may be written through the platform connection
        if self.new or self.dirty or self.deleted:
            raise ReadOnlyViolation("The AI CEO cannot change platform records.")
        return super().flush(objects)


platform_engine = make_platform_engine(settings.ceo_platform_read_url or settings.database_url)
PlatformSession = sessionmaker(bind=platform_engine, class_=_ReadOnlySession, autoflush=False)


def _ceo_url() -> str:
    if settings.ceo_database_url:
        return settings.ceo_database_url
    here = Path(__file__).resolve().parents[2]  # backend/
    return "sqlite:///" + (here / "ceo_intel.db").as_posix()


CEO_URL = _ceo_url()
_ceo_sqlite = CEO_URL.startswith("sqlite")
ceo_engine = create_engine(CEO_URL, connect_args={"check_same_thread": False, "timeout": 30} if _ceo_sqlite else {},
                           **({} if _ceo_sqlite else {"pool_pre_ping": True, "pool_size": 5, "max_overflow": 5}))
if _ceo_sqlite and ":memory:" not in CEO_URL:
    @event.listens_for(ceo_engine, "connect")
    def _wal(dbapi_conn, _r):
        c = dbapi_conn.cursor()
        c.execute("PRAGMA journal_mode=WAL")
        c.execute("PRAGMA busy_timeout=30000")
        c.close()
CeoSession = sessionmaker(bind=ceo_engine, autoflush=False, expire_on_commit=False)


class CeoBase(DeclarativeBase):
    pass


def init_ceo_db() -> None:
    from . import models  # noqa: F401 - registers the tables
    CeoBase.metadata.create_all(bind=ceo_engine)
    _upgrade()
    from .jobs import ensure_jobs
    ensure_jobs()


def _upgrade() -> None:
    """Bring tables created by earlier versions up to date. Non-destructive: widen columns, add new ones."""
    from sqlalchemy import inspect, text
    cols = {c["name"] for c in inspect(ceo_engine).get_columns("ceo_findings")}
    with ceo_engine.begin() as c:
        if "history" not in cols:
            c.execute(text("ALTER TABLE ceo_findings ADD COLUMN history JSON"))
        if not _ceo_sqlite:  # PostgreSQL enforces lengths; SQLite does not
            c.execute(text("ALTER TABLE ceo_evaluations ALTER COLUMN method TYPE TEXT"))
            c.execute(text("ALTER TABLE ceo_findings ALTER COLUMN module TYPE VARCHAR(200)"))
            c.execute(text("ALTER TABLE ceo_reports ALTER COLUMN kind TYPE VARCHAR(20)"))
    _move_ceo_notes()


def _move_ceo_notes() -> None:
    """Earlier versions wrote the CEO's 'Resolved ...' / 'Re-opened ...' lines into the owner's note. Move them to
    the finding's history (with their own timestamps) so the owner's note is the owner's alone. Idempotent."""
    import re
    from datetime import datetime, timezone
    from .models import Finding
    rx = re.compile(r"^(Resolved|Re-opened) (\d{4}-\d\d-\d\d \d\d:\d\d) UTC: (.*)$")
    db = CeoSession()
    try:
        for f in db.query(Finding).filter(Finding.decision_note.like("%UTC: %")):
            keep, moved = [], []
            for line in (f.decision_note or "").split("\n"):
                m = rx.match(line.strip())
                if m:
                    at = datetime.strptime(m.group(2), "%Y-%m-%d %H:%M").replace(tzinfo=timezone.utc)
                    moved.append({"at": at.isoformat(), "by": "ceo", "event": m.group(1).lower().replace("-", ""),
                                  "note": m.group(3)})
                else:
                    keep.append(line)
            if moved:
                f.history = sorted((f.history or []) + moved, key=lambda h: h["at"])
                f.decision_note = "\n".join(keep).strip()
        db.commit()
    finally:
        db.close()


def get_ceo_db():
    db = CeoSession()
    try:
        yield db
    finally:
        db.close()


def same_database() -> bool:
    """True when the CEO tables live in the platform database (allowed, but a separate database is preferred)."""
    try:
        a, b = make_url(CEO_URL), make_url(settings.database_url)
        return (a.host, a.database) == (b.host, b.database) and os.path.basename(a.database or "") != ""
    except Exception:  # noqa: BLE001
        return False
