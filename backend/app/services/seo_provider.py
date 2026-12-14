"""SEO data provider (DataForSEO). Everything returned here is PROVIDER-REPORTED.

If no credentials are configured, functions return None so the caller marks metrics as unavailable
instead of inventing numbers (report Section 2.2.4).
"""
from datetime import datetime, timezone

import httpx

from ..config import settings

BASE = "https://api.dataforseo.com/v3"
PROVIDER_NAME = "DataForSEO"

# DataForSEO location codes for common countries. Extend as needed.
LOCATION_CODES = {
    "pakistan": 2586, "united states": 2840, "usa": 2840, "us": 2840, "united kingdom": 2826,
    "uk": 2826, "india": 2356, "canada": 2124, "australia": 2036, "united arab emirates": 2784,
    "uae": 2784, "saudi arabia": 2682, "germany": 2276,
}


def _location(country: str) -> int:
    return LOCATION_CODES.get(country.strip().lower(), 2840)


def _post(path: str, payload: list[dict]) -> dict:
    r = httpx.post(f"{BASE}{path}", json=payload, timeout=120,
                   auth=(settings.dataforseo_login, settings.dataforseo_password))
    r.raise_for_status()
    data = r.json()
    if data.get("status_code") != 20000:
        raise RuntimeError(f"DataForSEO error: {data.get('status_message')}")
    return data


def keyword_ideas(seed: str, country: str, limit: int = 50) -> dict | None:
    """Returns {"provider", "retrieved_at", "items": [{phrase, volume, cpc, difficulty}]} or None."""
    if not settings.seo_provider_enabled:
        return None
    data = _post("/dataforseo_labs/google/keyword_ideas/live", [{
        "keywords": [seed], "location_code": _location(country), "language_code": "en", "limit": limit,
    }])
    items = []
    for task in data.get("tasks", []):
        for res in task.get("result") or []:
            for it in res.get("items") or []:
                info = it.get("keyword_info") or {}
                props = it.get("keyword_properties") or {}
                items.append({"phrase": it.get("keyword"), "volume": info.get("search_volume"),
                              "cpc": info.get("cpc"), "difficulty": props.get("keyword_difficulty")})
    return {"provider": PROVIDER_NAME, "retrieved_at": datetime.now(timezone.utc).isoformat(), "items": items}


def backlinks(domain: str, limit: int = 100) -> dict | None:
    """Backlinks the provider knows about for a domain (needs a DataForSEO Backlinks subscription), or None."""
    if not settings.seo_provider_enabled:
        return None
    data = _post("/backlinks/backlinks/live", [{"target": domain, "mode": "as_is", "limit": limit}])
    items = []
    for task in data.get("tasks", []):
        for res in task.get("result") or []:
            for it in res.get("items") or []:
                items.append({"url_from": it.get("url_from"), "url_to": it.get("url_to"),
                              "domain_from": it.get("domain_from"), "anchor": it.get("anchor"),
                              "dofollow": it.get("dofollow"), "first_seen": it.get("first_seen"),
                              "is_lost": it.get("is_lost")})
    return {"provider": PROVIDER_NAME, "retrieved_at": datetime.now(timezone.utc).isoformat(), "items": items}


def serp_domains(keyword: str, country: str, depth: int = 10) -> dict | None:
    """Top organic result domains for a keyword, or None if no provider."""
    if not settings.seo_provider_enabled:
        return None
    data = _post("/serp/google/organic/live/regular", [{
        "keyword": keyword, "location_code": _location(country), "language_code": "en", "depth": depth,
    }])
    results = []
    for task in data.get("tasks", []):
        for res in task.get("result") or []:
            for it in res.get("items") or []:
                if it.get("type") == "organic":
                    results.append({"rank": it.get("rank_absolute"), "domain": it.get("domain"),
                                    "url": it.get("url"), "title": it.get("title")})
    return {"provider": PROVIDER_NAME, "retrieved_at": datetime.now(timezone.utc).isoformat(), "items": results}
