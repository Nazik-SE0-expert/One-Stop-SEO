"""Keyword Research: the user's saved keyword list per project, with keyword-to-page mapping."""
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..db import get_db
from ..models import CrawledPage, KeywordList, SavedKeyword, User
from ..security import get_current_user, get_owned_project

router = APIRouter(prefix="/api", tags=["keyword-lists"])
MAX_SAVED = 500


class SavedIn(BaseModel):
    keyword: str = Field(min_length=1, max_length=300)
    volume: int | None = None
    difficulty: float | None = None
    intent: str | None = Field(default="", max_length=40)
    opportunity: float | None = None
    cpc: float | None = None
    role: str | None = Field(default="", max_length=20)
    note: str | None = Field(default="", max_length=500)
    meta: dict | None = None  # where the numbers came from (source, verified, collected_at, country, language)


class SavedPatch(BaseModel):
    target_url: str | None = Field(default=None, max_length=1000)
    note: str | None = Field(default=None, max_length=500)
    role: str | None = Field(default=None, max_length=20)
    list_id: int | None = None
    move: bool = False  # True: list_id is applied (None = the default list)


ROLES = {"", "primary", "secondary"}


def _out(k: SavedKeyword) -> dict:
    return {"id": k.id, "keyword": k.phrase, "volume": k.volume, "difficulty": k.difficulty, "intent": k.intent,
            "opportunity": k.opportunity, "target_url": k.target_url, "note": k.note, "added_at": k.added_at,
            "list_id": k.list_id, "role": k.role or "", "cpc": k.cpc, "meta": k.meta}


def _check_list(db: Session, project_id: int, list_id: int | None) -> None:
    if list_id is not None:
        lst = db.get(KeywordList, list_id)
        if not lst or lst.project_id != project_id:
            raise HTTPException(404, "List not found")


def _in_list(project_id: int, list_id: int | None):
    q = select(SavedKeyword).where(SavedKeyword.project_id == project_id)
    return q.where(SavedKeyword.list_id.is_(None) if list_id is None else SavedKeyword.list_id == list_id)


@router.get("/projects/{project_id}/saved-keywords")
def list_saved(project_id: int, list_id: int | None = None, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Keywords of one list (no list_id: the default "Saved keywords" list)."""
    get_owned_project(project_id, user, db)
    _check_list(db, project_id, list_id)
    rows = db.scalars(_in_list(project_id, list_id).order_by(SavedKeyword.id)).all()
    return [_out(k) for k in rows]


@router.post("/projects/{project_id}/saved-keywords")
def add_saved(project_id: int, items: list[SavedIn], list_id: int | None = None, user: User = Depends(get_current_user),
              db: Session = Depends(get_db)):
    """Add keywords to a list (already-saved ones are skipped). Returns the whole list."""
    get_owned_project(project_id, user, db)
    _check_list(db, project_id, list_id)
    have = {k.phrase.lower() for k in db.scalars(_in_list(project_id, list_id))}
    if len(have) + len(items) > MAX_SAVED:
        raise HTTPException(400, f"A list holds at most {MAX_SAVED} keywords.")
    for it in items:
        phrase = it.keyword.strip()
        if phrase and phrase.lower() not in have:
            have.add(phrase.lower())
            db.add(SavedKeyword(project_id=project_id, phrase=phrase, volume=it.volume, difficulty=it.difficulty,
                                intent=it.intent or "", opportunity=it.opportunity, cpc=it.cpc, list_id=list_id,
                                role=(it.role or "") if (it.role or "") in ROLES else "", note=(it.note or "").strip(),
                                meta=it.meta))
    db.commit()
    return list_saved(project_id, list_id, user, db)


def _item(db: Session, project_id: int, item_id: int) -> SavedKeyword:
    k = db.get(SavedKeyword, item_id)
    if not k or k.project_id != project_id:
        raise HTTPException(404, "Keyword not found")
    return k


@router.patch("/projects/{project_id}/saved-keywords/{item_id}")
def map_saved(project_id: int, item_id: int, body: SavedPatch, user: User = Depends(get_current_user),
              db: Session = Depends(get_db)):
    """Map a keyword to a page of the site (or note it)."""
    get_owned_project(project_id, user, db)
    k = _item(db, project_id, item_id)
    if body.target_url is not None:
        k.target_url = body.target_url.strip()
    if body.note is not None:
        k.note = body.note.strip()
    if body.role is not None:
        if body.role not in ROLES:
            raise HTTPException(400, "Role must be primary, secondary or empty")
        k.role = body.role
    if body.move:
        _check_list(db, project_id, body.list_id)
        k.list_id = body.list_id
    db.commit()
    return _out(k)


@router.delete("/projects/{project_id}/saved-keywords/{item_id}")
def remove_saved(project_id: int, item_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    get_owned_project(project_id, user, db)
    db.delete(_item(db, project_id, item_id))
    db.commit()
    return {"ok": True}


@router.delete("/projects/{project_id}/saved-keywords")
def clear_saved(project_id: int, list_id: int | None = None, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    get_owned_project(project_id, user, db)
    _check_list(db, project_id, list_id)
    for k in db.scalars(_in_list(project_id, list_id)).all():
        db.delete(k)
    db.commit()
    return {"ok": True}


@router.get("/projects/{project_id}/saved-keywords/export.xlsx")
def export_saved(project_id: int, list_id: int | None = None, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """One list as an Excel sheet. Empty cells = no data when the keyword was saved."""
    import io

    from fastapi.responses import StreamingResponse
    from openpyxl import Workbook
    from openpyxl.styles import Font
    get_owned_project(project_id, user, db)
    _check_list(db, project_id, list_id)
    name = db.get(KeywordList, list_id).name if list_id is not None else "Saved keywords"
    wb = Workbook()
    ws = wb.active
    ws.title = "".join(ch for ch in name if ch not in '[]:*?/\\')[:31] or "Keywords"
    ws.append(["Keyword", "Role", "Search volume", "Volume source", "Difficulty", "CPC", "Intent", "Opportunity", "Target page", "Note", "Saved"])
    for c in ws[1]:
        c.font = Font(bold=True)
    for k in db.scalars(_in_list(project_id, list_id).order_by(SavedKeyword.id)).all():
        src = ((k.meta or {}).get("volume") or {}).get("source", "") if isinstance((k.meta or {}).get("volume"), dict) else ""
        ws.append([k.phrase, k.role or "", k.volume, src, k.difficulty, k.cpc, k.intent, k.opportunity, k.target_url, k.note,
                   k.added_at.strftime("%Y-%m-%d") if k.added_at else ""])
    ws.column_dimensions["A"].width = 40
    buf = io.BytesIO()
    wb.save(buf)
    buf.seek(0)
    fname = "".join(ch if ch.isalnum() else "-" for ch in name)[:60]
    return StreamingResponse(buf, media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                             headers={"Content-Disposition": f'attachment; filename="{fname}.xlsx"'})


@router.get("/projects/{project_id}/site-urls")
def site_urls(project_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Pages found by the latest Website Audit crawl (HTML pages that answered 200), to map keywords to."""
    get_owned_project(project_id, user, db)
    out = []
    for p in db.scalars(select(CrawledPage).where(CrawledPage.project_id == project_id, CrawledPage.status_code == 200)):
        d = p.data or {}
        if "html" in (d.get("content_type") or "html") and not d.get("redirected"):
            h1 = d.get("h1")
            out.append({"url": p.url, "title": d.get("title") or "", "h1": (h1[0] if isinstance(h1, list) and h1 else h1) or ""})
    return sorted(out, key=lambda x: (len(x["url"]), x["url"]))[:1000]
