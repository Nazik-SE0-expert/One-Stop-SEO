"""Connected data flows between modules (Sheetgo-style "connections", run automatically on events).

Each flow is small, idempotent (never duplicates), logged in the activity log ("flow_*"), and only moves data the
user already produced inside the same organisation. Nothing is sent outside the app and nothing is deleted.

  1. Local SEO audit finished  -> Keyword list of the client site with the same website (High-priority keywords)
  2. Local SEO audit finished  -> Lead with the same website (audit result attached to its analysis)
  3. Lead marked "won"         -> a client site (project) is created for it, so every module can work on it
  4. Lead WhatsApp opt-in      -> Contacts (marketing) with WhatsApp consent and its source
  5. Lead opted out / do-not-contact -> matching Contact unsubscribed (no channel may message them)
"""
from __future__ import annotations

import logging
import re
from datetime import datetime, timezone

from sqlalchemy import func, select

from ..models import (AgentResult, AuditLog, ChatMessage, Contact, HuntCampaign, Lead, LocalAudit, Membership, Project,
                      SavedKeyword, Task, User)

log = logging.getLogger("onestopseo.flows")

FLOWS = [
    {"id": "local_audit_keywords", "from": "Local SEO Research", "to": "Keyword Research (your keyword list)",
     "when": "a Local SEO audit finishes for a website that is one of your client sites",
     "what": "its High-priority local keywords (max 20, no duplicates) with their suggested page"},
    {"id": "local_audit_lead", "from": "Local SEO Research", "to": "Client Hunter / Leads",
     "when": "a Local SEO audit finishes for a website that is one of your leads",
     "what": "the audit's overall result is added to the lead's analysis"},
    {"id": "lead_won_project", "from": "Client Hunter / Leads", "to": "All modules (new client site)",
     "when": "a lead's stage is set to 'won'",
     "what": "a client site with the lead's name, website and category, ready for audits, keywords and content"},
    {"id": "lead_optin_contact", "from": "Client Hunter", "to": "Contacts (marketing)",
     "when": "you record a lead's WhatsApp opt-in", "what": "a contact with WhatsApp consent and how it was given"},
    {"id": "lead_optout_contact", "from": "Client Hunter / Leads / WhatsApp replies", "to": "Contacts (marketing)",
     "when": "a lead opts out or is marked 'do not contact'", "what": "the matching contact is unsubscribed"},
]
KEYWORD_LIMIT, MAX_SAVED = 20, 500


def _now() -> datetime:
    return datetime.now(timezone.utc)


def domain(url: str) -> str:
    if not url:
        return ""
    from urllib.parse import urlparse
    return urlparse(url if "//" in url else "//" + url).netloc.lower().removeprefix("www.")


def _digits(phone: str) -> str:
    return re.sub(r"\D", "", phone or "")[-9:]  # last 9 digits: same number written with or without country code


def _log(db, action: str, detail: str, user_id: int | None, project_id: int | None) -> None:
    db.add(AuditLog(user_id=user_id, project_id=project_id, action=action, detail=detail[:1000]))


def _user_projects(db, user_id: int) -> list[Project]:
    orgs = db.scalars(select(Membership.org_id).where(Membership.user_id == user_id)).all()
    return db.scalars(select(Project).where(Project.org_id.in_(orgs))).all() if orgs else []


