"""Google Ads API: Keyword Planner (KeywordPlanIdeaService), REST.

Returns ACTUAL Google Ads planning data, labelled as such:
  avg monthly searches, 12-month history, advertising competition (LOW/MEDIUM/HIGH + index 0-100) and the
  top-of-page bid range (low / high, in the account currency).
Advertising competition is how many advertisers bid on a keyword. It is NOT organic keyword difficulty and is never
shown as such. The bid range is what advertisers paid for top-of-page placement; it is shown as the CPC estimate
Google provides, not as a measured cost per click.
"""
from datetime import datetime

from ...config import settings
from . import ApiError, NotConnected, country, creds, http_json, language, meta, now_iso
from . import google as google_auth

MONTHS = {m: i for i, m in enumerate(["JANUARY", "FEBRUARY", "MARCH", "APRIL", "MAY", "JUNE", "JULY", "AUGUST",
                                       "SEPTEMBER", "OCTOBER", "NOVEMBER", "DECEMBER"], start=1)}
SOURCE = "Google Ads Keyword Planner"
TTL = 7 * 86400  # Keyword Planner numbers change monthly


def _base() -> str:
    return f"https://googleads.googleapis.com/{settings.google_ads_api_version}"


def _account(org_id: int | None) -> tuple[dict, dict]:
    c = creds(org_id, "google_ads")
    cid = "".join(ch for ch in c.get("customer_id", "") if ch.isdigit())
    if not c.get("developer_token") or not cid:
        raise NotConnected("Google Ads is not set up: add the developer token and customer ID in Settings.")
    if not google_auth.has_scope(org_id, "google_ads"):
        raise NotConnected("Connect your Google account with Google Ads access (Settings > Data connections).")
    headers = {"Authorization": f"Bearer {google_auth.access_token(org_id)}", "developer-token": c["developer_token"]}
    login = "".join(ch for ch in c.get("login_customer_id", "") if ch.isdigit())
    if login:
        headers["login-customer-id"] = login
    return {"customer_id": cid}, headers


def targeting(country_name: str, language_name: str) -> tuple[list[str], str, list[str]]:
    """(geo target resource names, language resource name, notes about defaults used)."""
    notes = []
    geo = country(country_name)
    if not geo:
        raise ApiError(f"Unknown country '{country_name}' for Google Ads targeting.")
    lang = language(language_name)
    if not lang:
        notes.append(f"Language '{language_name}' is not in the list; English was used.")
        lang = ("en", 1000)
    return [f"geoTargetConstants/{geo[1]}"], f"languageConstants/{lang[1]}", notes


def city_target(org_id: int | None, city: str, country_name: str) -> str | None:
    """Resource name of a city (geoTargetConstants:suggest), or None when Google does not know it."""
    geo = country(country_name)
    if not city.strip() or not geo:
        return None
    acct, headers = _account(org_id)
    data = http_json("google_ads", org_id, "POST", f"{_base()}/geoTargetConstants:suggest", headers=headers,
                     json={"locale": "en", "countryCode": geo[0], "locationNames": {"names": [city.strip()]}},
                     ttl=30 * 86400, cache_parts=[city.strip().lower(), geo[0]])
    for s in data.get("geoTargetConstantSuggestions") or []:
        g = s.get("geoTargetConstant") or {}
        if g.get("status") == "ENABLED" and g.get("countryCode") == geo[0]:
            return g.get("resourceName")
    return None


def _metrics(m: dict, country_name: str, language_name: str) -> dict:
    hist = []
    for v in m.get("monthlySearchVolumes") or []:
        try:
            hist.append({"month": f"{int(v['year']):04d}-{MONTHS[v['month']]:02d}", "searches": int(v.get("monthlySearches", 0))})
        except (KeyError, ValueError):
            continue
    hist.sort(key=lambda x: x["month"])
    low, high = m.get("lowTopOfPageBidMicros"), m.get("highTopOfPageBidMicros")
    to_money = (lambda v: round(int(v) / 1_000_000, 2) if v not in (None, "") else None)
    avg = m.get("avgMonthlySearches")
    when = now_iso()
    return {
        "volume": int(avg) if avg not in (None, "") else None,
        "trend": [h["searches"] for h in hist][-12:], "trend_months": [h["month"] for h in hist][-12:],
        "ad_competition": m.get("competition"),  # LOW / MEDIUM / HIGH / UNSPECIFIED
        "ad_competition_index": int(m["competitionIndex"]) if m.get("competitionIndex") not in (None, "") else None,
        "bid_low": to_money(low), "bid_high": to_money(high),
        "meta": {
            "volume": meta(SOURCE, "search_volume", True, country_name, language_name, when,
                           "Average monthly searches over the last 12 months, as reported by Google Ads."),
            "trend": meta(SOURCE, "monthly_searches", True, country_name, language_name, when),
            "competition": meta(SOURCE, "advertising_competition", True, country_name, language_name, when,
                                "Advertiser competition in Google Ads, not organic ranking difficulty."),
            "cpc": meta(SOURCE, "top_of_page_bid", True, country_name, language_name, when,
                        "Top-of-page bid range in the Google Ads account currency."),
        },
    }


