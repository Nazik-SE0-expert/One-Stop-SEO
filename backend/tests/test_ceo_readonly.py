"""The AI CEO must never modify the SEO platform. These tests prove the boundaries hold."""
import ast
import hashlib
import json
import sqlite3
from pathlib import Path

import pytest
from sqlalchemy import text

from app.ceo import db as ceo_db
from app.ceo import jobs, net
from app.ceo.db import PlatformSession, ReadOnlyViolation, is_read_statement, platform_engine
from app.config import settings
from app.db import SessionLocal
from app.models import Project
from .conftest import register

CEO_DIR = Path(__file__).resolve().parents[1] / "app" / "ceo"


@pytest.mark.parametrize("sql", [
    "INSERT INTO projects (id) VALUES (1)", "UPDATE projects SET project_name='x'", "DELETE FROM tasks",
    "DROP TABLE users", "CREATE TABLE x (a int)", "ALTER TABLE users ADD COLUMN x int", "TRUNCATE tasks",
    "WITH d AS (DELETE FROM tasks RETURNING id) SELECT * FROM d", "SELECT * INTO copy FROM users",
    "PRAGMA journal_mode = DELETE", "GRANT ALL ON users TO public", "  update users set is_admin = true",
])
def test_write_statements_are_refused(sql):
    assert not is_read_statement(sql)
    with pytest.raises(ReadOnlyViolation):
        with platform_engine.connect() as c:
            c.execute(text(sql))


@pytest.mark.parametrize("sql", ["SELECT 1", "select count(*) from tasks where error like '%DELETE%'",
                                 "WITH x AS (SELECT 1 AS a) SELECT a FROM x", "PRAGMA table_info(tasks)"])
def test_reads_are_allowed(sql):
    assert is_read_statement(sql)


def test_orm_writes_through_the_platform_session_are_refused(client):
    s = PlatformSession()
    try:
        s.add(Project(user_id=1, project_name="should never be saved"))
        with pytest.raises(ReadOnlyViolation):
            s.flush()
    finally:
        s.close()


def test_sqlite_platform_connection_is_opened_read_only(client):
    """Even a raw driver write (bypassing SQLAlchemy) fails: the file is opened with mode=ro."""
    if not settings.database_url.startswith("sqlite"):
        pytest.skip("SQLite-specific")
    raw = platform_engine.raw_connection()
    try:
        with pytest.raises(sqlite3.OperationalError, match="readonly|read-only"):
            raw.cursor().execute("CREATE TABLE ceo_should_fail (a int)")
    finally:
        raw.close()


def test_ceo_code_has_no_write_paths_into_the_platform():
    """Static check of app/ceo: no platform session or models, no agents/orchestrator/WordPress, no shell, no file writes."""
    banned_imports = {"app.db", "app.models", "app.agents", "app.services.wordpress", "app.services.execution",
                      "subprocess", "shutil", "app.routers"}
    banned_relative = {"db", "models", "agents", "routers"}  # from the app package (two dots)
    for path in CEO_DIR.rglob("*.py"):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        rel = path.relative_to(CEO_DIR).as_posix()
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for a in node.names:
                    assert a.name not in banned_imports and not a.name.startswith("app.agents"), (rel, a.name)
            if isinstance(node, ast.ImportFrom):
                mod = node.module or ""
                depth = node.level - (rel.count("/") + 2)  # >= 0: the import reaches the app package (outside app/ceo)
                if depth >= 0 and node.level:
                    top = mod.split(".")[0]
                    assert top not in banned_relative, (rel, node.level, mod)
                    assert not (top == "services" and any(x in mod for x in ("wordpress", "execution"))), (rel, mod)
                assert mod not in banned_imports, (rel, mod)
            if isinstance(node, ast.Call):
                fn = ast.unparse(node.func)
                assert fn not in ("os.system", "os.remove", "os.unlink", "os.rename", "eval", "exec"), (rel, fn)
                assert not fn.endswith((".write_text", ".write_bytes", ".unlink", ".rmdir")), (rel, fn)
                if fn == "open" and len(node.args) > 1:
                    mode = ast.unparse(node.args[1])
                    assert not any(m in mode for m in "wax+"), (rel, mode)
                if fn.startswith("httpx.") and fn.split(".")[-1] in ("post", "put", "patch", "delete"):
                    assert rel == "notify.py", (rel, fn)  # only the Telegram alert posts, to Telegram


