"""Page Optimizer: the latest reports and re-validation after the draft was edited."""
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..agents import page_optimizer
from ..db import get_db
from ..models import AgentResult, Task, User
from ..security import get_current_user, get_owned_project, log_action

router = APIRouter(prefix="/api", tags=["page-optimizer"])


def _workflow(db: Session, project_id: int, workflow_id: int) -> Task:
    wf = db.get(Task, workflow_id)
    if not wf or wf.project_id != project_id or wf.task_type != "page_optimization" or wf.parent_id is not None:
        raise HTTPException(404, "Page optimisation run not found")
    return wf


def _reports(db: Session, workflow_id: int) -> list[AgentResult]:
    step_ids = db.scalars(select(Task.id).where(Task.parent_id == workflow_id)).all()
    if not step_ids:
        return []
    return db.scalars(select(AgentResult).where(AgentResult.task_id.in_(step_ids),
                                                AgentResult.result_type == "page_optimization_report")
                      .order_by(AgentResult.id.desc())).all()


@router.get("/projects/{project_id}/page-optimizer/runs")
def runs(project_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    get_owned_project(project_id, user, db)
    rows = db.scalars(select(Task).where(Task.project_id == project_id, Task.task_type == "page_optimization",
                                         Task.parent_id.is_(None)).order_by(Task.id.desc()).limit(20)).all()
    out = []
    for t in rows:
        rep = _reports(db, t.id)
        out.append({"id": t.id, "status": t.status, "error": t.error, "created_at": t.created_at,
                    "page": (t.input or {}).get("rewrite_url"), "keyword": (t.input or {}).get("keyword"),
                    "report_id": rep[0].id if rep else None})
    return out


@router.get("/projects/{project_id}/page-optimizer/{workflow_id}/report")
def report(project_id: int, workflow_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    get_owned_project(project_id, user, db)
    _workflow(db, project_id, workflow_id)
    rep = _reports(db, workflow_id)
    if not rep:
        raise HTTPException(404, "No report yet: the run is still working, or the page could not be analysed.")
    return {"id": rep[0].id, "created_at": rep[0].created_at, "versions": len(rep), **rep[0].output}


@router.post("/projects/{project_id}/page-optimizer/{workflow_id}/revalidate")
def revalidate(project_id: int, workflow_id: int, user: User = Depends(get_current_user),
               db: Session = Depends(get_db)):
    """Run the independent checks again on the draft as it is now (after edits in the editor) and say which of the
    earlier problems are now verified as fixed."""
    project = get_owned_project(project_id, user, db)
    _workflow(db, project_id, workflow_id)
    rep = _reports(db, workflow_id)
    if not rep:
        raise HTTPException(409, "There is no report to re-check yet.")
    new = page_optimizer.build_report(db, project.id, workflow_id, run_ai=False)
    before = {c["id"]: c["status"] for c in rep[0].output.get("checks") or []}
    new["fixed_since_last_check"] = [c["id"] for c in new["checks"] if before.get(c["id"]) == "fail" and c["status"] == "pass"]
    new["new_failures"] = [c["id"] for c in new["checks"] if c["status"] == "fail" and before.get(c["id"]) != "fail"]
    new["ai_review"] = rep[0].output.get("ai_review")  # the second opinion is not re-run on every check
    saved = AgentResult(task_id=rep[0].task_id, project_id=project.id, agent_name=rep[0].agent_name,
                        result_type="page_optimization_report", data_label="measured", output=new,
                        source="re-validation after edits")
    db.add(saved)
    db.commit()
    log_action(db, "page_optimizer_revalidate", str(workflow_id), user.id, project.id)
    return {"id": saved.id, "created_at": saved.created_at, "versions": len(rep) + 1, **new}
