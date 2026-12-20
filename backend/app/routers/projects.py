import csv
import io
from datetime import datetime, timezone

from urllib.parse import urlparse

from fastapi import APIRouter, Depends, HTTPException, Response, UploadFile
from fastapi.responses import HTMLResponse
from pydantic import BaseModel, Field
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from ..agents import content_pipeline, orchestrator
from ..agents.base import LIVE_PROGRESS
from ..config import settings
from ..db import get_db
from ..models import (AgentResult, Approval, AuditIssue, AuditLog, BacklinkProspect, ChatMessage, Competitor, Contact,
                      CrawledPage, HuntCampaign, OutreachMessage, GeneratedPage, Integration, Keyword, Lead, MonitorSchedule, Project, SavedKeyword, Task, User)
from ..schemas import (ApprovalOut, ContactIn, ContentDraftIn, ContactOut, DecisionIn, OrchestrateIn, PageUpdateIn, ProjectIn,
                       ProjectOut, ScheduleIn, TaskOut, WorkflowIn)
from ..services.issue_guide import guide
from ..security import current_org_id, get_current_user, get_owned_project, log_action, resolve_org
from ..services import ai_visibility, content_checks, content_export, execution, llm, rank_grid, research_sources
from ..services.audit_rules import CATEGORIES, ISSUE_TYPES, category_of
from ..services.report import build_report
from ..services.site_render import export_zip, render_page

router = APIRouter(prefix="/api", tags=["projects"])


def delete_project_data(db: Session, project_id: int) -> None:
    for model in (Approval, AgentResult, CrawledPage, AuditIssue, Keyword, Competitor, BacklinkProspect,
                  GeneratedPage, Contact, AuditLog, MonitorSchedule, Integration, ChatMessage, OutreachMessage,
                  HuntCampaign, Lead, SavedKeyword):
        db.execute(delete(model).where(model.project_id == project_id))
    db.execute(delete(Task).where(Task.project_id == project_id, Task.parent_id.is_not(None)))
    db.execute(delete(Task).where(Task.project_id == project_id))
    db.execute(delete(Project).where(Project.id == project_id))
    db.commit()


# ---------- system status ----------
@router.get("/status")
def system_status():
    """Which integrations are configured. Shown in the UI so users know what is real."""
    return {
        "llm": {"enabled": settings.llm_enabled, "model": llm.model_name(), "default": settings.llm_provider,
                "providers": llm.providers(),
                "models": {"anthropic": settings.anthropic_model, "openai": settings.openai_model,
                           "ollama": settings.ollama_model,
                           **{n: llm._cloud_model(n) for n in llm.FREE_CLOUD}}},
        "surfer": {"enabled": bool(settings.surfer_api_key)},
        "google_results": {"dataforseo": settings.seo_provider_enabled, "serper": bool(settings.serper_api_key)},
        "seo_provider": {"enabled": settings.seo_provider_enabled, "name": "DataForSEO"},
        "email_sending": {"enabled": bool(settings.smtp_host and settings.smtp_from)},
        "pagespeed": {"enabled": True, "api_key": bool(settings.pagespeed_api_key),
                      "note": "Runs only when requested; without a key Google allows limited free use."},
        "monitor_scheduler": {"enabled": settings.monitor_scheduler_enabled},
        "audit_checks": len(ISSUE_TYPES),
        "research_sources": research_sources.sources_status(),
        "whatsapp_sending": {"enabled": False, "note": "WhatsApp Business API integration not implemented yet"},
        "cms_publishing": {"enabled": False, "note": "Changes to external websites must be applied manually"},
        "workflows": {k: v["label"] for k, v in orchestrator.WORKFLOWS.items()},
    }


# ---------- dashboard and tools ----------
def _latest_output(db: Session, project_id: int, result_type: str) -> tuple[dict | None, str | None]:
    r = db.scalars(select(AgentResult).where(AgentResult.project_id == project_id, AgentResult.result_type == result_type)
                   .order_by(AgentResult.id.desc())).first()
    return (r.output, r.created_at.isoformat()) if r else (None, None)


