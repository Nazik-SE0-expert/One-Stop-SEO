"""Monitoring Agent: re-audits the site and reports what changed since the last crawl (all MEASURED).

It records uptime of the start page, SSL expiry, new and resolved issues, pages added/removed, and changes to
status codes, titles, descriptions, H1s, canonicals and noindex. Alerts can be emailed to the project owner
(only if SMTP is configured and the owner switched alerts on). A background scheduler runs it periodically
for projects that enabled monitoring.
"""
import smtplib
import threading
import time
import traceback
from datetime import datetime, timedelta, timezone
from email.message import EmailMessage

from sqlalchemy import select

from ..config import settings
from ..db import SessionLocal
from ..models import AgentResult, AuditIssue, CrawledPage, MonitorSchedule, Project, User
from .base import Agent, AgentContext, AgentSkipped
from .research import WebsiteAuditAgent

WATCHED_FIELDS = ("status", "title", "meta_description", "h1", "canonical", "noindex")


def _snap(data: dict, status) -> dict:
    return {"status": status, "title": data.get("title"), "meta_description": data.get("meta_description"),
            "h1": (data.get("h1") or [None])[0], "canonical": data.get("canonical"),
            "noindex": "noindex" in f"{data.get('meta_robots', '')},{data.get('x_robots_tag', '')}",
            "response_ms": data.get("response_ms"), "error": data.get("error")}


def _latest(db, project_id: int, result_type: str):
    return db.scalars(select(AgentResult).where(AgentResult.project_id == project_id,
                                                AgentResult.result_type == result_type)
                      .order_by(AgentResult.id.desc())).first()


def _send_alert(to: str, project_name: str, alerts: list[str]) -> str:
    if not (settings.smtp_host and settings.smtp_from):
        return "not sent: SMTP is not configured"
    msg = EmailMessage()
    msg["Subject"] = f"[One-Stop SEO] {len(alerts)} monitoring alert(s) for {project_name}"
    msg["From"], msg["To"] = settings.smtp_from, to
    msg.set_content("The Monitoring Agent found:\n\n" + "\n".join(f"- {a}" for a in alerts) +
                    "\n\nOpen the Monitoring tab in One-Stop SEO for details.")
    try:
        with smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=30) as smtp:
            if settings.smtp_use_tls:
                smtp.starttls()
            if settings.smtp_username:
                smtp.login(settings.smtp_username, settings.smtp_password)
            smtp.send_message(msg)
        return f"sent to {to}"
    except (smtplib.SMTPException, OSError) as e:
        return f"failed: {e}"


