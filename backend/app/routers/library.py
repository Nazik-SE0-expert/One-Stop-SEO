"""Research Library: every workflow run of every module, kept until the user removes it."""
import json
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Response
from pydantic import BaseModel, Field
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from ..agents import orchestrator
from ..agents.base import LIVE_PROGRESS
from ..db import get_db
from ..models import AgentResult, Approval, Project, Task, User
from ..security import current_org_id, get_current_user, get_owned_project, log_action, resolve_org
from ..services import report, run_report, system_status

router = APIRouter(prefix="/api", tags=["library"])

# An approval that was applied (website / page change) keeps its run: the history is needed for rollback.
APPLIED = ("applied",)


def _run(db: Session, task_id: int, user: User) -> tuple[Task, Project]:
    t = db.get(Task, task_id)
    if not t or t.parent_id is not None:
        raise HTTPException(404, "Research not found")
    return t, get_owned_project(t.project_id, user, db)


def _summary(t: Task, project: Project, n_results: int, types: list[str]) -> dict:
    i = t.input or {}
    live = LIVE_PROGRESS.get(t.id) if t.status in ("queued", "running") else None
    return {"id": t.id, "project_id": t.project_id, "project_name": project.project_name,
            "module": run_report.module_of(t.task_type), "task_type": t.task_type,
            "title": t.title or run_report.auto_title(t.task_type, i) or project.website_url or project.main_keyword
            or t.task_type.replace("_", " "),
            "auto_title": not t.title, "target": i.get("website_url") or i.get("website") or i.get("url") or "",
            "location": run_report.location_of(i), "status": t.status, "error": t.error, "kept": bool(t.kept),
            "created_at": t.created_at, "started_at": t.started_at, "finished_at": t.finished_at,
            "updated_at": (t.progress or {}).get("updated_at") or t.finished_at or t.started_at or t.created_at,
            "progress": t.progress, "live": live, "results": n_results, "result_types": types}


@router.get("/library")
def list_library(module: str = "", q: str = "", project_id: int | None = None, limit: int = 100,
                 user: User = Depends(get_current_user), db: Session = Depends(get_db),
                 org_id: int | None = Depends(current_org_id)):
    org = resolve_org(db, user, org_id)
    projects = {p.id: p for p in db.scalars(select(Project).where(Project.org_id == org.id)).all()}
    if not projects:
        return {"items": [], "modules": _module_list({})}
    stmt = select(Task).where(Task.parent_id.is_(None), Task.project_id.in_(projects)).order_by(Task.id.desc())
    if project_id:
        stmt = stmt.where(Task.project_id == project_id)
    if module:
        stmt = stmt.where(Task.task_type.in_(run_report.MODULES.get(module, ("", ""))[1]))
    rows = db.scalars(stmt.limit(1000)).all()
    counts: dict[str, int] = {}
    for t in db.scalars(select(Task).where(Task.parent_id.is_(None), Task.project_id.in_(projects))).all():
        m = run_report.module_of(t.task_type)
        counts[m] = counts.get(m, 0) + 1
    items = []
    for t in rows:
        step_ids = [s for s in db.scalars(select(Task.id).where(Task.parent_id == t.id)).all()] + [t.id]
        types = db.scalars(select(AgentResult.result_type).where(AgentResult.task_id.in_(step_ids))).all()
        item = _summary(t, projects[t.project_id], len(types), sorted(set(types)))
        if q and q.lower() not in f"{item['title']} {item['target']} {item['location']} {item['project_name']}".lower():
            continue
        items.append(item)
        if len(items) >= max(1, min(limit, 500)):
            break
    return {"items": items, "modules": _module_list(counts)}


def _module_list(counts: dict) -> list[dict]:
    return [{"key": k, "label": label, "count": counts.get(k, 0)} for k, (label, _) in run_report.MODULES.items()]


def _results(db: Session, t: Task) -> list[AgentResult]:
    step_ids = list(db.scalars(select(Task.id).where(Task.parent_id == t.id)).all()) + [t.id]
    return db.scalars(select(AgentResult).where(AgentResult.task_id.in_(step_ids)).order_by(AgentResult.id)).all()


