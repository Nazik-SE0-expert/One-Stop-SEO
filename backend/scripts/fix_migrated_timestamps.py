"""Find and correct timestamps shifted by an old SQLite -> PostgreSQL copy (fixed in sqlite_to_postgres.py).

The old copy inserted SQLite's timezone-less UTC values into `timestamp with time zone` columns, so PostgreSQL
read them as its own local time: on a UTC-8 server every copied time became 8 hours too late. This tool never
guesses: it compares every timestamp with the original SQLite file, row by row, and only corrects values that
differ by exactly the server's offset.

Steps (run from backend/, with DATABASE_URL pointing at PostgreSQL):
  1. Back up first and test the restore:   pg_dump -Fc -d onestopseo -f backup.dump  (then pg_restore into a scratch db)
  2. python scripts/fix_migrated_timestamps.py plan   --sqlite onestopseo.db --out plan.json
  3. python scripts/fix_migrated_timestamps.py apply  --plan plan.json            (dry run: always rolls back)
  4. python scripts/fix_migrated_timestamps.py apply  --plan plan.json --apply    (commits only if every check passes)
  5. python scripts/fix_migrated_timestamps.py verify --plan plan.json --backup-url postgresql+pg8000://.../scratch_db
  6. python scripts/fix_migrated_timestamps.py record --plan plan.json --sqlite onestopseo.db --backup backup.dump
     (re-runs the checks and shows the result in the AI SEO CEO Command Center under Reports)

Never deletes rows, never changes schemas, never touches rows created after the copy or values edited since.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sqlite3
import sys
from collections import Counter, defaultdict
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import sqlalchemy as sa  # noqa: E402

SHIFT = timedelta(hours=8)


def parse_sqlite(v) -> datetime | None:
    """SQLite stores the app's UTC times without a zone."""
    if v is None:
        return None
    d = datetime.fromisoformat(str(v))
    return d if d.tzinfo else d.replace(tzinfo=timezone.utc)


def classify(sqlite_value, pg_value, shift: timedelta = SHIFT) -> str:
    """same | shifted (exactly +shift: the copy bug) | changed (edited since; leave alone) | null"""
    s = parse_sqlite(sqlite_value)
    if s is None and pg_value is None:
        return "null"
    if s is None or pg_value is None:
        return "changed"
    if pg_value == s:
        return "same"
    if pg_value - s == shift:
        return "shifted"
    return "changed"


def _ts_columns(insp, table):
    return [c["name"] for c in insp.get_columns(table) if "TIMESTAMP" in str(c["type"]).upper()]


def compare(sqlite_path: str, pg_url: str, shift: timedelta = SHIFT) -> tuple[list[dict], dict]:
    src = sqlite3.connect(f"file:{sqlite_path}?mode=ro", uri=True)
    eng = sa.create_engine(pg_url)
    insp = sa.inspect(eng)
    src_tables = {r[0] for r in src.execute("select name from sqlite_master where type='table'")}
    plan, stats = [], defaultdict(Counter)
    with eng.connect() as c:
        c.exec_driver_sql("SET TIME ZONE 'UTC'")
        for t in sorted(insp.get_table_names()):
            cols = _ts_columns(insp, t)
            if not cols or t not in src_tables:
                continue
            pk = insp.get_pk_constraint(t)["constrained_columns"]
            scols = {r[1] for r in src.execute(f'PRAGMA table_info("{t}")')}
            cols = [x for x in cols if x in scols]
            sel = ", ".join(f'"{x}"' for x in pk + cols)
            srows = {tuple(r[:len(pk)]): r[len(pk):] for r in src.execute(f'SELECT {sel} FROM "{t}"')}
            prows = {tuple(r[:len(pk)]): r[len(pk):] for r in c.exec_driver_sql(f'SELECT {sel} FROM "{t}"')}
            stats[t]["rows_only_in_postgres"] = len(set(prows) - set(srows))
            for key in sorted(set(srows) & set(prows)):
                for col, sv, pv in zip(cols, srows[key], prows[key]):
                    k = classify(sv, pv, shift)
                    stats[t][k] += 1
                    if k == "shifted":
                        plan.append({"table": t, "pk": dict(zip(pk, key)), "column": col,
                                     "sqlite": parse_sqlite(sv).isoformat(), "pg_now": pv.isoformat(),
                                     "corrected": (pv - shift).isoformat()})
    return plan, {t: dict(s) for t, s in stats.items()}


