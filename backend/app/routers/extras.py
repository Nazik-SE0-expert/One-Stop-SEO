"""Reports and generators: PDF report, llms.txt, robots.txt, content calendar (CSV/ICS) and bulk content."""
import csv
import io
from concurrent.futures import ThreadPoolExecutor
from datetime import date
from urllib.parse import urlparse

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import PlainTextResponse, Response, StreamingResponse
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..agents import orchestrator
from ..db import get_db
from ..models import AgentResult, CrawledPage, Task, User
from ..security import get_current_user, get_owned_project, log_action
from ..services import generators
from ..services.crawler import Crawler, normalize_url
from ..services.report import build_pdf

router = APIRouter(prefix="/api", tags=["reports & generators"])
_bulk = ThreadPoolExecutor(max_workers=1, thread_name_prefix="bulk-content")  # one article at a time (free LLM limits)


def _pages(db, pid):
    return [c.data for c in db.scalars(select(CrawledPage).where(CrawledPage.project_id == pid))]


def _latest(db, pid, rtype):
    return db.scalars(select(AgentResult).where(AgentResult.project_id == pid, AgentResult.result_type == rtype)
                      .order_by(AgentResult.id.desc())).first()


@router.get("/projects/{project_id}/report.pdf")
def report_pdf(project_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    project = get_owned_project(project_id, user, db)
    return Response(build_pdf(db, project), media_type="application/pdf",
                    headers={"Content-Disposition": f'attachment; filename="seo-report-{project_id}.pdf"'})


@router.get("/projects/{project_id}/generate/llms.txt", response_class=PlainTextResponse)
def gen_llms(project_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    p = get_owned_project(project_id, user, db)
    pages = _pages(db, project_id)
    if not pages:
        raise HTTPException(400, "Run the Website Audit first: llms.txt is built from the crawled pages.")
    where = f" in {p.target_country}" if p.target_country else ""
    summary = " ".join(x for x in [f"{p.business_name or p.project_name}: {p.niche}{where}." if p.niche else "",
                                   ("Services: " + ", ".join(p.services) + ".") if p.services else ""] if x)
    return generators.llms_txt(pages, p.business_name or p.project_name, summary)


class RobotsIn(BaseModel):
    allow_ai_search: bool = True
    allow_ai_training: bool = True
    extra_disallow: list[str] = Field(default_factory=list, max_length=30)


@router.post("/projects/{project_id}/generate/robots")
def gen_robots(project_id: int, body: RobotsIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    p = get_owned_project(project_id, user, db)
    if not p.website_url:
        raise HTTPException(400, "Add a website URL first.")
    url = normalize_url(p.website_url)
    base = f"{urlparse(url).scheme}://{urlparse(url).netloc}"
    crawler = Crawler(max_pages=1, check_links=False)
    try:
        _, current, _ = crawler._load_robots_text(base)
    finally:
        crawler.close()
    sitemaps = [l.split(":", 1)[1].strip() for l in current.splitlines() if l.lower().startswith("sitemap:")]
    audit = _latest(db, project_id, "audit_summary")
    if not sitemaps and audit and audit.output.get("sitemap_found"):
        sitemaps = [f"{base}/sitemap.xml"]
    return generators.robots_txt(_pages(db, project_id), current, sitemaps, body.allow_ai_search, body.allow_ai_training,
                                 [x[:200] for x in body.extra_disallow])


class CalendarIn(BaseModel):
    weeks: int = Field(default=8, ge=1, le=26)
    per_week: int = Field(default=2, ge=1, le=7)
    start: date | None = None


@router.post("/projects/{project_id}/content-calendar")
def make_calendar(project_id: int, body: CalendarIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    get_owned_project(project_id, user, db)
    explorer = _latest(db, project_id, "keyword_explorer")
    if not explorer:
        raise HTTPException(400, "Run Keyword Research first: the calendar is built from its keyword clusters.")
    cal = generators.content_calendar(explorer.output, _pages(db, project_id), body.weeks, body.per_week,
                                      body.start or date.today())
    task = Task(project_id=project_id, task_type="content_calendar", agent_name="Content calendar", status="completed")
    db.add(task)
    db.flush()
    db.add(AgentResult(task_id=task.id, project_id=project_id, agent_name="Content calendar", result_type="content_calendar",
                       data_label="heuristic", source=f"Keyword Explorer run {explorer.created_at:%Y-%m-%d}", output=cal))
    db.commit()
    log_action(db, "content_calendar", f"{len(cal['items'])} items", user.id, project_id)
    return cal


def _calendar(db, project_id):
    r = _latest(db, project_id, "content_calendar")
    if not r:
        raise HTTPException(404, "No content calendar yet.")
    return r.output


@router.get("/projects/{project_id}/content-calendar.csv")
def calendar_csv(project_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    get_owned_project(project_id, user, db)
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(["date", "keyword", "page_type", "secondary_keywords", "priority_basis", "status"])
    for it in _calendar(db, project_id)["items"]:
        w.writerow([it["date"], it["keyword"], it["page_type"], "; ".join(it["secondary"]), it["priority_basis"], it["status"]])
    return StreamingResponse(iter([buf.getvalue()]), media_type="text/csv",
                             headers={"Content-Disposition": f'attachment; filename="content-calendar-{project_id}.csv"'})


@router.get("/projects/{project_id}/content-calendar.ics")
def calendar_ics(project_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    p = get_owned_project(project_id, user, db)
    return Response(generators.calendar_ics(_calendar(db, project_id), p.project_name), media_type="text/calendar",
                    headers={"Content-Disposition": f'attachment; filename="content-calendar-{project_id}.ics"'})


class BulkIn(BaseModel):
    keywords: list[str] = Field(min_length=1, max_length=20)
    settings: dict = Field(default_factory=dict)


@router.post("/projects/{project_id}/content/bulk")
def bulk_content(project_id: int, body: BulkIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """One research-and-write workflow per keyword, run one after another. Each draft still needs approval."""
    p = get_owned_project(project_id, user, db)
    kws = list(dict.fromkeys(k.strip() for k in body.keywords if k.strip()))[:20]
    tasks = []
    for k in kws:
        inputs = orchestrator._clean_inputs("content_research_write", {**body.settings, "keyword": k})
        t = orchestrator.create_workflow(db, p, "content_research_write", inputs)
        tasks.append(t.id)
    for tid in tasks:
        _bulk.submit(orchestrator.run_workflow, tid)
    log_action(db, "bulk_content", f"{len(tasks)} keywords", user.id, project_id)
    return {"tasks": tasks, "keywords": kws,
            "note": "Articles are written one at a time. Each one waits for your review in Content Writing."}
