"""Free keyword research sources (no API key):

* expand()          Google Autocomplete fan-out: A-Z, question words, prepositions, comparisons. PROVIDER data
                    (real suggestions people type), but no search volumes.
* serp_difficulty() ESTIMATED difficulty 0-100 from the live free SERP (DuckDuckGo): how many results come from
                    very strong sites, how many titles target the exact phrase, how many are home pages. Not a
                    vendor KD and labelled as an estimate.
* trends()          Google Trends interest over 12 months from the public Trends endpoints (unofficial;
                    failures are reported as "unavailable", never filled in). No pandas needed.
"""
import json
import re
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone

import httpx

from . import local_keywords, research_sources

LETTERS = "abcdefghijklmnopqrstuvwxyz"
QUESTIONS = ["how", "what", "why", "when", "where", "which", "who", "can", "is", "are", "does", "should", "best"]
PREPOSITIONS = ["for", "with", "without", "near", "in", "to", "under", "after", "before"]
COMPARISONS = ["vs", "or", "versus", "alternative to", "compared to"]

# Sites that are very hard to outrank for most queries (marketplaces, encyclopaedias, huge publishers, platforms).
STRONG = {"wikipedia.org", "amazon.com", "youtube.com", "reddit.com", "facebook.com", "instagram.com", "linkedin.com",
          "tripadvisor.com", "booking.com", "expedia.com", "yelp.com", "quora.com", "pinterest.com", "x.com",
          "twitter.com", "tiktok.com", "nytimes.com", "bbc.co.uk", "bbc.com", "forbes.com", "investopedia.com",
          "healthline.com", "webmd.com", "mayoclinic.org", "imdb.com", "ebay.com", "walmart.com", "apple.com",
          "microsoft.com", "google.com", "github.com", "stackoverflow.com", "medium.com", "britannica.com",
          "getyourguide.com", "viator.com", "airbnb.com", "indeed.com", "glassdoor.com", "nerdwallet.com"}


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def queries_for(seed: str) -> list[tuple[str, str]]:
    seed = " ".join(seed.lower().split())
    q = [(seed, "autocomplete")]
    q += [(f"{seed} {c}", "autocomplete A-Z") for c in LETTERS]
    q += [(f"{w} {seed}", "question") for w in QUESTIONS]
    q += [(f"{seed} {p}", "preposition") for p in PREPOSITIONS]
    q += [(f"{seed} {c}", "comparison") for c in COMPARISONS]
    return q


def expand(seed: str, country: str, language: str, workers: int = 6, suggest=None,
           extra: list[str] | None = None) -> dict:
    """Run the fan-out. `extra` adds prefixes such as '{seed} {service area}'. Returns {rows: [{keyword, source}],
    queries, failed, errors}."""
    qs = queries_for(seed) + [(q, "service area") for q in (extra or [])]
    suggest = suggest or local_keywords.autocomplete

    def one(item):
        query, kind = item
        try:
            return kind, suggest(query, country, language), None
        except Exception as e:  # noqa: BLE001 - recorded per query
            return kind, [], f"{query}: {str(e)[:120]}"

    with ThreadPoolExecutor(workers) as pool:
        results = list(pool.map(one, qs))
    seen: dict[str, str] = {}
    errors = []
    for kind, sugg, err in results:
        if err:
            errors.append(err)
        for s in sugg:
            s = " ".join(s.lower().split())
            if s and s not in seen:
                seen[s] = kind
    rows = [{"keyword": k, "source": f"Google Autocomplete ({kind})"} for k, kind in seen.items()]
    return {"rows": rows, "queries": len(qs), "failed": len(errors), "errors": errors[:10], "fetched_at": _now()}


def bing_autocomplete(query: str, country: str, language: str) -> list[str]:
    """Bing's public OpenSearch suggestion endpoint (no key; unofficial, may rate-limit). Same role as Google
    Autocomplete for research aimed at Bing."""
    from .connectors import country as _country
    c = _country(country)
    market = f"{research_sources.language_code(language)}-{c[0] if c else 'US'}"
    r = httpx.get("https://api.bing.com/osjson.aspx", params={"query": query, "market": market}, timeout=15,
                  headers={"User-Agent": "OneStopSEO-Bot/0.1 (+academic project)"})
    r.raise_for_status()
    data = r.json()
    return [s.strip().lower() for s in (data[1] if isinstance(data, list) and len(data) > 1 else []) if isinstance(s, str)]


def _domain(url: str) -> str:
    host = re.sub(r"^https?://", "", url or "").split("/")[0].lower()
    return host.removeprefix("www.")


def _strong(domain: str) -> bool:
    return (domain in STRONG or any(domain.endswith("." + s) for s in STRONG)
            or bool(re.search(r"\.(gov|edu|ac\.[a-z]{2}|gov\.[a-z]{2})$", domain)))


