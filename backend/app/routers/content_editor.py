"""Content Writer editor: live analysis of a draft against the researched competitors, versions, PDF export."""
from collections import OrderedDict
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Response
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..config import settings
from ..db import get_db
from ..models import AgentResult, Approval, Task, User
from ..security import get_current_user, get_owned_project, log_action
from ..agents import orchestrator
from ..agents.content_pipeline import approved_sections
from ..services import content_editor, content_export, llm

router = APIRouter(prefix="/api", tags=["content-editor"])
_PREP: "OrderedDict[tuple, dict]" = OrderedDict()  # (approval, excluded) -> competitor-dependent analysis
MAX_VERSIONS = 20


def _approval(db: Session, approval_id: int, user: User) -> Approval:
    a = db.get(Approval, approval_id)
    if not a or a.action_type != "approve_content":
        raise HTTPException(404, "Draft not found")
    get_owned_project(a.project_id, user, db)
    return a


def _research(db: Session, task_id: int) -> tuple[dict, dict]:
    ids = list(db.scalars(select(Task.id).where(Task.parent_id == task_id)).all()) + [task_id]
    get = lambda t: db.scalars(select(AgentResult).where(AgentResult.task_id.in_(ids), AgentResult.result_type == t)
                               .order_by(AgentResult.id.desc())).first()
    res, raw = get("content_research"), get("content_research_raw")
    if not res:
        raise HTTPException(404, "The research for this draft was removed, so it can't be analysed.")
    return res.output, (raw.output.get("top_pages_text") if raw else {}) or {}


def draft_markdown(draft: dict) -> str:
    return content_export.to_markdown(draft)


def markdown_to_draft(md: str, old: dict) -> dict:
    """The editor edits one Markdown document; store it back as H1 + body (the direct answer becomes part of the body)."""
    lines = (md or "").strip().splitlines()
    h1 = old.get("h1", "")
    if lines and lines[0].startswith("# "):
        h1, lines = lines[0][2:].strip(), lines[1:]
    return {**old, "h1": h1, "direct_answer": "", "body_markdown": "\n".join(lines).strip()}


class AnalyzeIn(BaseModel):
    markdown: str = Field(max_length=400000)
    excluded: list[str] = Field(default_factory=list, max_length=30)


