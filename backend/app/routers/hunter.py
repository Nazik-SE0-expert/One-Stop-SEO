"""Client Hunter API: prompt -> plan -> approval -> run; leads, scores, WhatsApp drafts/approval/sending, replies,
dashboard, activity log, CSV/Excel export, and the WhatsApp Cloud API webhook."""
from __future__ import annotations

import csv
import io
from collections import Counter
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response
from fastapi.responses import PlainTextResponse, StreamingResponse
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..config import settings
from ..db import get_db
from ..models import ChatMessage, HuntCampaign, Integration, Lead, OutreachMessage, User
from ..security import encrypt_secret, get_current_user, get_owned_project, log_action
from ..services import flows, hunt_prompt, hunter, llm
from ..services import whatsapp as wa

router = APIRouter(prefix="/api", tags=["client-hunter"])


def _now():
    return datetime.now(timezone.utc)


def _iso(d):
    return d.isoformat() if d else None


# ------------------------------------------------------------------ serializers
def _campaign(c: HuntCampaign) -> dict:
    alive = hunter.is_alive(c.id)
    return {"id": c.id, "prompt": c.prompt, "intent": c.intent, "plan": c.plan, "status": c.status,
            "interrupted": c.status in ("running", "paused") and not alive, "progress": c.progress, "result": c.result,
            "error": c.error, "created_at": _iso(c.created_at), "approved_at": _iso(c.approved_at), "finished_at": _iso(c.finished_at)}


def _lead(l: Lead, brief: bool = True) -> dict:
    d = {"id": l.id, "name": l.name, "website": l.website, "phone": l.phone, "email": l.email, "address": l.address,
         "category": l.category, "city": l.city, "rating": l.rating, "reviews": l.reviews, "maps_url": l.maps_url,
         "source": l.source, "source_url": l.source_url, "on_google_maps": l.on_google_maps, "lead_score": l.lead_score,
         "temperature": l.temperature, "seo_opportunity": l.score, "stage": l.stage, "interest": l.interest,
         "qualified": l.qualified, "do_not_contact": l.do_not_contact, "wa_number": l.wa_number, "wa_optin": l.wa_optin,
         "campaign_id": l.campaign_id, "hours": l.hours, "analysis": l.analysis, "analysis_label": l.analysis_label,
         "last_contacted_at": _iso(l.last_contacted_at), "last_reply_at": _iso(l.last_reply_at), "created_at": _iso(l.created_at)}
    if not brief:
        d.update({"audit": l.audit, "score_detail": l.score_detail, "notes": l.notes, "wa_optin_source": l.wa_optin_source})
    return d


def _msg(m: OutreachMessage, lead: Lead | None) -> dict:
    return {"id": m.id, "lead_id": m.lead_id, "lead_name": lead.name if lead else "", "lead_temperature": lead.temperature if lead else "",
            "wa_number": lead.wa_number if lead else "", "wa_optin": bool(lead and lead.wa_optin), "kind": m.kind, "body": m.body,
            "label": m.label, "status": m.status, "via": m.via, "error": m.error, "created_at": _iso(m.created_at),
            "approved_at": _iso(m.approved_at), "sent_at": _iso(m.sent_at),
            "click_to_chat": wa.click_to_chat(lead.wa_number, m.body) if lead and lead.wa_number and not lead.do_not_contact else ""}


def _get(db: Session, user: User, model, obj_id: int):
    obj = db.get(model, obj_id)
    if not obj:
        raise HTTPException(404, "Not found")
    get_owned_project(obj.project_id, user, db)
    return obj


# ------------------------------------------------------------------ commands / campaigns
class CommandIn(BaseModel):
    prompt: str = Field(min_length=3, max_length=2000)
    lead_ids: list[int] = Field(default_factory=list, max_length=1000)