class MonitoringAgent(Agent):
    name = "Monitoring Agent"
    description = ("Re-crawls the site on demand or on a schedule and reports uptime, SSL expiry, new and fixed "
                   "issues, and changes to pages since the previous crawl. Can email alerts.")

    def run(self, ctx: AgentContext) -> dict:
        p, db = ctx.project, ctx.db
        if not p.website_url:
            raise AgentSkipped("Add a website URL to monitor.")
        prev_pages = {c.url: _snap(c.data, c.status_code)
                      for c in db.scalars(select(CrawledPage).where(CrawledPage.project_id == p.id)).all()}
        prev_issues = {(i.url, i.issue_type): i.severity
                       for i in db.scalars(select(AuditIssue).where(AuditIssue.project_id == p.id)).all()}
        prev_summary = _latest(db, p.id, "audit_summary")
        score_before = prev_summary.output.get("health_score") if prev_summary else None
        baseline_at = prev_summary.created_at.isoformat() if prev_summary else None

        audit = WebsiteAuditAgent().run(ctx)  # new crawl + audit, stored as the latest results

        now_pages_rows = db.scalars(select(CrawledPage).where(CrawledPage.project_id == p.id)
                                    .order_by(CrawledPage.id)).all()
        now_pages = {c.url: _snap(c.data, c.status_code) for c in now_pages_rows}
        now_issues = {(i.url, i.issue_type): i.severity
                      for i in db.scalars(select(AuditIssue).where(AuditIssue.project_id == p.id)).all()}
        has_baseline = bool(prev_pages)
        common = set(prev_pages) & set(now_pages)

        def comparable(url: str) -> bool:
            """Only pages both crawls checked (and site-wide findings) can be compared. On a large site each crawl
            may cover different pages, and a page missing from one crawl is not a new or a fixed issue."""
            return url in common or (url not in prev_pages and url not in now_pages)

        new_issues = [{"url": u, "issue_type": t, "severity": s} for (u, t), s in now_issues.items()
                      if (u, t) not in prev_issues and comparable(u)] if has_baseline else []
        resolved = [{"url": u, "issue_type": t, "severity": s} for (u, t), s in prev_issues.items()
                    if (u, t) not in now_issues and comparable(u)] if has_baseline else []
        changes = []
        for url in sorted(set(prev_pages) & set(now_pages)):
            for f in WATCHED_FIELDS:
                if prev_pages[url][f] != now_pages[url][f]:
                    changes.append({"url": url, "field": f, "before": prev_pages[url][f], "after": now_pages[url][f]})

        start = now_pages_rows[0] if now_pages_rows else None
        home = _snap(start.data, start.status_code) if start else {}
        alerts = []
        if not start or home.get("error") or home.get("status") != 200:
            alerts.append(f"Start page is not responding normally (status {home.get('status')}, {home.get('error') or 'no error text'}).")
        days = audit.get("ssl_days_left")
        if days is not None and days < 30:
            alerts.append(f"SSL certificate expires in {days} day(s).")
        high_new = [i for i in new_issues if i["severity"] == "high"]
        if high_new:
            alerts.append(f"{len(high_new)} new high-severity issue(s), e.g. {high_new[0]['issue_type']} on {high_new[0]['url']}.")
        for c in changes:
            if c["field"] == "noindex" and c["after"]:
                alerts.append(f"Page became noindex: {c['url']}")
            if c["field"] == "status" and (c["after"] or 0) >= 400 and (c["before"] or 0) < 400:
                alerts.append(f"Page now returns {c['after']}: {c['url']}")
        score_after = audit.get("health_score")
        if score_before is not None and score_after is not None and score_after <= score_before - 10:
            alerts.append(f"Health score dropped from {score_before} to {score_after}.")

        report = {
            "baseline": baseline_at, "has_baseline": has_baseline,
            "score_before": score_before, "score_after": score_after,
            "start_page": {"url": start.url if start else p.website_url, "status": home.get("status"),
                           "response_ms": home.get("response_ms"), "error": home.get("error")},
            "ssl_days_left": days, "pages_before": len(prev_pages), "pages_after": len(now_pages),
            "pages_added": sorted(set(now_pages) - set(prev_pages))[:50] if has_baseline else [],
            "pages_removed": sorted(set(prev_pages) - set(now_pages))[:50] if has_baseline else [],
            "pages_compared": len(common), "pages_only_in_one_crawl": len(set(prev_pages) ^ set(now_pages)),
            "new_issues": new_issues[:100], "resolved_issues": resolved[:100], "new_issues_total": len(new_issues),
            "resolved_issues_total": len(resolved), "page_changes": changes[:100], "alerts": alerts,
            "note": "" if has_baseline else "First monitoring run: this crawl is the baseline for future comparisons.",
            "checked_at": datetime.now(timezone.utc).isoformat(),
        }
        if alerts and ctx.inputs.get("email_alerts"):
            owner = db.get(User, p.user_id)
            report["email_alert"] = _send_alert(owner.email, p.project_name, alerts) if owner else "no owner email"
        ctx.save_result("monitoring_report", "measured", report, source="One-Stop SEO crawler")
        return {"alerts": len(alerts), "new_issues": len(new_issues), "resolved_issues": len(resolved),
                "health_score": score_after}


# ---------------- background scheduler ----------------
_started = False


def _due_schedules(db) -> list[MonitorSchedule]:
    now = datetime.now(timezone.utc)
    rows = db.scalars(select(MonitorSchedule).where(MonitorSchedule.enabled.is_(True))).all()
    due = []
    for s in rows:
        nxt = s.next_run_at
        if nxt is not None and nxt.tzinfo is None:
            nxt = nxt.replace(tzinfo=timezone.utc)  # SQLite returns naive datetimes
        if nxt is None or nxt <= now:
            due.append(s)
    return due


def run_due_once() -> int:
    """Start a monitoring workflow for every project whose schedule is due. Returns how many started."""
    from . import orchestrator  # local import: orchestrator imports this module
    db = SessionLocal()
    started = 0
    try:
        for s in _due_schedules(db):
            project = db.get(Project, s.project_id)
            if not project or not project.website_url:
                continue
            task = orchestrator.create_workflow(db, project, "monitoring",
                                                {"email_alerts": s.email_alerts, "scheduled": True})
            now = datetime.now(timezone.utc)
            s.last_run_at, s.next_run_at = now, now + timedelta(hours=max(1, s.interval_hours))
            db.commit()
            orchestrator.submit(task.id)
            started += 1
    finally:
        db.close()
    return started


def start_scheduler() -> None:
    global _started
    if _started or not settings.monitor_scheduler_enabled:
        return
    _started = True

    def loop():
        while True:
            try:
                run_due_once()
            except Exception:  # noqa: BLE001 - keep the scheduler alive
                traceback.print_exc()
            time.sleep(max(30, settings.monitor_check_interval_seconds))

    threading.Thread(target=loop, name="monitor-scheduler", daemon=True).start()
