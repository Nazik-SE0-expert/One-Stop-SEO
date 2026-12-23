"""CEO scheduler and worker.

Persistent job state (ceo_jobs), a lease so two workers never run the same job at once, exponential back-off on
failure, "dead" after 6 failures in a row (a dead-letter state: needs a manual retry), a heartbeat per worker, and
recovery after restart (expired leases are taken over). Run it as its own process for 24/7 operation:
    python -m app.ceo.worker
or inside the API process (CEO_WORKER_EMBEDDED=true, the default for local use).
"""
from __future__ import annotations

import logging
import os
import socket
import threading
import time
import traceback
from datetime import datetime, timedelta, timezone
from typing import Callable

from sqlalchemy import or_, update

from ..dberrors import is_connection_error
from .db import CeoSession
from .models import Heartbeat, Job, JobRun, now

log = logging.getLogger("onestopseo.ceo")
LEASE = timedelta(minutes=30)
MAX_FAILURES = 6
WORKER_ID = f"{socket.gethostname()}:{os.getpid()}"


def _platform_events(db, job):
    from . import monitor
    res = monitor.evaluate_new_runs(db, job.cursor or {})
    job.cursor = {"task_id": res.pop("task_id")}
    made = monitor.aggregate_issues(db)
    return f"evaluated {dict(res) or 'no new runs'}; {made} new recurring-issue findings"


def _failures(db, job):
    from . import monitor
    return f"{monitor.analyse_failures(db)} new failure findings; {monitor.check_timestamps(db)} timestamp findings"


def _google(db, job):
    from .collect import feeds
    names = {n for n, _, kind, _, _ in feeds.FEEDS if kind == "google"}
    s = feeds.collect(db, names)
    return f"{s['new']} new items, {s['findings']} findings" + (f", unavailable: {', '.join(s['failed'])}" if s["failed"] else "")


def _industry(db, job):
    from .collect import feeds
    names = {n for n, _, kind, _, _ in feeds.FEEDS if kind == "industry"}
    s = feeds.collect(db, names)
    return f"{s['new']} new items, {s['findings']} findings" + (f", unavailable: {', '.join(s['failed'])}" if s["failed"] else "")


def _competitors(db, job):
    from .collect import competitors
    s = competitors.run_due(db)
    return f"checked {s['checked']}: " + "; ".join(f"{r['domain']} {r.get('error') or str(r.get('new', 0)) + ' new URLs'}"
                                                   for r in s["results"])[:600]


def _github(db, job):
    from .collect import github
    s = github.collect(db)
    return f"{s['repos']} repos, {s['releases']} releases, {s['findings']} findings" + (
        f", failed: {len(s['failed'])}" if s["failed"] else "")


def _code(db, job):
    from .collect import code_review
    s = code_review.collect(db)
    return f"rules matched {s['matches']}, {s['findings']} new findings"


def _crosscheck(db, job):
    from . import monitor
    s = monitor.audit_crosscheck(db)
    return f"checked {s['checked']} pages, {s['differences']} differences"


def _health(db, job):
    from . import monitor
    from .models import Setting
    synced = monitor.resync_run_times(db)  # follow corrections made to platform run times
    h = monitor.module_health(db)
    row = db.get(Setting, "module_health") or Setting(key="module_health", value={})
    row.value = {"at": now().isoformat(), "modules": h}
    db.add(row)
    return f"{len(h)} modules scored" + (f"; {synced} run times re-synced from the platform" if synced else "")


def _api_watch(db, job):
    """Sources failing several times in a row become one finding each."""
    from .findings import New, record
    from .models import ApiStatus
    n = 0
    for a in db.query(ApiStatus).filter(ApiStatus.consecutive_errors >= 3):
        _, is_new = record(db, New(
            key=f"api-down|{a.name}|{a.last_ok_at.date() if a.last_ok_at else 'never'}", category="api", module="AI CEO sources",
            title=f"Data source failing: {a.name}", finding=f"{a.consecutive_errors} failures in a row. Last error: {a.last_error}",
            evidence={"calls": a.calls, "errors": a.errors, "last_ok": a.last_ok_at.isoformat() if a.last_ok_at else None},
            recommendation="Check whether the source moved, now blocks automated readers, or needs a key.",
            verification="Next run of the job succeeds.", priority="P2", confidence=90, basis="measured",
            confidence_note="Counted from the CEO's own requests."))
        n += int(is_new)
    return f"{n} new source alerts"


def _report(kind: str):
    def run(db, job):
        from . import reports
        r = reports.build(db, kind)
        return f"report #{r.id}"
    return run


def _notify(db, job):
    from . import notify
    r = notify.dispatch(db)
    return f"email {r['email']}, telegram {r['telegram']}" + (f" ({'; '.join(r['results'])})" if r["results"] else "")


# name -> (function, interval minutes, description)
JOBS: dict[str, tuple[Callable, int, str]] = {
    "platform_events": (_platform_events, 2, "Check every finished platform run"),
    "failures": (_failures, 30, "Analyse failed runs"),
    "google_updates": (_google, 30, "Google Search Central, docs updates, Search Status Dashboard, Chrome, web.dev"),
    "industry_news": (_industry, 180, "Bing Webmaster blog, Search Engine Roundtable (third-party)"),
    "competitors": (_competitors, 180, "Competitor sites (each at most once a day)"),
    "github": (_github, 1440, "GitHub repositories and releases"),
    "code_review": (_code, 1440, "Read-only review of the platform source code"),
    "audit_crosscheck": (_crosscheck, 1440, "Re-check audited pages against a fresh fetch"),
    "module_health": (_health, 60, "Product health score per module"),
    "api_watch": (_api_watch, 60, "Alert on failing data sources"),
    "notify": (_notify, 15, "Send email / Telegram alerts"),
    "daily_report": (_report("daily"), 1440, "Daily intelligence report"),
    "weekly_report": (_report("weekly"), 10080, "Weekly strategic report"),
    "monthly_report": (_report("monthly"), 43200, "Monthly trend report"),
}


