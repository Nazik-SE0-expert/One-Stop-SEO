"""Bing Webmaster Tools API (JSON over HTTPS, API key). The site's ACTUAL Bing data for verified sites only.

GetQueryStats reports weekly buckets of the site's Bing search queries (clicks, impressions, average positions)."""
import re
from datetime import datetime, timezone

from . import NotConnected, creds, http_json, meta, now_iso

BASE = "https://ssl.bing.com/webmaster/api.svc/json"
SOURCE = "Bing Webmaster Tools"


def _key(org_id: int | None) -> str:
    k = creds(org_id, "bing").get("api_key")
    if not k:
        raise NotConnected("Add your Bing Webmaster Tools API key in Settings > Data connections.")
    return k


def _get(org_id: int | None, method: str, ttl: int = 6 * 3600, **params) -> object:
    key = _key(org_id)
    data = http_json("bing", org_id, "GET", f"{BASE}/{method}", params={**params, "apikey": key}, ttl=ttl,
                     cache_parts=[method, params])
    return data.get("d") if isinstance(data, dict) else data


def _date(v) -> str | None:
    """Bing returns WCF dates like /Date(1700000000000-0800)/."""
    m = re.search(r"/Date\((-?\d+)", str(v or ""))
    return datetime.fromtimestamp(int(m.group(1)) / 1000, timezone.utc).date().isoformat() if m else None


def sites(org_id: int | None) -> list[dict]:
    return [{"site": s.get("Url"), "verified": s.get("IsVerified")} for s in _get(org_id, "GetUserSites", ttl=3600) or []]


def query_stats(org_id: int | None, site: str) -> dict:
    rows = []
    for r in _get(org_id, "GetQueryStats", siteUrl=site) or []:
        rows.append({"query": (r.get("Query") or "").lower(), "date": _date(r.get("Date")),
                     "clicks": r.get("Clicks", 0), "impressions": r.get("Impressions", 0),
                     "avg_click_position": r.get("AvgClickPosition"), "avg_impression_position": r.get("AvgImpressionPosition")})
    return {"rows": rows, "site": site,
            "meta": meta(SOURCE, "search_performance", True, "", "", now_iso(), "Your site's own Bing data, weekly buckets.")}


def traffic(org_id: int | None, site: str) -> list[dict]:
    return [{"date": _date(r.get("Date")), "clicks": r.get("Clicks", 0), "impressions": r.get("Impressions", 0)}
            for r in _get(org_id, "GetRankAndTrafficStats", siteUrl=site) or []]


def crawl_stats(org_id: int | None, site: str) -> list[dict]:
    out = []
    for r in _get(org_id, "GetCrawlStats", siteUrl=site) or []:
        out.append({"date": _date(r.get("Date")), "crawled_pages": r.get("CrawledPages"), "crawl_errors": r.get("CrawlErrors"),
                    "in_index": r.get("InIndex"), "in_links": r.get("InLinks"), "blocked_by_robots": r.get("BlockedByRobotsTxt"),
                    "http_errors": (r.get("Code4xx") or 0) + (r.get("Code5xx") or 0)})
    return out


def link_counts(org_id: int | None, site: str) -> dict:
    d = _get(org_id, "GetLinkCounts", siteUrl=site, page=0) or {}
    links = d.get("Links") if isinstance(d, dict) else d
    return {"pages": [{"url": x.get("Url"), "inbound_links": x.get("Count")} for x in links or []],
            "total_pages": d.get("TotalPages") if isinstance(d, dict) else None, "source": SOURCE, "fetched_at": now_iso()}


def test(org_id: int | None) -> str:
    s = sites(org_id)
    ver = [x for x in s if x["verified"]]
    return f"Connected: {len(ver)} verified site(s) in Bing Webmaster Tools" + (f" ({', '.join(x['site'] for x in ver[:3])})." if ver else ".")