def serp_difficulty(keyword: str, country: str, serp=None) -> dict:
    """Estimated difficulty from who ranks in the free SERP. Returns {value, label, evidence} or {value: None}."""
    rec = (serp or research_sources.free_serp)(keyword, country)
    organic = (rec.get("data") or {}).get("organic") or []
    if not organic:
        return {"value": None, "label": "unavailable", "reason": rec.get("error") or "no search results returned"}
    top = organic[:10]
    words = [w for w in re.findall(r"[a-z0-9]+", keyword.lower()) if len(w) > 2]
    strong = [r["domain"] or _domain(r["url"]) for r in top if _strong(r.get("domain") or _domain(r["url"]))]
    exact = [r["url"] for r in top if words and all(w in (r.get("title") or "").lower() for w in words)]
    home = [r["url"] for r in top if re.sub(r"^https?://[^/]+", "", r["url"]).strip("/") == ""]
    n = len(top)
    value = round(100 * (0.5 * len(strong) / n + 0.3 * len(exact) / n + 0.2 * len(home) / n))
    return {"value": value, "label": "estimated",
            "top": [{"url": r["url"], "domain": r.get("domain") or _domain(r["url"]), "title": r.get("title") or ""} for r in top],
            "evidence": {"results": n, "strong_sites": strong, "exact_match_titles": len(exact), "home_pages": len(home),
                         "source": rec.get("provider", "DuckDuckGo"), "fetched_at": _now()},
            "method": "50% share of very strong sites + 30% titles containing every keyword word + 20% home pages, "
                      "from the live free search results. An estimate, not a vendor keyword difficulty."}


TRENDS = "https://trends.google.com/trends/api"
BROWSER_UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131 Safari/537.36"


def _trends_json(text: str) -> dict:
    return json.loads(text[text.index("{"):])  # responses start with an anti-JSON-hijacking prefix ")]}'"


def monthly(points: list[dict], kws: list[str]) -> tuple[list[str], dict[str, list[float]]]:
    """Average weekly Trends points per calendar month (by each point's start time)."""
    months: dict[str, list[list[int]]] = {}
    for pt in points:
        m = datetime.fromtimestamp(int(pt["time"]), timezone.utc).strftime("%Y-%m")
        months.setdefault(m, []).append(pt["value"])
    order = sorted(months)
    return order, {k: [round(sum(v[i] for v in months[m]) / len(months[m]), 1) for m in order] for i, k in enumerate(kws)}


def trends(keywords: list[str], country_code: str = "", timeframe: str = "today 12-m") -> dict:
    """Google Trends relative interest (0-100), averaged per month, for up to 5 keywords compared together.
    Uses the public endpoints the Trends website itself calls (unofficial, no key, may be rate-limited);
    any failure is returned as an error and shown as "unavailable"."""
    kws = [k for k in keywords if k][:5]
    if not kws:
        return {"status": "no_data", "series": {}}
    geo = (country_code or "").upper()
    try:
        with httpx.Client(timeout=20, headers={"User-Agent": BROWSER_UA, "Accept-Language": "en-US"}) as c:
            c.get("https://trends.google.com/trends/")  # sets the cookie the API expects
            req = {"comparisonItem": [{"keyword": k, "geo": geo, "time": timeframe} for k in kws],
                   "category": 0, "property": ""}
            r = c.get(f"{TRENDS}/explore", params={"hl": "en-US", "tz": "0", "req": json.dumps(req)})
            r.raise_for_status()
            widget = next(w for w in _trends_json(r.text)["widgets"] if w["id"] == "TIMESERIES")
            params = {"hl": "en-US", "tz": "0", "token": widget["token"], "req": json.dumps(widget["request"])}
            r = c.get(f"{TRENDS}/widgetdata/multiline", params=params)
            if r.status_code == 429:  # one polite retry
                time.sleep(4)
                r = c.get(f"{TRENDS}/widgetdata/multiline", params=params)
            r.raise_for_status()
            points = _trends_json(r.text)["default"]["timelineData"]
    except (httpx.HTTPError, KeyError, ValueError, StopIteration) as e:
        return {"status": "error", "series": {}, "error": str(e)[:200], "source": "Google Trends", "fetched_at": _now()}
    order, series = monthly(points, kws)
    if not any(any(v) for v in series.values()):
        return {"status": "no_data", "series": {}, "source": "Google Trends", "fetched_at": _now()}
    return {"status": "ok", "series": series, "months": order, "label": "provider",
            "source": "Google Trends (public web endpoints, unofficial)",
            "note": "Relative interest: 100 = the peak among these keywords in this period. Not search volume.",
            "fetched_at": _now()}
