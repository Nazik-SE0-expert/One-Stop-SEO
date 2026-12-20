"""Live Local SEO audits of any business: start, follow progress, history, delete, PDF report."""
from __future__ import annotations

import re
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, Response
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..db import SessionLocal, get_db
from ..models import LocalAudit, User
from ..security import get_current_user, log_action
from ..services import flows, local_audit, local_sources

router = APIRouter(prefix="/api", tags=["local-audits"])
_executor = ThreadPoolExecutor(max_workers=3, thread_name_prefix="local-audit")
MAX_RUNNING_PER_USER = 2
STALE_AFTER = timedelta(minutes=20)  # a server restart stops running audits: they are shown as failed


class GbpDetails(BaseModel):
    """Optional facts copied from the owner's own Business Profile dashboard (Google's API is not connected)."""
    description: str = Field("", max_length=2000)
    services: list[str] = Field(default_factory=list, max_length=100)
    hours: str = Field("", max_length=500)
    phone: str = Field("", max_length=50)
    photos: int | None = Field(None, ge=0, le=100000)
    reviews: int | None = Field(None, ge=0, le=1000000)
    rating: float | None = Field(None, ge=1, le=5)
    review_reply_rate: float | None = Field(None, ge=0, le=100)
    days_since_last_post: int | None = Field(None, ge=0, le=10000)
    qa_answered: int | None = Field(None, ge=0, le=100000)


class LocalAuditIn(BaseModel):
    gbp_name: str = Field(min_length=2, max_length=200)
    website: str = Field(min_length=4, max_length=500)
    primary_category: str = Field(min_length=2, max_length=120)
    secondary_categories: list[str] = Field(default_factory=list, max_length=10)
    location: str = Field(min_length=2, max_length=200)
    country: str = Field("", max_length=80)
    areas: list[str] = Field(default_factory=list, max_length=15)
    address: str = Field("", max_length=300)
    gbp_url: str = Field("", max_length=500)
    radius_km: float = Field(5, ge=1, le=50)
    gbp_details: GbpDetails | None = None

    @field_validator("website")
    @classmethod
    def _site(cls, v: str) -> str:
        v = v.strip()
        if not re.match(r"^https?://", v, re.I):
            v = "https://" + v
        if not re.match(r"^https?://[a-z0-9.-]+\.[a-z]{2,}(:\d+)?(/.*)?$", v, re.I):
            raise ValueError("Enter the website address, e.g. https://example.com")
        return v

    @field_validator("secondary_categories", "areas")
    @classmethod
    def _clean_list(cls, v: list[str]) -> list[str]:
        return list(dict.fromkeys(x.strip()[:120] for x in v if x and x.strip()))

    @field_validator("gbp_url")
    @classmethod
    def _gbp(cls, v: str) -> str:
        v = v.strip()
        if v and not v.startswith("https://"):
            raise ValueError("The Business Profile link must start with https://")
        return v


def _out(a: LocalAudit, full: bool = True) -> dict:
    status = a.status
    if status in ("queued", "running") and a.created_at and \
            datetime.now(timezone.utc) - a.created_at.replace(tzinfo=a.created_at.tzinfo or timezone.utc) > STALE_AFTER:
        status = "failed"
    d = {"id": a.id, "business_name": a.business_name, "website": a.website, "status": status,
         "created_at": a.created_at.isoformat() if a.created_at else None,
         "finished_at": a.finished_at.isoformat() if a.finished_at else None,
         "overall": (a.result or {}).get("overall", {}).get("score"),
         "audit_status": ((a.result or {}).get("audit") or {}).get("label"),
         "error": a.error or ("The audit was interrupted (the server restarted). Run it again." if status != a.status else "")}
    if full:
        d.update({"inputs": a.inputs, "steps": a.steps, "step_labels": local_audit.STEP_LABELS,
                  "step_order": local_audit.STEPS, "result": a.result})
    return d


def _owned(audit_id: int, user: User, db: Session) -> LocalAudit:
    a = db.get(LocalAudit, audit_id)
    if not a or a.user_id != user.id:
        raise HTTPException(404, "Audit not found")
    return a


def _run(audit_id: int) -> None:
    with SessionLocal() as db:
        a = db.get(LocalAudit, audit_id)
        if not a:
            return
        a.status = "running"
        db.commit()
        inputs = dict(a.inputs)

    def on_step(step: str, status: str) -> None:
        with SessionLocal() as db:
            row = db.get(LocalAudit, audit_id)
            if row:
                row.steps = {**(row.steps or {}), step: status}
                db.commit()
    try:
        result = local_audit.run(inputs, on_step)
        status, error = "done", ""
    except Exception as e:  # each section already fails on its own; this is the last safety net
        result, status, error = {}, "failed", f"The audit stopped: {str(e)[:300]}"
    with SessionLocal() as db:
        row = db.get(LocalAudit, audit_id)
        if row:
            row.result, row.status, row.error = result, status, error
            row.finished_at = datetime.now(timezone.utc)
            db.commit()
    _flow(audit_id)


