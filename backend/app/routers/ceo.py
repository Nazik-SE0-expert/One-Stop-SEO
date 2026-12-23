"""AI SEO CEO Command Center API. Owner/admin only. Every write here changes CEO records only (finding status,
decisions, competitor watch list, notification settings, chat history); nothing in the platform."""
from __future__ import annotations

import threading
from datetime import timedelta

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import func
from sqlalchemy.orm import Session

from ..ceo import chat as ceo_chat
from ..ceo import findings as F
from ..ceo import jobs as ceo_jobs
from ..ceo import notify, reports
from ..ceo.collect import competitors as comp_mod
from ..ceo.collect import feeds
from ..ceo.db import get_ceo_db, same_database
from ..ceo.models import (ApiStatus, ChatTurn, Competitor, Evaluation, Finding, Heartbeat, Job, JobRun, Report,
                          Setting, Snapshot, SourceItem, now)
from ..config import settings
from ..models import User
from ..security import get_current_user

router = APIRouter(prefix="/api/ceo", tags=["ai-ceo"])


def is_ceo_admin(user: User) -> bool:
    emails = {e.strip().lower() for e in settings.ceo_admin_emails.split(",") if e.strip()}
    return bool(user.is_admin or user.email.lower() in emails)


def ceo_user(user: User = Depends(get_current_user)) -> User:
    if not is_ceo_admin(user):
        raise HTTPException(403, "The AI CEO Command Center is for the platform owner. Ask an admin to add your "
                                 "email to CEO_ADMIN_EMAILS.")
    return user


@router.get("/access")
def access(user: User = Depends(get_current_user), db: Session = Depends(get_ceo_db)):
    if not is_ceo_admin(user):
        return {"allowed": False}
    return {"allowed": True, "unread": notify.unread(db)["total"]}


ALERT_CATS = ("bug", "api", "content", "keyword", "technical", "product")


@router.get("/overview")
def overview(_: User = Depends(ceo_user), db: Session = Depends(get_ceo_db)):
    t = now()
    beats = db.query(Heartbeat).order_by(Heartbeat.beat_at.desc()).all()
    alive = [b for b in beats if t - b.beat_at < timedelta(minutes=3)]
    jobs = db.query(Job).all()
    upcoming = sorted((j for j in jobs if j.enabled and j.next_run_at), key=lambda j: j.next_run_at)
    last = max((j.last_run_at for j in jobs if j.last_run_at), default=None)
    open_q = db.query(Finding).filter(Finding.status.in_(["new", "saved"]))
    by_pri = dict(db.query(Finding.priority, func.count()).filter(Finding.status == "new").group_by(Finding.priority).all())
    pending_rec = db.query(func.count(Finding.id)).filter(Finding.decision == "", Finding.status.notin_(F.CLOSED),
                                                         Finding.priority.in_(["P0", "P1", "P2"])).scalar()
    health = (db.get(Setting, "module_health") or Setting(value={})).value
    scored = [m for m in health.get("modules", []) if m.get("score") is not None]
    comps = db.query(Competitor).filter(Competitor.enabled.is_(True)).all()
    return {
        "status": "running" if alive else "stopped",
        "workers": [{"worker": b.worker, "mode": b.mode, "beat_at": b.beat_at.isoformat(),
                     "alive": b in alive} for b in beats[:5]],
        "last_activity": last.isoformat() if last else None,
        "next": [{"job": j.name, "at": j.next_run_at.isoformat(), "what": ceo_jobs.JOBS.get(j.name, (0, 0, ""))[2]}
                 for j in upcoming[:5]],
        "findings_total": db.query(func.count(Finding.id)).scalar(),
        "open": open_q.count(), "new_by_priority": {p: by_pri.get(p, 0) for p in F.PRIORITY_RANK},
        "critical": by_pri.get("P0", 0) + by_pri.get("P1", 0), "pending_recommendations": pending_rec,
        "competitors": {"watched": len(comps), "checked": sum(1 for c in comps if c.last_checked)},
        "health": {"average": round(sum(m["score"] for m in scored) / len(scored)) if scored else None,
                   "modules": len(health.get("modules", [])), "at": health.get("at")},
        "unread": notify.unread(db), "channels": notify.channels(),
        "dead_jobs": [j.name for j in jobs if j.last_status == "dead"],
        "separate_database": not same_database(),
        "read_only": True,
    }


