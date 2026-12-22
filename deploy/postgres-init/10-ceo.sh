#!/bin/sh
# Runs once, when the PostgreSQL volume is first created: the AI CEO's own database and a SELECT-only role
# for reading the platform. For an existing volume run: docker compose exec backend python scripts/ceo_setup_postgres.py
set -e
psql -v ON_ERROR_STOP=1 -U "$POSTGRES_USER" -d "$POSTGRES_DB" <<SQL
CREATE DATABASE onestopseo_ceo OWNER "$POSTGRES_USER";
CREATE ROLE ceo_reader LOGIN PASSWORD '$CEO_READER_PASSWORD' NOSUPERUSER NOCREATEDB NOCREATEROLE;
GRANT CONNECT ON DATABASE "$POSTGRES_DB" TO ceo_reader;
GRANT USAGE ON SCHEMA public TO ceo_reader;
GRANT SELECT ON ALL TABLES IN SCHEMA public TO ceo_reader;
ALTER DEFAULT PRIVILEGES FOR ROLE "$POSTGRES_USER" IN SCHEMA public GRANT SELECT ON TABLES TO ceo_reader;
ALTER ROLE ceo_reader SET default_transaction_read_only = on;
SQL