@router.get("/dashboard")
def dashboard(user: User = Depends(get_current_user), db: Session = Depends(get_db),
              org_id: int | None = Depends(current_org_id)):
    """One card per project with its latest headline numbers (each with its source/date), plus totals."""
    org = resolve_org(db, user, org_id)
    projects = db.scalars(select(Project).where(Project.org_id == org.id).order_by(Project.id.desc())).all()
    cards = []
    for p in projects:
        audit, audit_at = _latest_output(db, p.id, "audit_summary")
        kw, kw_at = _latest_output(db, p.id, "keyword_explorer")
        gap, gap_at = _latest_output(db, p.id, "competitor_gap")
        grid, grid_at = _latest_output(db, p.id, "rank_grid")
        pending = db.query(Approval).filter(Approval.project_id == p.id, Approval.decision == "pending").count()
        last = db.scalars(select(Task).where(Task.project_id == p.id, Task.parent_id.is_(None))
                          .order_by(Task.id.desc())).first()
        cards.append({
            "id": p.id, "name": p.project_name, "website_url": p.website_url, "main_keyword": p.main_keyword,
            "country": p.target_country, "pending_approvals": pending,
            "last_task": {"type": last.task_type, "status": last.status, "at": last.created_at.isoformat()} if last else None,
            "audit": {"health_score": audit.get("health_score"), "issues": audit.get("issues_total"), "at": audit_at} if audit else None,
            "keywords": {"seed": kw["seed"], "count": kw["summary"]["keywords"], "total_volume": kw["summary"]["total_volume"],
                         "mode": kw["mode"], "at": kw_at} if kw else None,
            "competitors": {"count": len(gap.get("competitors") or []), "missing": gap["summary"].get("missing"),
                            "missing_volume": gap["summary"].get("missing_volume"), "at": gap_at} if gap and gap.get("summary") else None,
            "rank_grid": {"keyword": grid["keyword"], "top3_share": grid["metrics"]["top3_share"],
                          "avg_rank_all": grid["metrics"]["avg_rank_all"], "at": grid_at} if grid else None,
        })
    return {"projects": cards, "totals": {
        "projects": len(cards), "pending_approvals": sum(c["pending_approvals"] for c in cards),
        "keyword_runs": db.query(AgentResult).join(Project, AgentResult.project_id == Project.id)
        .filter(Project.org_id == org.id, AgentResult.result_type == "keyword_explorer").count(),
        "grid_scans": db.query(AgentResult).join(Project, AgentResult.project_id == Project.id)
        .filter(Project.org_id == org.id, AgentResult.result_type == "rank_grid").count()}}


@router.get("/geocode")
def geocode(q: str, user: User = Depends(get_current_user)):
    """Find coordinates for an address (OpenStreetMap Nominatim). Called only when the user clicks 'Find'."""
    if len(q.strip()) < 3:
        raise HTTPException(400, "Type an address or place name")
    try:
        return rank_grid.geocode(q.strip()[:200])
    except Exception as e:  # noqa: BLE001 - external service
        raise HTTPException(502, f"Geocoding failed: {e}")


# ---------- projects ----------
@router.get("/projects", response_model=list[ProjectOut])
def list_projects(user: User = Depends(get_current_user), db: Session = Depends(get_db),
                  org_id: int | None = Depends(current_org_id)):
    org = resolve_org(db, user, org_id)
    return db.scalars(select(Project).where(Project.org_id == org.id).order_by(Project.id.desc())).all()


@router.post("/projects", response_model=ProjectOut, status_code=201)
def create_project(body: ProjectIn, user: User = Depends(get_current_user), db: Session = Depends(get_db),
                   org_id: int | None = Depends(current_org_id)):
    org = resolve_org(db, user, org_id)
    project = Project(user_id=user.id, org_id=org.id, **body.model_dump())
    db.add(project)
    db.commit()
    log_action(db, "create_project", project.project_name, user.id, project.id)
    return project


