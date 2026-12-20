"""Leads + CRM endpoints: list/add/edit/delete leads, re-audit, draft outreach (for approval), CSV export."""
import csv
import io
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..db import get_db
from ..models import Approval, Lead, Task, User
from ..security import get_current_user, get_owned_project, log_action
from ..services import leads as leadsvc
from ..services import flows, llm

router = APIRouter(prefix="/api", tags=["leads"])


class LeadIn(BaseModel):
    name: str = Field(min_length=1, max_length=300)
    website: str = Field(default="", max_length=500)
    email: EmailStr | None = None
    phone: str = Field(default="", max_length=60)
    address: str = Field(default="", max_length=500)
    category: str = Field(default="", max_length=120)
    notes: str = Field(default="", max_length=5000)


class LeadPatch(BaseModel):
    stage: str | None = None
    notes: str | None = Field(default=None, max_length=5000)
    email: EmailStr | None = None
    phone: str | None = Field(default=None, max_length=60)
    do_not_contact: bool | None = None


def _out(l: Lead) -> dict:
    return {"id": l.id, "name": l.name, "website": l.website, "domain": l.domain, "email": l.email, "phone": l.phone,
            "address": l.address, "category": l.category, "source": l.source, "source_url": l.source_url,
            "stage": l.stage, "score": l.score, "audit": l.audit, "notes": l.notes, "do_not_contact": l.do_not_contact,
            "created_at": l.created_at.isoformat(), "updated_at": l.updated_at.isoformat()}


def _lead(db: Session, user: User, lead_id: int) -> Lead:
    lead = db.get(Lead, lead_id)
    if not lead:
        raise HTTPException(404, "Lead not found")
    get_owned_project(lead.project_id, user, db)
    return lead


@router.get("/projects/{project_id}/leads")
def list_leads(project_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    get_owned_project(project_id, user, db)
    rows = db.scalars(select(Lead).where(Lead.project_id == project_id).order_by(Lead.id.desc())).all()
    stages = {s: sum(1 for l in rows if l.stage == s) for s in leadsvc.STAGES}
    return {"leads": [_out(l) for l in rows], "stages": stages, "stage_order": leadsvc.STAGES,
            "checks": [{"id": c[0], "label": c[1], "points": c[2]} for c in leadsvc.CHECKS]}


@router.post("/projects/{project_id}/leads", status_code=201)
def add_lead(project_id: int, body: LeadIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    get_owned_project(project_id, user, db)
    lead = Lead(project_id=project_id, name=body.name.strip(), website=body.website.strip(),
                domain=leadsvc.domain_of(body.website), email=str(body.email or ""), phone=body.phone, address=body.address,
                category=body.category, notes=body.notes, source="manual")
    db.add(lead)
    db.commit()
    log_action(db, "lead_added", lead.name, user.id, project_id)
    return _out(lead)


@router.patch("/leads/{lead_id}")
def edit_lead(lead_id: int, body: LeadPatch, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    lead = _lead(db, user, lead_id)
    before = flows.lead_snapshot(lead)
    if body.stage is not None:
        if body.stage not in leadsvc.STAGES:
            raise HTTPException(422, f"stage must be one of {', '.join(leadsvc.STAGES)}")
        lead.stage = body.stage
    for f in ("notes", "phone", "do_not_contact"):
        if getattr(body, f) is not None:
            setattr(lead, f, getattr(body, f))
    if body.email is not None:
        lead.email = str(body.email)
    lead.updated_at = datetime.now(timezone.utc)
    db.commit()
    log_action(db, "lead_updated", f"#{lead.id} {lead.stage}", user.id, lead.project_id)
    flows.lead_changed(db, lead, before, user.id)
    return _out(lead)


@router.delete("/leads/{lead_id}", status_code=204)
def delete_lead(lead_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    lead = _lead(db, user, lead_id)
    pid = lead.project_id
    db.delete(lead)
    db.commit()
    log_action(db, "lead_deleted", f"#{lead_id}", user.id, pid)


@router.post("/leads/{lead_id}/audit")
def reaudit(lead_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    lead = _lead(db, user, lead_id)
    if not lead.website:
        raise HTTPException(400, "This lead has no website to audit.")
    lead.audit = leadsvc.audit_site(lead.website)
    lead.score = lead.audit.get("opportunity_score")
    lead.updated_at = datetime.now(timezone.utc)
    db.commit()
    return _out(lead)


@router.post("/leads/{lead_id}/outreach")
def draft_outreach(lead_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """AI drafts one e-mail from the audit facts. It becomes an Approval; nothing is sent until a human approves."""
    lead = _lead(db, user, lead_id)
    project = get_owned_project(lead.project_id, user, db)
    if lead.do_not_contact:
        raise HTTPException(400, "This lead is marked 'do not contact'.")
    failed = [{"finding": c["label"], "evidence": c["evidence"], "why": c["why"]}
              for c in (lead.audit or {}).get("checks", []) if c.get("passed") is False][:3]
    try:
        out = llm.complete_json(
            role="Outreach writer", task=leadsvc.OUTREACH_TASK,
            inputs=llm.wrap_untrusted({"sender": {"business": project.business_name or project.project_name,
                                                  "services": project.services, "website": project.website_url},
                                       "prospect": {"name": lead.name, "website": lead.website, "category": lead.category},
                                       "findings": failed}),
            schema_hint='{"subject": "...", "body": "..."}', required={"subject": str, "body": str}, max_tokens=900)
    except llm.LLMUnavailable as e:
        raise HTTPException(503, str(e))
    task = Task(project_id=project.id, task_type="lead_outreach", status="awaiting_approval", agent_name="Outreach writer")
    db.add(task)
    db.flush()
    a = Approval(project_id=project.id, task_id=task.id, action_type="send_outreach", target=lead.email or lead.name,
                 field="email", current_value="", proposed_value=out["body"].strip()[:5000],
                 reason=f"First contact with {lead.name}. Based on {len(failed)} audit finding(s).",
                 payload={"lead_id": lead.id, "subject": out["subject"].strip()[:200], "lead_name": lead.name,
                          "findings": failed, "label": "ai", "model": llm.model_name()})
    db.add(a)
    db.commit()
    log_action(db, "outreach_drafted", f"lead #{lead.id}", user.id, project.id)
    return {"approval_id": a.id, "subject": a.payload["subject"], "body": a.proposed_value}


@router.get("/projects/{project_id}/leads.csv")
def export_leads(project_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    get_owned_project(project_id, user, db)
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(["name", "website", "email", "phone", "address", "category", "stage", "opportunity_score", "top_issues",
                "do_not_contact", "source", "source_url", "notes"])
    for l in db.scalars(select(Lead).where(Lead.project_id == project_id).order_by(Lead.id)).all():
        w.writerow([l.name, l.website, l.email, l.phone, l.address, l.category, l.stage, "" if l.score is None else l.score,
                    "; ".join((l.audit or {}).get("top_issues", [])), "yes" if l.do_not_contact else "", l.source,
                    l.source_url, l.notes])
    return StreamingResponse(iter([buf.getvalue()]), media_type="text/csv",
                             headers={"Content-Disposition": f'attachment; filename="leads-{project_id}.csv"'})