def test_ceo_router_only_exposes_ceo_endpoints():
    from app.routers import ceo
    assert all(r.path.startswith("/api/ceo") for r in ceo.router.routes)
    src = (Path(ceo.__file__)).read_text(encoding="utf-8")
    assert "orchestrator" not in src and "SessionLocal" not in src and "get_db" not in src


def _platform_fingerprint() -> dict:
    db = SessionLocal()
    try:
        out = {}
        for t in ("users", "projects", "tasks", "agent_results", "crawled_pages", "competitors", "approvals",
                  "keywords", "audit_issues", "generated_pages", "leads", "saved_keywords"):
            rows = db.execute(text(f"SELECT * FROM {t} ORDER BY id")).all()
            out[t] = hashlib.sha256(json.dumps([list(map(str, r)) for r in rows]).encode()).hexdigest()
        return out
    finally:
        db.close()


def test_running_every_ceo_job_and_endpoint_changes_nothing_in_the_platform(client, monkeypatch):
    """Snapshot the platform tables, run every CEO job and call every CEO endpoint, compare: identical."""
    h = register(client, "ceo-owner-ro@example.com")
    monkeypatch.setattr(settings, "ceo_admin_emails", "ceo-owner-ro@example.com")
    p = client.post("/api/projects", json={"project_name": "RO", "website_url": "https://example.com"}, headers=h)
    assert p.status_code in (200, 201), p.text
    monkeypatch.setattr(net, "get", lambda *a, **k: None)  # no network in tests
    monkeypatch.setattr(net, "allowed", lambda url: False)
    before = _platform_fingerprint()
    for name in jobs.JOBS:
        res = jobs.run_job(name)
        assert res["status"] in ("ok", "busy"), (name, res)
    for path in ("/api/ceo/overview", "/api/ceo/findings", "/api/ceo/findings?view=alerts", "/api/ceo/reports",
                 "/api/ceo/evaluations", "/api/ceo/health", "/api/ceo/competitors", "/api/ceo/research",
                 "/api/ceo/jobs", "/api/ceo/apis", "/api/ceo/settings/notifications", "/api/ceo/chat"):
        assert client.get(path, headers=h).status_code == 200, path
    assert client.post("/api/ceo/competitors", json={"domain": "competitor-example.com"}, headers=h).status_code == 200
    assert client.post("/api/ceo/reports", json={"kind": "weekly"}, headers=h).status_code == 200
    assert client.post("/api/ceo/chat", json={"question": "What should I change in my system?"}, headers=h).status_code == 200
    assert client.put("/api/ceo/settings/notifications", json={"email_min_priority": "P0"}, headers=h).status_code == 200
    f = client.get("/api/ceo/findings", headers=h).json()["items"]
    if f:
        r = client.patch(f"/api/ceo/findings/{f[0]['id']}", json={"decision": "accepted", "status": "reviewed"}, headers=h)
        assert r.status_code == 200 and r.json()["decision"] == "accepted"
    assert _platform_fingerprint() == before


def test_ceo_endpoints_are_owner_only(client, monkeypatch):
    h = register(client, "not-ceo@example.com")
    monkeypatch.setattr(settings, "ceo_admin_emails", "someone-else@example.com")
    assert client.get("/api/ceo/access", headers=h).json() == {"allowed": False}  # and no counts leak
    for path in ("/api/ceo/overview", "/api/ceo/findings", "/api/ceo/jobs"):
        assert client.get(path, headers=h).status_code == 403
    assert client.post("/api/ceo/jobs/github/run", headers=h).status_code == 403
    assert client.get("/api/ceo/overview").status_code == 401


def test_ceo_database_is_separate_from_the_platform_database():
    assert ceo_db.CEO_URL != settings.database_url
    assert not ceo_db.same_database()


def test_standalone_worker_never_loads_the_platform_write_layer():
    """The 24/7 worker process imports no platform session, models or agents (checked in a fresh interpreter)."""
    import subprocess
    import sys
    code = ("import sys, app.ceo.worker, app.ceo.jobs\n"
            "from app.ceo import monitor, chat, reports, notify\n"
            "from app.ceo.collect import feeds, github, competitors, code_review\n"
            "bad = [m for m in sys.modules if m in ('app.db', 'app.models') or m.startswith(('app.agents', 'app.routers'))]\n"
            "print(','.join(bad))")
    out = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, timeout=120,
                         cwd=str(Path(__file__).resolve().parents[1]))
    assert out.returncode == 0, out.stderr[-500:]
    assert out.stdout.strip() == "", out.stdout
