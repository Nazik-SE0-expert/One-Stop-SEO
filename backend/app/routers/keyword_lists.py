"""Keyword Research: the user's saved keyword list per project, with keyword-to-page mapping."""
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..db import get_db
from ..models import CrawledPage, SavedKeyword, User
from ..security import get_current_user, get_owned_project

router = APIRouter(prefix="/api", tags=["keyword-lists"])
MAX_SAVED = 500


class SavedIn(BaseModel):
    keyword: str = Field(min_length=1, max_length=300)
    volume: int | None = None
    difficulty: float | None = None
    intent: str | None = Field(default="", max_length=40)
    opportunity: float | None = None


class SavedPatch(BaseModel):
    target_url: str | None = Field(default=None, max_length=1000)
    note: str | None = Field(default=None, max_length=500)


def _out(k: SavedKeyword) -> dict:
    return {"id": k.id, "keyword": k.phrase, "volume": k.volume, "difficulty": k.difficulty, "intent": k.intent,
            "opportunity": k.opportunity, "target_url": k.target_url, "note": k.note, "added_at": k.added_at}


@router.get("/projects/{project_id}/saved-keywords")
def list_saved(project_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    get_owned_project(project_id, user, db)
    rows = db.scalars(select(SavedKeyword).where(SavedKeyword.project_id == project_id).order_by(SavedKeyword.id)).all()
    return [_out(k) for k in rows]


@router.post("/projects/{project_id}/saved-keywords")
def add_saved(project_id: int, items: list[SavedIn], user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Add keywords (already-saved ones are skipped). Returns the whole list."""
    get_owned_project(project_id, user, db)
    have = {k.phrase.lower() for k in db.scalars(select(SavedKeyword).where(SavedKeyword.project_id == project_id))}
    if len(have) + len(items) > MAX_SAVED:
        raise HTTPException(400, f"A list holds at most {MAX_SAVED} keywords.")
    for it in items:
        phrase = it.keyword.strip()
        if phrase and phrase.lower() not in have:
            have.add(phrase.lower())
            db.add(SavedKeyword(project_id=project_id, phrase=phrase, volume=it.volume, difficulty=it.difficulty,
                                intent=it.intent or "", opportunity=it.opportunity))
    db.commit()
    return list_saved(project_id, user, db)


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
    db.commit()
    return _out(k)


@router.delete("/projects/{project_id}/saved-keywords/{item_id}")
def remove_saved(project_id: int, item_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    get_owned_project(project_id, user, db)
    db.delete(_item(db, project_id, item_id))
    db.commit()
    return {"ok": True}


@router.delete("/projects/{project_id}/saved-keywords")
def clear_saved(project_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    get_owned_project(project_id, user, db)
    for k in db.scalars(select(SavedKeyword).where(SavedKeyword.project_id == project_id)).all():
        db.delete(k)
    db.commit()
    return {"ok": True}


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
