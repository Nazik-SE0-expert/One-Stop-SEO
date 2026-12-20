"""Website Audit extras: live crawl progress, site graph, Quick Wins, audit report PDF and the fix checklist (Option A)."""
import re
import csv
import io
import math
from collections import Counter, defaultdict
from datetime import datetime, timezone
from urllib.parse import urlparse

from fastapi import APIRouter, Depends, Response
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..agents.base import LIVE_PROGRESS
from ..db import get_db
from ..models import AgentResult, AuditIssue, CrawledPage, Project, Task, User
from ..security import get_current_user, get_owned_project
from ..services.audit_rules import CATEGORIES, ISSUE_TYPES, category_of
from ..services.issue_guide import guide
from ..services.report import render_pdf

router = APIRouter(prefix="/api", tags=["audit"])
AUDIT_WORKFLOWS = ("site_audit", "existing_site_seo")
SEVERITY_WEIGHT = {"high": 3, "medium": 2, "low": 1}

# Effort to fix one occurrence. "low": an edit in the CMS or a settings change, no developer needed.
LOW_EFFORT = {
    "missing_title", "title_too_long", "title_too_short", "duplicate_title", "missing_meta_description",
    "duplicate_meta_description", "meta_description_length", "missing_h1", "multiple_h1", "empty_heading",
    "images_missing_alt", "robots_no_sitemap", "missing_robots_txt", "missing_sitemap", "missing_canonical",
    "missing_lang", "missing_charset", "missing_viewport", "missing_og_tags", "generic_anchor_text", "empty_anchor",
    "nofollow_internal_link", "internal_link_redirects", "broken_internal_link", "noindex", "nofollow_page",
    "ai_search_crawler_blocked", "missing_favicon", "redirect", "orphan_page", "weak_internal_links",
    "sitemap_url_error", "dead_end_page", "http_not_redirected", "multiple_canonical", "canonical_mismatch",
}
HIGH_EFFORT = {
    "thin_content", "duplicate_content", "near_duplicate_content", "keyword_cannibalization", "slow_response",
    "large_html", "render_blocking_scripts", "not_https", "deep_page", "url_format", "no_compression", "soft_404",
    "www_duplicate", "keyword_stuffing",
}
# Business choices or unconfirmed proposals: listed in the report, never pushed as a "quick win".
NOT_A_WIN = {"ai_training_crawler_blocked", "missing_llms_txt"}


def effort(issue_type: str) -> str:
    return "low" if issue_type in LOW_EFFORT else "high" if issue_type in HIGH_EFFORT else "medium"


def _issue_groups(issues: list[AuditIssue]) -> list[dict]:
    by_type: dict[str, list[AuditIssue]] = defaultdict(list)
    for i in issues:
        if i.status != "ignored":
            by_type[i.issue_type].append(i)
    groups = []
    for t, rows in by_type.items():
        sev = rows[0].severity
        urls = sorted({r.url for r in rows})
        impact = SEVERITY_WEIGHT.get(sev, 1) * math.sqrt(len(urls))
        groups.append({"issue_type": t, "title": ISSUE_TYPES.get(t, ("", "", t))[2], "severity": sev,
                       "category": CATEGORIES.get(category_of(t), category_of(t)), "pages": len(urls), "urls": urls,
                       "effort": effort(t), "priority": round(impact * {"low": 3, "medium": 1.5, "high": 0.7}[effort(t)], 2),
                       "details": [r.detail for r in rows[:5]], **guide(t)})
    return sorted(groups, key=lambda g: -g["priority"])


def _latest(db: Session, project_id: int, rtype: str):
    return db.scalars(select(AgentResult).where(AgentResult.project_id == project_id, AgentResult.result_type == rtype)
                      .order_by(AgentResult.id.desc())).first()


