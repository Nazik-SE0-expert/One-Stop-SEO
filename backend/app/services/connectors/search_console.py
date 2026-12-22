"""Google Search Console API: the site's ACTUAL search queries (clicks, impressions, CTR, average position), URL
inspection and sitemaps. Read-only scope. Data is Google's own, for verified properties only."""
from datetime import date, timedelta
from urllib.parse import quote

from . import ApiError, NotConnected, country, http_json, meta, now_iso
from . import google as google_auth

WM = "https://www.googleapis.com/webmasters/v3"
SC = "https://searchconsole.googleapis.com/v1"
SOURCE = "Google Search Console"


def _headers(org_id: int | None) -> dict:
    if not google_auth.has_scope(org_id, "search_console"):
        raise NotConnected("Connect your Google account with Search Console access (Settings > Data connections).")
    return {"Authorization": f"Bearer {google_auth.access_token(org_id)}"}


def sites(org_id: int | None) -> list[dict]:
    data = http_json("search_console", org_id, "GET", f"{WM}/sites", headers=_headers(org_id), ttl=3600,
                     cache_parts=["sites"])
    return [{"site": s.get("siteUrl"), "permission": s.get("permissionLevel")} for s in data.get("siteEntry") or []
            if s.get("permissionLevel") != "siteUnverifiedUser"]


def _host(url: str) -> str:
    return (url or "").lower().split("://")[-1].split("/")[0].removeprefix("www.")


def property_for(org_id: int | None, website: str) -> str | None:
    """The verified property matching a website: domain property first, then URL-prefix properties."""
    host = _host(website)
    if not host:
        return None
    best = None
    for s in sites(org_id):
        u = s["site"] or ""
        if u == f"sc-domain:{host}":
            return u
        if _host(u) == host:
            best = best or u
    return best


def query(org_id: int | None, site: str, *, days: int = 90, dimensions: list[str] | None = None,
          country_name: str = "", device: str = "", contains: str = "", row_limit: int = 5000) -> dict:
    """searchAnalytics.query. Data ends 3 days ago (Search Console's usual delay)."""
    end = date.today() - timedelta(days=3)
    start = end - timedelta(days=days)
    filters = []
    if country_name:
        c = country(country_name)
        if c:
            filters.append({"dimension": "country", "operator": "equals", "expression": _alpha3(c[0])})
    if device in ("desktop", "mobile", "tablet"):
        filters.append({"dimension": "device", "operator": "equals", "expression": device.upper()})
    if contains:
        filters.append({"dimension": "query", "operator": "contains", "expression": contains})
    body = {"startDate": start.isoformat(), "endDate": end.isoformat(), "dimensions": dimensions or ["query"],
            "rowLimit": min(25000, row_limit), "dataState": "final"}
    if filters:
        body["dimensionFilterGroups"] = [{"groupType": "and", "filters": filters}]
    data = http_json("search_console", org_id, "POST", f"{WM}/sites/{quote(site, safe='')}/searchAnalytics/query",
                     headers=_headers(org_id), json=body, ttl=6 * 3600, cache_parts=[site, body])
    when = now_iso()
    rows = []
    for r in data.get("rows") or []:
        keys = dict(zip(body["dimensions"], r.get("keys") or []))
        rows.append({**keys, "clicks": int(r.get("clicks", 0)), "impressions": int(r.get("impressions", 0)),
                     "ctr": round(float(r.get("ctr", 0)) * 100, 2), "position": round(float(r.get("position", 0)), 1)})
    return {"rows": rows, "site": site, "start": body["startDate"], "end": body["endDate"],
            "meta": meta(SOURCE, "search_performance", True, country_name, "", when,
                         f"Your site's own Google search data, {body['startDate']} to {body['endDate']}.")}


def inspect_url(org_id: int | None, site: str, url: str) -> dict:
    data = http_json("search_console", org_id, "POST", f"{SC}/urlInspection/index:inspect", headers=_headers(org_id),
                     json={"inspectionUrl": url, "siteUrl": site}, ttl=3600, cache_parts=[site, url])
    r = (data.get("inspectionResult") or {}).get("indexStatusResult") or {}
    return {"url": url, "verdict": r.get("verdict"), "coverage": r.get("coverageState"),
            "indexing": r.get("indexingState"), "last_crawl": r.get("lastCrawlTime"),
            "google_canonical": r.get("googleCanonical"), "user_canonical": r.get("userCanonical"),
            "robots": r.get("robotsTxtState"), "fetched_at": now_iso(), "source": SOURCE}


def sitemaps(org_id: int | None, site: str) -> list[dict]:
    data = http_json("search_console", org_id, "GET", f"{WM}/sites/{quote(site, safe='')}/sitemaps",
                     headers=_headers(org_id), ttl=3600, cache_parts=[site, "sitemaps"])
    out = []
    for s in data.get("sitemap") or []:
        out.append({"path": s.get("path"), "last_submitted": s.get("lastSubmitted"), "last_downloaded": s.get("lastDownloaded"),
                    "errors": int(s.get("errors", 0) or 0), "warnings": int(s.get("warnings", 0) or 0),
                    "pending": s.get("isPending"),
                    "submitted": sum(int(c.get("submitted", 0) or 0) for c in s.get("contents") or [])})
    return out


def test(org_id: int | None) -> str:
    s = sites(org_id)
    if not s:
        return "Connected, but this Google account has no verified Search Console properties."
    return f"Connected: {len(s)} verified propert{'y' if len(s) == 1 else 'ies'} ({', '.join(x['site'] for x in s[:3])})."


# Search Console filters countries by ISO 3166-1 alpha-3.
_A3 = {"US": "usa", "GB": "gbr", "CA": "can", "AU": "aus", "AE": "are", "PK": "pak", "IN": "ind", "SA": "sau", "DE": "deu",
       "FR": "fra", "ES": "esp", "IT": "ita", "NL": "nld", "IE": "irl", "NZ": "nzl", "SG": "sgp", "ZA": "zaf", "QA": "qat",
       "KW": "kwt", "OM": "omn", "BH": "bhr", "EG": "egy", "TR": "tur", "MY": "mys", "BD": "bgd", "NG": "nga", "BR": "bra",
       "MX": "mex", "JP": "jpn", "SE": "swe", "CH": "che", "BE": "bel", "AT": "aut", "PL": "pol", "PT": "prt", "KE": "ken",
       "PH": "phl", "ID": "idn", "TH": "tha", "VN": "vnm"}


def _alpha3(a2: str) -> str:
    if a2 not in _A3:
        raise ApiError(f"No Search Console country code for {a2}")
    return _A3[a2]