@router.get("/findings")
def list_findings(category: str = "", priority: str = "", status: str = "", decision: str = "", q: str = "",
                  view: str = "", limit: int = 50, offset: int = 0, _: User = Depends(ceo_user),
                  db: Session = Depends(get_ceo_db)):
    qry = db.query(Finding)
    if view == "alerts":
        qry = qry.filter(Finding.priority.in_(["P0", "P1"]), Finding.status.notin_(F.CLOSED))
    elif view == "recommendations":
        qry = qry.filter(Finding.recommendation != "", Finding.status.notin_(F.CLOSED),
                         Finding.category.notin_(["google", "industry"]) | Finding.priority.in_(["P0", "P1"]))
    if category:
        qry = qry.filter(Finding.category.in_(category.split(",")))
    if priority:
        qry = qry.filter(Finding.priority.in_(priority.split(",")))
    if status:
        qry = qry.filter(Finding.status.in_(status.split(",")))
    if decision:
        qry = qry.filter(Finding.decision.in_([d if d != "none" else "" for d in decision.split(",")]))
    if q:
        like = f"%{q.lower()}%"
        qry = qry.filter(func.lower(Finding.title).like(like) | func.lower(Finding.finding).like(like))
    total = qry.count()
    order = [Finding.priority, Finding.last_seen.desc()] if view in ("alerts", "recommendations") else [Finding.first_seen.desc()]
    rows = qry.order_by(*order).offset(max(0, offset)).limit(min(200, max(1, limit))).all()
    return {"total": total, "items": [F.as_dict(r) for r in rows]}


class FindingPatch(BaseModel):
    status: str | None = Field(default=None, pattern="^(new|reviewed|saved|dismissed|resolved)$")
    decision: str | None = Field(default=None, pattern="^(|accepted|rejected|deferred)$")
    decision_note: str | None = Field(default=None, max_length=2000)


@router.patch("/findings/{fid}")
def patch_finding(fid: int, body: FindingPatch, _: User = Depends(ceo_user), db: Session = Depends(get_ceo_db)):
    """Marks a CEO record. Accepting a recommendation records the decision only: the CEO never implements it."""
    f = db.get(Finding, fid)
    if not f:
        raise HTTPException(404, "Finding not found")
    if body.status is not None and body.status != f.status:
        F.log(f, "owner", "status", f"{f.status} -> {body.status}")
        f.status = body.status
    if body.decision is not None and body.decision != f.decision:
        F.log(f, "owner", "decision", f"{body.decision or 'decision cleared'}"
                                      + (f" (was {f.decision})" if f.decision else ""))
        f.decision, f.decided_at = body.decision, now() if body.decision else None
        if body.decision and f.status == "new":
            F.log(f, "owner", "status", "new -> reviewed (a decision was made)")
            f.status = "reviewed"
    if body.decision_note is not None and body.decision_note != f.decision_note:
        F.log(f, "owner", "note", body.decision_note[:300])
        f.decision_note = body.decision_note
    db.commit()
    return F.as_dict(f)


@router.get("/reports")
def list_reports(kind: str = "", _: User = Depends(ceo_user), db: Session = Depends(get_ceo_db)):
    q = db.query(Report)
    if kind:
        q = q.filter(Report.kind == kind)
    return [reports.as_dict(r, full=False) for r in q.order_by(Report.id.desc()).limit(60)]