def _where(p):
    return (" AND ".join(f'"{k}" = :pk_{k}' for k in p["pk"]), {f"pk_{k}": v for k, v in p["pk"].items()})


def apply(plan: list[dict], pg_url: str, commit: bool) -> dict:
    """Preview, guarded update and in-transaction validation; commits only with commit=True and all checks OK."""
    ts = datetime.fromisoformat
    conn = sa.create_engine(pg_url).connect()
    tx = conn.begin()
    res = {"planned": len(plan), "preview_ok": 0, "updated": 0, "validated": 0, "committed": False, "problems": []}
    ok = False
    try:
        conn.exec_driver_sql("SET TIME ZONE 'UTC'")
        for p in plan:
            w, params = _where(p)
            cur = conn.execute(sa.text(f'SELECT "{p["column"]}" FROM "{p["table"]}" WHERE {w}'), params).scalar()
            if cur == ts(p["pg_now"]):
                res["preview_ok"] += 1
            else:
                res["problems"].append(f"not as planned: {p['table']} {p['pk']} {p['column']} = {cur}")
        if res["preview_ok"] == len(plan):
            for p in plan:
                w, params = _where(p)
                params["old"] = ts(p["pg_now"])
                params["shift"] = ts(p["pg_now"]) - ts(p["corrected"])
                r = conn.execute(sa.text(f'UPDATE "{p["table"]}" SET "{p["column"]}" = "{p["column"]}" - :shift '
                                         f'WHERE {w} AND "{p["column"]}" = :old'), params)
                res["updated"] += r.rowcount
            for p in plan:
                w, params = _where(p)
                cur = conn.execute(sa.text(f'SELECT "{p["column"]}" FROM "{p["table"]}" WHERE {w}'), params).scalar()
                if cur == ts(p["sqlite"]) == ts(p["corrected"]):
                    res["validated"] += 1
        ok = res["preview_ok"] == res["updated"] == res["validated"] == len(plan)
        if not ok and not res["problems"]:
            res["problems"].append("counts did not match the plan")
    finally:
        if ok and commit:
            tx.commit()
            res["committed"] = True
        else:
            tx.rollback()
        conn.close()
    return res


def verify_against_backup(plan: list[dict], pg_url: str, backup_url: str) -> dict:
    """Cell-by-cell diff of every table, live vs a restored backup: only planned cells may differ."""
    planned = {(p["table"], json.dumps(p["pk"], sort_keys=True), p["column"]): p for p in plan}
    live, back = sa.create_engine(pg_url), sa.create_engine(backup_url)
    insp = sa.inspect(live)
    out = {"as_planned": 0, "unexpected": [], "row_set_changes": {}}
    with live.connect() as a, back.connect() as b:
        for c in (a, b):
            c.exec_driver_sql("SET TIME ZONE 'UTC'")
        for t in sorted(insp.get_table_names()):
            pk = insp.get_pk_constraint(t)["constrained_columns"]
            A = {tuple(r._mapping[k] for k in pk): dict(r._mapping) for r in a.exec_driver_sql(f'SELECT * FROM "{t}"')}
            B = {tuple(r._mapping[k] for k in pk): dict(r._mapping) for r in b.exec_driver_sql(f'SELECT * FROM "{t}"')}
            if set(A) != set(B):
                out["row_set_changes"][t] = {"only_live": len(set(A) - set(B)), "only_backup": len(set(B) - set(A))}
            for key in set(A) & set(B):
                for col, v in A[key].items():
                    if v == B[key][col]:
                        continue
                    p = planned.get((t, json.dumps(dict(zip(pk, key)), sort_keys=True, default=str), col))
                    if p and B[key][col] - v == datetime.fromisoformat(p["pg_now"]) - datetime.fromisoformat(p["corrected"]):
                        out["as_planned"] += 1
                    else:
                        out["unexpected"].append(f"{t} {key} {col}")
    return out