@router.post("/approvals/{approval_id}/analyze")
def analyze(approval_id: int, body: AnalyzeIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    a = _approval(db, approval_id, user)
    research, texts = _research(db, a.task_id)
    i = (db.get(Task, a.task_id).input or {})
    target = (int(i.get("min_words") or 0) + int(i.get("max_words") or i.get("min_words") or 0)) // 2
    key = (a.id, tuple(sorted(body.excluded)), target)
    pre = _PREP.get(key)
    if pre is None:
        pre = content_editor.prepare(research["keyword"], research, texts, body.excluded, target,
                                     settings.keyword_density_limit)
        _PREP[key] = pre
        while len(_PREP) > 30:
            _PREP.popitem(last=False)
    if (a.payload.get("editor") or {}).get("excluded") != body.excluded:  # remember the choice, cached or not
        a.payload = {**a.payload, "editor": {"excluded": body.excluded}}
        db.commit()
    site = (research.get("site_pages") or {}).get("pages") or []
    out = content_editor.analyze(body.markdown, research["keyword"], research, pre, site, settings.keyword_density_limit)
    return {**out, "research": {"keyword": research["keyword"], "country": research.get("country"),
                                "collected_at": research.get("collected_at"), "pages_analysed": len(content_editor.readable_texts(texts)),
                                "pages_found": len(research.get("top_pages") or [])}}


@router.get("/approvals/{approval_id}/editor")
def editor_state(approval_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Everything the editor page needs to open a draft."""
    a = _approval(db, approval_id, user)
    research, texts = _research(db, a.task_id)
    draft = a.payload.get("draft") or {}
    return {"approval_id": a.id, "project_id": a.project_id, "task_id": a.task_id, "decision": a.decision,
            "markdown": draft_markdown(draft), "title_tag": draft.get("title_tag", ""),
            "meta_description": draft.get("meta_description", ""), "keyword": research["keyword"],
            "country": research.get("country"), "excluded": (a.payload.get("editor") or {}).get("excluded", []),
            "versions": len(a.payload.get("versions") or []),
            "brief": {"faqs": research.get("faqs", [])[:25], "common_headings": research.get("common_headings", [])[:25],
                      "rare_topics": research.get("rare_topics", [])[:15], "sources": research.get("sources_status", [])}}


class SaveIn(BaseModel):
    markdown: str = Field(max_length=400000)
    title_tag: str | None = Field(default=None, max_length=300)
    meta_description: str | None = Field(default=None, max_length=600)


def _push_version(a: Approval, note: str) -> list:
    versions = list(a.payload.get("versions") or [])
    d = a.payload.get("draft") or {}
    versions.append({"at": datetime.now(timezone.utc).isoformat(), "note": note, "draft": d,
                     "words": len(content_editor.words(draft_markdown(d)))})
    return versions[-MAX_VERSIONS:]


@router.put("/approvals/{approval_id}/markdown")
def save(approval_id: int, body: SaveIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Save the editor's text. The previous text is kept as a version (last 20)."""
    a = _approval(db, approval_id, user)
    if a.decision != "pending":
        raise HTTPException(409, "This draft was already decided")
    draft = markdown_to_draft(body.markdown, a.payload.get("draft") or {})
    if body.title_tag is not None:
        draft["title_tag"] = body.title_tag
    if body.meta_description is not None:
        draft["meta_description"] = body.meta_description
    a.payload = {**a.payload, "versions": _push_version(a, "before edit"), "draft": draft,
                 "label": {**a.payload.get("label", {}), "edited_by_user": True,
                           "edited_at": datetime.now(timezone.utc).isoformat()}}
    a.proposed_value = draft.get("title_tag", "")
    db.commit()
    log_action(db, "content_edited", f"#{a.id} editor", user.id, a.project_id)
    return {"saved": True, "versions": len(a.payload["versions"])}


@router.get("/approvals/{approval_id}/versions")
def versions(approval_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    a = _approval(db, approval_id, user)
    return [{"n": n, "at": v["at"], "note": v.get("note", ""), "words": v.get("words"),
             "h1": (v.get("draft") or {}).get("h1", "")} for n, v in enumerate(a.payload.get("versions") or [])]


@router.post("/approvals/{approval_id}/versions/{n}/restore")
def restore(approval_id: int, n: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    a = _approval(db, approval_id, user)
    if a.decision != "pending":
        raise HTTPException(409, "This draft was already decided")
    vs = a.payload.get("versions") or []
    if not 0 <= n < len(vs):
        raise HTTPException(404, "Version not found")
    a.payload = {**a.payload, "versions": _push_version(a, f"before restoring version {n + 1}"), "draft": vs[n]["draft"]}
    db.commit()
    log_action(db, "content_restored", f"#{a.id} v{n + 1}", user.id, a.project_id)
    return {"markdown": draft_markdown(vs[n]["draft"])}


@router.get("/approvals/{approval_id}/export.pdf")
def export_pdf(approval_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    a = _approval(db, approval_id, user)
    d = a.payload.get("draft") or {}
    name = content_export.slugify(d.get("h1") or d.get("title_tag") or a.target)
    return Response(content_export.to_pdf(d), media_type="application/pdf",
                    headers={"Content-Disposition": f'attachment; filename="{name}.pdf"'})


class OptimizeIn(BaseModel):
    markdown: str = Field(max_length=400000)
    excluded: list[str] = Field(default_factory=list, max_length=30)


@router.post("/approvals/{approval_id}/optimize")
def auto_optimize(approval_id: int, body: OptimizeIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Auto-Optimize: AI-written short additions for missing terms, questions and entities, using only facts from the
    crawled top pages. The text before the change is saved as a version first."""
    a = _approval(db, approval_id, user)
    if a.decision != "pending":
        raise HTTPException(409, "This draft was already decided")
    if not llm.enabled():
        raise HTTPException(409, "Auto-Optimize needs an AI writer. Add a free key (e.g. GROQ_API_KEY) in Settings.")
    research, texts = _research(db, a.task_id)
    i = (db.get(Task, a.task_id).input or {})
    target = (int(i.get("min_words") or 0) + int(i.get("max_words") or i.get("min_words") or 0)) // 2
    pre = content_editor.prepare(research["keyword"], research, texts, body.excluded, target, settings.keyword_density_limit)
    before = content_editor.analyze(body.markdown, research["keyword"], research, pre, None, settings.keyword_density_limit)
    try:
        out = content_editor.optimize(body.markdown, before, texts, llm)
    except (llm.LLMOutputInvalid, llm.LLMUnavailable, RuntimeError) as e:
        raise HTTPException(502, f"The AI writer did not return usable additions: {e}")
    if out["applied"]:
        draft = markdown_to_draft(out["markdown"], a.payload.get("draft") or {})
        a.payload = {**a.payload, "versions": _push_version(a, "before Auto-Optimize"), "draft": draft}
        db.commit()
        log_action(db, "content_auto_optimize", f"#{a.id} +{len(out['applied'])}", user.id, a.project_id)
    return out


class OutlineIn(BaseModel):
    task_id: int
    outline: dict


@router.post("/content/write-from-outline", status_code=202)
def write_from_outline(body: OutlineIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Brief review: write the article from the outline the user edited, reusing the reviewed run's research (no new
    search or crawl) and the same settings (writer, length, tone...)."""
    src = db.get(Task, body.task_id)
    if src and src.parent_id:
        src = db.get(Task, src.parent_id)
    if not src or src.task_type != "content_research_write":
        raise HTTPException(404, "Research run not found")
    project = get_owned_project(src.project_id, user, db)
    if not approved_sections(body.outline):
        raise HTTPException(400, "The outline needs at least one H2 section.")
    inputs = {k: v for k, v in (src.input or {}).items() if k not in ("_resumes", "_queue", "retry_of", "brief_only")}
    inputs.update(reuse_research_from=src.id, outline=body.outline)
    task = orchestrator.create_workflow(db, project, "content_research_write", inputs)
    log_action(db, "write_from_outline", f"from #{src.id}", user.id, project.id)
    orchestrator.submit(task.id)
    return {"id": task.id, "status": task.status}


def brief_to_draft(o: dict) -> dict:
    """A content brief and its draft in the article shape the exporters use: brief notes first, then the draft."""
    title = str(o.get("title") or o.get("topic") or "Content brief")
    notes = ["## Content brief", f"**Topic:** {o.get('topic', '')}"]
    if o.get("intent"):
        notes.append(f"**Search intent:** {o['intent']}")
    if o.get("target_keyword"):
        notes.append(f"**Target keyword:** {o['target_keyword']}")
    if o.get("related_keywords"):
        notes.append("**Related keywords:** " + ", ".join(map(str, o["related_keywords"])))
    for head, key, mark in (("Outline", "outline", "1."), ("Questions to answer", "questions", "-"),
                            ("Internal link ideas", "internal_links", "-")):
        items = [str(x) for x in o.get(key) or [] if str(x).strip()]
        if items:
            notes.append(f"### {head}\n" + "\n".join(f"{mark} {x}" for x in items))
    draft = str(o.get("draft_markdown") or "").strip()
    lines = draft.splitlines()
    if lines and lines[0].startswith("# "):  # the title is already the document heading
        draft = "\n".join(lines[1:]).strip()
    return {"title_tag": title, "h1": title, "meta_description": str(o.get("meta_description") or ""),
            "direct_answer": "", "body_markdown": "\n\n".join(notes) + "\n\n## Draft\n\n" + draft, "faq": []}


@router.get("/results/{result_id}/export")
def export_brief(result_id: int, format: str = "pdf", user: User = Depends(get_current_user),
                 db: Session = Depends(get_db)):
    """Download a content brief and draft as PDF, Word, HTML or Markdown."""
    r = db.get(AgentResult, result_id)
    if not r or r.result_type != "content_brief":
        raise HTTPException(404, "Content brief not found")
    get_owned_project(r.project_id, user, db)
    d = brief_to_draft(r.output or {})
    name = content_export.slugify(d["h1"])
    makers = {"pdf": (content_export.to_pdf, "application/pdf"),
              "docx": (content_export.to_docx, "application/vnd.openxmlformats-officedocument.wordprocessingml.document"),
              "html": (content_export.to_html, "text/html; charset=utf-8"),
              "md": (content_export.to_markdown, "text/markdown; charset=utf-8")}
    if format not in makers:
        raise HTTPException(422, "format must be pdf, docx, html or md")
    make, mime = makers[format]
    return Response(make(d), media_type=mime, headers={"Content-Disposition": f'attachment; filename="{name}.{format}"'})


@router.delete("/approvals/{approval_id}/content", status_code=204)
def delete_draft(approval_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Delete one written article (the UI asks for confirmation first). Only the article goes: the research it was
    written from stays in the Research Library. Approving an article never publishes it anywhere, so there is no
    website change to roll back."""
    a = _approval(db, approval_id, user)
    title = (a.payload.get("draft") or {}).get("title_tag") or a.target
    project_id = a.project_id
    db.delete(a)
    db.commit()
    _forget_prep(approval_id)
    log_action(db, "content_deleted", f"#{approval_id} {title}"[:300], user.id, project_id)
    return Response(status_code=204)


@router.delete("/results/{result_id}", status_code=204)
def delete_brief(result_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Delete one content brief and draft (the UI asks for confirmation first)."""
    r = db.get(AgentResult, result_id)
    if not r or r.result_type != "content_brief":
        raise HTTPException(404, "Content brief not found")
    get_owned_project(r.project_id, user, db)
    title, project_id = str((r.output or {}).get("title") or ""), r.project_id
    db.delete(r)
    db.commit()
    log_action(db, "content_brief_deleted", f"#{result_id} {title}"[:300], user.id, project_id)
    return Response(status_code=204)


def _forget_prep(approval_id: int) -> None:
    """Forget cached editor analysis for a deleted draft."""
    for k in [k for k in _PREP if k and k[0] == approval_id]:
        _PREP.pop(k, None)
