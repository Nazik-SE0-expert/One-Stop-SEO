"""Read-only views of the platform: runs, their steps and results, projects, competitors, crawled pages.

Only SELECT statements on `platform_engine` (which refuses anything else). Personal data is not copied: no user
emails, lead contacts or message texts are read.
"""
from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from typing import Any

from sqlalchemy import text

from .db import platform_engine

# task_type -> module name shown in the Command Center
MODULES = {
    "keyword_explorer": "Keyword research", "keyword_research": "Keyword research",
    "local_keyword_research": "Local keyword research", "content_research_write": "Content writing",
    "content_brief": "Content writing", "content_calendar": "Content writing", "site_audit": "Website audit",
    "existing_site_seo": "Website audit", "monitoring": "Site monitoring", "onpage_optimization": "On-page SEO",
    "geo_analysis": "AI visibility", "design_suggestions": "Design suggestions", "new_website": "Website generation",
    "local_seo": "Local SEO", "rank_grid": "Local rank grid", "lead_discovery": "Client Hunter",
    "lead_outreach": "Client Hunter", "competitor_gap": "Competitor analysis", "backlinks": "Backlinks",
}


def module_of(task_type: str) -> str:
    return MODULES.get(task_type, task_type.replace("_", " ").capitalize())


def _j(v: Any) -> Any:
    if isinstance(v, (bytes, str)):
        try:
            return json.loads(v)
        except (ValueError, TypeError):
            return v
    return v


def _dt(v: Any) -> datetime | None:
    if v is None:
        return None
    if isinstance(v, str):
        v = datetime.fromisoformat(v.replace("Z", "+00:00"))
    return v if v.tzinfo else v.replace(tzinfo=timezone.utc)


def _rows(sql: str, **params) -> list[dict]:
    with platform_engine.connect() as c:
        return [dict(r._mapping) for r in c.execute(text(sql), params)]


def runs_after(task_id: int, limit: int = 200) -> list[dict]:
    """Finished top-level runs with id > task_id (oldest first)."""
    out = _rows("SELECT id, project_id, task_type, status, error, input, created_at, started_at, finished_at "
                "FROM tasks WHERE parent_id IS NULL AND id > :i AND status IN ('completed', 'failed', 'awaiting_approval') "
                "ORDER BY id LIMIT :n", i=task_id, n=limit)
    for r in out:
        r["input"] = _j(r["input"]) or {}
        for k in ("created_at", "started_at", "finished_at"):
            r[k] = _dt(r[k])
    return out


def runs_since(days: int) -> list[dict]:
    since = datetime.now(timezone.utc) - timedelta(days=days)
    out = _rows("SELECT id, project_id, task_type, status, error, created_at, started_at, finished_at FROM tasks "
                "WHERE parent_id IS NULL AND created_at >= :s ORDER BY id", s=since)
    for r in out:
        for k in ("created_at", "started_at", "finished_at"):
            r[k] = _dt(r[k])
    return out


def step_errors(parent_ids: list[int]) -> dict[int, list[dict]]:
    if not parent_ids:
        return {}
    ids = ",".join(str(int(i)) for i in parent_ids)
    out: dict[int, list[dict]] = {}
    for r in _rows(f"SELECT parent_id, agent_name, status, error FROM tasks WHERE parent_id IN ({ids}) AND status = 'failed'"):
        out.setdefault(r["parent_id"], []).append(r)
    return out


def results_for(task_id: int) -> list[dict]:
    """Results of a run (the run's steps save them under their own task ids)."""
    out = _rows("SELECT r.id, r.task_id, r.project_id, r.agent_name, r.result_type, r.data_label, r.source, r.output, "
                "r.created_at FROM agent_results r WHERE r.task_id = :t OR r.task_id IN "
                "(SELECT id FROM tasks WHERE parent_id = :t) ORDER BY r.id", t=task_id)
    for r in out:
        r["output"] = _j(r["output"]) or {}
        r["created_at"] = _dt(r["created_at"])
    return out


def latest_results(result_type: str, limit: int = 20) -> list[dict]:
    out = _rows("SELECT id, task_id, project_id, data_label, output, created_at FROM agent_results "
                "WHERE result_type = :t ORDER BY id DESC LIMIT :n", t=result_type, n=limit)
    for r in out:
        r["output"] = _j(r["output"]) or {}
        r["created_at"] = _dt(r["created_at"])
    return out


def projects() -> list[dict]:
    return _rows("SELECT id, project_name AS name, website_url, target_country FROM projects ORDER BY id")


def platform_competitors() -> list[dict]:
    return _rows("SELECT c.domain, c.project_id, p.website_url FROM competitors c JOIN projects p ON p.id = c.project_id")


def crawled_page(project_id: int, url: str) -> dict | None:
    rows = _rows("SELECT url, status_code, data, crawled_at FROM crawled_pages WHERE project_id = :p AND url = :u "
                 "ORDER BY id DESC LIMIT 1", p=project_id, u=url)
    if not rows:
        return None
    r = rows[0]
    r["data"] = _j(r.get("data")) or {}
    r["crawled_at"] = _dt(r["crawled_at"])
    return r


def crawled_urls(project_id: int, limit: int = 5000) -> list[str]:
    return [r["url"] for r in _rows("SELECT url FROM crawled_pages WHERE project_id = :p LIMIT :n", p=project_id, n=limit)]


def counts() -> dict:
    """Row counts of the main platform tables (used by the read-only test and the overview)."""
    out = {}
    for t in ("users", "projects", "tasks", "agent_results", "crawled_pages", "competitors", "approvals", "leads"):
        try:
            out[t] = _rows(f"SELECT COUNT(*) AS n FROM {t}")[0]["n"]
        except Exception:  # noqa: BLE001 - a table missing in an older database
            out[t] = None
    return out