# ------------------------------------------------------------------ 1 + 2: Local SEO audit finished
def local_audit_done(db, audit_id: int) -> dict:
    a = db.get(LocalAudit, audit_id)
    if not a or a.status != "done" or not a.result:
        return {}
    dom = domain(a.website)
    if not dom:
        return {}
    out = {"keywords_added": 0, "projects": [], "leads": []}
    projects = _user_projects(db, a.user_id)
    kws = [k for k in ((a.result.get("keywords") or {}).get("keywords") or []) if k.get("priority") == "High"][:KEYWORD_LIMIT]
    for p in projects:
        if domain(p.website_url) != dom:
            continue
        have = {k.lower() for k in db.scalars(select(SavedKeyword.phrase).where(SavedKeyword.project_id == p.id)).all()}
        added = 0
        for k in kws:
            if len(have) >= MAX_SAVED or k["keyword"].lower() in have:
                continue
            have.add(k["keyword"].lower())
            db.add(SavedKeyword(project_id=p.id, phrase=k["keyword"][:300], volume=k.get("volume"), difficulty=k.get("difficulty"),
                                intent=(k.get("intent") or "")[:40], target_url=(k.get("landing_page") or k.get("recommended_page") or "")[:1000],
                                note=f"From Local SEO audit #{a.id}"[:500]))
            added += 1
        out["keywords_added"] += added
        out["projects"].append(p.id)
        _log(db, "flow_local_audit_keywords", f"Local SEO audit #{a.id} -> {added} keyword(s) added to the keyword list", a.user_id, p.id)
    overall = (a.result.get("overall") or {}).get("score")
    status = (a.result.get("audit") or {}).get("label") or (a.result.get("audit") or {}).get("status") or ""
    note = f"Full Local SEO audit #{a.id} ({a.finished_at.date() if a.finished_at else 'today'}): overall " \
           f"{str(overall) + '/100' if overall is not None else 'not scored (too little data)'}{', ' + status if status else ''}."
    pids = [p.id for p in projects]
    for lead in db.scalars(select(Lead).where(Lead.project_id.in_(pids), Lead.domain == dom)).all() if pids else []:
        lead.analysis = (re.sub(r"\s*Full Local SEO audit #\d+ \([^)]*\): overall [^.]*\.", "", lead.analysis or "").strip() + " " + note).strip()
        lead.updated_at = _now()
        out["leads"].append(lead.id)
        _log(db, "flow_local_audit_lead", f"Local SEO audit #{a.id} -> lead #{lead.id} {lead.name}", a.user_id, lead.project_id)
    db.commit()
    return out


# ------------------------------------------------------------------ 3, 4, 5: lead changes
def lead_changed(db, lead: Lead, before: dict, user_id: int | None) -> dict:
    """Call after a lead was edited (before = its old stage / wa_optin / do_not_contact / interest)."""
    out = {}
    if lead.stage == "won" and before.get("stage") != "won":
        out["project_id"] = _won_project(db, lead, user_id)
    if lead.wa_optin and not before.get("wa_optin"):
        out["contact_id"] = _optin_contact(db, lead, user_id)
    opted_out = lead.do_not_contact or lead.interest == "not_interested"
    was_out = before.get("do_not_contact") or before.get("interest") == "not_interested"
    if opted_out and not was_out:
        out["unsubscribed"] = _optout_contacts(db, lead, user_id)
    db.commit()
    return out


def _won_project(db, lead: Lead, user_id: int | None) -> int:
    src = db.get(Project, lead.project_id)
    dom = lead.domain or domain(lead.website)
    for p in db.scalars(select(Project).where(Project.org_id == src.org_id)).all():
        if (dom and domain(p.website_url) == dom) or p.project_name.strip().lower() == lead.name.strip().lower():
            return p.id  # already a client site: link, don't duplicate
    p = Project(user_id=user_id or src.user_id, org_id=src.org_id, project_name=lead.name[:200], business_name=lead.name[:200],
                niche=(lead.category or "")[:200], target_country=src.target_country, website_url=lead.website[:500],
                main_keyword="", services=[], description=f"Client won from lead #{lead.id} ({lead.city or lead.address})."[:2000])
    db.add(p)
    db.flush()
    _log(db, "flow_lead_won_project", f"Lead #{lead.id} {lead.name} won -> client site #{p.id} created", user_id, lead.project_id)
    _log(db, "flow_lead_won_project", f"Created from won lead #{lead.id} {lead.name}", user_id, p.id)
    return p.id