@router.get("/reports/{rid}")
def get_report(rid: int, _: User = Depends(ceo_user), db: Session = Depends(get_ceo_db)):
    r = db.get(Report, rid)
    if not r:
        raise HTTPException(404, "Report not found")
    return reports.as_dict(r)


class ReportIn(BaseModel):
    kind: str = Field(default="daily", pattern="^(daily|weekly|monthly)$")


@router.post("/reports")
def make_report(body: ReportIn, _: User = Depends(ceo_user), db: Session = Depends(get_ceo_db)):
    return reports.as_dict(reports.build(db, body.kind))


@router.get("/evaluations")
def evaluations(kind: str = "", limit: int = 50, _: User = Depends(ceo_user), db: Session = Depends(get_ceo_db)):
    q = db.query(Evaluation)
    if kind:
        q = q.filter(Evaluation.kind == kind)
    rows = q.order_by(Evaluation.id.desc()).limit(min(200, limit)).all()
    return [{"id": e.id, "kind": e.kind, "task_id": e.task_id, "project_id": e.project_id, "subject": e.subject,
             "score": e.score, "issues": e.issues, "metrics": e.metrics, "method": e.method,
             "created_at": e.created_at.isoformat(), "run_at": e.run_at.isoformat() if e.run_at else None} for e in rows]


@router.get("/health")
def health(_: User = Depends(ceo_user), db: Session = Depends(get_ceo_db)):
    h = (db.get(Setting, "module_health") or Setting(value={})).value
    fails = db.query(Finding).filter(Finding.category.in_(["bug", "api"]), Finding.status.notin_(F.CLOSED)) \
        .order_by(Finding.last_seen.desc()).limit(20).all()
    return {"at": h.get("at"), "modules": h.get("modules", []), "method": "Per module, last 30 days: 60% success rate of "
            "finished runs + 40% share of CEO-checked runs without a high-severity issue (success rate only where the CEO "
            "does not check outputs). No score below 3 finished runs.", "recent_problems": [F.as_dict(f) for f in fails]}


class CompetitorIn(BaseModel):
    domain: str = Field(min_length=3, max_length=255)
    label: str = ""
    tier: str = Field(default="primary", pattern="^(primary|secondary|own)$")
    our_domain: str = ""


@router.get("/competitors")
def competitors(_: User = Depends(ceo_user), db: Session = Depends(get_ceo_db)):
    out = []
    for c in db.query(Competitor).order_by(Competitor.tier, Competitor.domain):
        snaps = db.query(Snapshot).filter(Snapshot.domain == c.domain).order_by(Snapshot.id.desc()).limit(2).all()
        out.append({"id": c.id, "domain": c.domain, "label": c.label, "tier": c.tier, "our_domain": c.our_domain,
                    "source": c.source, "enabled": c.enabled, "last_status": c.last_status,
                    "last_checked": c.last_checked.isoformat() if c.last_checked else None,
                    "snapshots": db.query(func.count(Snapshot.id)).filter(Snapshot.domain == c.domain).scalar(),
                    "urls": len(snaps[0].urls) if snaps else None, "home": snaps[0].home if snaps else None,
                    "changes": db.query(func.count(Finding.id)).filter(Finding.category == "competitor",
                                                                       Finding.title.like(f"{c.domain}%")).scalar()})
    return out


@router.post("/competitors")
def add_competitor(body: CompetitorIn, _: User = Depends(ceo_user), db: Session = Depends(get_ceo_db)):
    dom = comp_mod.norm_domain(body.domain)
    if "." not in dom or " " in dom:
        raise HTTPException(422, "Enter a domain such as example.com")
    c = db.query(Competitor).filter(Competitor.domain == dom).first() or Competitor(domain=dom)
    c.label, c.tier, c.our_domain, c.enabled = body.label or dom, body.tier, comp_mod.norm_domain(body.our_domain), True
    c.source = "owner"
    db.add(c)
    db.commit()
    return {"id": c.id, "domain": c.domain}