@router.post("/projects/{project_id}/hunt/commands", status_code=201)
def new_command(project_id: int, body: CommandIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Read the command and build the plan. Only 'show top N' (read-only) runs at once; everything else waits."""
    project = get_owned_project(project_id, user, db)
    parsed = hunt_prompt.parse(body.prompt)
    plan = hunter.build_plan(parsed, project, body.lead_ids)
    c = HuntCampaign(project_id=project_id, user_id=user.id, prompt=body.prompt.strip(), intent=parsed["intent"] or "unknown",
                     plan=plan, status="awaiting_approval" if plan["ready"] else "needs_input", progress={})
    if parsed["intent"] == "top" and plan["ready"]:
        q = select(Lead).where(Lead.project_id == project_id, Lead.lead_score.is_not(None))
        if parsed.get("segment"):
            q = q.where(Lead.temperature == parsed["segment"])
        if parsed.get("website") == "none":
            q = q.where(Lead.website == "")
        top = db.scalars(q.order_by(Lead.lead_score.desc()).limit(parsed["quantity"])).all()
        c.status, c.finished_at = "done", _now()
        c.result = {"summary": f"Top {len(top)} lead(s) by score" + (f" (asked for {parsed['quantity']})" if len(top) < parsed["quantity"] else "") + ".",
                    "lead_ids": [x.id for x in top]}
    db.add(c)
    db.commit()
    log_action(db, "hunt_command", f"#{c.id} {c.intent}: {c.prompt[:200]}", user.id, project_id)
    return _campaign(c)


@router.get("/projects/{project_id}/hunt/campaigns")
def list_campaigns(project_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    get_owned_project(project_id, user, db)
    rows = db.scalars(select(HuntCampaign).where(HuntCampaign.project_id == project_id).order_by(HuntCampaign.id.desc()).limit(50)).all()
    return [_campaign(c) for c in rows]


@router.get("/hunt/campaigns/{cid}")
def get_campaign(cid: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return _campaign(_get(db, user, HuntCampaign, cid))


@router.post("/hunt/campaigns/{cid}/{action}")
def campaign_action(cid: int, action: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    c = _get(db, user, HuntCampaign, cid)
    if action == "approve":
        if c.status != "awaiting_approval":
            raise HTTPException(409, f"This command is '{c.status}', not waiting for approval.")
        if not c.plan.get("ready"):
            raise HTTPException(422, "The plan still needs input: " + " ".join(c.plan.get("needs_input") or []))
        c.status, c.approved_at = "running", _now()
        db.commit()
        log_action(db, "hunt_approved", f"#{c.id} {c.intent}", user.id, c.project_id)
        hunter.start(c.id)
    elif action == "reject":
        if c.status not in ("awaiting_approval", "needs_input"):
            raise HTTPException(409, "Only a plan that has not started can be rejected.")
        c.status = "rejected"
        db.commit()
        log_action(db, "hunt_rejected", f"#{c.id}", user.id, c.project_id)
    elif action == "pause":
        if c.status != "running":
            raise HTTPException(409, "Only a running campaign can be paused.")
        c.status = "paused"
        db.commit()
        log_action(db, "hunt_paused", f"#{c.id}", user.id, c.project_id)
    elif action == "resume":
        if c.status not in ("paused", "running"):
            raise HTTPException(409, "Only a paused or interrupted campaign can be resumed.")
        c.status = "running"
        db.commit()
        hunter.start(c.id)  # no-op if its worker is alive; restarts it after a server restart
        log_action(db, "hunt_resumed", f"#{c.id}", user.id, c.project_id)
    elif action == "stop":
        if c.status not in ("running", "paused"):
            raise HTTPException(409, "Only a running or paused campaign can be stopped.")
        c.status, c.finished_at = "stopped", _now()
        db.commit()
        log_action(db, "hunt_stopped", f"#{c.id}", user.id, c.project_id)
    else:
        raise HTTPException(404, "Unknown action")
    return _campaign(c)


# ------------------------------------------------------------------ leads
@router.get("/projects/{project_id}/hunt/leads")
def hunt_leads(project_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    get_owned_project(project_id, user, db)
    rows = db.scalars(select(Lead).where(Lead.project_id == project_id).order_by(Lead.id.desc())).all()
    return [_lead(x) for x in rows]


@router.get("/hunt/leads/{lead_id}")
def hunt_lead(lead_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    lead = _get(db, user, Lead, lead_id)
    msgs = db.scalars(select(OutreachMessage).where(OutreachMessage.lead_id == lead.id).order_by(OutreachMessage.id)).all()
    chat = db.scalars(select(ChatMessage).where(ChatMessage.lead_id == lead.id).order_by(ChatMessage.id)).all()
    return {**_lead(lead, brief=False), "messages": [_msg(m, lead) for m in msgs],
            "chat": [{"id": x.id, "direction": x.direction, "body": x.body, "classification": x.classification,
                      "at": _iso(x.created_at)} for x in chat]}


class LeadPatch(BaseModel):
    qualified: bool | None = None
    interest: str | None = None
    stage: str | None = None
    do_not_contact: bool | None = None
    wa_optin: bool | None = None
    wa_optin_source: str | None = Field(default=None, max_length=300)
    phone: str | None = Field(default=None, max_length=60)
    notes: str | None = Field(default=None, max_length=5000)


@router.patch("/hunt/leads/{lead_id}")
def patch_lead(lead_id: int, body: LeadPatch, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    lead = _get(db, user, Lead, lead_id)
    before = flows.lead_snapshot(lead)
    if body.wa_optin:
        src = (body.wa_optin_source or lead.wa_optin_source or "").strip()
        if len(src) < 5:
            raise HTTPException(422, "Say how this business agreed to WhatsApp messages (e.g. 'asked us on 12 Dec via our website form').")
        lead.wa_optin, lead.wa_optin_source = True, src
    elif body.wa_optin is False:
        lead.wa_optin = False
    if body.interest is not None:
        if body.interest not in ("unknown", "interested", "not_interested"):
            raise HTTPException(422, "interest must be unknown, interested or not_interested")
        lead.interest = body.interest
    if body.stage is not None:
        from ..services import leads as leadsvc
        if body.stage not in leadsvc.STAGES:
            raise HTTPException(422, "Unknown stage")
        lead.stage = body.stage
    for f in ("qualified", "do_not_contact", "notes"):
        if getattr(body, f) is not None:
            setattr(lead, f, getattr(body, f))
    if body.phone is not None:
        lead.phone = body.phone.strip()
        lead.wa_number = wa.to_wa_number(lead.phone)
    lead.updated_at = _now()
    db.commit()
    log_action(db, "lead_updated", f"#{lead.id} {body.model_dump(exclude_none=True)}"[:300], user.id, lead.project_id)
    flowed = flows.lead_changed(db, lead, before, user.id)
    return {**_lead(lead, brief=False), "flows": flowed}


@router.post("/hunt/leads/{lead_id}/analyze")
def analyze_one(lead_id: int, ai: bool = False, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    lead = _get(db, user, Lead, lead_id)
    project = get_owned_project(lead.project_id, user, db)
    hunter.analyze_lead(lead, project.services or [])
    if ai:
        try:
            out = llm.complete_json(
                role="Lead analyst", task=("In 2-3 short sentences, say what this business could improve online and how "
                                           "that could bring more leads or bookings. Use ONLY the facts given; say when "
                                           "something was not checked. No invented numbers."),
                inputs=llm.wrap_untrusted({"business": lead.name, "category": lead.category, "facts": lead.analysis,
                                           "score_parts": lead.score_detail.get("parts")}),
                schema_hint='{"analysis": "..."}', required={"analysis": str}, max_tokens=400)
            lead.analysis, lead.analysis_label = out["analysis"].strip()[:1500], "ai"
        except llm.LLMUnavailable as e:
            raise HTTPException(503, str(e))
    db.commit()
    return _lead(lead, brief=False)


@router.post("/hunt/leads/{lead_id}/draft", status_code=201)
def draft_one(lead_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    lead = _get(db, user, Lead, lead_id)
    project = get_owned_project(lead.project_id, user, db)
    if lead.do_not_contact or lead.interest == "not_interested":
        raise HTTPException(400, "This lead opted out / is marked 'do not contact'.")
    if not lead.wa_number:
        raise HTTPException(400, "This lead has no phone number usable for WhatsApp (add one with the country code, e.g. +1 ...).")
    kind = "followup" if lead.last_contacted_at else "first"
    try:
        body, label = hunter.draft_message(lead, project, kind)
    except hunter.NoSenderProfile as e:
        raise HTTPException(400, str(e))
    m = OutreachMessage(project_id=lead.project_id, lead_id=lead.id, kind=kind, body=body, label=label)
    db.add(m)
    db.commit()
    log_action(db, "outreach_drafted", f"lead #{lead.id}", user.id, lead.project_id)
    return _msg(m, lead)


# ------------------------------------------------------------------ messages
@router.get("/projects/{project_id}/hunt/messages")
def list_messages(project_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    get_owned_project(project_id, user, db)
    rows = db.scalars(select(OutreachMessage).where(OutreachMessage.project_id == project_id).order_by(OutreachMessage.id.desc()).limit(500)).all()
    leads = {x.id: x for x in db.scalars(select(Lead).where(Lead.id.in_({m.lead_id for m in rows}))).all()} if rows else {}
    return [_msg(m, leads.get(m.lead_id)) for m in rows]


class MsgEdit(BaseModel):
    body: str = Field(min_length=5, max_length=1000)


@router.patch("/hunt/messages/{mid}")
def edit_message(mid: int, body: MsgEdit, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    m = _get(db, user, OutreachMessage, mid)
    if m.status not in ("draft", "approved"):
        raise HTTPException(409, "Only unsent messages can be edited.")
    m.body, m.status, m.approved_at, m.approved_by = body.body.strip(), "draft", None, None  # an edit needs a new approval
    db.commit()
    return _msg(m, db.get(Lead, m.lead_id))


class Ids(BaseModel):
    ids: list[int] = Field(min_length=1, max_length=500)


def _approve(db, m: OutreachMessage, user: User) -> None:
    lead = db.get(Lead, m.lead_id)
    if m.status != "draft":
        raise HTTPException(409, f"Message #{m.id} is '{m.status}', not a draft.")
    if lead.do_not_contact or lead.interest == "not_interested":
        raise HTTPException(400, f"{lead.name} opted out / is marked 'do not contact'.")
    m.status, m.approved_at, m.approved_by = "approved", _now(), user.id
    log_action(db, "outreach_approved", f"message #{m.id} to lead #{m.lead_id}", user.id, m.project_id)


@router.post("/projects/{project_id}/hunt/messages/approve")
def approve_many(project_id: int, body: Ids, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    get_owned_project(project_id, user, db)
    done, errors = 0, []
    for m in db.scalars(select(OutreachMessage).where(OutreachMessage.project_id == project_id, OutreachMessage.id.in_(body.ids))).all():
        try:
            _approve(db, m, user)
            done += 1
        except HTTPException as e:
            errors.append(e.detail)
    db.commit()
    return {"approved": done, "errors": errors}


@router.post("/hunt/messages/{mid}/{action}")
def message_action(mid: int, action: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    m = _get(db, user, OutreachMessage, mid)
    lead = db.get(Lead, m.lead_id)
    if action == "approve":
        _approve(db, m, user)
        db.commit()
    elif action == "reject":
        if m.status not in ("draft", "approved"):
            raise HTTPException(409, "Only unsent messages can be rejected.")
        m.status = "rejected"
        db.commit()
        log_action(db, "outreach_rejected", f"message #{m.id}", user.id, m.project_id)
    elif action == "send":
        res = hunter.send_one(db, m, user.id)
        if not res["ok"]:
            raise HTTPException(400, res["error"])
    elif action == "sent-manually":
        if m.status != "approved":
            raise HTTPException(409, "Approve the message first.")
        if lead.do_not_contact:
            raise HTTPException(400, "This lead opted out.")
        m.status, m.via, m.sent_at = "sent_manually", "manual", _now()
        lead.last_contacted_at = _now()
        if lead.stage == "new":
            lead.stage = "contacted"
        db.add(ChatMessage(project_id=m.project_id, lead_id=lead.id, direction="out", body=m.body, seen=True))
        db.commit()
        log_action(db, "wa_sent_manually", f"lead #{lead.id} {lead.name}", user.id, m.project_id)
    else:
        raise HTTPException(404, "Unknown action")
    return _msg(m, lead)


# ------------------------------------------------------------------ inbox / follow-ups / activity / dashboard
@router.get("/projects/{project_id}/hunt/inbox")
def inbox(project_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    get_owned_project(project_id, user, db)
    rows = db.scalars(select(ChatMessage).where(ChatMessage.project_id == project_id, ChatMessage.direction == "in")
                      .order_by(ChatMessage.id.desc()).limit(300)).all()
    names = {x.id: x.name for x in db.scalars(select(Lead).where(Lead.id.in_({r.lead_id for r in rows if r.lead_id}))).all()} if rows else {}
    return [{"id": r.id, "lead_id": r.lead_id, "lead_name": names.get(r.lead_id, ""), "from": r.wa_from, "body": r.body,
             "classification": r.classification, "seen": r.seen, "at": _iso(r.created_at)} for r in rows]


@router.post("/projects/{project_id}/hunt/inbox/seen")
def inbox_seen(project_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    get_owned_project(project_id, user, db)
    for r in db.scalars(select(ChatMessage).where(ChatMessage.project_id == project_id, ChatMessage.seen.is_(False))).all():
        r.seen = True
    db.commit()
    return {"ok": True}


@router.get("/projects/{project_id}/hunt/followups")
def followups(project_id: int, days: int = Query(3, ge=1, le=60), user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    get_owned_project(project_id, user, db)
    return [_lead(x) for x in hunter.due_followups(db, project_id, days)]


@router.get("/projects/{project_id}/hunt/activity")
def activity(project_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    get_owned_project(project_id, user, db)
    return hunter.activity(db, project_id)


@router.get("/projects/{project_id}/hunt/dashboard")
def dashboard(project_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    get_owned_project(project_id, user, db)
    leads = db.scalars(select(Lead).where(Lead.project_id == project_id)).all()
    msgs = db.scalars(select(OutreachMessage).where(OutreachMessage.project_id == project_id)).all()
    inbound = db.scalars(select(ChatMessage).where(ChatMessage.project_id == project_id, ChatMessage.direction == "in")).all()
    opps = [x.score for x in leads if x.score is not None]
    sent_states = ("sent", "delivered", "read", "sent_manually")
    integ = db.scalars(select(Integration).where(Integration.project_id == project_id, Integration.kind == "whatsapp")).first()
    return {
        "total": len(leads),
        "temperature": {t: sum(1 for x in leads if x.temperature == t) for t in ("hot", "warm", "cold")}
        | {"unscored": sum(1 for x in leads if not x.temperature)},
        "by_city": Counter((x.city or "Not recorded").split(",")[0] for x in leads).most_common(10),
        "by_category": Counter((x.category or "Not recorded").lower() for x in leads).most_common(10),
        "website": {"with": sum(1 for x in leads if x.website), "without": sum(1 for x in leads if not x.website)},
        "avg_seo_opportunity": round(sum(opps) / len(opps)) if opps else None, "seo_checked": len(opps),
        "messages": {s: sum(1 for m in msgs if m.status == s) for s in
                     ("draft", "approved", "sent", "delivered", "read", "sent_manually", "failed", "rejected")},
        "sent": sum(1 for m in msgs if m.status in sent_states),
        "replies": len(inbound), "unread": sum(1 for r in inbound if not r.seen),
        "interested": sum(1 for x in leads if x.interest == "interested"),
        "opted_out": sum(1 for x in leads if x.do_not_contact),
        "qualified": sum(1 for x in leads if x.qualified),
        "converted": sum(1 for x in leads if x.stage == "won"),
        "followups_due": len(hunter.due_followups(db, project_id)),
        "whatsapp_connected": bool(integ and integ.status == "connected"),
        "google_places": bool(settings.google_places_api_key), "ai": llm.enabled(),
    }


# ------------------------------------------------------------------ export
EXPORT_COLS = ["name", "category", "city", "address", "phone", "wa_number", "email", "website", "maps_url", "rating", "reviews",
               "lead_score", "temperature", "seo_opportunity", "on_google_maps", "stage", "interest", "qualified",
               "do_not_contact", "wa_optin", "source", "analysis"]


def _export_rows(db, project_id: int) -> list[list]:
    rows = []
    for x in db.scalars(select(Lead).where(Lead.project_id == project_id).order_by(Lead.lead_score.desc().nullslast(), Lead.id)).all():
        d = _lead(x)
        rows.append(["" if d[k] is None else d[k] for k in EXPORT_COLS])
    return rows


@router.get("/projects/{project_id}/hunt/export.csv")
def export_csv(project_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    get_owned_project(project_id, user, db)
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(EXPORT_COLS)
    w.writerows(_export_rows(db, project_id))
    return StreamingResponse(iter(["﻿" + buf.getvalue()]), media_type="text/csv",
                             headers={"Content-Disposition": f'attachment; filename="client-hunter-leads-{project_id}.csv"'})


@router.get("/projects/{project_id}/hunt/export.xlsx")
def export_xlsx(project_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    from openpyxl import Workbook
    from openpyxl.styles import Font
    get_owned_project(project_id, user, db)
    wb = Workbook()
    ws = wb.active
    ws.title = "Leads"
    ws.append(EXPORT_COLS)
    for c in ws[1]:
        c.font = Font(bold=True)
    for r in _export_rows(db, project_id):
        ws.append([str(v) if isinstance(v, bool) else v for v in r])
    ws.freeze_panes = "A2"
    out = io.BytesIO()
    wb.save(out)
    return Response(out.getvalue(), media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                    headers={"Content-Disposition": f'attachment; filename="client-hunter-leads-{project_id}.xlsx"'})


# ------------------------------------------------------------------ outreach profile (who messages come from)
class ProfileIn(BaseModel):
    business_name: str = Field(min_length=2, max_length=120)
    your_name: str = Field(default="", max_length=80)
    services: str = Field(min_length=3, max_length=400)
    website: str = Field(default="", max_length=300)


@router.get("/projects/{project_id}/hunt/profile")
def get_profile(project_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    get_owned_project(project_id, user, db)
    return hunter.get_profile(db, project_id)


@router.put("/projects/{project_id}/hunt/profile")
def put_profile(project_id: int, body: ProfileIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    get_owned_project(project_id, user, db)
    i = db.scalars(select(Integration).where(Integration.project_id == project_id, Integration.kind == "hunter_profile")).first()
    if not i:
        i = Integration(project_id=project_id, kind="hunter_profile", base_url="", created_by=user.id)
        db.add(i)
    i.info = {k: v.strip() for k, v in body.model_dump().items()}
    db.commit()
    log_action(db, "hunt_profile_saved", i.info["business_name"], user.id, project_id)
    return i.info


# ------------------------------------------------------------------ WhatsApp connection (token stored encrypted)
def _wa_out(i: Integration | None) -> dict:
    base = {"webhook_ready": bool(settings.whatsapp_verify_token and settings.whatsapp_app_secret),
            "webhook_path": "/api/whatsapp/webhook", "daily_limit": settings.whatsapp_daily_limit,
            "api_version": settings.whatsapp_api_version}
    if not i:
        return {**base, "connected": False}
    info = i.info or {}
    return {**base, "connected": i.status == "connected", "status": i.status, "phone_number_id": info.get("phone_number_id"),
            "display_phone_number": info.get("display_phone_number"), "verified_name": info.get("verified_name"),
            "quality_rating": info.get("quality_rating"), "template_name": info.get("template_name"),
            "template_lang": info.get("template_lang"), "connected_at": _iso(i.created_at)}


@router.get("/projects/{project_id}/whatsapp")
def wa_status(project_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    get_owned_project(project_id, user, db)
    return _wa_out(hunter._wa_integration(db, project_id))


class WaConnect(BaseModel):
    access_token: str = Field(min_length=20, max_length=1000)
    phone_number_id: str = Field(pattern=r"^\d{5,30}$")
    template_name: str = Field(default="", max_length=120, pattern=r"^[a-z0-9_]*$")
    template_lang: str = Field(default="en", max_length=10)


@router.post("/projects/{project_id}/whatsapp")
def wa_connect(project_id: int, body: WaConnect, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    get_owned_project(project_id, user, db)
    t = wa.test_connection(body.access_token.strip(), body.phone_number_id)
    if not t["ok"]:
        raise HTTPException(400, t["error"])
    i = hunter._wa_integration(db, project_id) or Integration(project_id=project_id, kind="whatsapp", base_url="https://graph.facebook.com",
                                                             created_by=user.id)
    i.secret_enc, i.status = encrypt_secret(body.access_token.strip()), "connected"
    i.username = t.get("display_phone_number", "")
    i.info = {"phone_number_id": body.phone_number_id, "display_phone_number": t.get("display_phone_number"),
              "verified_name": t.get("verified_name"), "quality_rating": t.get("quality_rating"),
              "template_name": body.template_name, "template_lang": body.template_lang or "en"}
    db.add(i)
    db.commit()
    log_action(db, "wa_connected", f"{t.get('display_phone_number')} ({t.get('verified_name')})", user.id, project_id)
    return _wa_out(i)


@router.delete("/projects/{project_id}/whatsapp", status_code=204)
def wa_disconnect(project_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    get_owned_project(project_id, user, db)
    i = hunter._wa_integration(db, project_id)
    if i:
        db.delete(i)
        db.commit()
        log_action(db, "wa_disconnected", "", user.id, project_id)


# ------------------------------------------------------------------ webhook (called by Meta, no user login)
@router.get("/whatsapp/webhook")
def wa_verify(mode: str = Query("", alias="hub.mode"), token: str = Query("", alias="hub.verify_token"),
              challenge: str = Query("", alias="hub.challenge")):
    if not settings.whatsapp_verify_token or mode != "subscribe" or token != settings.whatsapp_verify_token:
        raise HTTPException(403, "Verification failed")
    return PlainTextResponse(challenge)


@router.post("/whatsapp/webhook")
async def wa_webhook(request: Request, db: Session = Depends(get_db)):
    raw = await request.body()
    if not wa.verify_signature(raw, request.headers.get("X-Hub-Signature-256", "")):
        raise HTTPException(401, "Bad signature")
    try:
        payload = __import__("json").loads(raw)
    except ValueError:
        raise HTTPException(400, "Not JSON")
    parsed = wa.parse_webhook(payload)
    for m in parsed["messages"]:
        hunter.handle_inbound(db, m)
    for s in parsed["statuses"]:
        hunter.handle_status(db, s)
    return {"ok": True}


# ------------------------------------------------------------------ connected flows + live sync
@router.get("/projects/{project_id}/connections")
def project_connections(project_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    get_owned_project(project_id, user, db)
    return flows.connections(db, project_id)


@router.get("/sync/stamp")
def sync_stamp(project_id: int | None = None, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Open screens poll this (cheap); when the stamp changes they reload their data."""
    if project_id:
        try:
            get_owned_project(project_id, user, db, write=False)
        except HTTPException:
            project_id = None
    return {"stamp": flows.change_stamp(db, user, project_id)}