def health_checks(pg_url: str) -> dict:
    """Future-dated values per column (expiry/next-run columns are meant to be in the future) and orphan rows."""
    eng = sa.create_engine(pg_url)
    insp = sa.inspect(eng)
    out = {"future": {}, "foreign_keys": 0, "orphans": 0}
    with eng.connect() as c:
        for t in insp.get_table_names():
            for col in _ts_columns(insp, t):
                n = c.exec_driver_sql(f'select count(*) from "{t}" where "{col}" > now() + interval \'5 minutes\'').scalar()
                if n:
                    out["future"][f"{t}.{col}"] = n
            for fk in insp.get_foreign_keys(t):
                out["foreign_keys"] += 1
                on = " AND ".join(f'c."{x}" = p."{y}"' for x, y in zip(fk["constrained_columns"], fk["referred_columns"]))
                nn = " AND ".join(f'c."{x}" IS NOT NULL' for x in fk["constrained_columns"])
                out["orphans"] += c.exec_driver_sql(
                    f'select count(*) from "{t}" c where {nn} and not exists '
                    f'(select 1 from "{fk["referred_table"]}" p where {on})').scalar()
    return out


EXPECTED_FUTURE = ("expires_at", "next_run_at")  # columns whose values are meant to be ahead of now


def record_report(plan: list[dict], sqlite_path: str, pg_url: str, backup: str, note: str = "") -> int:
    """Re-run the checks now and store the result as a maintenance report in the CEO Command Center."""
    from app.ceo.db import CeoSession, init_ceo_db
    from app.ceo import maintenance
    remaining, stats = compare(sqlite_path, pg_url)
    hc = health_checks(pg_url)
    by_table = defaultdict(lambda: {"rows": set(), "cols": set(), "values": 0})
    for p in plan:
        d = by_table[p["table"]]
        d["rows"].add(json.dumps(p["pk"], sort_keys=True))
        d["cols"].add(p["column"])
        d["values"] += 1
    same = sum(s.get("same", 0) for s in stats.values())
    changed = {t: s["changed"] for t, s in stats.items() if s.get("changed")}
    newer = sum(s.get("rows_only_in_postgres", 0) for s in stats.values())
    unexpected_future = {k: v for k, v in hc["future"].items() if not k.endswith(EXPECTED_FUTURE)}
    bfile = Path(backup)
    sha = hashlib.sha256(bfile.read_bytes()).hexdigest() if bfile.is_file() else ""
    first = min((p for p in plan if p["table"] == "tasks"), key=lambda p: p["corrected"], default=None)
    examples = sorted((p for p in plan if p["table"] == "tasks" and p["column"] == "created_at"),
                      key=lambda p: p["pg_now"], reverse=True)[:5]
    sections = [
        {"heading": "What was wrong",
         "text": "When the database was copied from SQLite to PostgreSQL, stored times lost their timezone and were read "
                 "as server local time (UTC-8). Every copied time became 8 hours too late; only the most recent ones "
                 "showed as 'in the future'. The copy script was fixed so it cannot happen again."},
        {"heading": "How the affected values were identified",
         "text": "Every timestamp in every table was compared with the original SQLite file, row by row (by primary key). "
                 "Only values exactly 8:00:00 later than the original were corrected. Rows created after the copy and "
                 "values edited since were left alone."},
        {"heading": "Backup",
         "items": [{"text": f"File: {bfile}"}, {"text": f"SHA-256: {sha or 'file not found on this machine'}"},
                   *([{"text": note}] if note else [])]},
        {"heading": "Values corrected (moved back 8 hours)",
         "text": f"{len(plan)} values in {sum(len(d['rows']) for d in by_table.values())} rows across "
                 f"{len(by_table)} tables.",
         "table": [["Table", "Rows", "Columns", "Values"]] +
                  [[t, len(d["rows"]), ", ".join(sorted(d["cols"])), d["values"]] for t, d in sorted(by_table.items())]},
        {"heading": "Examples (tasks.created_at)",
         "table": [["Run", "Was stored as (UTC)", "Corrected to (UTC)"]] +
                  [[list(p["pk"].values())[0], p["pg_now"][:19].replace("T", " "), p["corrected"][:19].replace("T", " ")]
                   for p in examples]},
        {"heading": "Checks now",
         "items": [
             {"text": f"Against the SQLite original: {same} copied values match, {len(remaining)} still shifted."},
             {"text": "Edited after the copy, left as they are: " +
                      (", ".join(f"{t} ({n})" for t, n in changed.items()) or "none") + "."},
             {"text": f"Rows created after the copy (already correct, not touched): {newer}."},
             {"text": f"Foreign keys checked: {hc['foreign_keys']}; orphan rows: {hc['orphans']}."},
             {"text": "Values dated in the future: " + (", ".join(f"{k} {v}" for k, v in hc["future"].items()) or "none") +
                      (" (cache expiry / next-run times, meant to be in the future)" if hc["future"] and not unexpected_future else "")},
         ]},
        {"heading": "Result",
         "text": ("Corrected and verified: no copied timestamp is shifted any more." if not remaining and not hc["orphans"]
                  and not unexpected_future else "Not fully resolved: see the checks above.")},
    ]
    init_ceo_db()
    db = CeoSession()
    try:
        start = datetime.fromisoformat(first["corrected"]) if first else datetime.now(timezone.utc)
        r = maintenance.record(db, "Database maintenance: migrated timestamps corrected", start,
                               datetime.now(timezone.utc), sections)
        return r.id
    finally:
        db.close()