def _matching_contacts(db, lead: Lead) -> list[Contact]:
    d = _digits(lead.wa_number or lead.phone)
    rows = db.scalars(select(Contact).where(Contact.project_id == lead.project_id)).all()
    return [c for c in rows if (d and _digits(c.phone) == d) or (lead.email and c.email.lower() == lead.email.lower())]


def _optin_contact(db, lead: Lead, user_id: int | None) -> int:
    rows = _matching_contacts(db, lead)
    c = rows[0] if rows else Contact(project_id=lead.project_id, name=lead.name[:200], email=lead.email[:255],
                                     phone=("+" + lead.wa_number if lead.wa_number else lead.phone)[:40], tags=["client-hunter"])
    if not rows:
        db.add(c)
    c.whatsapp_consent, c.unsubscribed = True, False
    c.consent_source = f"WhatsApp opt-in recorded on lead #{lead.id}: {lead.wa_optin_source}"[:200]
    db.flush()
    _log(db, "flow_lead_optin_contact", f"Lead #{lead.id} {lead.name} -> contact #{c.id} (WhatsApp consent)", user_id, lead.project_id)
    return c.id


def _optout_contacts(db, lead: Lead, user_id: int | None) -> int:
    n = 0
    for c in _matching_contacts(db, lead):
        c.unsubscribed, c.whatsapp_consent, c.email_consent = True, False, False
        n += 1
    if n:
        _log(db, "flow_lead_optout_contact", f"Lead #{lead.id} {lead.name} opted out -> {n} contact(s) unsubscribed", user_id, lead.project_id)
    return n


def lead_snapshot(lead: Lead) -> dict:
    return {"stage": lead.stage, "wa_optin": lead.wa_optin, "do_not_contact": lead.do_not_contact, "interest": lead.interest}


# ------------------------------------------------------------------ connections overview + change stamp
def connections(db, project_id: int) -> list[dict]:
    rows = db.scalars(select(AuditLog).where(AuditLog.project_id == project_id, AuditLog.action.like("flow_%"))
                      .order_by(AuditLog.id.desc()).limit(300)).all()
    out = []
    for f in FLOWS:
        mine = [r for r in rows if r.action == f"flow_{f['id']}"]
        out.append({**f, "runs": len(mine), "last_run": mine[0].created_at.isoformat() if mine else None,
                    "last_detail": mine[0].detail if mine else ""})
    return out


def change_stamp(db, user: User, project_id: int | None) -> str:
    """Cheap fingerprint of everything a screen may show. When it changes, open screens refresh themselves."""
    parts = [db.scalar(select(func.max(LocalAudit.id)).where(LocalAudit.user_id == user.id)),
             db.scalar(select(func.count()).select_from(LocalAudit).where(LocalAudit.user_id == user.id, LocalAudit.status == "done")),
             db.scalar(select(func.max(LocalAudit.finished_at)).where(LocalAudit.user_id == user.id))]
    if project_id:
        parts += [db.scalar(select(func.max(AuditLog.id)).where(AuditLog.project_id == project_id)),
                  db.scalar(select(func.max(AgentResult.id)).where(AgentResult.project_id == project_id)),
                  db.scalar(select(func.count()).select_from(Task).where(Task.project_id == project_id, Task.status.in_(("queued", "running")))),
                  db.scalar(select(func.max(Task.id)).where(Task.project_id == project_id)),
                  db.scalar(select(func.max(Lead.updated_at)).where(Lead.project_id == project_id)),
                  db.scalar(select(func.count()).select_from(Lead).where(Lead.project_id == project_id)),
                  db.scalar(select(func.max(ChatMessage.id)).where(ChatMessage.project_id == project_id)),
                  db.scalar(select(func.max(HuntCampaign.finished_at)).where(HuntCampaign.project_id == project_id))]
    return "|".join("" if x is None else str(x) for x in parts)