def keyword_ideas(org_id: int | None, seeds: list[str], country_name: str, language_name: str, url: str = "",
                  city: str = "", limit: int = 500) -> dict:
    """Keyword ideas with metrics. Returns {rows, notes, collected_at, source}."""
    acct, headers = _account(org_id)
    geos, lang, notes = targeting(country_name, language_name)
    if city:
        city_rn = city_target(org_id, city, country_name)
        if city_rn:
            geos = [city_rn]
        else:
            notes.append(f"Google Ads does not know the location '{city}'; country-level data is shown.")
    body: dict = {"language": lang, "geoTargetConstants": geos, "includeAdultKeywords": False,
                  "keywordPlanNetwork": "GOOGLE_SEARCH", "pageSize": min(1000, max(10, limit))}
    seeds = [s for s in seeds if s.strip()][:20]
    if url and seeds:
        body["keywordAndUrlSeed"] = {"url": url, "keywords": seeds}
    elif url:
        body["urlSeed"] = {"url": url}
    else:
        body["keywordSeed"] = {"keywords": seeds}
    data = http_json("google_ads", org_id, "POST", f"{_base()}/customers/{acct['customer_id']}:generateKeywordIdeas",
                     headers=headers, json=body, ttl=TTL, cache_parts=[acct["customer_id"], body])
    rows = []
    for it in data.get("results") or []:
        text = (it.get("text") or "").strip().lower()
        if text:
            rows.append({"keyword": text, **_metrics(it.get("keywordIdeaMetrics") or {}, country_name, language_name)})
    return {"rows": rows[:limit], "notes": notes, "collected_at": now_iso(), "source": SOURCE,
            "targeting": {"geo": geos, "language": lang, "network": "Google Search"}}


def historical_metrics(org_id: int | None, keywords: list[str], country_name: str, language_name: str) -> dict:
    """Metrics for keywords that came from elsewhere (Autocomplete, AI). Up to 10,000 per call; we send <= 1,000."""
    acct, headers = _account(org_id)
    geos, lang, notes = targeting(country_name, language_name)
    kws = list(dict.fromkeys(k.strip().lower() for k in keywords if k.strip()))[:1000]
    if not kws:
        return {"rows": {}, "notes": notes}
    body = {"keywords": kws, "language": lang, "geoTargetConstants": geos, "keywordPlanNetwork": "GOOGLE_SEARCH",
            "includeAdultKeywords": False}
    data = http_json("google_ads", org_id, "POST",
                     f"{_base()}/customers/{acct['customer_id']}:generateKeywordHistoricalMetrics",
                     headers=headers, json=body, ttl=TTL, cache_parts=[acct["customer_id"], body])
    out = {}
    for it in data.get("results") or []:
        m = _metrics(it.get("keywordMetrics") or {}, country_name, language_name)
        for k in [it.get("text", "")] + list(it.get("closeVariants") or []):
            if k:
                out.setdefault(k.strip().lower(), m)
    return {"rows": out, "notes": notes, "collected_at": now_iso()}


def test(org_id: int | None) -> str:
    """A tiny real request (one seed, United States, English)."""
    res = keyword_ideas(org_id, ["coffee"], "United States", "English", limit=10)
    if not res["rows"]:
        return "Connected, but Google Ads returned no ideas (a test-only developer token returns no data)."
    v = res["rows"][0]
    return f"Connected: '{v['keyword']}' has {v['volume']} average monthly searches (Google Ads)."


def month_label(m: str) -> str:
    return datetime.strptime(m, "%Y-%m").strftime("%b %Y")
