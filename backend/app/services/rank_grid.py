"""Local Rank Grid: Google Maps rankings checked from a grid of points around a business (provider data).

Each grid point is one Google Maps search made "from" that coordinate (DataForSEO Maps SERP,
location_coordinate = "lat,lng,zoom"). Metrics (our names; the industry also calls them ARP / ATRP / SoLV):
  avg_rank_found  average position over the points where the business appears in the top 20
  avg_rank_all    average over every point, counting "not found" as 21
  top3_share      % of points where the business is in the top 3
  reach_km        furthest point (km from the centre) where the business is in the top 3
"""
import math
import re
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone

import httpx

from ..config import settings
from . import seo_provider
from .research_sources import language_code

NOT_FOUND = 21
MAX_SIZE = 9


def grid_points(lat: float, lng: float, size: int, radius_km: float) -> list[dict]:
    """size x size square grid centred on (lat, lng); the outer ring sits radius_km from the centre."""
    size = max(3, min(MAX_SIZE, size | 1))  # odd, so the centre is a grid point
    step = (2 * radius_km) / (size - 1)
    half = size // 2
    pts = []
    for r in range(size):
        for c in range(size):
            dy, dx = (half - r) * step, (c - half) * step
            plat = lat + dy / 110.574
            plng = lng + dx / (111.320 * math.cos(math.radians(lat)))
            pts.append({"row": r, "col": c, "lat": round(plat, 7), "lng": round(plng, 7),
                        "distance_km": round(math.hypot(dx, dy), 2)})
    return pts


def zoom_for(radius_km: float) -> int:
    return 15 if radius_km <= 2 else 14 if radius_km <= 5 else 13 if radius_km <= 12 else 12


def _norm(s: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", (s or "").lower()).strip()


def matches(item: dict, target: dict) -> bool:
    if target.get("place_id") and item.get("place_id") == target["place_id"]:
        return True
    if target.get("cid") and str(item.get("cid")) == str(target["cid"]):
        return True
    if target.get("domain") and item.get("domain") and target["domain"] in item["domain"].lower():
        return True
    name = _norm(target.get("name", ""))
    return bool(name) and name in _norm(item.get("title", ""))


def _scan_point(keyword: str, pt: dict, zoom: int, lang: str) -> dict:
    try:
        data = seo_provider._post("/serp/google/maps/live/advanced", [{
            "keyword": keyword, "language_code": lang, "depth": 20,
            "location_coordinate": f"{pt['lat']},{pt['lng']},{zoom}z"}])
    except (httpx.HTTPError, RuntimeError) as e:
        return {**pt, "error": str(e)[:200], "results": []}
    results = []
    for t in data.get("tasks", []):
        for res in t.get("result") or []:
            for it in res.get("items") or []:
                if it.get("type") not in ("maps_search", "maps_paid_item"):
                    continue
                rating = it.get("rating") or {}
                results.append({"rank": it.get("rank_group") or it.get("rank_absolute"), "title": it.get("title"),
                                "domain": it.get("domain"), "place_id": it.get("place_id"), "cid": it.get("cid"),
                                "category": it.get("category"), "address": it.get("address"),
                                "rating": rating.get("value"), "reviews": rating.get("votes_count"),
                                "paid": it.get("type") == "maps_paid_item",
                                "lat": it.get("latitude"), "lng": it.get("longitude")})
    results = [r for r in results if not r["paid"]][:20]
    return {**pt, "error": "", "results": results}


def metrics(ranks: list[int | None], dists: list[float]) -> dict:
    found = [r for r in ranks if r]
    all_ = [r if r else NOT_FOUND for r in ranks]
    top3 = [d for r, d in zip(ranks, dists) if r and r <= 3]
    n = max(1, len(ranks))
    return {"avg_rank_found": round(sum(found) / len(found), 2) if found else None,
            "avg_rank_all": round(sum(all_) / n, 2), "top3_share": round(len(top3) / n * 100, 1),
            "found_share": round(len(found) / n * 100, 1), "reach_km": max(top3) if top3 else 0.0}


def scan(keyword: str, lat: float, lng: float, size: int, radius_km: float, target: dict, language: str) -> dict:
    if not settings.seo_provider_enabled:
        raise RuntimeError("The rank grid needs DataForSEO (DATAFORSEO_LOGIN / DATAFORSEO_PASSWORD): every grid "
                           "point is a live Google Maps search.")
    pts = grid_points(lat, lng, size, radius_km)
    zoom, lang = zoom_for(radius_km), language_code(language)
    with ThreadPoolExecutor(max_workers=6) as pool:
        scanned = list(pool.map(lambda p: _scan_point(keyword, p, zoom, lang), pts))

    target_ranks, dists = [], []
    businesses: dict[str, dict] = {}
    per_biz_rank: dict[str, dict[int, int]] = defaultdict(dict)
    for i, p in enumerate(scanned):
        mine = next((r for r in p["results"] if matches(r, target)), None)
        p["rank"] = mine["rank"] if mine else None
        target_ranks.append(p["rank"])
        dists.append(p["distance_km"])
        for r in p["results"]:
            key = r["place_id"] or str(r["cid"] or "") or _norm(r["title"])
            if not key:
                continue
            b = businesses.setdefault(key, {"key": key, "title": r["title"], "domain": r["domain"],
                                            "category": r["category"], "address": r["address"], "rating": r["rating"],
                                            "reviews": r["reviews"], "is_target": matches(r, target)})
            per_biz_rank[key][i] = r["rank"]
    leaderboard = []
    for key, b in businesses.items():
        ranks = [per_biz_rank[key].get(i) for i in range(len(scanned))]
        leaderboard.append({**b, **metrics(ranks, dists), "ranks": ranks})
    leaderboard.sort(key=lambda b: (b["avg_rank_all"], -b["top3_share"]))
    for i, b in enumerate(leaderboard, 1):
        b["position"] = i
    target_metrics = metrics(target_ranks, dists)
    top_comp = max((b["top3_share"] for b in leaderboard if not b["is_target"]), default=0)
    errors = [p["error"] for p in scanned if p["error"]]
    return {
        "keyword": keyword, "center": {"lat": lat, "lng": lng}, "size": int(math.isqrt(len(pts))),
        "radius_km": radius_km, "zoom": zoom, "language": language, "target": target,
        "scanned_at": datetime.now(timezone.utc).isoformat(), "provider": seo_provider.PROVIDER_NAME,
        "points": [{k: p[k] for k in ("row", "col", "lat", "lng", "distance_km", "rank", "error")} |
                   {"top3": [r["title"] for r in p["results"][:3]]} for p in scanned],
        "metrics": {**target_metrics, "top_competitor_top3_share": top_comp,
                    "competitors_seen": sum(1 for b in leaderboard if not b["is_target"]),
                    "target_found": any(target_ranks)},
        "leaderboard": leaderboard[:100], "errors": errors[:10], "points_failed": len(errors),
        "labels": {"ranks": "provider (Google Maps via DataForSEO)", "metrics": "computed from those ranks"},
    }


def geocode(query: str) -> list[dict]:
    """Address -> coordinates via OpenStreetMap Nominatim (only when the user clicks 'Find')."""
    r = httpx.get("https://nominatim.openstreetmap.org/search", params={"q": query, "format": "json", "limit": 5, "accept-language": "en"},
                  headers={"User-Agent": settings.crawler_user_agent}, timeout=20)
    r.raise_for_status()
    return [{"name": x.get("display_name"), "lat": float(x["lat"]), "lng": float(x["lon"])} for x in r.json()]