@router.get("/projects/{project_id}", response_model=ProjectOut)
def get_project(project_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return get_owned_project(project_id, user, db)


@router.put("/projects/{project_id}", response_model=ProjectOut)
def update_project(project_id: int, body: ProjectIn, user: User = Depends(get_current_user),
                   db: Session = Depends(get_db)):
    project = get_owned_project(project_id, user, db)
    for k, v in body.model_dump().items():
        setattr(project, k, v)
    db.commit()
    return project


@router.delete("/projects/{project_id}", status_code=204)
def remove_project(project_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    get_owned_project(project_id, user, db)
    delete_project_data(db, project_id)


# ---------- workflows and tasks ----------
@router.post("/projects/{project_id}/workflows", response_model=TaskOut, status_code=202)
def start_workflow(project_id: int, body: WorkflowIn, user: User = Depends(get_current_user),
                   db: Session = Depends(get_db)):
    project = get_owned_project(project_id, user, db)
    try:
        task = orchestrator.create_workflow(db, project, body.workflow, body.inputs)
    except ValueError as e:
        raise HTTPException(400, str(e))
    log_action(db, "start_workflow", body.workflow, user.id, project.id)
    orchestrator.submit(task.id)
    return task


@router.get("/agents")
def list_agents():
    """The Main Orchestrator and all specialist agents (public: contains no user data)."""
    return orchestrator.agent_catalog()


@router.post("/projects/{project_id}/orchestrate")
def orchestrate(project_id: int, body: OrchestrateIn, user: User = Depends(get_current_user),
                db: Session = Depends(get_db)):
    """Main Orchestrator: turn a plain-language request into a plan. Nothing runs until the user starts it."""
    project = get_owned_project(project_id, user, db)
    plan = orchestrator.plan_request(project, body.request)
    log_action(db, "orchestrate", f"{body.request[:200]} -> {[s['workflow'] for s in plan['steps']]}",
               user.id, project.id)
    return plan


@router.get("/projects/{project_id}/monitoring/schedule")
def get_schedule(project_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    get_owned_project(project_id, user, db)
    s = db.scalars(select(MonitorSchedule).where(MonitorSchedule.project_id == project_id)).first()
    return {"enabled": bool(s and s.enabled), "interval_hours": s.interval_hours if s else 24,
            "email_alerts": bool(s and s.email_alerts), "last_run_at": s.last_run_at if s else None,
            "next_run_at": s.next_run_at if s and s.enabled else None,
            "scheduler_running": settings.monitor_scheduler_enabled,
            "email_available": bool(settings.smtp_host and settings.smtp_from)}


@router.put("/projects/{project_id}/monitoring/schedule")
def set_schedule(project_id: int, body: ScheduleIn, user: User = Depends(get_current_user),
                 db: Session = Depends(get_db)):
    project = get_owned_project(project_id, user, db)
    if body.enabled and not project.website_url:
        raise HTTPException(400, "Add a website URL before enabling monitoring.")
    s = db.scalars(select(MonitorSchedule).where(MonitorSchedule.project_id == project_id)).first()
    if not s:
        s = MonitorSchedule(project_id=project_id)
        db.add(s)
    was_enabled = s.enabled
    s.enabled, s.interval_hours, s.email_alerts = body.enabled, body.interval_hours, body.email_alerts
    if body.enabled and not was_enabled:
        s.next_run_at = datetime.now(timezone.utc)  # first check soon after enabling
    db.commit()
    log_action(db, "monitoring_schedule", f"enabled={body.enabled} every {body.interval_hours}h", user.id, project_id)
    return get_schedule(project_id, user, db)


@router.get("/projects/{project_id}/tasks", response_model=list[TaskOut])
def list_tasks(project_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    get_owned_project(project_id, user, db)
    tasks = db.scalars(select(Task).where(Task.project_id == project_id).order_by(Task.id.desc()).limit(300)).all()
    for t in tasks:  # what a running workflow is doing right now (reported by the agent; never estimated)
        t.live = LIVE_PROGRESS.get(t.id) if t.status in ("queued", "running") else None
    return tasks


@router.get("/projects/{project_id}/content-jobs")
def content_jobs(project_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Content writing jobs (running and recent) with live progress, so several pages can be written at once."""
    get_owned_project(project_id, user, db)
    rows = db.scalars(select(Task).where(Task.project_id == project_id, Task.parent_id.is_(None),
                                         Task.task_type == "content_research_write").order_by(Task.id.desc()).limit(15)).all()
    retried = {(t.input or {}).get("retry_of") for t in rows}
    out = []
    for t in rows:
        if t.id in retried:  # replaced by a retry: show the new job only
            continue
        i = (t.input or {}).get("inputs") or t.input or {}
        appr = db.scalar(select(Approval.id).where(Approval.task_id == t.id, Approval.action_type == "approve_content"))
        out.append({"id": t.id, "status": t.status, "keyword": i.get("keyword", ""), "city": i.get("city", ""),
                    "min_words": i.get("min_words"), "max_words": i.get("max_words"), "writer": i.get("writer", ""),
                    "created_at": t.created_at, "started_at": t.started_at, "finished_at": t.finished_at,
                    "error": t.error, "approval_id": appr,
                    "progress": content_pipeline.PROGRESS.get(t.id) if t.status in ("queued", "running") else None})
    return out


@router.post("/projects/{project_id}/content-jobs/{task_id}/retry", response_model=TaskOut, status_code=202)
def retry_content_job(project_id: int, task_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Run a failed or interrupted content job again with the same inputs (a new job; the old one stays in history)."""
    project = get_owned_project(project_id, user, db)
    old = db.get(Task, task_id)
    if not old or old.project_id != project.id or old.parent_id is not None or old.task_type != "content_research_write":
        raise HTTPException(404, "Content job not found")
    task = orchestrator.create_workflow(db, project, old.task_type, {**{k: v for k, v in (old.input or {}).items() if k not in ("_resumes", "_queue")}, "retry_of": old.id})
    log_action(db, "retry_content_job", f"{task_id} -> {task.id}", user.id, project.id)
    orchestrator.submit(task.id)
    return task


# ---------- results ----------
@router.get("/projects/{project_id}/results")
def list_results(project_id: int, result_type: str | None = None, user: User = Depends(get_current_user),
                 db: Session = Depends(get_db)):
    get_owned_project(project_id, user, db)
    q = select(AgentResult).where(AgentResult.project_id == project_id)
    if result_type:
        q = q.where(AgentResult.result_type == result_type)
    rows = db.scalars(q.order_by(AgentResult.id.desc()).limit(50)).all()
    return [{"id": r.id, "task_id": r.task_id, "agent_name": r.agent_name, "result_type": r.result_type,
             "data_label": r.data_label, "source": r.source, "output": r.output, "created_at": r.created_at}
            for r in rows]


@router.get("/projects/{project_id}/audit")
def get_audit(project_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    get_owned_project(project_id, user, db)
    issues = db.scalars(select(AuditIssue).where(AuditIssue.project_id == project_id)).all()
    pages = db.scalars(select(CrawledPage).where(CrawledPage.project_id == project_id)).all()
    return {
        "categories": CATEGORIES,
        "checks": {k: {"severity": s, "category": c, "description": d, **guide(k)} for k, (s, c, d) in ISSUE_TYPES.items()},
        "analysis": _latest_output(db, project_id, "site_analysis")[0],
        "issues": [{"id": i.id, "url": i.url, "issue_type": i.issue_type, "severity": i.severity,
                    "category": category_of(i.issue_type), "detail": i.detail, "status": i.status} for i in issues],
        "pages": [{"url": p.url, "status_code": p.status_code, "title": p.data.get("title"),
                   "meta_description": p.data.get("meta_description"), "h1": p.data.get("h1"),
                   "word_count": p.data.get("word_count"), "response_ms": p.data.get("response_ms"),
                   "crawled_at": p.crawled_at} for p in pages],
    }


class WordPressConnectIn(BaseModel):
    site_url: str = Field(max_length=500)
    username: str = Field(min_length=1, max_length=200)
    app_password: str = Field(min_length=8, max_length=200)


def _wp_out(integ: Integration | None) -> dict:
    if not integ:
        return {"connected": False}
    return {"connected": integ.status == "connected", "status": integ.status, "base_url": integ.base_url,
            "username": integ.username, "info": integ.info, "created_at": integ.created_at.isoformat()}


@router.get("/projects/{project_id}/integrations/wordpress")
def wordpress_status(project_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    get_owned_project(project_id, user, db)
    return _wp_out(db.scalars(select(Integration).where(Integration.project_id == project_id,
                                                        Integration.kind == "wordpress")).first())


def _wp_connect(project_id: int, site_url: str, username: str, app_password: str, user: User, db: Session) -> dict:
    """Test the application password against the site, then store it encrypted. The password is never returned."""
    from ..security import encrypt_secret
    from ..services import wordpress
    get_owned_project(project_id, user, db)
    try:
        base = wordpress.check_site_url(site_url)
        client = wordpress.WPClient(base, username.strip(), app_password)
        try:
            info = client.site_info()
        finally:
            client.close()
    except wordpress.WPError as e:
        raise HTTPException(400, str(e))
    if not info["can_edit"]:
        raise HTTPException(400, "This WordPress user cannot edit pages. Use an Editor or Administrator account.")
    home = (info.get("url") or "").rstrip("/")  # a login or page address was entered: keep the site's home address
    if home.startswith("https://") and urlparse(home).hostname == urlparse(base).hostname:
        base = home
    integ = db.scalars(select(Integration).where(Integration.project_id == project_id,
                                                 Integration.kind == "wordpress")).first() or Integration(
        project_id=project_id, kind="wordpress", created_by=user.id)
    integ.base_url, integ.username, integ.status = base, username.strip(), "connected"
    integ.secret_enc = encrypt_secret(app_password.replace(" ", ""))
    integ.info = {k: info.get(k) for k in ("name", "seo_plugin", "user", "roles", "helper_plugin")}
    db.add(integ)
    db.commit()
    log_action(db, "wordpress_connected", f"{base} as {integ.username}", user.id, project_id)
    return _wp_out(integ)


@router.post("/projects/{project_id}/integrations/wordpress")
def wordpress_connect(project_id: int, body: WordPressConnectIn, user: User = Depends(get_current_user),
                      db: Session = Depends(get_db)):
    return _wp_connect(project_id, body.site_url, body.username, body.app_password, user, db)


class WordPressLoginIn(BaseModel):
    login_url: str = Field(max_length=500)
    username: str = Field(min_length=1, max_length=200)
    password: str = Field(min_length=1, max_length=500)


@router.post("/projects/{project_id}/integrations/wordpress/login")
def wordpress_login(project_id: int, body: WordPressLoginIn, user: User = Depends(get_current_user),
                    db: Session = Depends(get_db)):
    """Connect with the normal WordPress login: it is used once, on the user's own site, to have WordPress create
    an application password for One-Stop SEO, and is then dropped (never stored or logged). Only the application
    password is kept, encrypted, and the user can revoke it in WordPress."""
    from ..services import wordpress
    get_owned_project(project_id, user, db)
    try:
        home, app_password = wordpress.app_password_by_login(body.login_url, body.username.strip(), body.password)
    except wordpress.WPError as e:
        raise HTTPException(400, str(e))
    finally:
        body.password = ""
    return _wp_connect(project_id, home, body.username, app_password, user, db)


@router.get("/projects/{project_id}/integrations/wordpress/authorize")
def wordpress_authorize(project_id: int, site_url: str, return_url: str | None = None,
                        user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """The site's 'Authorize Application' page: the user logs in on their own WordPress and approves One-Stop SEO."""
    from ..services import wordpress
    get_owned_project(project_id, user, db)
    try:
        return wordpress.authorize_url(site_url, return_url)
    except wordpress.WPError as e:
        raise HTTPException(400, str(e))


@router.get("/integrations/wordpress/helper-plugin.zip")
def wordpress_helper_plugin(user: User = Depends(get_current_user)):
    """The optional One-Stop SEO Helper plugin (source in app/static): lets approved SEO title/description changes be
    saved through the REST API and shows whether the login header reaches WordPress."""
    import io
    import zipfile
    from pathlib import Path
    src = Path(__file__).resolve().parents[1] / "static" / "onestop-seo-helper.php"
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("onestop-seo-helper/onestop-seo-helper.php", src.read_text(encoding="utf-8"))
    return Response(buf.getvalue(), media_type="application/zip",
                    headers={"Content-Disposition": 'attachment; filename="onestop-seo-helper.zip"'})


@router.delete("/projects/{project_id}/integrations/wordpress")
def wordpress_disconnect(project_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    get_owned_project(project_id, user, db)
    db.execute(delete(Integration).where(Integration.project_id == project_id, Integration.kind == "wordpress"))
    db.commit()
    log_action(db, "wordpress_disconnected", "", user.id, project_id)
    return {"connected": False}


@router.get("/projects/{project_id}/ai-visibility")
def ai_visibility_overview(project_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Engines that can be checked now, and the visibility history (one point per check, oldest first)."""
    get_owned_project(project_id, user, db)
    rows = db.scalars(select(AgentResult).where(AgentResult.project_id == project_id,
                                                AgentResult.result_type == "geo_visibility")
                      .order_by(AgentResult.id.asc())).all()
    history = []
    for r in rows:
        o = r.output or {}
        history.append({"tested_at": o.get("tested_at") or r.created_at.isoformat(),
                        "visibility_rate": o.get("visibility_rate", o.get("mention_rate")),
                        "answers": o.get("answers", o.get("answered")), "runs_per_question": o.get("runs_per_question", 1),
                        "by_engine": {e: g.get("rate") for e, g in (o.get("by_engine") or {}).items()}})
    return {"engines": ai_visibility.engine_status(), "max_runs": ai_visibility.MAX_RUNS,
            "max_questions": ai_visibility.MAX_PROMPTS, "history": history}


@router.get("/projects/{project_id}/audit/export.csv")
def export_audit_csv(project_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Every issue with its affected URL, severity, why it matters and how to fix it."""
    get_owned_project(project_id, user, db)
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(["url", "issue", "severity", "category", "detail", "why_it_matters", "how_to_fix", "status"])
    for i in db.scalars(select(AuditIssue).where(AuditIssue.project_id == project_id)
                        .order_by(AuditIssue.severity, AuditIssue.issue_type, AuditIssue.url)).all():
        g = guide(i.issue_type)
        desc = ISSUE_TYPES.get(i.issue_type, ("", "", i.issue_type))[2]
        w.writerow([i.url, desc, i.severity, CATEGORIES.get(category_of(i.issue_type), ""), i.detail,
                    g["why"], g["fix"], i.status])
    return Response(buf.getvalue(), media_type="text/csv",
                    headers={"Content-Disposition": f'attachment; filename="audit-project-{project_id}.csv"'})


@router.get("/projects/{project_id}/keywords")
def get_keywords(project_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    get_owned_project(project_id, user, db)
    rows = db.scalars(select(Keyword).where(Keyword.project_id == project_id)).all()
    return [{"id": k.id, "phrase": k.phrase, "cluster": k.cluster, "intent": k.intent,
             "intent_label": k.intent_label, "idea_label": k.idea_label, "volume": k.volume, "cpc": k.cpc,
             "difficulty": k.difficulty, "provider": k.provider, "retrieved_at": k.retrieved_at} for k in rows]


@router.get("/projects/{project_id}/competitors")
def get_competitors(project_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    get_owned_project(project_id, user, db)
    return [{"id": c.id, "domain": c.domain, "data": c.data}
            for c in db.scalars(select(Competitor).where(Competitor.project_id == project_id)).all()]


@router.get("/projects/{project_id}/backlinks")
def get_backlinks(project_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    get_owned_project(project_id, user, db)
    rows = db.scalars(select(BacklinkProspect).where(BacklinkProspect.project_id == project_id)).all()
    rows = sorted(rows, key=lambda b: -(b.score if b.score is not None else -1))
    return [{"id": b.id, "domain": b.domain, "score": b.score, "evidence": b.evidence,
             "outreach_draft": b.outreach_draft, "status": b.status} for b in rows]


# ---------- approvals ----------
@router.get("/projects/{project_id}/approvals", response_model=list[ApprovalOut])
def list_approvals(project_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    get_owned_project(project_id, user, db)
    return db.scalars(select(Approval).where(Approval.project_id == project_id).order_by(Approval.id.desc())).all()


def _owned_approval(approval_id: int, user: User, db: Session) -> Approval:
    approval = db.get(Approval, approval_id)
    if not approval:
        raise HTTPException(404, "Approval not found")
    get_owned_project(approval.project_id, user, db)
    return approval


@router.post("/approvals/{approval_id}/decision", response_model=ApprovalOut)
def decide(approval_id: int, body: DecisionIn, user: User = Depends(get_current_user),
           db: Session = Depends(get_db)):
    approval = _owned_approval(approval_id, user, db)
    if approval.decision != "pending":
        raise HTTPException(409, "This item was already decided")
    if approval.action_type == "approve_content" and body.decision == "approved":
        checks = _recheck_content(db, approval, approval.payload.get("draft", {}))
        approval.payload = {**approval.payload, "checks": checks}
        db.commit()
        if not checks["can_approve"]:
            raise HTTPException(409, "This draft cannot be approved yet: " + "; ".join(checks.get("blocking") or [
                f"{len(checks['facts_needed'])} [FACT NEEDED] marker(s)"])[:600])
    if body.proposed_value is not None and approval.action_type not in ("send_campaign", "approve_content"):
        approval.proposed_value = body.proposed_value
    approval.decision, approval.decided_by = body.decision, user.id
    approval.decision_date = datetime.now(timezone.utc)
    db.commit()
    log_action(db, f"approval_{body.decision}", f"#{approval.id} {approval.action_type} {approval.target}",
               user.id, approval.project_id)
    if body.decision == "approved":
        execution.execute(db, approval)
    orchestrator.refresh_workflow_status(db, approval.task_id)
    return approval


def _recheck_content(db: Session, approval: Approval, draft: dict) -> dict:
    """Re-run the Stage 4 code checks against the stored research (names found there are 'verify', not 'unknown')."""
    p = approval.payload or {}
    research = db.get(AgentResult, p.get("research_result_id") or 0)
    raw = None
    if research:
        raw = db.scalars(select(AgentResult).where(AgentResult.task_id == research.task_id,
                                                   AgentResult.result_type == "content_research_raw")).first()
    research_text = content_pipeline.research_text_for(research.output if research else {},
                                                       raw.output.get("top_pages_text") if raw else {})
    others = []
    rows = db.scalars(select(AgentResult).where(AgentResult.project_id == approval.project_id,
                                                AgentResult.result_type == "content_draft")
                      .order_by(AgentResult.id.desc()).limit(20)).all()
    for r in rows:
        o = (r.output or {}).get("check_opts") or {}
        mine = (p.get("check_context") or {}).get("opts") or {}
        same_page = o.get("keyword") == mine.get("keyword") and (o.get("city") or "").lower() == (mine.get("city") or "").lower()
        if r.id == p.get("draft_result_id") or same_page:
            continue
        d = (r.output or {}).get("draft") or {}
        if d.get("title_tag"):
            others.append({"title": d["title_tag"], "text": content_checks.full_text(d), "city": o.get("city", "")})
    return content_pipeline.recheck(approval, draft, research_text, research.output if research else None, others[:10])


@router.get("/approvals/{approval_id}/export")
def export_content(approval_id: int, format: str = "html", user: User = Depends(get_current_user),
                   db: Session = Depends(get_db)):
    """Download an article as HTML (with meta, OG/Twitter tags and JSON-LD), Markdown or Word (DOCX)."""
    approval = _owned_approval(approval_id, user, db)
    if approval.action_type != "approve_content":
        raise HTTPException(400, "Not a content draft")
    draft = approval.payload.get("draft", {})
    name = content_export.slugify(draft.get("h1") or draft.get("title_tag") or approval.target)
    if format == "md":
        body, mime, ext = content_export.to_markdown(draft), "text/markdown; charset=utf-8", "md"
    elif format == "docx":
        body, ext = content_export.to_docx(draft), "docx"
        mime = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
    elif format == "html":
        body, mime, ext = content_export.to_html(draft), "text/html; charset=utf-8", "html"
    else:
        raise HTTPException(422, "format must be html, md or docx")
    return Response(body, media_type=mime, headers={"Content-Disposition": f'attachment; filename="{name}.{ext}"'})


@router.post("/approvals/{approval_id}/social")
def social_assets(approval_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Facebook, X thread, LinkedIn and YouTube versions of an article (AI, from the article's own facts),
    plus Open Graph / Twitter Card tags built from its title and description."""
    approval = _owned_approval(approval_id, user, db)
    if approval.action_type != "approve_content":
        raise HTTPException(400, "Not a content draft")
    draft = approval.payload.get("draft", {})
    article = content_export.to_markdown(draft)[:24000]
    try:
        out = llm.complete_json("social media editor", content_export.SOCIAL_TASK, llm.wrap_untrusted(article),
                                content_export.SOCIAL_SCHEMA,
                                {"facebook_post": str, "x_thread": list, "linkedin_post": str, "youtube": dict},
                                max_tokens=3500)
    except llm.LLMUnavailable as e:
        raise HTTPException(503, str(e))
    social = {**out, "og_twitter_tags": content_export.social_tags(draft), "label": "ai", "model": llm.model_name(),
              "generated_at": datetime.now(timezone.utc).isoformat()}
    approval.payload = {**approval.payload, "social": social}
    db.commit()
    log_action(db, "social_assets", f"approval {approval_id}", user.id, approval.project_id)
    return social


@router.put("/approvals/{approval_id}/content", response_model=ApprovalOut)
def edit_content(approval_id: int, body: ContentDraftIn, user: User = Depends(get_current_user),
                 db: Session = Depends(get_db)):
    """Edit an AI-written draft before approval. The code checks run again on every save."""
    approval = _owned_approval(approval_id, user, db)
    if approval.action_type != "approve_content":
        raise HTTPException(400, "Not a content draft")
    if approval.decision != "pending":
        raise HTTPException(409, "This draft was already decided")
    draft = {**approval.payload.get("draft", {}), **body.model_dump(exclude_none=True)}
    checks = _recheck_content(db, approval, draft)
    label = {**approval.payload.get("label", {}), "edited_by_user": True,
             "edited_at": datetime.now(timezone.utc).isoformat()}
    approval.payload = {**approval.payload, "draft": draft, "checks": checks, "label": label}
    approval.proposed_value = draft.get("title_tag", "")
    db.commit()
    log_action(db, "content_edited", f"#{approval.id} {approval.target}", user.id, approval.project_id)
    return approval


@router.post("/approvals/{approval_id}/rollback", response_model=ApprovalOut)
def rollback(approval_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    approval = _owned_approval(approval_id, user, db)
    try:
        execution.rollback(db, approval)
    except ValueError as e:
        raise HTTPException(400, str(e))
    log_action(db, "rollback", f"#{approval.id}", user.id, approval.project_id)
    return approval


# ---------- generated website ----------
def _pages(db, project_id):
    return db.scalars(select(GeneratedPage).where(GeneratedPage.project_id == project_id)
                      .order_by(GeneratedPage.position)).all()


@router.get("/projects/{project_id}/site/pages")
def site_pages(project_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    get_owned_project(project_id, user, db)
    return [{"id": p.id, "slug": p.slug, "nav_label": p.nav_label, "title": p.title,
             "meta_description": p.meta_description, "h1": p.h1, "target_keyword": p.target_keyword,
             "sections": p.sections, "faqs": p.faqs} for p in _pages(db, project_id)]


@router.put("/projects/{project_id}/site/pages/{page_id}")
def edit_page(project_id: int, page_id: int, body: PageUpdateIn, user: User = Depends(get_current_user),
              db: Session = Depends(get_db)):
    """Direct edits by the user are themselves human decisions, so they need no separate approval."""
    get_owned_project(project_id, user, db)
    page = db.get(GeneratedPage, page_id)
    if not page or page.project_id != project_id:
        raise HTTPException(404, "Page not found")
    for k, v in body.model_dump(exclude_none=True).items():
        setattr(page, k, v)
    db.commit()
    log_action(db, "edit_page", page.slug, user.id, project_id)
    return {"ok": True}


@router.get("/projects/{project_id}/site/preview/{slug}", response_class=HTMLResponse)
def preview(project_id: int, slug: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    project = get_owned_project(project_id, user, db)
    pages = _pages(db, project_id)
    page = next((p for p in pages if p.slug == slug), None)
    if not page:
        raise HTTPException(404, "Page not found")
    return render_page(project, page, pages, project.website_url)


@router.get("/projects/{project_id}/site/export")
def export_site(project_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    project = get_owned_project(project_id, user, db)
    pages = _pages(db, project_id)
    if not pages:
        raise HTTPException(404, "No generated website yet")
    log_action(db, "export_site", "", user.id, project_id)
    return Response(export_zip(project, pages, project.website_url), media_type="application/zip",
                    headers={"Content-Disposition": f'attachment; filename="site-{project_id}.zip"'})


# ---------- contacts (consent-based marketing) ----------
@router.get("/projects/{project_id}/contacts", response_model=list[ContactOut])
def list_contacts(project_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    get_owned_project(project_id, user, db)
    return db.scalars(select(Contact).where(Contact.project_id == project_id).order_by(Contact.id.desc())).all()


@router.post("/projects/{project_id}/contacts", response_model=ContactOut, status_code=201)
def add_contact(project_id: int, body: ContactIn, user: User = Depends(get_current_user),
                db: Session = Depends(get_db)):
    get_owned_project(project_id, user, db)
    c = Contact(project_id=project_id, **body.model_dump())
    db.add(c)
    db.commit()
    return c


@router.post("/projects/{project_id}/contacts/import")
async def import_contacts(project_id: int, file: UploadFile, user: User = Depends(get_current_user),
                          db: Session = Depends(get_db)):
    """CSV columns: name,email,phone,email_consent,whatsapp_consent,consent_source,tags (tags separated by ;)."""
    get_owned_project(project_id, user, db)
    text = (await file.read()).decode("utf-8-sig", errors="replace")
    truthy = {"1", "true", "yes", "y"}
    added = 0
    for row in csv.DictReader(io.StringIO(text)):
        db.add(Contact(project_id=project_id, name=(row.get("name") or "").strip(),
                       email=(row.get("email") or "").strip(), phone=(row.get("phone") or "").strip(),
                       email_consent=(row.get("email_consent") or "").strip().lower() in truthy,
                       whatsapp_consent=(row.get("whatsapp_consent") or "").strip().lower() in truthy,
                       consent_source=(row.get("consent_source") or "csv import").strip(),
                       tags=[t.strip() for t in (row.get("tags") or "").split(";") if t.strip()]))
        added += 1
    db.commit()
    return {"imported": added}


@router.post("/contacts/{contact_id}/unsubscribe", response_model=ContactOut)
def unsubscribe(contact_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    c = db.get(Contact, contact_id)
    if not c:
        raise HTTPException(404, "Contact not found")
    get_owned_project(c.project_id, user, db)
    c.unsubscribed = True
    db.commit()
    return c


@router.delete("/contacts/{contact_id}", status_code=204)
def delete_contact(contact_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    c = db.get(Contact, contact_id)
    if not c:
        raise HTTPException(404, "Contact not found")
    get_owned_project(c.project_id, user, db)
    db.delete(c)
    db.commit()


# ---------- report ----------
@router.get("/projects/{project_id}/report", response_class=HTMLResponse)
def report(project_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    project = get_owned_project(project_id, user, db)
    return build_report(db, project)