@router.delete("/competitors/{cid}")
def remove_competitor(cid: int, _: User = Depends(ceo_user), db: Session = Depends(get_ceo_db)):
    c = db.get(Competitor, cid)
    if not c:
        raise HTTPException(404, "Not found")
    c.enabled = False  # history (snapshots, findings) is kept
    db.commit()
    return {"ok": True}


@router.get("/research")
def research(kind: str = "", official: str = "", limit: int = 60, _: User = Depends(ceo_user),
             db: Session = Depends(get_ceo_db)):
    q = db.query(SourceItem)
    if kind:
        q = q.filter(SourceItem.kind.in_(kind.split(",")))
    if official in ("true", "false"):
        q = q.filter(SourceItem.official.is_(official == "true"))
    rows = q.order_by(func.coalesce(SourceItem.published_at, SourceItem.discovered_at).desc()).limit(min(300, limit)).all()
    return [{"id": s.id, "source": s.source, "kind": s.kind, "official": s.official, "title": s.title, "url": s.url,
             "summary": s.summary, "published_at": s.published_at.isoformat() if s.published_at else None,
             "discovered_at": s.discovered_at.isoformat(), "modules": s.modules, "data": s.data} for s in rows]


@router.get("/jobs")
def jobs(_: User = Depends(ceo_user), db: Session = Depends(get_ceo_db)):
    out = []
    for j in db.query(Job).order_by(Job.name):
        out.append({"name": j.name, "what": ceo_jobs.JOBS.get(j.name, (0, 0, ""))[2], "interval_minutes": j.interval_minutes,
                    "enabled": j.enabled, "status": j.last_status, "summary": j.last_summary, "error": j.last_error[:600],
                    "failures": j.failures, "runs": j.runs, "seconds": j.last_seconds,
                    "last_run_at": j.last_run_at.isoformat() if j.last_run_at else None,
                    "next_run_at": j.next_run_at.isoformat() if j.next_run_at else None})
    recent = db.query(JobRun).order_by(JobRun.id.desc()).limit(40).all()
    return {"jobs": out, "recent": [{"job": r.job, "status": r.status, "summary": r.summary[:300], "error": r.error[:300],
                                     "seconds": r.seconds, "at": r.started_at.isoformat()} for r in recent]}


@router.post("/jobs/{name}/run")
def run_now(name: str, _: User = Depends(ceo_user), db: Session = Depends(get_ceo_db)):
    """Runs one research/monitoring job now (in the background). Jobs only read and write CEO records."""
    if name not in ceo_jobs.JOBS:
        raise HTTPException(404, "Unknown job")
    j = db.get(Job, name)
    if j and not j.enabled:
        j.enabled, j.failures, j.last_status = True, 0, "never"  # manual retry of a dead job
        db.commit()
    threading.Thread(target=ceo_jobs.run_job, args=(name, True), daemon=True).start()
    return {"started": name}


# outside sources the CEO uses: purpose, cost, limits, credentials
API_REGISTRY = [
    ("Google Search Central Blog", "Official Google Search announcements", "free", "RSS, no key", "none"),
    ("Search Central documentation updates", "Changes to Google Search documentation", "free", "RSS, no key", "none"),
    ("Google Search Status Dashboard", "Confirmed ranking updates and incidents", "free", "JSON, no key", "none"),
    ("Chrome for Developers blog", "Chrome, Lighthouse and Core Web Vitals news", "free", "RSS, no key", "none"),
    ("web.dev blog", "Web performance and Core Web Vitals guidance", "free", "RSS, no key", "none"),
    ("Bing Webmaster blog", "Bing and IndexNow announcements", "free", "RSS, no key", "none"),
    ("Search Engine Roundtable", "Industry news (third-party, unconfirmed)", "free", "RSS, no key", "none"),
    ("GitHub API", "Open-source projects and releases", "free", "60 requests/hour without a token, 5,000 with GITHUB_TOKEN",
     "optional GITHUB_TOKEN"),
    ("Competitor sites", "Public home pages and sitemaps (robots.txt respected)", "free", "1 request / 1.5 s per site",
     "none"),
    ("Audit cross-check", "Fresh fetch of audited start pages", "free", "3 pages a day", "none"),
    ("AI model (chat, optional reviews)", "Answers in CEO Chat; optional content reviews", "free tier or paid, as "
     "configured", "provider limits", "LLM_PROVIDER key (already used by the platform)"),
    ("Email (SMTP)", "Alert emails", "depends on your mail provider", "provider limits", "SMTP_* + CEO_ALERT_EMAIL"),
    ("Telegram Bot API", "Alert messages", "free", "about 30 messages/second", "TELEGRAM_BOT_TOKEN + TELEGRAM_CHAT_ID"),
]