def ensure_jobs() -> None:
    db = CeoSession()
    try:
        t = now()
        for i, (name, (_, minutes, _)) in enumerate(JOBS.items()):
            if not db.get(Job, name):
                first = t + timedelta(minutes=minutes) if name.endswith("_report") else t + timedelta(seconds=20 + 15 * i)
                db.add(Job(name=name, interval_minutes=minutes, next_run_at=first))
        db.commit()
    finally:
        db.close()


def _utc(d: datetime | None) -> datetime | None:
    return d if d is None or d.tzinfo else d.replace(tzinfo=timezone.utc)


def _acquire(db, name: str) -> bool:
    t = now()
    res = db.execute(update(Job).where(Job.name == name, Job.enabled.is_(True),
                                       or_(Job.lease_until.is_(None), Job.lease_until < t))
                     .values(lease_until=t + LEASE, lease_owner=WORKER_ID, last_status="running"))
    db.commit()
    return res.rowcount == 1


def run_job(name: str, manual: bool = False) -> dict:
    """Run one job now (if its lease is free). Returns {status, summary|error}."""
    fn = JOBS[name][0]
    db = CeoSession()
    try:
        if not _acquire(db, name):
            return {"status": "busy", "summary": "already running or disabled"}
        job = db.get(Job, name)
        db.refresh(job)
        start = time.monotonic()
        try:
            summary = fn(db, job) or ""
            db.commit()
            job.failures, job.last_status, job.last_error, job.last_ok_at = 0, "ok", "", now()
            job.last_summary = str(summary)[:2000]
            status, err = "ok", ""
        except Exception as e:  # noqa: BLE001 - recorded, backed off, never crashes the worker
            db.rollback()
            job = db.get(Job, name)
            err = f"{type(e).__name__}: {e}"[:1500]
            job.last_error = err + "\n" + traceback.format_exc(limit=4)[-1500:]
            if is_connection_error(e):
                # the platform database was unreachable (restarting, stopped): not the job's fault, so it does not
                # count towards "dead"; retried in 2 minutes
                job.last_status, status, summary = "waiting", "waiting", ""
                err = "Database unreachable - will retry: " + err
                log.warning("CEO job %s waiting for the database: %s", name, err[:300])
            else:
                job.failures = (job.failures or 0) + 1
                job.last_status = "dead" if job.failures >= MAX_FAILURES else "failed"
                status, summary = "failed", ""
                log.warning("CEO job %s failed: %s", name, err)
        secs = round(time.monotonic() - start, 2)
        job.runs = (job.runs or 0) + 1
        job.last_run_at, job.last_seconds = now(), secs
        if status == "ok":
            job.next_run_at = now() + timedelta(minutes=job.interval_minutes)
        elif status == "waiting":
            job.next_run_at = now() + timedelta(minutes=2)
        else:  # exponential back-off: 2, 4, 8 ... minutes, at most the normal interval
            job.next_run_at = now() + timedelta(minutes=min(job.interval_minutes, 2 ** job.failures))
        job.lease_until, job.lease_owner = None, ""
        if job.last_status == "dead":
            job.enabled = False
        db.add(JobRun(job=name, seconds=secs, status=status, summary=str(summary)[:2000], error=err, worker=WORKER_ID))
        db.commit()
        return {"status": status, "summary": summary, "error": err, "seconds": secs}
    finally:
        db.close()


def due_jobs() -> list[str]:
    db = CeoSession()
    try:
        t = now()
        return [j.name for j in db.query(Job).filter(Job.enabled.is_(True)).order_by(Job.next_run_at)
                if j.name in JOBS and (not j.next_run_at or _utc(j.next_run_at) <= t)
                and (not j.lease_until or _utc(j.lease_until) < t)]
    finally:
        db.close()


def beat(mode: str) -> None:
    db = CeoSession()
    try:
        hb = db.get(Heartbeat, WORKER_ID) or Heartbeat(worker=WORKER_ID, started_at=now(), mode=mode)
        hb.beat_at, hb.mode = now(), mode
        db.add(hb)
        db.commit()
    finally:
        db.close()


def loop(mode: str, stop: threading.Event | None = None, tick: float = 20.0) -> None:
    stop = stop or threading.Event()
    log.info("AI CEO worker %s started (%s)", WORKER_ID, mode)
    db_down = False
    while not stop.is_set():
        try:
            beat(mode)
            if db_down:
                log.warning("AI CEO worker: the database is reachable again; resuming jobs")
                db_down = False
            for name in due_jobs():
                if stop.is_set():
                    break
                run_job(name)
                beat(mode)
        except Exception as e:  # noqa: BLE001 - never let the worker thread die; try again next tick
            if is_connection_error(e):
                if not db_down:  # one line per outage, not a traceback every tick
                    log.warning("AI CEO worker: database unreachable, waiting (%s)", str(e).splitlines()[0][:200])
                db_down = True
            else:
                log.exception("CEO worker tick failed")
        stop.wait(tick)


_started = False


def start_embedded() -> None:
    global _started
    if _started:
        return
    _started = True
    threading.Thread(target=loop, args=("embedded",), name="ceo-worker", daemon=True).start()
