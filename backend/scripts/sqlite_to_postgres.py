"""Copy every table of the SQLite database into an empty PostgreSQL database (one-time move).

    .venv\\Scripts\\python scripts\\sqlite_to_postgres.py sqlite:///./onestopseo.db postgresql+pg8000://user:pw@localhost/onestopseo

Stop the backend first. The SQLite file is not changed (keep it as the backup). Tables are created from the app's
models, rows are copied in foreign-key order with their original ids, ID sequences are moved past the copied ids, and
row counts are compared at the end. Refuses to run when the PostgreSQL tables already hold data."""
from __future__ import annotations

import sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sqlalchemy import create_engine, func, inspect, select, text  # noqa: E402


def main(src_url: str, dst_url: str) -> int:
    import app.models  # noqa: F401 - registers every table
    from app.db import Base

    src = create_engine(src_url)
    dst = create_engine(dst_url)
    with src.connect() as c:
        c.exec_driver_sql("PRAGMA wal_checkpoint(FULL)")
    existing = set(inspect(dst).get_table_names())
    if existing:
        with dst.connect() as d:
            rows_there = sum(d.execute(text(f'SELECT COUNT(*) FROM "{n}"')).scalar() for n in existing)
        if rows_there == 0:  # empty tables from an earlier attempt: rebuild them from the current models
            Base.metadata.drop_all(dst)
    Base.metadata.create_all(dst)
    src_tables = set(inspect(src).get_table_names())
    tables = [t for t in Base.metadata.sorted_tables if t.name in src_tables]
    with dst.connect() as d:
        busy = [t.name for t in tables if d.execute(select(func.count()).select_from(t)).scalar()]
    if busy:
        print("PostgreSQL already has rows in:", ", ".join(busy), "- nothing copied.")
        return 1
    src_cols = {t: {c["name"] for c in inspect(src).get_columns(t)} for t in src_tables}
    report = []
    with src.connect() as s, dst.begin() as d:
        for t in tables:
            cols = [c for c in t.columns if c.name in src_cols[t.name]]
            rows = [dict(r._mapping) for r in s.execute(select(*cols))]
            # SQLite keeps datetimes without a timezone; the app wrote them in UTC. Mark them as UTC, or PostgreSQL
            # would read them as its own local time and shift every date.
            for r in rows:
                for k, v in r.items():
                    if isinstance(v, datetime) and v.tzinfo is None:
                        r[k] = v.replace(tzinfo=timezone.utc)
            for i in range(0, len(rows), 500):
                d.execute(t.insert(), rows[i:i + 500])
            report.append((t.name, len(rows)))
        for t in tables:  # move each serial sequence past the copied ids
            pk = list(t.primary_key.columns)
            if len(pk) == 1 and pk[0].autoincrement in (True, "auto") and pk[0].type.python_type is int:
                d.execute(text(f"SELECT setval(pg_get_serial_sequence('{t.name}', '{pk[0].name}'), "
                               f"COALESCE((SELECT MAX({pk[0].name}) FROM \"{t.name}\"), 0) + 1, false)"))
    bad = []
    with dst.connect() as d:
        for name, n in report:
            got = d.execute(text(f'SELECT COUNT(*) FROM "{name}"')).scalar()
            if got != n:
                bad.append(f"{name}: {n} -> {got}")
    print(f"Copied {sum(n for _, n in report)} rows in {len(report)} tables.")
    skipped = sorted(src_tables - {t.name for t in tables})
    if skipped:
        print("Not part of the app's models (left in SQLite):", ", ".join(skipped))
    if bad:
        print("COUNT MISMATCH:", "; ".join(bad))
        return 2
    print("Row counts match.")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1], sys.argv[2]))