def _flow(audit_id: int) -> None:
    """Connected flows: the finished audit feeds the keyword list / lead of the same website (see services/flows.py)."""
    try:
        with SessionLocal() as db:
            flows.local_audit_done(db, audit_id)
    except Exception:  # noqa: BLE001 - a flow must never break the audit itself
        import logging
        logging.getLogger("onestopseo.flows").exception("local audit flow failed for #%s", audit_id)


def _retry(audit_id: int, section: str) -> None:
    with SessionLocal() as db:
        a = db.get(LocalAudit, audit_id)
        if not a:
            return
        result, inputs = dict(a.result or {}), dict(a.inputs)
    try:
        result = local_audit.rerun(result, inputs, section)
        status = "ok"
    except Exception as e:  # the old result stays; the step shows the failure
        status, result = "failed", None
        err = str(e)[:300]
    with SessionLocal() as db:
        row = db.get(LocalAudit, audit_id)
        if row:
            if result is not None:
                row.result = result
            row.steps = {**(row.steps or {}), section: (result or {}).get(section, {}).get("status", status) if result else "failed"}
            row.status = "done"
            row.error = "" if result is not None else f"Running {section} again failed: {err}"
            row.finished_at = datetime.now(timezone.utc)
            db.commit()
    _flow(audit_id)


@router.get("/local-audit-providers")
def providers(user: User = Depends(get_current_user)):
    """Every data source: cost, whether it is configured (key present), last success and last error. Keys never leave the server."""
    return {"providers": local_sources.catalogue(),
            "note": "Keys are set in backend/.env and never sent to the browser. Status is since the server started."}


@router.get("/local-audit-areas")
def suggest_areas(location: str, country: str = "", radius_km: float = 5, user: User = Depends(get_current_user)):
    """Neighbourhoods, suburbs and towns around a location (OpenStreetMap), for the form's 'Suggest areas' button."""
    loc = local_sources.locate("", location[:200], country[:80])
    if loc["status"] != "ok":
        raise HTTPException(422, loc.get("why") or "Location not found")
    out = local_sources.suggest_areas(loc["lat"], loc["lng"], max(1.0, min(radius_km, 50.0)), location)
    return {**out, "place": loc["place"]}


@router.post("/local-audits/{audit_id}/retry/{section}", status_code=202)
def retry_section(audit_id: int, section: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    a = _owned(audit_id, user, db)
    if section not in local_audit.RETRYABLE:
        raise HTTPException(422, f"Only these sections can be run again: {', '.join(local_audit.RETRYABLE)}")
    if a.status != "done" or not a.result:
        raise HTTPException(409, "Wait for the audit to finish first.")
    a.status, a.steps = "running", {**(a.steps or {}), section: "running"}
    db.commit()
    log_action(db, "local_audit_retry", f"{a.business_name}: {section}", user.id, None)
    _executor.submit(_retry, a.id, section)
    return _out(a)


@router.post("/local-audits", status_code=201)
def start_audit(body: LocalAuditIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    since = datetime.now(timezone.utc) - STALE_AFTER
    running = db.scalar(select(func.count()).select_from(LocalAudit).where(
        LocalAudit.user_id == user.id, LocalAudit.status.in_(("queued", "running")), LocalAudit.created_at > since))
    if running >= MAX_RUNNING_PER_USER:
        raise HTTPException(429, f"{running} audits are already running. Wait for one to finish, then start the next.")
    a = LocalAudit(user_id=user.id, business_name=body.gbp_name.strip(), website=body.website,
                   inputs=body.model_dump(exclude_none=True), steps={s: "waiting" for s in local_audit.STEPS})
    db.add(a)
    db.commit()
    log_action(db, "local_audit_started", f"{a.business_name} ({a.website})", user.id, None)
    _executor.submit(_run, a.id)
    return _out(a)


@router.get("/local-audits")
def list_audits(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    rows = db.scalars(select(LocalAudit).where(LocalAudit.user_id == user.id)
                      .order_by(LocalAudit.id.desc()).limit(100)).all()
    return [_out(a, full=False) for a in rows]


@router.get("/local-audits/{audit_id}")
def get_audit(audit_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return _out(_owned(audit_id, user, db))


@router.delete("/local-audits/{audit_id}", status_code=204)
def delete_audit(audit_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    a = _owned(audit_id, user, db)
    name = a.business_name
    db.delete(a)
    db.commit()
    log_action(db, "local_audit_deleted", name, user.id, None)
    return Response(status_code=204)


@router.get("/local-audits/{audit_id}/report.pdf")
def audit_report(audit_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    from ..services.local_audit_report import build_pdf
    a = _owned(audit_id, user, db)
    if a.status != "done":
        raise HTTPException(409, "The report is available once the audit has finished.")
    slug = re.sub(r"[^a-z0-9]+", "-", a.business_name.lower()).strip("-")[:60] or "business"
    return Response(build_pdf(a), media_type="application/pdf",
                    headers={"Content-Disposition": f'attachment; filename="local-seo-audit-{slug}.pdf"'})