@router.get("/apis")
def apis(_: User = Depends(ceo_user), db: Session = Depends(get_ceo_db)):
    stat = {a.name: a for a in db.query(ApiStatus)}
    ch = notify.channels()
    out = []
    for name, purpose, cost, quota, creds in API_REGISTRY:
        a = stat.get(name)
        configured = {"Email (SMTP)": ch["email"], "Telegram Bot API": ch["telegram"],
                      "AI model (chat, optional reviews)": settings.llm_enabled}.get(name, True)
        out.append({"name": name, "purpose": purpose, "cost": cost, "quota": quota, "credentials": creds,
                    "configured": configured, "calls": a.calls if a else 0, "errors": a.errors if a else 0,
                    "last_ok_at": a.last_ok_at.isoformat() if a and a.last_ok_at else None,
                    "last_error": a.last_error if a else "", "last_status": a.last_status if a else "",
                    "state": ("not configured" if not configured else "never used" if not a else
                              "failing" if a.consecutive_errors >= 3 else "ok" if a.last_ok_at else "error")})
    for name, url, why in feeds.UNAVAILABLE:
        out.append({"name": name, "purpose": "Industry news", "cost": "free", "quota": "", "credentials": "",
                    "configured": False, "calls": 0, "errors": 0, "last_ok_at": None, "last_error": why,
                    "last_status": "", "state": "unavailable", "url": url})
    return out


@router.get("/settings/notifications")
def get_notify(_: User = Depends(ceo_user), db: Session = Depends(get_ceo_db)):
    return {"settings": notify.get_settings(db), "channels": notify.channels()}


@router.put("/settings/notifications")
def put_notify(body: dict, _: User = Depends(ceo_user), db: Session = Depends(get_ceo_db)):
    try:
        return {"settings": notify.save_settings(db, body), "channels": notify.channels()}
    except ValueError as e:
        raise HTTPException(422, str(e)) from e


class ChatIn(BaseModel):
    question: str = Field(min_length=2, max_length=1000)


@router.post("/chat")
def ask(body: ChatIn, user: User = Depends(ceo_user), db: Session = Depends(get_ceo_db)):
    res = ceo_chat.answer(db, body.question)
    db.add(ChatTurn(user_id=user.id, question=body.question, answer=res["answer"], basis=res["basis"], cited=res["cited"]))
    db.commit()
    return res


@router.get("/chat")
def chat_history(user: User = Depends(ceo_user), db: Session = Depends(get_ceo_db)):
    rows = db.query(ChatTurn).filter(ChatTurn.user_id == user.id).order_by(ChatTurn.id.desc()).limit(30).all()
    return [{"id": r.id, "question": r.question, "answer": r.answer, "basis": r.basis, "cited": r.cited,
             "at": r.created_at.isoformat()} for r in reversed(rows)]


@router.get("/findings/{fid}")
def get_finding(fid: int, _: User = Depends(ceo_user), db: Session = Depends(get_ceo_db)):
    f = db.get(Finding, fid)
    if not f:
        raise HTTPException(404, "Finding not found")
    return F.as_dict(f)
