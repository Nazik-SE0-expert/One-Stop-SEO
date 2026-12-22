"""Keyword Research v2 API: edited clusters, run comparison, Excel export, SERP analysis, content briefs, named lists.

All routes are scoped to a project the user can see (organisation membership); writes need a write role."""
import io
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..db import get_db
from ..models import AgentResult, CrawledPage, KeywordClusterSet, KeywordList, Project, SavedKeyword, User
from ..security import get_current_user, get_owned_project
from ..services import connectors, keyword_brief, keyword_studio

router = APIRouter(prefix="/api/projects/{project_id}", tags=["keyword-studio"])


def _result(db: Session, project_id: int, result_id: int) -> AgentResult:
    r = db.get(AgentResult, result_id)
    if not r or r.project_id != project_id or r.result_type != "keyword_explorer":
        raise HTTPException(404, "Keyword research run not found")
    return r


def site_pages(db: Session, project_id: int) -> list[dict]:
    out = []
    for p in db.scalars(select(CrawledPage).where(CrawledPage.project_id == project_id, CrawledPage.status_code == 200)):
        d = p.data or {}
        if "html" in (d.get("content_type") or "html") and not d.get("redirected"):
            h1 = d.get("h1")
            out.append({"url": p.url, "title": d.get("title") or "", "h1": (h1[0] if isinstance(h1, list) and h1 else h1) or ""})
    return out[:2000]


# ------------------------------------------------------------------------------------------------------ clusters
class ClusterIn(BaseModel):
    name: str = Field(default="", max_length=120)
    keywords: list[str] = Field(default_factory=list, max_length=2000)
    primary_keyword: str = Field(default="", max_length=300)
    page_type: str = Field(default="", max_length=80)
    suggested_url: str = Field(default="", max_length=300)
    note: str = Field(default="", max_length=1000)


class ClustersIn(BaseModel):
    clusters: list[ClusterIn] = Field(max_length=1000)


def _clusters(db: Session, r: AgentResult) -> dict:
    edit = db.scalars(select(KeywordClusterSet).where(KeywordClusterSet.result_id == r.id)).first()
    if edit:
        return {"clusters": edit.clusters, "edited": True, "updated_at": edit.updated_at}
    return {"clusters": r.output.get("clusters") or [], "edited": False, "updated_at": None}