def check_backup(path: str) -> str:
    """'' if `path` is a readable pg_dump custom-format archive, else the reason it is not."""
    import shutil
    import subprocess
    p = Path(path) if path else None
    if not p or not p.is_file() or p.stat().st_size == 0:
        return "a backup file is required (--backup FILE from pg_dump -Fc), and it must exist and not be empty."
    exe = shutil.which("pg_restore") or str(Path.home() / "pgsql" / "bin" / "pg_restore.exe")
    if not Path(exe).exists():
        return "pg_restore was not found, so the backup cannot be checked; add PostgreSQL's bin folder to PATH."
    r = subprocess.run([exe, "--list", str(p)], capture_output=True, text=True)
    if r.returncode != 0 or "TABLE DATA" not in r.stdout:
        return f"the backup could not be read by pg_restore: {(r.stderr or r.stdout)[:300]}"
    return ""


def main(argv=None) -> int:
    from app.config import settings
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    p1 = sub.add_parser("plan"); p1.add_argument("--sqlite", required=True); p1.add_argument("--out", default="ts_plan.json")
    p2 = sub.add_parser("apply"); p2.add_argument("--plan", required=True); p2.add_argument("--apply", action="store_true")
    p2.add_argument("--backup", default="", help="pg_dump -Fc file of this database, taken just before (required with --apply)")
    p3 = sub.add_parser("verify"); p3.add_argument("--plan", required=True); p3.add_argument("--backup-url", required=True)
    p4 = sub.add_parser("record"); p4.add_argument("--plan", required=True); p4.add_argument("--sqlite", required=True)
    p4.add_argument("--backup", required=True); p4.add_argument("--note", default="")
    a = ap.parse_args(argv)
    url = settings.database_url
    if not url.startswith("postgresql"):
        print("DATABASE_URL is not PostgreSQL - nothing to do.")
        return 1
    if a.cmd == "plan":
        plan, stats = compare(a.sqlite, url)
        for t, s in stats.items():
            print(f"{t:24s} {s}")
        Path(a.out).write_text(json.dumps(plan, indent=1), encoding="utf-8")
        print(f"shifted values: {len(plan)} -> {a.out}")
        return 0
    plan = json.loads(Path(a.plan).read_text(encoding="utf-8"))
    if a.cmd == "apply":
        if not plan:
            print("Nothing to correct: the plan is empty (no shifted values). The database was not touched.")
            return 0
        if a.apply:
            problem = check_backup(a.backup)
            if problem:
                print("Refusing to change the database:", problem)
                return 1
        res = apply(plan, url, a.apply)
        print(json.dumps(res, indent=1))
        print("COMMITTED" if res["committed"] else "ROLLED BACK" + ("" if res["problems"] else " (dry run)"))
        return 0 if (res["committed"] or not a.apply) and not res["problems"] else 1
    if a.cmd == "verify":
        res = verify_against_backup(plan, url, a.backup_url)
        print(json.dumps(res, indent=1, default=str)[:4000])
        return 0 if res["as_planned"] == len(plan) and not res["unexpected"] else 1
    if a.cmd == "record":
        print("maintenance report id:", record_report(plan, a.sqlite, url, a.backup, a.note))
        return 0
    return 1


if __name__ == "__main__":
    sys.exit(main())