@router.get("/library/{task_id}")
def get_run(task_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    t, p = _run(db, task_id, user)
    results = _results(db, t)
    steps = db.scalars(select(Task).where(Task.parent_id == t.id).order_by(Task.id)).all()
    return {**_summary(t, p, len(results), sorted({r.result_type for r in results})),
            "inputs": {k: v for k, v in (t.input or {}).items() if not k.startswith("_")},
            "steps": [{"agent": s.agent_name, "status": s.status, "error": s.error, "started_at": s.started_at,
                       "finished_at": s.finished_at} for s in steps],
            "outputs": [{"id": r.id, "type": r.result_type, "label": r.data_label, "source": r.source,
                         "agent": r.agent_name, "created_at": r.created_at, "output": r.output} for r in results]}


class RunPatch(BaseModel):
    title: str | None = Field(default=None, max_length=300)
    kept: bool | None = None


@router.patch("/library/{task_id}")
def patch_run(task_id: int, body: RunPatch, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    t, p = _run(db, task_id, user)
    if body.title is not None:
        t.title = body.title.strip()
    if body.kept is not None:
        t.kept = body.kept
    db.commit()
    log_action(db, "library_update", f"{task_id}", user.id, p.id)
    return {"id": t.id, "title": t.title, "kept": t.kept}


@router.delete("/library/{task_id}", status_code=204)
def remove_run(task_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Remove one run and only its own results (the UI asks for confirmation first). A run whose approved changes
    were applied to a website keeps its change history, because rollback needs it."""
    t, p = _run(db, task_id, user)
    if t.status in ("queued", "running"):
        raise HTTPException(409, "This research is still running. Wait for it to finish, then remove it.")
    if db.scalar(select(Approval.id).where(Approval.task_id == t.id, Approval.execution_status.in_(APPLIED))):
        raise HTTPException(409, "This run made approved changes. Its history is kept so the changes can be rolled back.")
    step_ids = list(db.scalars(select(Task.id).where(Task.parent_id == t.id)).all())
    db.execute(delete(AgentResult).where(AgentResult.task_id.in_(step_ids + [t.id])))
    db.execute(delete(Approval).where(Approval.task_id == t.id))
    db.execute(delete(Task).where(Task.id.in_(step_ids)))
    db.execute(delete(Task).where(Task.id == t.id))
    db.commit()
    log_action(db, "library_remove", f"{task_id} {t.task_type}", user.id, p.id)
    return Response(status_code=204)


@router.post("/library/{task_id}/rerun", status_code=202)
def rerun(task_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Run the same research again as a NEW record; the old one stays untouched."""
    t, p = _run(db, task_id, user)
    inputs = {k: v for k, v in (t.input or {}).items() if not k.startswith("_") and k != "retry_of"}
    new = orchestrator.create_workflow(db, p, t.task_type, {**inputs, "retry_of": t.id})
    orchestrator.submit(new.id)
    log_action(db, "library_rerun", f"{task_id} -> {new.id}", user.id, p.id)
    return {"id": new.id}


@router.get("/library/{task_id}/download")
def download(task_id: int, fmt: str = "json", user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    t, p = _run(db, task_id, user)
    results = _results(db, t)
    if not results:
        raise HTTPException(404, "This research has no saved results to download.")
    s = _summary(t, p, len(results), [])
    name = f"{s['module']}-{t.id}"
    if fmt == "json":
        body = {"research": {k: (v.isoformat() if isinstance(v, datetime) else v) for k, v in s.items()},
                "inputs": {k: v for k, v in (t.input or {}).items() if not k.startswith("_")},
                "results": [{"type": r.result_type, "label": r.data_label, "source": r.source, "agent": r.agent_name,
                             "created_at": r.created_at.isoformat(), "output": r.output} for r in results]}
        return Response(json.dumps(body, ensure_ascii=False, indent=2, default=str), media_type="application/json",
                        headers={"Content-Disposition": f'attachment; filename="{name}.json"'})
    title = f"{run_report.MODULES.get(s['module'], ('Research',))[0]}: {s['title']}"
    meta = (f"Run {t.id} - {t.created_at:%Y-%m-%d %H:%M} UTC - status {t.status}"
            + (f" - {s['location']}" if s["location"] else "") + f" - generated {datetime.now(timezone.utc):%Y-%m-%d %H:%M} UTC")
    legend = ("Every section is the saved output of this run, labelled measured / provider / ai / heuristic. "
              "Nothing here was added after the run. This document does not guarantee rankings.")
    secs = run_report.sections(results)
    if fmt == "html":
        return Response(report.render_html(title, meta, legend, secs), media_type="text/html",
                        headers={"Content-Disposition": f'attachment; filename="{name}.html"'})
    if fmt == "pdf":
        return Response(report.render_pdf(title, meta, legend, secs), media_type="application/pdf",
                        headers={"Content-Disposition": f'attachment; filename="{name}.pdf"'})
    raise HTTPException(400, "fmt must be json, html or pdf")


@router.post("/projects/default")
def default_project(user: User = Depends(get_current_user), db: Session = Depends(get_db),
                    org_id: int | None = Depends(current_org_id)):
    """The workspace modules run in. Created on first use, so no module ever asks for a 'project name'."""
    org = resolve_org(db, user, org_id)
    p = db.scalars(select(Project).where(Project.org_id == org.id).order_by(Project.id.desc())).first()
    if not p:
        p = Project(user_id=user.id, org_id=org.id, project_name="My research")
        db.add(p)
        db.commit()
        log_action(db, "create_project", "My research (automatic)", user.id, p.id)
    return {"id": p.id, "project_name": p.project_name, "website_url": p.website_url,
            "target_country": p.target_country, "main_keyword": p.main_keyword}


@router.get("/status/live")
def status_live(refresh: bool = False, user: User = Depends(get_current_user)):
    """Settings & Integrations -> System Status: every data source with a live green/red state and the reason."""
    return system_status.live_status(refresh)
