"""Set up PostgreSQL for the AI CEO: a SELECT-only role to read the platform, and its own intelligence database.

    python scripts/ceo_setup_postgres.py            # uses DATABASE_URL from backend/.env as the admin connection

Creates (if missing):
  - role `ceo_reader` (random password) with CONNECT + SELECT on the platform tables, also on tables created later;
  - database `onestopseo_ceo` for the CEO's findings, reports and jobs.
Then writes CEO_PLATFORM_READ_URL and CEO_DATABASE_URL into backend/.env (the password is not printed).
Nothing in the platform database is changed apart from these grants.
"""
from __future__ import annotations

import re
import secrets
import sys
from pathlib import Path

from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url

ENV = Path(__file__).resolve().parents[1] / ".env"


def env_value(key: str) -> str:
    for line in ENV.read_text(encoding="utf-8").splitlines():
        if line.startswith(key + "="):
            return line.split("=", 1)[1].strip()
    return ""


def set_env(key: str, value: str) -> None:
    lines = ENV.read_text(encoding="utf-8").splitlines()
    out, done = [], False
    for line in lines:
        if line.startswith(key + "="):
            out.append(f"{key}={value}")
            done = True
        else:
            out.append(line)
    if not done:
        out.append(f"{key}={value}")
    ENV.write_text("\n".join(out) + "\n", encoding="utf-8")


def main() -> int:
    admin_url = env_value("DATABASE_URL")
    if not admin_url.startswith("postgresql"):
        print("DATABASE_URL is not PostgreSQL; nothing to do (SQLite is opened read-only automatically).")
        return 1
    u = make_url(admin_url)
    platform_db = u.database
    eng = create_engine(admin_url, isolation_level="AUTOCOMMIT")
    existing = env_value("CEO_PLATFORM_READ_URL")
    password = make_url(existing).password if existing.startswith("postgresql") else secrets.token_urlsafe(24)
    with eng.connect() as c:
        if not c.execute(text("SELECT 1 FROM pg_roles WHERE rolname = 'ceo_reader'")).first():
            c.execute(text(f"CREATE ROLE ceo_reader LOGIN PASSWORD '{password}' NOSUPERUSER NOCREATEDB NOCREATEROLE"))
            print("created role ceo_reader")
        else:
            c.execute(text(f"ALTER ROLE ceo_reader WITH LOGIN PASSWORD '{password}' NOSUPERUSER NOCREATEDB NOCREATEROLE"))
        c.execute(text(f'GRANT CONNECT ON DATABASE "{platform_db}" TO ceo_reader'))
        c.execute(text("GRANT USAGE ON SCHEMA public TO ceo_reader"))
        c.execute(text("GRANT SELECT ON ALL TABLES IN SCHEMA public TO ceo_reader"))
        c.execute(text(f'ALTER DEFAULT PRIVILEGES FOR ROLE "{u.username}" IN SCHEMA public GRANT SELECT ON TABLES TO ceo_reader'))
        c.execute(text("ALTER ROLE ceo_reader SET default_transaction_read_only = on"))
        if not c.execute(text("SELECT 1 FROM pg_database WHERE datname = 'onestopseo_ceo'")).first():
            c.execute(text(f'CREATE DATABASE onestopseo_ceo OWNER "{u.username}"'))
            print("created database onestopseo_ceo")
    reader = u.set(username="ceo_reader", password=password)
    ceo = u.set(database="onestopseo_ceo")
    set_env("CEO_PLATFORM_READ_URL", reader.render_as_string(hide_password=False))
    set_env("CEO_DATABASE_URL", ceo.render_as_string(hide_password=False))
    # prove the reader cannot write
    r = create_engine(reader.render_as_string(hide_password=False))
    with r.connect() as c:
        n = c.execute(text("SELECT COUNT(*) FROM tasks")).scalar()
        try:
            c.execute(text("CREATE TABLE ceo_write_probe (a int)"))
            print("WARNING: ceo_reader could create a table")
            return 2
        except Exception as e:  # noqa: BLE001
            ok = re.search(r"permission denied|read-only", str(e), re.I)
    print(f"ceo_reader can read ({n} tasks) and cannot write: {bool(ok)}")
    print("Wrote CEO_PLATFORM_READ_URL and CEO_DATABASE_URL to backend/.env. Restart the backend.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
