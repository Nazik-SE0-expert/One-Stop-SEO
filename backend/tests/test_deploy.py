"""Deployment checks that run without Docker: the schema compiles for PostgreSQL and the config files parse."""
from pathlib import Path

import yaml
from sqlalchemy.dialects import postgresql
from sqlalchemy.schema import CreateIndex, CreateTable

from app.db import Base

ROOT = Path(__file__).resolve().parents[2]


def test_schema_compiles_for_postgresql():
    dialect = postgresql.dialect()
    for table in Base.metadata.sorted_tables:
        assert "CREATE TABLE" in str(CreateTable(table).compile(dialect=dialect))
        for index in table.indexes:
            str(CreateIndex(index).compile(dialect=dialect))


def test_compose_and_ci_files():
    compose = yaml.safe_load((ROOT / "docker-compose.yml").read_text(encoding="utf-8"))
    assert set(compose["services"]) == {"db", "backend", "ceo-worker", "frontend"}
    worker = compose["services"]["ceo-worker"]
    assert worker["command"] == ["python", "-m", "app.ceo.worker"]
    # the AI CEO worker gets only the SELECT-only role for the platform database, even as DATABASE_URL
    assert "ceo_reader:" in worker["environment"]["DATABASE_URL"]
    assert "ceo_reader:" in worker["environment"]["CEO_PLATFORM_READ_URL"]
    assert worker["environment"]["CEO_DATABASE_URL"].endswith("/onestopseo_ceo")
    assert compose["services"]["backend"]["environment"]["CEO_WORKER_EMBEDDED"] == "false"
    backend = compose["services"]["backend"]
    assert backend["environment"]["DATABASE_URL"].startswith(("postgresql+pg8000://", "postgresql+psycopg://"))
    assert "POSTGRES_PASSWORD" in compose["services"]["db"]["environment"]["POSTGRES_PASSWORD"]  # from .env, not hard-coded
    ci = yaml.safe_load((ROOT / ".github/workflows/ci.yml").read_text(encoding="utf-8"))
    assert set(ci["jobs"]) == {"backend", "frontend"}
    for ignore in ("backend/.dockerignore", "frontend/.dockerignore"):
        assert ".env" in (ROOT / ignore).read_text(encoding="utf-8")  # secrets never baked into an image