@router.get("/projects/{project_id}/audit/live")
def audit_live(project_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """The running audit's real progress: stage, pages crawled, and the pages and links found so far."""
    get_owned_project(project_id, user, db)
    t = db.scalars(select(Task).where(Task.project_id == project_id, Task.parent_id.is_(None),
                                      Task.task_type.in_(AUDIT_WORKFLOWS)).order_by(Task.id.desc())).first()
    if not t:
        return {"task_id": None, "status": None, "live": None}
    live = LIVE_PROGRESS.get(t.id) if t.status in ("queued", "running") else None
    error = t.error
    if t.status == "failed":  # the audit step's own explanation is more useful than "All steps failed"
        steps = db.scalars(select(Task).where(Task.parent_id == t.id, Task.status == "failed")).all()
        msgs = [re.sub(r"^\w+(Error|Exception): ", "", s.error or "") for s in steps if s.error]
        error = " ".join(m for m in msgs if m) or error
    return {"task_id": t.id, "status": t.status, "error": error, "live": live, "progress": t.progress,
            "started_at": t.started_at or t.created_at,
            "input": {k: (t.input or {}).get(k) for k in ("url", "website_url", "max_pages", "include", "exclude", "sitemap_url")}}


@router.get("/projects/{project_id}/audit/graph")
def audit_graph(project_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Site graph of the latest crawl: pages, the internal links between them, issues per page, orphans."""
    get_owned_project(project_id, user, db)
    pages = db.scalars(select(CrawledPage).where(CrawledPage.project_id == project_id).order_by(CrawledPage.id)).all()[:600]
    idx = {p.url: n for n, p in enumerate(pages)}
    issues = Counter(i.url for i in db.scalars(select(AuditIssue).where(AuditIssue.project_id == project_id)))
    edges, inlinks = [], Counter()
    for p in pages:
        for link in (p.data or {}).get("internal_links") or []:
            j = idx.get(link)
            if j is not None and j != idx[p.url]:
                edges.append([idx[p.url], j])
                inlinks[j] += 1
    nodes = []
    for n, p in enumerate(pages):
        d = p.data or {}
        nodes.append({"id": n, "url": p.url, "path": urlparse(p.url).path or "/", "title": d.get("title") or "",
                      "status": p.status_code, "depth": d.get("depth"), "inlinks": inlinks[n], "issues": issues[p.url],
                      "orphan": n > 0 and inlinks[n] == 0})
    return {"nodes": nodes, "edges": edges[:4000], "orphans": sum(1 for x in nodes if x["orphan"]),
            "note": "Orphan = no other crawled page links to it (it was found only through the sitemap)."}


@router.get("/projects/{project_id}/audit/quick-wins")
def quick_wins(project_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    get_owned_project(project_id, user, db)
    groups = _issue_groups(db.scalars(select(AuditIssue).where(AuditIssue.project_id == project_id)).all())
    wins = [g for g in groups if g["effort"] == "low" and g["issue_type"] not in NOT_A_WIN][:8]
    return {"items": [{**g, "urls": g["urls"][:25]} for g in wins],
            "method": "Low-effort fixes (an edit in your CMS or a settings change) ranked by severity x the square root "
                      "of pages affected. Project-defined priority, not a ranking forecast."}


def _summary_rows(s: dict) -> list[list]:
    return [["Pages crawled", s.get("pages_crawled")], ["Health score (project-defined)", s.get("health_score")],
            ["Issues", s.get("issues_total")], ["High severity", (s.get("issues_by_severity") or {}).get("high", 0)],
            ["robots.txt", "found" if s.get("robots_txt_found") else "missing"],
            ["Sitemap", f"found ({s.get('sitemap_urls', 0)} URLs)" if s.get("sitemap_found") else "missing"],
            ["Crawl", "complete" if s.get("crawl_complete") else f"partial ({s.get('stop_reason') or 'page limit reached'})"],
            ["Average response", f"{s['avg_response_ms']} ms" if s.get("avg_response_ms") is not None else "n/a"],
            ["Crawled at", s.get("crawled_at", "")]]


@router.get("/projects/{project_id}/audit/report.pdf")
def audit_pdf(project_id: int, kind: str = "report", user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """kind=report: the full audit report. kind=checklist: Option A, a printable fix list in priority order."""
    project: Project = get_owned_project(project_id, user, db)
    res = _latest(db, project_id, "audit_summary")
    s = res.output if res else {}
    groups = _issue_groups(db.scalars(select(AuditIssue).where(AuditIssue.project_id == project_id)).all())
    site = s.get("start_url") or project.website_url or ""
    when = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    legend = ("Measured: found by this crawl. Why/how-to-fix text is general guidance based on Google Search Central "
              "documentation. Priorities are this project's own rule (severity x pages, effort), not a ranking forecast.")
    if kind == "checklist":
        secs = [{"title": f"{n + 1}. {g['title']} ({g['pages']} page{'s' if g['pages'] != 1 else ''})", "label": "measured",
                 "blocks": [("p", f"Severity: {g['severity']} · effort: {g['effort']} · {g['category']}"),
                            ("p", f"How to fix: {g['fix'] or 'see the issue detail'}"),
                            ("ul", [f"[ ]  {u}" for u in g["urls"][:40]] +
                             ([f"... and {len(g['urls']) - 40} more (see the CSV)"] if len(g["urls"]) > 40 else []))]}
                for n, g in enumerate(groups)]
        pdf = render_pdf(f"Fix checklist: {site}", f"From the audit of {s.get('crawled_at', 'n/a')} · printed {when}",
                         legend, secs or [{"title": "No issues found", "label": "", "blocks": [("p", "Nothing to fix.")]}])
        name = "audit-checklist"
    else:
        wins = [g for g in groups if g["effort"] == "low" and g["issue_type"] not in NOT_A_WIN][:8]
        secs = [{"title": "Summary", "label": "measured", "blocks": [("table", ["Item", "Value"], _summary_rows(s))]}]
        if wins:
            secs.append({"title": "Quick wins", "label": "heuristic", "blocks": [("table", ["Fix", "Pages", "Severity", "How"],
                         [[g["title"], g["pages"], g["severity"], g["fix"]] for g in wins])]})
        for cat in dict.fromkeys(g["category"] for g in groups):
            blocks = []
            for g in [g for g in groups if g["category"] == cat]:
                blocks += [("h3", f"{g['title']} - {g['pages']} page(s), {g['severity']}"),
                           ("p", f"Why it matters: {g['why'] or 'n/a'}"), ("p", f"How to fix: {g['fix'] or 'n/a'}"),
                           ("ul", g["urls"][:10] + ([f"... {len(g['urls']) - 10} more"] if len(g["urls"]) > 10 else []))]
            secs.append({"title": cat, "label": "measured", "blocks": blocks})
        pdf = render_pdf(f"Website audit: {site}", f"Crawled {s.get('crawled_at', 'n/a')} · printed {when}", legend, secs)
        name = "audit-report"
    host = urlparse(site).netloc.replace("www.", "") or f"project-{project_id}"
    return Response(pdf, media_type="application/pdf", headers={"Content-Disposition": f'attachment; filename="{name}-{host}.pdf"'})


@router.get("/projects/{project_id}/audit/checklist.csv")
def checklist_csv(project_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Option A as a spreadsheet: one row per page to fix, in priority order, with an empty Done column."""
    get_owned_project(project_id, user, db)
    groups = _issue_groups(db.scalars(select(AuditIssue).where(AuditIssue.project_id == project_id)).all())
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(["priority", "done", "issue", "severity", "effort", "category", "url", "how_to_fix"])
    for n, g in enumerate(groups, 1):
        for u in g["urls"]:
            w.writerow([n, "", g["title"], g["severity"], g["effort"], g["category"], u, g["fix"]])
    return Response(buf.getvalue(), media_type="text/csv",
                    headers={"Content-Disposition": f'attachment; filename="audit-checklist-{project_id}.csv"'})