@router.get("/keyword-research/{result_id}/clusters")
def get_clusters(project_id: int, result_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    get_owned_project(project_id, user, db)
    return _clusters(db, _result(db, project_id, result_id))


@router.put("/keyword-research/{result_id}/clusters")
def save_clusters(project_id: int, result_id: int, body: ClustersIn, user: User = Depends(get_current_user),
                  db: Session = Depends(get_db)):
    """Save merged / split / renamed clusters. Totals are recomputed from the run's own keyword data; keywords that
    are not in the run are dropped (no new data can enter this way). Each keyword sits in one cluster."""
    get_owned_project(project_id, user, db)
    r = _result(db, project_id, result_id)
    rows = {x["keyword"]: x for x in r.output.get("rows") or []}
    seen, cleaned = set(), []
    for c in body.clusters:
        kws = [k for k in dict.fromkeys(k.strip().lower() for k in c.keywords) if k in rows and k not in seen]
        seen.update(kws)
        if kws:
            slug = c.suggested_url.strip()
            if slug and not keyword_brief.slug_ok(slug):
                raise HTTPException(400, f"Suggested URL '{slug}' must be a path like /my-page/")
            cleaned.append({**c.model_dump(), "keywords": kws, "suggested_url": slug})
    out = keyword_studio.recompute(cleaned, rows)
    edit = db.scalars(select(KeywordClusterSet).where(KeywordClusterSet.result_id == r.id)).first() or \
        KeywordClusterSet(project_id=project_id, result_id=r.id)
    edit.clusters, edit.updated_at = out, datetime.now(timezone.utc)
    db.add(edit)
    db.commit()
    return {"clusters": out, "edited": True, "updated_at": edit.updated_at}


@router.delete("/keyword-research/{result_id}/clusters")
def reset_clusters(project_id: int, result_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    get_owned_project(project_id, user, db)
    r = _result(db, project_id, result_id)
    edit = db.scalars(select(KeywordClusterSet).where(KeywordClusterSet.result_id == r.id)).first()
    if edit:
        db.delete(edit)
        db.commit()
    return _clusters(db, r)


# ------------------------------------------------------------------------------------------------- compare / export
@router.get("/keyword-research/compare")
def compare_runs(project_id: int, a: int, b: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    get_owned_project(project_id, user, db)
    ra, rb = _result(db, project_id, a), _result(db, project_id, b)
    out = keyword_studio.compare(ra.output, rb.output)
    out["a"] = {"id": ra.id, "seed": ra.output.get("seed"), "created_at": ra.created_at, "country": ra.output.get("country")}
    out["b"] = {"id": rb.id, "seed": rb.output.get("seed"), "created_at": rb.created_at, "country": rb.output.get("country")}
    return out


def _meta_cols(row: dict, metric: str) -> tuple[str, str, str]:
    m = (row.get("meta") or {}).get(metric) or {}
    if not m:
        return "", "", ""
    return m.get("source", ""), "verified" if m.get("verified") else "estimated", (m.get("collected_at") or "")[:10]


@router.get("/keyword-research/{result_id}/export.xlsx")
def export_xlsx(project_id: int, result_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Excel workbook: Overview, Keywords (each metric with its source and whether verified), Clusters, AI search."""
    from openpyxl import Workbook
    from openpyxl.styles import Font
    get_owned_project(project_id, user, db)
    r = _result(db, project_id, result_id)
    o = r.output
    wb = Workbook()
    ws = wb.active
    ws.title = "Overview"
    ov = o.get("overview") or {}
    for k, v in [("Seed keyword", o.get("seed")), ("Country", o.get("country")), ("City / area", ", ".join(o.get("locations") or [])),
                 ("Language", o.get("language")), ("Search engine", o.get("search_engine", "google")),
                 ("Device", o.get("device", "all")), ("Depth", o.get("depth", "standard")), ("Website", o.get("domain")),
                 ("Collected", o.get("generated_at")), ("Keywords", ov.get("keywords", len(o.get("rows") or []))),
                 ("Total search volume", ov.get("total_volume")), ("Search volume source", ov.get("volume_source") or "unavailable"),
                 ("Average difficulty", ov.get("avg_difficulty")), ("Difficulty kind", ov.get("difficulty_kind") or "unavailable"),
                 ("Average CPC / bid", ov.get("avg_cpc")), ("Clusters", len(o.get("clusters") or [])),
                 ("Data sources", "; ".join(f"{s['name']}: {s['status']}" for s in o.get("sources_used") or []))]:
        ws.append([k, "unavailable" if v is None else v])
    ws.append([])
    ws.append(["Unavailable metrics are left empty; nothing is estimated unless the column says 'estimated'."])
    ws.column_dimensions["A"].width, ws.column_dimensions["B"].width = 26, 60

    kw = wb.create_sheet("Keywords")
    head = ["Keyword", "Search volume", "Volume source", "Volume verified", "Collected", "Difficulty", "Difficulty kind",
            "Difficulty source", "CPC", "Top-of-page bid low", "Top-of-page bid high", "Ads competition", "Intent",
            "Intent source", "Type", "Opportunity", "Opportunity band", "Missing factors", "Position", "Ranking URL",
            "GSC clicks", "GSC impressions", "Cluster", "Role", "12-month trend", "Sources"]
    kw.append(head)
    for c in kw[1]:
        c.font = Font(bold=True)
    for x in o.get("rows") or []:
        vs, vv, vd = _meta_cols(x, "volume")
        ds, _dv, _dd = _meta_cols(x, "difficulty")
        kd = x.get("difficulty")
        est = (x.get("difficulty_est") or {}).get("value")
        _is, _iv, _id = _meta_cols(x, "intent")
        gsc = x.get("gsc") or {}
        kw.append([x["keyword"], x.get("volume"), vs, vv, vd, kd if kd is not None else est,
                   "vendor estimate" if kd is not None else ("our estimate" if est is not None else ""), ds,
                   x.get("cpc"), x.get("cpc_low"), x.get("cpc_high"), x.get("competition"), x.get("intent"), _is,
                   x.get("type"), x.get("opportunity"), x.get("opportunity_band"), ", ".join(x.get("opportunity_missing") or []),
                   x.get("position"), x.get("ranking_url"), gsc.get("clicks"), gsc.get("impressions"), x.get("cluster"),
                   x.get("role"), " ".join(str(v) for v in x.get("trend") or []), ", ".join(x.get("sources") or [])])
    kw.freeze_panes = "B2"
    kw.column_dimensions["A"].width = 42

    edited = _clusters(db, r)
    cl = wb.create_sheet("Clusters")
    cl.append(["Cluster", "Primary keyword", "Secondary keywords", "Keywords", "Total volume", "Avg difficulty",
               "Main intent", "Page type", "Suggested URL", "Content opportunity", "Edited"])
    for c in edited["clusters"]:
        cl.append([c.get("name"), c.get("primary_keyword"), ", ".join(c.get("secondary_keywords") or []), c.get("size"),
                   c.get("total_volume"), c.get("avg_difficulty"), c.get("main_intent"), c.get("page_type"),
                   c.get("suggested_url"), c.get("content_opportunity", ""), "yes" if edited["edited"] else "no"])

    ai = o.get("ai_search") or {}
    sh = wb.create_sheet("AI search")
    sh.append(["Group", "Suggestion", "Kind"])
    for key, label in keyword_studio.AI_GROUPS:
        for s in (ai.get("ai") or {}).get(key) or []:
            sh.append([label, s, f"AI-written ({ai.get('ai_source')}), not measured"])
        for s in (ai.get("rules") or {}).get(key) or []:
            sh.append([label, s, "collected keyword (Autocomplete / Ads), sorted by rule"])

    buf = io.BytesIO()
    wb.save(buf)
    buf.seek(0)
    name = "".join(ch if ch.isalnum() else "-" for ch in (o.get("seed") or "keywords"))[:60]
    return StreamingResponse(buf, media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                             headers={"Content-Disposition": f'attachment; filename="keyword-research-{name}.xlsx"'})


# -------------------------------------------------------------------------------------------------- SERP + brief
class SerpIn(BaseModel):
    keyword: str = Field(min_length=1, max_length=300)
    country: str = Field(default="", max_length=80)
    language: str = Field(default="English", max_length=40)


@router.post("/keyword-research/serp")
def serp_analysis(project_id: int, body: SerpIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    p = get_owned_project(project_id, user, db, write=False)
    return keyword_brief.serp(p.org_id, body.keyword.strip().lower(), body.country or p.target_country or "United States",
                              body.language)


class BriefIn(BaseModel):
    result_id: int
    keyword: str = Field(default="", max_length=300)
    cluster_id: int | None = None


@router.post("/keyword-research/brief")
def content_brief(project_id: int, body: BriefIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    p = get_owned_project(project_id, user, db, write=False)
    r = _result(db, project_id, body.result_id)
    clusters = _clusters(db, r)["clusters"]
    cluster = None
    if body.cluster_id is not None:
        cluster = next((c for c in clusters if c.get("id") == body.cluster_id), None)
        if not cluster:
            raise HTTPException(404, "Cluster not found")
    elif not body.keyword.strip():
        raise HTTPException(400, "Choose a keyword or a cluster")
    return keyword_brief.brief(p.org_id, r.output, keyword=body.keyword, cluster=cluster,
                               site_pages=site_pages(db, project_id), clusters=clusters)


@router.get("/keyword-research/data-sources")
def data_sources(project_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Which keyword data sources this project's workspace can use (for the form and the feature switches)."""
    p: Project = get_owned_project(project_id, user, db)
    from ..config import settings
    from ..services.connectors import gemini
    org = p.org_id
    return {"google_ads": connectors.configured(org, "google_ads"), "search_console": connectors.configured(org, "search_console"),
            "bing": connectors.configured(org, "bing"), "gemini": gemini.available(org), "ai": gemini.available(org) or settings.llm_enabled,
            "dataforseo": settings.seo_provider_enabled, "serp_google": settings.seo_provider_enabled or bool(settings.serper_api_key),
            "site_pages": bool(site_pages(db, project_id)), "semantic": keyword_studio._embedder() is not None}


# ---------------------------------------------------------------------------------------------------- named lists
class ListIn(BaseModel):
    name: str = Field(min_length=1, max_length=120)


def _list_out(db: Session, k: KeywordList) -> dict:
    n = len(db.scalars(select(SavedKeyword.id).where(SavedKeyword.list_id == k.id)).all())
    return {"id": k.id, "name": k.name, "created_at": k.created_at, "count": n}


@router.get("/keyword-lists")
def get_lists(project_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    get_owned_project(project_id, user, db)
    default = len(db.scalars(select(SavedKeyword.id).where(SavedKeyword.project_id == project_id,
                                                           SavedKeyword.list_id.is_(None))).all())
    lists = db.scalars(select(KeywordList).where(KeywordList.project_id == project_id).order_by(KeywordList.id)).all()
    return [{"id": None, "name": "Saved keywords", "count": default, "created_at": None}] + [_list_out(db, k) for k in lists]


@router.post("/keyword-lists", status_code=201)
def create_list(project_id: int, body: ListIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    get_owned_project(project_id, user, db)
    if len(db.scalars(select(KeywordList.id).where(KeywordList.project_id == project_id)).all()) >= 50:
        raise HTTPException(400, "A project holds at most 50 lists.")
    k = KeywordList(project_id=project_id, name=body.name.strip())
    db.add(k)
    db.commit()
    return _list_out(db, k)


def _own_list(db: Session, project_id: int, list_id: int) -> KeywordList:
    k = db.get(KeywordList, list_id)
    if not k or k.project_id != project_id:
        raise HTTPException(404, "List not found")
    return k


@router.patch("/keyword-lists/{list_id}")
def rename_list(project_id: int, list_id: int, body: ListIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    get_owned_project(project_id, user, db)
    k = _own_list(db, project_id, list_id)
    k.name = body.name.strip()
    db.commit()
    return _list_out(db, k)


@router.delete("/keyword-lists/{list_id}")
def delete_list(project_id: int, list_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Deletes the list and the keywords saved in it (asks for confirmation in the UI)."""
    get_owned_project(project_id, user, db)
    k = _own_list(db, project_id, list_id)
    for s in db.scalars(select(SavedKeyword).where(SavedKeyword.list_id == k.id)).all():
        db.delete(s)
    db.delete(k)
    db.commit()
    return {"ok": True}
