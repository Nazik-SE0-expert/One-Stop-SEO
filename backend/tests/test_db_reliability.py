"""Database outages: clear messages, 503 instead of 500, real health checks, CEO jobs wait instead of dying."""
import sqlite3

import pytest
from sqlalchemy import create_engine
from sqlalchemy.exc import InterfaceError, OperationalError, ProgrammingError

from app.dberrors import is_connection_error


class _PgErr(Exception):
    pass


def test_connection_errors_are_told_apart_from_bugs():
    assert is_connection_error(InterfaceError("SELECT 1", {}, Exception("Can't create a connection")))
    assert is_connection_error(ProgrammingError("SELECT 1", {}, _PgErr({"C": "57P01", "M": "terminating connection"})))
    assert is_connection_error(ProgrammingError("SELECT 1", {}, _PgErr({"C": "08006", "M": "connection failure"})))
    assert not is_connection_error(ProgrammingError("SELECT x", {}, _PgErr({"C": "42703", "M": "column x does not exist"})))
    assert not is_connection_error(OperationalError("SELECT", {}, sqlite3.OperationalError("no such table: t")))
    assert is_connection_error(OperationalError("SELECT", {}, sqlite3.OperationalError("unable to open database file")))
    assert not is_connection_error(ValueError("not a database error"))


def test_startup_wait_gives_a_clear_message_when_postgres_is_down():
    from app.db import wait_for_database
    eng = create_engine("postgresql+pg8000://u:p@127.0.0.1:1/nothing")  # nothing listens on port 1
    with pytest.raises(RuntimeError, match="database is not reachable.*Start PostgreSQL"):
        wait_for_database(eng, seconds=0)


def test_health_checks_the_database(client):
    r = client.get("/api/health")
    assert r.status_code == 200 and r.json()["status"] == "ok" and r.json()["database"] == "ok"


def test_lost_database_connection_is_a_503_with_a_clear_message(client):
    from app.main import app

    def boom():
        raise InterfaceError("SELECT 1", {}, Exception("Can't create a connection to host localhost"))
    app.add_api_route("/api/_test_db_down", boom)
    try:
        r = client.get("/api/_test_db_down")
        assert r.status_code == 503 and "database is not reachable" in r.json()["detail"]
        assert r.headers.get("retry-after") == "30"
    finally:
        app.router.routes[:] = [x for x in app.router.routes if getattr(x, "path", "") != "/api/_test_db_down"]


def test_ceo_jobs_wait_for_the_database_instead_of_dying(monkeypatch):
    from app.ceo import jobs
    from app.ceo.db import CeoSession
    from app.ceo.models import Job, now

    def down(_db, _job):
        raise InterfaceError("SELECT", {}, Exception("Can't create a connection"))
    monkeypatch.setitem(jobs.JOBS, "test_db_down", (down, 60, "test"))
    db = CeoSession()
    db.add(Job(name="test_db_down", interval_minutes=60, next_run_at=now()))
    db.commit()
    for _ in range(jobs.MAX_FAILURES + 2):  # an outage longer than the dead-letter limit
        r = jobs.run_job("test_db_down")
        assert r["status"] == "waiting" and "Database unreachable" in r["error"]
    db.expire_all()
    j = db.get(Job, "test_db_down")
    assert j.enabled and j.failures == 0 and j.last_status == "waiting"
    assert (j.next_run_at - now()).total_seconds() <= 125  # retried in about 2 minutes
    db.close()
