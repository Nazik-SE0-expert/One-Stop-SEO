"""Live Local SEO research and audit for any business: website crawl, speed and Core Web Vitals, map location,
nearby competitors (several sources), Business Profile checklist, local keyword research, target-area analysis,
AI recommendations from the collected evidence, and a 30/60/90-day plan.

Honesty rules:
* Every section says where its data came from and how it is labelled: measured (our own crawl or test), provider
  (a third-party source), owner (details the owner typed in), heuristic (a documented rule of thumb), ai (written by
  a model from the evidence shown to it). A section without data is "unavailable" and gets no score.
* The overall score is the weighted average of the sections that could be scored, and says which were left out.
* The audit status is Complete / Partially complete / Incomplete / Failed, from which sections produced data: an
  audit whose main sections failed is never called complete.
* Nothing is estimated in place of missing data: no rankings, review counts, search volumes or traffic are invented.
"""
from __future__ import annotations

import re
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from urllib.parse import urlparse

from . import audit_rules, issue_guide, local_seo, local_sources
from .crawler import Crawler

GBP_MIN_CHECKS = 6  # fewer checked items than this is too little to score a profile
MIN_COMPETITORS_COMPARED = 2
WEIGHTS = {"gbp": 20, "website": 25, "pagespeed": 10, "competitors": 15, "keywords": 15, "areas": 15}
SECTION_NAMES = {"gbp": "Google Business Profile", "website": "Website SEO", "pagespeed": "Technical performance",
                 "competitors": "Competitor positioning", "keywords": "Local keyword coverage",
                 "areas": "Target area coverage", "location": "Map location", "ai": "AI recommendations"}
STEPS = ["website", "pagespeed", "location", "competitors", "gbp", "areas", "keywords", "ai", "score"]
STEP_LABELS = {"website": "Crawling the website", "pagespeed": "Measuring speed and Core Web Vitals",
               "location": "Locating the business on the map", "competitors": "Finding nearby competitors",
               "gbp": "Checking the Business Profile", "areas": "Analysing target service areas",
               "keywords": "Researching local keywords", "ai": "Writing recommendations from the evidence",
               "score": "Scoring and building the 30/60/90-day plan"}
CORE = ("website", "competitors", "gbp", "keywords")
RETRYABLE = ("pagespeed", "competitors", "areas", "keywords", "ai")


def _norm(s: str) -> str:
    return re.sub(r"[^a-z0-9 ]+", " ", (s or "").lower()).strip()


def _words(s: str) -> list[str]:
    return [w for w in _norm(s).split() if len(w) > 2]


def _mentions(text: str, phrase: str) -> bool:
    """All significant words of phrase appear in text (so 'Dubai, UAE' matches a title saying 'Dubai')."""
    t, ws = _norm(text), _words(phrase.split(",")[0])
    return bool(ws) and all(w in t for w in ws)


def _domain(url: str) -> str:
    return urlparse(url if "//" in url else "//" + url).netloc.lower().removeprefix("www.")


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _city(inputs: dict) -> str:
    return (inputs.get("location") or "").split(",")[0].strip()


def unavailable(why: str, source: str = "", **extra) -> dict:
    return {"status": "unavailable", "why": why, "source": source, "score": None, **extra}


def finding(level: str, section: str, title: str, detail: str = "", fix: str = "", label: str = "measured",
            why: str = "", target: str = "", effort: str = "") -> dict:
    """level: critical | warning | opportunity."""
    return {"level": level, "section": section, "title": title, "detail": detail, "fix": fix, "label": label,
            "why": why, "target": target, "effort": effort}


# ------------------------------------------------------------------ website
def page_signals(p: dict, city: str, category: str) -> dict:
    """Local SEO signals of one page that can be compared across sites (all measured from the HTML)."""
    text = " ".join([p.get("title") or ""] + (p.get("h1") or []))
    return {
        "https": (p.get("final_url") or p.get("url") or "").startswith("https://"),
        "title_mentions_city": bool(city) and _mentions(p.get("title") or "", city),
        "title_mentions_service": bool(category) and _mentions(text, category),
        "local_business_schema": bool(p.get("local_business")),
        "phone_on_page": bool(p.get("phones")),
        "mobile_viewport": bool(p.get("has_viewport")),
        "meta_description": bool(p.get("meta_description")),
        "single_h1": len(p.get("h1") or []) == 1,
    }


SIGNAL_LABELS = {"https": "Secure (https)", "title_mentions_city": "Title mentions the city",
                 "title_mentions_service": "Title or H1 names the service", "local_business_schema": "LocalBusiness schema",
                 "phone_on_page": "Phone number on the page", "mobile_viewport": "Mobile viewport",
                 "meta_description": "Meta description", "single_h1": "Exactly one H1"}

BLOCKED_HELP = ("The site's firewall shows a bot check to automated visitors, and this audit never gets around a site's "
                "protection. If this is your site, allow the auditor: in Cloudflare, Security > WAF > Custom rules, add a "
                "rule 'User Agent contains OneStopSEO-Bot' with action Skip, then run the audit again. Google's own crawler "
                "is normally allowed by Cloudflare, so this does not by itself mean Google cannot read the site.")


def website_section(url: str, inputs: dict, max_pages: int = 60, time_budget: float = 75) -> tuple[dict, list[dict]]:
    """Crawl the site and check technical, on-page and local signals. Returns (section, crawled page dicts)."""
    started = time.time()
    result = Crawler(max_pages=max_pages, time_budget=time_budget).crawl(url)
    if result.block_reason:
        bot_check = any(w in result.block_reason.lower() for w in ("bot check", "cloudflare", "captcha", "challenge", "refused"))
        return unavailable(f"The website could not be crawled: {result.block_reason}", "One-Stop SEO crawler",
                           blocked=bot_check, how_to_allow=BLOCKED_HELP if bot_check else "",
                           robots_txt=result.robots_txt_found, coverage={"pages_crawled": 0, "complete": False}), []
    pages = [p.to_dict() for p in result.pages]
    ok = [p for p in pages if p.get("status_code") == 200 and "html" in (p.get("content_type") or "html")]
    if not ok:
        return unavailable("No HTML page answered with HTTP 200, so there was nothing to audit.", "One-Stop SEO crawler"), pages
    issues = audit_rules.run_audit(result)
    score = audit_rules.audit_score(issues, len(pages))
    city, category = _city(inputs), inputs.get("primary_category", "")
    home = next((p for p in ok if (p.get("final_url") or p["url"]).rstrip("/") == (result.pages[0].final_url or url).rstrip("/")), ok[0])

    broken = sorted(u for u, st in result.link_status.items() if audit_rules._broken(st))  # unique addresses
    titles = [p.get("title") or "" for p in ok]
    metas = [p.get("meta_description") or "" for p in ok]
    noindex = [p["url"] for p in ok if "noindex" in (p.get("meta_robots") or "").lower() + (p.get("x_robots_tag") or "").lower()]
    inbound: dict[str, int] = {}
    for p in ok:
        for link in set(p.get("internal_links") or []):
            inbound[link.rstrip("/")] = inbound.get(link.rstrip("/"), 0) + 1
    weak = [p["url"] for p in ok if p is not home and inbound.get(p["url"].rstrip("/"), 0) <= 1]
    local_pages = [p for p in ok if city and _mentions(" ".join([p.get("title") or ""] + (p.get("h1") or [])), city)]
    nap = local_seo.nap_consistency(pages, inputs.get("gbp_name", ""),
                                    {"name": inputs.get("gbp_name"), "address": inputs.get("address")})
    schema = local_seo.schema_check(pages, home.get("final_url") or url)
    checks = {
        "pages_crawled": len(pages), "html_pages_ok": len(ok),
        "robots_txt": result.robots_txt_found, "sitemap": result.sitemap_found,
        "https": home.get("final_url", url).startswith("https://"),
        "titles_missing": sum(1 for t in titles if not t), "titles_duplicate": sum(1 for t in titles if t and titles.count(t) > 1),
        "titles_too_long": sum(1 for t in titles if len(t) > 60),
        "meta_missing": sum(1 for m in metas if not m), "meta_duplicate": sum(1 for m in metas if m and metas.count(m) > 1),
        "h1_missing": sum(1 for p in ok if not p.get("h1")), "h1_multiple": sum(1 for p in ok if len(p.get("h1") or []) > 1),
        "no_h2": sum(1 for p in ok if not p.get("h2")),
        "canonical_missing": sum(1 for p in ok if not p.get("canonical")),
        "images_missing_alt": sum(p.get("images_missing_alt") or 0 for p in ok),
        "thin_pages": sum(1 for p in ok if (p.get("word_count") or 0) < 300),
        "mobile_viewport_missing": sum(1 for p in ok if not p.get("has_viewport")),
        "noindex_pages": len(noindex), "weak_internal_links": len(weak),
        "broken_links": len(broken),
        "pages_linking_to_broken": len({i["url"] for i in issues if i["issue_type"] == "broken_internal_link"}),
        "pages_mentioning_city": len(local_pages),
    }
    section = {
        "status": "ok", "label": "measured", "source": "One-Stop SEO crawler (identifies itself as OneStopSEO-Bot, obeys robots.txt)",
        "score": score, "score_note": "Project-defined health score from the issues found (not a Google metric).",
        "url": home.get("final_url") or url, "checks": checks, "home_signals": page_signals(home, city, category),
        "home": {"title": home.get("title"), "meta_description": home.get("meta_description"), "h1": home.get("h1"),
                 "h2": (home.get("h2") or [])[:8], "word_count": home.get("word_count")},
        "schema": schema, "nap": {"issues": nap["issues"], "phones": nap["phones"][:5]},
        "broken_examples": broken[:3],
        "issue_counts": {s: sum(1 for i in issues if i["severity"] == s) for s in ("high", "medium", "low")},
        "top_issues": _top_issues(issues), "stop_reason": result.stop_reason,
        "coverage": {"pages_crawled": len(pages), "complete": result.crawl_complete and not result.stop_reason,
                     "sitemap_urls": len(result.sitemap_urls), "note": result.stop_reason or "Every page found was crawled."},
        "page_index": [{"url": p.get("final_url") or p["url"], "title": p.get("title") or "", "h1": (p.get("h1") or [""])[0],
                        "words": p.get("word_count") or 0, "h2": (p.get("h2") or [])[:6]} for p in ok][:150],
        "seconds": round(time.time() - started), "measured_at": _now(),
    }
    return section, pages


def _top_issues(issues: list[dict], n: int = 14) -> list[dict]:
    rows: dict[str, dict] = {}
    for i in issues:
        r = rows.setdefault(i["issue_type"], {"type": i["issue_type"], "severity": i["severity"],
                                              "label": audit_rules.ISSUE_TYPES[i["issue_type"]][2], "pages": 0,
                                              "example": i["url"], "evidence": i.get("detail") or "", "urls": [],
                                              **issue_guide.guide(i["issue_type"])})
        r["pages"] += 1
        if len(r["urls"]) < 5:
            r["urls"].append(i["url"])
    rank = {"high": 0, "medium": 1, "low": 2}
    return sorted(rows.values(), key=lambda r: (rank[r["severity"]], -r["pages"]))[:n]


# ------------------------------------------------------------------ speed / Core Web Vitals
def pagespeed_section(url: str, site_blocked: bool = False) -> dict:
    """Google PageSpeed Insights first (lab + real-user data); local Lighthouse when PSI is unavailable."""
    from . import pagespeed
    from ..config import settings
    try:
        out = pagespeed.run(url, "mobile")
        local_sources.record("pagespeed", True)
        res = {"status": "ok", "label": "provider", **out, "score": (out.get("scores") or {}).get("performance"),
               "score_note": "Google Lighthouse mobile performance score (lab test)."}
        if settings.pagespeed_api_key:  # desktop too when there is a key (keeps the shared free quota for others)
            try:
                d = pagespeed.run(url, "desktop")
                res["desktop"] = {"scores": d["scores"], "lab": d["lab"]}
            except Exception:
                pass
        if site_blocked:
            res["caution"] = ("The site shows a bot check to automated visitors. If Google's test was shown that page too, "
                              "these numbers describe the bot-check page rather than your site.")
        return res
    except Exception as e:  # quota, timeouts, site errors: shown, never estimated
        msg = str(e)
        local_sources.record("pagespeed", False, msg)
        psi_error = ("Google PageSpeed Insights' shared free quota is used up right now. Add your own free API key "
                     "(PAGESPEED_API_KEY in backend/.env, from Google Cloud Console > APIs > PageSpeed Insights API; no "
                     "billing needed) to get Google's data." if ("429" in msg or "Quota" in msg)
                     else f"Google PageSpeed Insights did not answer: {msg[:200]}")
    if site_blocked:
        return unavailable(psi_error + " A local Lighthouse test was not run: the site shows a bot check to automated "
                           "visitors, so it would measure the bot-check page, not your site.", "Google PageSpeed Insights")
    try:
        try:
            out = local_sources.lighthouse_run(url, "mobile")
        except RuntimeError as e:  # a one-off browser interstitial or slow load: one more try
            if "timed out" in str(e) or "not installed" in str(e):
                raise
            time.sleep(3)
            out = local_sources.lighthouse_run(url, "mobile")
    except Exception as e:
        return unavailable(f"{psi_error} The local Lighthouse fallback also failed: {str(e)[:200]}", "Google PageSpeed Insights / Lighthouse")
    return {"status": "ok", "label": "measured", **out, "score": (out.get("scores") or {}).get("performance"),
            "score_note": "Lighthouse mobile performance score, run locally (lab test, no real-user data).",
            "fallback_note": psi_error}


# ------------------------------------------------------------------ competitors
def competitors_section(inputs: dict, lat: float, lng: float, own_signals: dict | None,
                        fetch_sites: bool = True) -> dict:
    radius, own_domain = float(inputs.get("radius_km") or 5), _domain(inputs["website"])
    entered = [c for c in dict.fromkeys([inputs["primary_category"], *(inputs.get("secondary_categories") or [])]) if c][:4]
    tried = list(dict.fromkeys(entered + map_synonyms(entered)))[:6]
    sources: list[dict] = []
    category = " / ".join(entered)
    osm_error = ""
    found = local_seo.osm_competitors("|".join(tried), lat, lng, radius, own_domain)  # one request for every category
    if found["status"] == "error":
        osm_error = found["error"]
    used_radius = radius
    if not osm_error and not found["places"] and radius < 25:  # nothing close: look once more, twice as far
        used_radius = min(25.0, radius * 2)
        found = local_seo.osm_competitors("|".join(tried), lat, lng, used_radius, own_domain)
        if found["status"] == "error":
            osm_error = found["error"]
    osm_rows = [] if osm_error else [{**p, "sources": ["OpenStreetMap"]} for p in found["places"]]
    sources.append({"name": "OpenStreetMap", "status": "error" if osm_error else "ok" if osm_rows else "no_data",
                    "count": len(osm_rows), "detail": osm_error or found.get("source", "")})
    geo = local_sources.geoapify_places(inputs["primary_category"], lat, lng, used_radius)
    sources.append({"name": "Geoapify Places", "status": geo["status"], "count": len(geo["places"]),
                    "detail": geo.get("why") or ("Add GEOAPIFY_API_KEY (free plan, no card) for a second map source."
                                                 if geo["status"] == "not_configured" else "")})
    city = _city(inputs)
    gp = local_sources.google_places(f"{inputs['primary_category']} in {city}".strip(), lat, lng, used_radius)
    sources.append({"name": "Google Places API", "status": gp["status"], "count": len(gp["places"]),
                    "detail": gp.get("why") or ("Not connected: Google ratings and review counts need GOOGLE_PLACES_API_KEY "
                                                "(billable after 1,000 free calls a month; needs a billing account)."
                                                if gp["status"] == "not_configured" else "")})
    places = local_sources.merge_places(gp["places"], osm_rows, geo["places"])
    if osm_error and not places:
        return unavailable(osm_error, "OpenStreetMap", sources=sources)
    for p in places:
        p["is_you"] = p.get("is_you") or bool(own_domain and p.get("domain") == own_domain)
    you = next((p for p in places if p["is_you"] or _norm(p["name"]) == _norm(inputs.get("gbp_name", ""))), None)
    rivals = [p for p in places if p is not you]
    has_ratings = any(p.get("reviews") is not None for p in rivals)
    section = {"status": "ok" if rivals else "no_data", "label": "provider",
               "source": " + ".join(s["name"] for s in sources if s["status"] == "ok") or "OpenStreetMap",
               "sources": sources, "radius_km": used_radius, "radius_widened": used_radius != radius,
               "center": {"lat": lat, "lng": lng}, "keyword": category,
               "count": len(rivals), "categories_tried": tried, "you_on_map": bool(you),
               "your_listing": you, "competitors": rivals[:15], "note": found.get("note", ""),
               "reviews_note": ("Ratings and review counts come from Google Places." if has_ratings else
                                "Ratings and review counts are not available: OpenStreetMap and Geoapify have none, and "
                                "Google's are only readable through the Google Places API, which is not connected."),
               "rankings_note": ("Google Maps / local pack positions are not measured here: they need a search data "
                                 "provider (DataForSEO, paid). Use the Local Rank Grid for that."),
               "score": None}
    if not rivals:
        section["why"] = (f"No {' / '.join(repr(c) for c in tried)} businesses within {used_radius:g} km in "
                          f"{' or '.join(s['name'] for s in sources if s['status'] in ('ok', 'no_data'))}. Map coverage varies by "
                          "area; try a broader category, or add a Geoapify or Google Places key for more sources.")
        return section
    if fetch_sites and own_signals:
        sites = [c for c in rivals if c.get("website")][:6]
        with ThreadPoolExecutor(max_workers=6) as ex:
            reads = list(ex.map(lambda c: _home_read(c["website"], inputs), sites))
        for c, r in zip(sites, reads):
            c["signals"] = r["signals"] if r else None
            c["page"] = r["page"] if r else None
        compared = [c for c in sites if c.get("signals")]
        own = sum(own_signals.values())
        if not sites:
            section["why"] = (f"None of the {len(rivals)} nearby competitors list a website in these sources, so there were no "
                              "websites to compare with yours. The competitor list is still shown.")
        elif len(compared) < MIN_COMPETITORS_COMPARED:
            section["why"] = (f"Only {len(compared)} of {len(sites)} competitor websites could be read (the others refused "
                              "automated visitors or did not answer), too few to score your position. The list is still shown.")
        if len(compared) >= MIN_COMPETITORS_COMPARED:
            beaten = sum(1 for c in compared if sum(c["signals"].values()) <= own)
            section["score"] = round(100 * beaten / len(compared))
            section["score_note"] = (f"Heuristic: your homepage matches or beats {beaten} of {len(compared)} nearby "
                                     f"competitor homepages on {len(own_signals)} local SEO signals.")
            section["score_label"] = "heuristic"
            section["signal_table"] = {k: {"you": own_signals[k], "competitors_with_it": sum(1 for c in compared if c["signals"][k]),
                                           "compared": len(compared)} for k in own_signals}
    elif fetch_sites and not own_signals:
        section["why"] = "Your website could not be read, so competitor websites were not compared with it."
    for c in rivals:
        strengths, weaknesses = [], []
        for k, has in (c.get("signals") or {}).items():
            (strengths if has else weaknesses).append(SIGNAL_LABELS[k])
        for k, has in c["fields"].items():
            if k == "opening_hours" and "OpenStreetMap" not in c.get("sources", ["OpenStreetMap"]):
                continue
            (strengths if has else weaknesses).append(f"map listing {'has' if has else 'lacks'} {k.replace('_', ' ')}")
        if c.get("reviews") is not None:
            strengths.insert(0, f"{c['reviews']} Google reviews, rating {c.get('rating')}")
        c["strengths"], c["weaknesses"] = strengths[:6], weaknesses[:6]
    section["insights"] = _competitor_insights(rivals, has_ratings)
    return section


MAP_SYNONYMS = {  # how OpenStreetMap usually tags businesses that Google categories name differently
    "tour operator": ["travel agency"], "tour agency": ["travel agency"], "sightseeing": ["travel agency"],
    "travel agent": ["travel agency"], "liquor": ["alcohol"], "wine shop": ["alcohol"], "beer": ["alcohol"],
    "smoke shop": ["tobacco"], "tobacco": ["tobacco"], "vape": ["e-cigarette"], "attorney": ["lawyer"],
    "law firm": ["lawyer"], "auto repair": ["car repair"], "mechanic": ["car repair"], "barber": ["hairdresser"],
    "hair salon": ["hairdresser"], "dental": ["dentist"], "medical clinic": ["clinic", "doctors"], "pharmacy": ["chemist"],
    "real estate": ["estate agent"], "coffee": ["cafe"], "gym": ["fitness"],
}


def map_synonyms(categories: list[str]) -> list[str]:
    out = []
    for c in categories:
        for k, v in MAP_SYNONYMS.items():
            if k in c.lower():
                out += v
    return out


def _competitor_insights(rivals: list[dict], has_ratings: bool) -> dict:
    """Strongest and closest competitors, by documented rules (not by rankings, which are not measured)."""
    def strength(c):
        sig = sum((c.get("signals") or {}).values())
        return ((c.get("reviews") or 0) if has_ratings else 0, sig, c.get("listing_completeness") or 0)
    ranked = sorted(rivals, key=strength, reverse=True)
    top = ranked[0] if ranked and strength(ranked[0]) != (0, 0, 0) else None
    return {"label": "heuristic",
            "strongest": {"name": top["name"], "why": ("most Google reviews" if has_ratings and top.get("reviews") else
                          "most local SEO signals on its home page and the most complete map listing")} if top else None,
            "closest": [{"name": c["name"], "distance_km": c.get("distance_km")} for c in rivals
                        if c.get("distance_km") is not None][:3],
            "rule": ("Strongest = most Google reviews, then local SEO signals, then listing completeness. Closest = straight-line "
                     "distance. Neither is a Google ranking.")}


def _home_read(url: str, inputs: dict) -> dict | None:
    try:
        r = Crawler(max_pages=1, check_links=False, time_budget=25, workers=1).crawl(url)
    except Exception:
        return None
    p = next((x for x in r.pages if x.status_code == 200), None)
    if not p or r.block_reason:
        return None
    d = p.to_dict()
    return {"signals": page_signals(d, _city(inputs), inputs.get("primary_category", "")),
            "page": {"title": d.get("title") or "", "h1": (d.get("h1") or [""])[0], "h2": (d.get("h2") or [])[:12],
                     "words": d.get("word_count") or 0, "local_business": bool(d.get("local_business"))}}


def _home_signals(url: str, inputs: dict) -> dict | None:  # kept for callers that only need the signals
    r = _home_read(url, inputs)
    return r["signals"] if r else None


# ------------------------------------------------------------------ Business Profile
def gbp_section(inputs: dict) -> dict:
    d = inputs.get("gbp_details") or {}
    profile = {"name": inputs.get("gbp_name"), "primary_category": inputs.get("primary_category"),
               "secondary_categories": inputs.get("secondary_categories") or [], "website": inputs.get("website"),
               **{k: v for k, v in d.items() if v not in (None, "")}}
    g = local_seo.gbp_audit(profile, inputs.get("gbp_name", ""), _domain(inputs["website"]), _city(inputs))
    for chk in g["checks"]:  # not entered is 'not checked', never 'failed'
        if chk["id"] in ("hours", "phone", "services") and not d.get(chk["id"]):
            chk.update(passed=None, evidence="not entered", fix="")
        chk["source"] = "owner" if chk["passed"] is not None else "unavailable"
    scored = [c for c in g["checks"] if c["passed"] is not None]
    total = sum(c["weight"] for c in scored)
    g["checked"], g["not_checked"] = len(scored), len(g["checks"]) - len(scored)
    g["fixes"] = [c["fix"] for c in sorted(g["checks"], key=lambda c: -c["weight"]) if c["passed"] is False]
    g["score"] = round(100 * sum(c["weight"] for c in scored if c["passed"]) / total) if total and len(scored) >= GBP_MIN_CHECKS else None
    url = (inputs.get("gbp_url") or "").strip()
    url_ok = bool(re.match(r"https://(www\.)?(google\.[a-z.]+/maps|maps\.google\.[a-z.]+|maps\.app\.goo\.gl|g\.page|goo\.gl/maps|share\.google)", url))
    extra = [  # the brief's other profile items, with what this audit can and cannot know
        {"id": "address", "label": "Business address", "passed": True if inputs.get("address") else None,
         "evidence": inputs.get("address") or "not entered", "source": "owner" if inputs.get("address") else "unavailable"},
        {"id": "service_areas", "label": "Service areas", "passed": True if inputs.get("areas") else None,
         "evidence": ", ".join(inputs.get("areas") or []) or "not entered", "source": "owner" if inputs.get("areas") else "unavailable"},
        {"id": "nap", "label": "Same name, address and phone as the website", "passed": None,
         "evidence": "see the Website section's NAP check", "source": "measured"},
    ]
    return {"status": "ok", "label": "owner", "source": "Business Profile details you entered (Google's API is not connected)",
            "why": "" if g["score"] is not None else (f"Only {g['checked']} of {len(g['checks'])} profile checks had data, so the "
                   f"profile is not scored. Add the details from your Business Profile dashboard to score it."),
            "score": g["score"], "score_note": g["score_note"], "checks": g["checks"], "extra_checks": extra,
            "checked": g["checked"], "not_checked": g["not_checked"], "fixes": g["fixes"], "profile_url": url or None,
            "profile_url_ok": url_ok if url else None,
            "live_note": ("Live profile data (reviews, photos, posts, Q&A) needs the owner to connect the Google Business "
                          "Profile API, which Google grants only after an access review. Items you did not enter are "
                          "shown as 'not checked' and are not counted in the score.")}


# ------------------------------------------------------------------ target areas
def areas_section(pages: list[dict], inputs: dict, website_ok: bool, lat: float | None = None, lng: float | None = None,
                  competitors: list[dict] | None = None, page_index: list[dict] | None = None, geocode=None) -> dict:
    areas = [a for a in inputs.get("areas") or [] if a.strip()]
    radius = float(inputs.get("radius_km") or 5)
    suggested = local_sources.suggest_areas(lat, lng, radius, _city(inputs)) if lat is not None else \
        {"status": "unavailable", "areas": [], "why": "The business was not found on the map."}
    entered = {_norm(a) for a in areas}
    suggested["areas"] = [s for s in suggested.get("areas", []) if _norm(s["name"]) not in entered]
    category = inputs["primary_category"]
    if not areas:
        out = unavailable("No target service areas were entered, so coverage is not scored. Suggested areas near the "
                          "business are listed: add the ones you really serve and run the audit again.")
        out["status"] = "suggested"
        out["suggested"] = suggested
        if website_ok and suggested["areas"]:
            lp = local_seo.location_pages(pages or _as_pages(page_index), [s["name"] for s in suggested["areas"][:8]])
            out["suggested_coverage"] = [{"area": a["area"], "status": a["status"], "url": a.get("url")} for a in lp["areas"]]
        return out
    if not website_ok:
        return unavailable("The website could not be crawled, so its location pages could not be checked.",
                           suggested=suggested, areas_entered=areas)
    lp = local_seo.location_pages(pages or _as_pages(page_index), areas)
    ok = sum(1 for a in lp["areas"] if a["status"] == "ok")
    thin = sum(1 for a in lp["areas"] if a["status"] == "thin")
    score = round(100 * (ok + 0.5 * thin) / len(lp["areas"]))
    coords = _area_coords(areas[:6], inputs, geocode) if lat is not None else {}
    for a in lp["areas"]:
        slug = re.sub(r"[^a-z0-9]+", "-", a["area"].lower()).strip("-")
        c = coords.get(a["area"])
        if c and competitors is not None:
            near = [x for x in competitors if x.get("lat") is not None and
                    local_sources.dist_km(c[0], c[1], x["lat"], x["lng"]) <= 3]
            a["competitors_within_3km"] = len(near)
            a["competitor_names"] = [x["name"] for x in near[:5]]
        if a["status"] == "missing":
            a["recommendation"] = {
                "url": f"/{re.sub(r'[^a-z0-9]+', '-', category.lower()).strip('-')}-{slug}/",
                "title": f"{category} in {a['area']} | {inputs.get('gbp_name', '')}".strip(" |"),
                "h1": f"{category} in {a['area']}",
                "sections": [f"Our {category.lower()} services in {a['area']}", f"Areas and landmarks we cover near {a['area']}",
                             "Real customer reviews or project photos from this area", "Prices or how quotes work",
                             f"FAQs from customers in {a['area']}", "Contact details, map and a clear call to action"],
                "note": "Write unique content for each area: copied pages with only the place name changed are "
                        "treated as doorway pages by Google."}
        elif a["status"] == "thin":
            a["recommendation"] = {"note": f"Expand {a['url']} past 300 words with area-specific details, reviews and FAQs."}
        a["opportunity"] = ("High" if a["status"] == "missing" and (a.get("competitors_within_3km") or 0) <= 2 else
                            "Medium" if a["status"] != "ok" else "Low")
    return {"status": "ok", "label": "measured", "source": "Pages found on your website by the crawl",
            "score": score, "score_note": "Share of target areas with their own page (a thin page counts half).",
            "areas": lp["areas"], "covered": lp["covered"], "missing": lp["missing"], "thin": lp["thin"],
            "note": lp["note"], "suggested": suggested,
            "opportunity_rule": "Heuristic: an area with no page and few mapped competitors within 3 km is a High opportunity.",
            "keyword_ideas": _keyword_ideas(category, areas, inputs.get("country", ""))}


def _as_pages(index: list[dict] | None) -> list[dict]:
    return [{"url": p["url"], "final_url": p["url"], "status_code": 200, "content_type": "text/html", "title": p["title"],
             "h1": [p["h1"]] if p.get("h1") else [], "word_count": p.get("words") or 0} for p in index or []]


def _area_coords(areas: list[str], inputs: dict, geocode=None) -> dict:
    out = {}
    geocode = geocode or (lambda q: local_sources.geocode_detailed(q))
    for a in areas:
        try:
            hits = geocode(f"{a}, {inputs.get('location', '')}")
        except Exception:
            hits = []
        if hits:
            out[a] = (hits[0]["lat"], hits[0]["lng"])
    return out


def _keyword_ideas(category: str, areas: list[str], country: str) -> dict:
    from . import local_keywords
    out, errors = {}, 0
    for area in areas[:6]:
        try:
            out[area] = local_keywords.autocomplete(f"{category} {area}", country, "English")[:8]
        except Exception:
            errors += 1
    return {"label": "provider", "source": "Google search suggestions (public, unofficial; no search volumes)",
            "by_area": out, "status": "ok" if out else "unavailable",
            "why": "Google's suggestion service did not answer." if errors and not out else ""}


# ------------------------------------------------------------------ local keyword research
INTENT_RULES = [  # first match wins
    ("near_me", r"\bnear (me|by)\b|\bnearby\b|\bopen now\b"),
    ("commercial", r"^how much\b.*\b(cost|costs|price|prices|charge|fee|fees)\b"),
    ("informational", r"^(how|what|why|when|which|where|who|is|are|can|do|does|should)\b"),
    ("transactional", r"\b(book|booking|buy|order|price|prices|pricing|cost|costs|hire|quote|deal|deals|cheap|tickets?|"
                      r"reserve|rent|rental|delivery|discount|offer|tour packages?)\b"),
    ("commercial", r"\b(best|top|reviews?|vs|compare|comparison|recommended|rated|agency|company|companies|services?)\b"),
    ("informational", r"^(how|what|why|when|which|where|who|is|can|do|does|should)\b|\b(guide|tips|ideas|things to do)\b"),
]
PRIORITY = {"near_me": "High", "transactional": "High", "commercial": "Medium", "informational": "Low", "local": "Medium"}


def classify(kw: str) -> str:
    for intent, rx in INTENT_RULES:
        if re.search(rx, kw, re.I):
            return intent
    return "local"


def keywords_section(inputs: dict, page_index: list[dict] | None, competitor_pages: list[dict] | None = None,
                     area_names: list[str] | None = None, max_queries: int = 14) -> dict:
    from . import local_keywords
    from ..config import settings
    city, country = _city(inputs), inputs.get("country", "")
    cats = [c for c in dict.fromkeys([inputs["primary_category"], *(inputs.get("secondary_categories") or [])]) if c][:3]
    areas = [a for a in (area_names or []) if a][:4]
    queries = []
    for i, c in enumerate(cats):
        c = c.lower()
        queries += [f"{c} {city}".strip(), f"{c} near me", f"best {c} {city}".strip()]
        if i == 0:
            queries += [c, f"{c} price {city}".strip(), f"how much {c}"] + [f"{c} {a}" for a in areas]
    queries = list(dict.fromkeys(q.lower().strip() for q in queries if q.strip()))[:max_queries]
    found: dict[str, dict] = {}
    errors = 0
    for q in queries:
        try:
            sugg = local_keywords.autocomplete(q, country, "English")
        except Exception:
            errors += 1
            continue
        for rank, s in enumerate(sugg[:10]):
            found.setdefault(s, {"keyword": s, "seed": q, "suggest_rank": rank + 1})
        time.sleep(0.25)
    local_sources.record("suggest", bool(found), "" if found else "no suggestions")
    if not found:
        return unavailable("Google's suggestion service returned nothing for the seed keywords"
                           + (" (it did not answer)." if errors else "."), "Google search suggestions", queries=queries)
    main_words = set(_words(cats[0]))
    other_words = {w for c in cats[1:] for w in _words(c)}
    volumes, vol_source = _volumes(list(found), country) if settings.seo_provider_enabled else ({}, "")
    rows = []
    for kw, r in found.items():
        kws = set(_words(kw)) | {w.rstrip("s") for w in _words(kw)}
        hit_main = len({w for w in main_words if w in kws or w.rstrip("s") in kws})
        relevance = round(100 * hit_main / max(1, len(main_words)))
        if relevance < 50 and other_words & kws:
            relevance = max(relevance, 60)
        intent = classify(kw)
        groups = [intent]
        if city and _mentions(kw, city):
            groups.append("city")
        if any(_mentions(kw, a) for a in areas):
            groups.append("neighbourhood")
        if len(kw.split()) >= 4:
            groups.append("long_tail")
        page = _matching_page(kw, page_index, city)
        v = volumes.get(kw) or {}
        rows.append({**r, "intent": intent, "groups": groups, "relevance": min(100, relevance),
                     "target_location": next((a for a in areas if _mentions(kw, a)), city if city and _mentions(kw, city) else ""),
                     "volume": v.get("volume"), "difficulty": v.get("difficulty"),
                     "landing_page": page["url"] if page else None,
                     "recommended_page": page["url"] if page else _new_page(kw, city),
                     "priority": PRIORITY[intent] if relevance >= 50 else "Low"})
    rows.sort(key=lambda r: ({"High": 0, "Medium": 1, "Low": 2}[r["priority"]], -r["relevance"], r["suggest_rank"]))
    first = cats[0].lower()
    grouped = {
        "primary": [r["keyword"] for r in rows if r["relevance"] >= 50 and "city" in r["groups"] and r["seed"].startswith(first)][:8],
        "secondary": [r["keyword"] for r in rows if r["relevance"] >= 50 and "city" in r["groups"] and not r["seed"].startswith(first)][:8],
        "transactional": [r["keyword"] for r in rows if r["intent"] == "transactional"][:10],
        "commercial": [r["keyword"] for r in rows if r["intent"] == "commercial"][:10],
        "near_me": [r["keyword"] for r in rows if r["intent"] == "near_me"][:10],
        "city": [r["keyword"] for r in rows if "city" in r["groups"]][:10],
        "neighbourhood": [r["keyword"] for r in rows if "neighbourhood" in r["groups"]][:10],
        "long_tail": [r["keyword"] for r in rows if "long_tail" in r["groups"]][:10],
        "informational": [r["keyword"] for r in rows if r["intent"] == "informational"][:10],
    }
    high = [r for r in rows if r["priority"] == "High"]
    score = round(100 * sum(1 for r in high if r["landing_page"]) / len(high)) if high and page_index else None
    gap = _keyword_gap(page_index, competitor_pages, inputs)
    return {"status": "ok", "label": "provider", "source": "Google search suggestions (public, unofficial)"
            + (f" + {vol_source}" if vol_source else ""),
            "queries": queries, "keywords": rows[:80], "groups": grouped, "count": len(rows),
            "volume_note": ("Search volume and difficulty from " + vol_source) if vol_source else
            ("Search volume and keyword difficulty are not shown: no keyword data provider is connected (DataForSEO is "
             "optional and paid). Suggestions are real searches people type, ordered by Google, but without numbers."),
            "intent_note": "Intent and priority are rule-based (heuristic) from the words in each keyword.",
            "score": score, "score_label": "heuristic",
            "score_note": "Share of high-priority keywords that already have a matching page on your site." if score is not None else "",
            "why": "" if score is not None else ("Your website could not be read, so keyword coverage is not scored." if not page_index
                                                 else "No high-priority keywords were found to score coverage."),
            "gap": gap}


def _volumes(kws: list[str], country: str) -> tuple[dict, str]:
    from . import seo_provider
    try:
        data = seo_provider._post("/keywords_data/google_ads/search_volume/live", [{
            "keywords": kws[:100], "location_code": seo_provider._location(country), "language_code": "en"}])
    except Exception as e:
        local_sources.record("dataforseo", False, str(e))
        return {}, ""
    out = {}
    for t in data.get("tasks", []):
        for it in t.get("result") or []:
            out[(it.get("keyword") or "").lower()] = {"volume": it.get("search_volume"), "difficulty": it.get("competition_index")}
    local_sources.record("dataforseo", True)
    return out, "DataForSEO (Google Ads data)"


def _matching_page(kw: str, index: list[dict] | None, city: str) -> dict | None:
    stop = {"near", "best", "top", "price", "prices", "cost", "how", "much", "the", "and", "for", "with"} | set(_words(city))
    need = [w for w in _words(kw) if w not in stop]
    if not need or not index:
        return None
    best, best_hits = None, 0
    for p in index:
        text = _norm(" ".join([p["title"], p.get("h1") or "", p["url"]]))
        hits = sum(1 for w in need if w in text or w.rstrip("s") in text)
        if hits > best_hits:
            best, best_hits = p, hits
    return best if best_hits >= max(1, round(len(need) * 0.67)) else None


def _new_page(kw: str, city: str) -> str:
    words = [w for w in _words(kw) if w not in ("near", "best", "top", "how", "much")]
    return "/" + "-".join(words[:6]) + "/" if words else "/"


GAP_STOP = set("the and for with your our you are from this that have has will can best top home page welcome contact about "
               "more read services service company official site website online call now book info news blog".split())


def _keyword_gap(index: list[dict] | None, competitor_pages: list[dict] | None, inputs: dict) -> dict:
    """Terms several competitor home pages use in titles/headings that your site never uses (heuristic)."""
    comps = [c for c in competitor_pages or [] if c.get("page")]
    if len(comps) < 2 or not index:
        return {"status": "unavailable", "terms": [],
                "why": "Needs your site and at least 2 readable competitor home pages."}
    mine = _norm(" ".join(" ".join([p["title"], p.get("h1") or "", " ".join(p.get("h2") or [])]) for p in index))
    mine_words = set(mine.split())
    drop = GAP_STOP | set(_words(_city(inputs))) | set(_words(inputs.get("country", "")))
    counts: dict[str, set] = {}
    for c in comps:
        brand = set(_words(c["name"]))
        pg = c["page"]
        text = _norm(" ".join([pg["title"], pg["h1"], " ".join(pg["h2"])]))
        toks = [w for w in text.split() if len(w) > 3 and w not in drop and w not in brand and not w.isdigit()]
        grams = set(toks) | {f"{a} {b}" for a, b in zip(toks, toks[1:])}
        for g in grams:
            counts.setdefault(g, set()).add(c["name"])
    terms = [{"term": t, "competitors": sorted(n)[:4], "count": len(n)} for t, n in counts.items()
             if len(n) >= 2 and all(w not in mine_words for w in t.split())]
    terms.sort(key=lambda t: (-t["count"], -len(t["term"])))
    return {"status": "ok", "label": "heuristic", "terms": terms[:15], "compared": len(comps),
            "note": "Words and phrases at least 2 competitor home pages use in their title or headings, and your site never uses."}


# ------------------------------------------------------------------ AI recommendations
AI_CATEGORIES = ["Critical technical issues", "Business Profile optimisation", "Competitor gap", "Missing website pages",
                 "Pages to optimise", "Commercial keyword opportunities", "Local citations", "Review management",
                 "Content", "Internal linking", "Local authority building", "AI search visibility"]


def _plain(v) -> str:
    """Model text with typographic hyphens/spaces made plain (PDF fonts lack some of them)."""
    return re.sub(r"[\u2010\u2011\u2012]", "-", str(v or "")).replace("\u202f", " ").replace("\u00a0", " ")


def evidence_pack(s: dict, inputs: dict) -> dict:
    w, k, c, a, g, ps = (s.get(x) or {} for x in ("website", "keywords", "competitors", "areas", "gbp", "pagespeed"))
    return {
        "business": {k2: inputs.get(k2) for k2 in ("gbp_name", "website", "primary_category", "secondary_categories", "location", "country")},
        "website": {"status": w.get("status"), "why": w.get("why"), "checks": w.get("checks"), "home": w.get("home"),
                    "top_issues": [{"issue": i["label"], "pages": i["pages"], "example": i["example"]} for i in (w.get("top_issues") or [])[:8]],
                    "schema": {"local_business_pages": (w.get("schema") or {}).get("pages_with_local_business")},
                    "pages": [{"url": p["url"], "title": p["title"]} for p in (w.get("page_index") or [])[:25]]},
        "speed": {"status": ps.get("status"), "scores": ps.get("scores"), "lab": ps.get("lab"), "why": ps.get("why")},
        "business_profile": {"checked": g.get("checked"), "failed": [x["label"] for x in g.get("checks") or [] if x["passed"] is False],
                             "not_checked": [x["label"] for x in g.get("checks") or [] if x["passed"] is None]},
        "competitors": {"data_note": "Competitors come from " + str(c.get("source") or "OpenStreetMap") + " (map data, NOT Google Maps "
                        "rankings); found_on_these_map_sources refers to those sources only.",
                        "status": c.get("status"), "why": c.get("why"), "count": c.get("count"), "found_on_these_map_sources": c.get("you_on_map"),
                        "list": [{"name": x["name"], "distance_km": x.get("distance_km"), "website": x.get("domain"),
                                  "reviews": x.get("reviews"), "rating": x.get("rating"),
                                  "home_title": (x.get("page") or {}).get("title")} for x in (c.get("competitors") or [])[:8]],
                        "signal_table": c.get("signal_table"), "keyword_gap": [t["term"] for t in ((k.get("gap") or {}).get("terms") or [])[:10]]},
        "keywords": {"status": k.get("status"), "top": [{"keyword": r["keyword"], "intent": r["intent"], "has_page": bool(r["landing_page"]),
                                                         "page": r["recommended_page"]} for r in (k.get("keywords") or [])[:25]]},
        "areas": {"status": a.get("status"), "entered": [{"area": x["area"], "status": x["status"]} for x in a.get("areas") or []],
                  "suggested": [x["name"] for x in ((a.get("suggested") or {}).get("areas") or [])[:10]]},
    }


def ai_section(s: dict, inputs: dict) -> dict:
    from . import llm
    if not llm.enabled():
        return unavailable("No AI model is configured (LLM_PROVIDER in backend/.env), so there are no AI recommendations. "
                           "Every rule-based finding and the action plan are still shown.", "AI model")
    pack = evidence_pack(s, inputs)
    task = ("You are a local SEO consultant. Using ONLY the evidence given, write specific recommendations for this business. "
            f"Cover these categories where the evidence supports it: {', '.join(AI_CATEGORIES)}. Every recommendation must cite "
            "evidence from the input (numbers, URLs, competitor names, keywords). Where data is missing or 'unavailable', say "
            "what to collect instead of guessing. Never invent rankings, reviews, ratings, traffic or search volumes, and never "
            "promise rankings. Competitor and map data come from the sources named in the input (usually OpenStreetMap): do not "
            "describe them as Google Maps data or Google rankings. 8 to 14 recommendations.")
    hint = ('{"summary": "2-3 sentences on why the business underperforms, from the evidence", "recommendations": [{"category": '
            '"one of the categories", "problem": "...", "evidence": "facts from the input", "why": "why it matters", "action": '
            '"exact steps", "priority": "High|Medium|Low", "benefit": "expected benefit, no guarantees", "difficulty": "Low|Medium|High"}]}')
    try:
        out = llm.complete_json("Local SEO analyst", task, llm.wrap_untrusted(pack), hint,
                                {"summary": str, "recommendations": list}, max_tokens=5000)
    except Exception as e:
        local_sources.record("llm", False, str(e))
        return unavailable(f"The AI model did not answer: {str(e)[:200]}", "AI model")
    local_sources.record("llm", True)
    recs = []
    for r in out.get("recommendations") or []:
        if not isinstance(r, dict) or not str(r.get("evidence", "")).strip() or not str(r.get("action", "")).strip():
            continue  # a recommendation without evidence is dropped, not shown
        recs.append({k: _plain(r.get(k, ""))[:900] for k in ("category", "problem", "evidence", "why", "action", "benefit")}
                    | {"priority": r.get("priority") if r.get("priority") in ("High", "Medium", "Low") else "Medium",
                       "difficulty": r.get("difficulty") if r.get("difficulty") in ("Low", "Medium", "High") else "Medium"})
    if not recs:
        return unavailable("The AI model returned no recommendation backed by evidence.", "AI model")
    return {"status": "ok", "label": "ai", "source": f"AI model ({llm.model_name()}) given only this audit's evidence",
            "summary": _plain(out.get("summary", ""))[:1200], "recommendations": recs, "score": None,
            "note": "Written by an AI model from the evidence collected above. Check each point before acting on it."}


# ------------------------------------------------------------------ scores, status and plan
def overall(sections: dict) -> dict:
    used = {k: sections[k]["score"] for k in WEIGHTS if (sections.get(k) or {}).get("score") is not None}
    if not used:
        return {"score": None, "used": [], "left_out": list(WEIGHTS),
                "note": "No section could be scored, so there is no overall score."}
    total = sum(WEIGHTS[k] for k in used)
    return {"score": round(sum(WEIGHTS[k] * v for k, v in used.items()) / total), "used": list(used),
            "left_out": [k for k in WEIGHTS if k not in used],
            "weights": {k: WEIGHTS[k] for k in used},
            "note": ("Weighted average of the sections that could be scored (weights: " +
                     ", ".join(f"{SECTION_NAMES[k]} {v}" for k, v in WEIGHTS.items()) +
                     "). Sections without data are left out, never guessed.")}


def audit_status(s: dict) -> dict:
    """Complete / Partially complete / Incomplete / Failed, with data coverage."""
    names = ["website", "pagespeed", "location", "competitors", "gbp", "keywords", "areas", "ai"]
    st = {k: (s.get(k) or {}).get("status", "unavailable") for k in names}
    have = [k for k in names if st[k] == "ok"]
    core_missing = [k for k in CORE if st[k] != "ok"]
    if not have or have == ["gbp"]:
        status = "failed"
    elif not core_missing and st["pagespeed"] == "ok" and st["areas"] == "ok":
        status = "complete"
    elif len(core_missing) >= 2 or "website" in core_missing:  # the website is the base of most other checks
        status = "incomplete"
    else:
        status = "partial"
    g = s.get("gbp") or {}
    w = (s.get("website") or {}).get("checks") or {}
    fs = s.get("findings") or {}
    return {"status": status, "label": {"complete": "Complete", "partial": "Partially complete", "incomplete": "Incomplete",
                                        "failed": "Failed"}[status],
            "coverage": round(100 * len(have) / len(names)), "sections": st,
            "items": {"checked": (g.get("checked") or 0) + len(w), "unchecked": g.get("not_checked") or 0,
                      "unavailable_sections": [SECTION_NAMES[k] for k in names if st[k] != "ok"]},
            "counts": {"failed_checks": len(fs.get("critical") or []), "warnings": len(fs.get("warning") or []),
                       "opportunities": len(fs.get("opportunity") or [])},
            "missing_core": [SECTION_NAMES[k] for k in core_missing], "updated_at": _now()}


def findings(s: dict, inputs: dict | None = None) -> list[dict]:
    out: list[dict] = []
    w = s.get("website") or {}
    if w.get("status") == "ok":
        c = w["checks"]
        if not c["https"]:
            out.append(finding("critical", "website", "Site is not on https", fix="Install an SSL certificate and redirect http to https.",
                               why="Browsers mark http sites as not secure and Google prefers https pages.", target=w.get("url", ""), effort="Low"))
        if c["noindex_pages"]:
            out.append(finding("critical", "website", f"{c['noindex_pages']} pages are set to noindex",
                               fix="Remove noindex from pages that should appear in Google.",
                               why="noindex pages are dropped from search results.", effort="Low"))
        if c["broken_links"]:
            out.append(finding("critical", "website", f"{c['broken_links']} broken internal link{'s' if c['broken_links'] != 1 else ''}",
                               f"Linked from {c['pages_linking_to_broken']} pages, e.g. {', '.join(w.get('broken_examples') or [])}",
                               "Fix or redirect each broken address (one fix in a menu or footer often repairs every page).",
                               why="Broken links waste crawling and send visitors to dead ends.", target=", ".join(w.get("broken_examples") or []), effort="Low"))
        if not w["schema"]["pages_with_local_business"]:
            out.append(finding("critical", "website", "No LocalBusiness schema on the site",
                               fix="Add LocalBusiness JSON-LD with name, address, phone, hours and geo to the home and contact pages.",
                               why="Structured data tells Google and AI assistants exactly who and where you are.", target=w.get("url", ""), effort="Low"))
        if c["mobile_viewport_missing"]:
            out.append(finding("warning", "website", f"{c['mobile_viewport_missing']} pages lack a mobile viewport",
                               fix='Add <meta name="viewport" content="width=device-width, initial-scale=1">.', effort="Low"))
        for key, title, fix, effort in (("titles_missing", "pages have no title", "Write a unique title per page with service + city.", "Low"),
                                        ("titles_duplicate", "pages share a duplicate title", "Make every title unique.", "Low"),
                                        ("meta_missing", "pages have no meta description", "Write a 140-160 character description per page.", "Medium"),
                                        ("h1_missing", "pages have no H1", "Give every page one H1 naming its topic.", "Low"),
                                        ("h1_multiple", "pages have more than one H1", "Keep one H1 per page.", "Low"),
                                        ("canonical_missing", "pages have no canonical tag", "Add a self-referencing canonical to each page.", "Low")):
            if c.get(key):
                out.append(finding("warning", "website", f"{c[key]} {title}", fix=fix, effort=effort))
        if c.get("images_missing_alt"):
            out.append(finding("opportunity", "website", f"{c['images_missing_alt']} images have no alt text",
                               fix="Describe each meaningful image in its alt attribute.", effort="Medium"))
        hs = w["home_signals"]
        if not hs["title_mentions_city"]:
            out.append(finding("warning", "website", "Home page title does not mention your city",
                               fix="Put your main service and city in the home page title.", target=w.get("url", ""), effort="Low",
                               why="The home page title is the strongest on-page signal for '<service> <city>' searches."))
        if not c["sitemap"]:
            out.append(finding("opportunity", "website", "No XML sitemap found", fix="Publish /sitemap.xml and submit it in Search Console.", effort="Low"))
        if c["weak_internal_links"]:
            out.append(finding("opportunity", "website", f"{c['weak_internal_links']} pages have 0-1 internal links pointing to them",
                               fix="Link to them from related pages and the menu.", effort="Medium"))
        for n in w["nap"]["issues"][:3]:
            out.append(finding("critical" if n.get("severity") == "high" else "warning", "website", n.get("issue", "NAP issue"),
                               "Name, address and phone (NAP) consistency", n.get("fix") or "Use exactly the same name, address and phone everywhere.", effort="Low"))
    elif w.get("blocked"):
        out.append(finding("warning", "website", "Your site shows a bot check to automated visitors",
                           w.get("why", ""), "Make sure Googlebot, Bingbot and the AI search crawlers you want (OAI-SearchBot, "
                           "PerplexityBot, ClaudeBot) are allowed in Cloudflare (Security > Bots), and allow OneStopSEO-Bot to "
                           "get a full audit.", "heuristic", why="AI assistants and some search tools cannot read pages behind a "
                           "bot check, so they cannot recommend or cite them.", target=(inputs or {}).get("website", ""), effort="Low"))
    ps = s.get("pagespeed") or {}
    if ps.get("status") == "ok":
        perf = (ps.get("scores") or {}).get("performance")
        lbl = ps.get("label", "provider")
        if perf is not None and perf < 50:
            out.append(finding("critical", "website", f"Mobile performance score {perf}/100", label=lbl, effort="High",
                               fix="Compress images, remove unused scripts and defer non-critical JavaScript.",
                               why="Slow mobile pages lose visitors and calls; Core Web Vitals are part of Google's page experience signals."))
        elif perf is not None and perf < 90:
            out.append(finding("warning", "website", f"Mobile performance score {perf}/100", label=lbl, effort="Medium",
                               fix="Work through the speed opportunities listed in the report."))
        for a in (ps.get("seo_failed") or [])[:4]:
            out.append(finding("warning", "website", f"Lighthouse SEO check failed: {a['title']}", label=lbl, effort="Low",
                               fix="See the Lighthouse SEO audit for this check.", target=ps.get("url", "")))
    g = s.get("gbp") or {}
    for chk in g.get("checks") or []:
        if chk["passed"] is False:
            lvl = "critical" if chk["weight"] >= 3 else "warning" if chk["weight"] == 2 else "opportunity"
            out.append(finding(lvl, "gbp", chk["label"], chk["evidence"], chk["fix"], "heuristic", target=f"Business Profile: {chk['label']}",
                               effort="Low" if chk["id"] not in ("reviews", "photos", "review_replies") else "Medium"))
    if g.get("profile_url_ok") is False:
        out.append(finding("warning", "gbp", "Business Profile link does not look like a Google Maps link",
                           g.get("profile_url") or "", "Copy the 'Share' link from your profile on Google Maps.", effort="Low"))
    loc = s.get("location") or {}
    if loc.get("status") == "too_broad":
        out.append(finding("critical", "competitors", "Location is too broad to research competitors", loc.get("why", ""),
                           "Enter the city or town, or a simple street address, and run the audit again.", "provider", effort="Low"))
    a = s.get("areas") or {}
    for row in a.get("areas") or []:
        if row["status"] == "missing":
            out.append(finding("critical" if len(a["areas"]) <= 3 else "warning", "areas",
                               f"No landing page for {row['area']}", fix=f"Create {row['recommendation']['url']} with unique local content.",
                               target=row["recommendation"]["url"], effort="Medium",
                               why="A page about the area is how a site ranks for '<service> in <area>' searches."))
        elif row["status"] == "thin":
            out.append(finding("opportunity", "areas", f"Thin page for {row['area']} ({row['words']} words)", row["url"],
                               row["recommendation"]["note"], target=row["url"], effort="Medium"))
    comp = s.get("competitors") or {}
    for k, v in (comp.get("signal_table") or {}).items():
        if not v["you"] and v["competitors_with_it"] * 2 >= v["compared"]:
            out.append(finding("warning", "competitors", f"Most nearby competitors have: {SIGNAL_LABELS[k]}",
                               f"{v['competitors_with_it']} of {v['compared']} competitor home pages; yours does not.",
                               "Add it to your home page.", "heuristic", effort="Low"))
    if comp.get("status") == "ok" and not comp.get("you_on_map"):
        out.append(finding("opportunity", "competitors", "Your business was not found on the open map sources",
                           fix="Add it at openstreetmap.org (free): many apps, maps and AI assistants use this data.",
                           label="provider", target="openstreetmap.org", effort="Low"))
    kw = s.get("keywords") or {}
    missing_pages = [r for r in kw.get("keywords") or [] if r["priority"] == "High" and not r["landing_page"]]
    if missing_pages and (s.get("website") or {}).get("status") == "ok":
        out.append(finding("warning", "keywords", f"{len(missing_pages)} high-priority searches have no matching page",
                           ", ".join(r["keyword"] for r in missing_pages[:5]),
                           "Create or retitle pages for them (see the Keywords tab for the suggested address of each).",
                           "heuristic", target=missing_pages[0]["recommended_page"], effort="Medium"))
    for t in ((kw.get("gap") or {}).get("terms") or [])[:3]:
        out.append(finding("opportunity", "keywords", f"Competitors target '{t['term']}', your site does not",
                           f"Used by {', '.join(t['competitors'])}", "If you offer it, add a page or section about it.",
                           "heuristic", effort="Medium"))
    return out


PHASE_BY = {("critical", "website"): 30, ("critical", "gbp"): 30, ("warning", "gbp"): 30, ("critical", "competitors"): 30,
            ("warning", "website"): 30, ("critical", "areas"): 60, ("warning", "areas"): 60, ("warning", "keywords"): 60,
            ("warning", "competitors"): 60, ("opportunity", "gbp"): 60, ("opportunity", "keywords"): 60,
            ("opportunity", "areas"): 60}
OUTCOME = {"website": "Fewer technical barriers for Google and visitors", "gbp": "A more complete, more relevant Business Profile",
           "areas": "Pages that can rank for '<service> in <area>' searches", "keywords": "Pages matched to what customers search",
           "competitors": "Closing a gap nearby competitors already cover"}


def action_plan(items: list[dict]) -> list[dict]:
    rank = {"critical": 0, "warning": 1, "opportunity": 2}
    impact = {"gbp": 0, "areas": 1, "website": 2, "keywords": 3, "competitors": 4}
    plan = sorted([f for f in items if f.get("fix")], key=lambda f: (rank[f["level"]], impact.get(f["section"], 9)))
    return [{"priority": i + 1, "when": "This week" if f["level"] == "critical" else "This month" if f["level"] == "warning" else "Next",
             **f} for i, f in enumerate(plan[:25])]


def plan_90(items: list[dict], s: dict) -> dict:
    """30/60/90-day plan from the findings, plus evidence-based recurring tasks."""
    phases: dict[int, list] = {30: [], 60: [], 90: []}
    for f in items:
        if not f.get("fix"):
            continue
        ph = PHASE_BY.get((f["level"], f["section"]), 90)
        phases[ph].append({"title": f["title"], "action": f["fix"], "target": f.get("target") or SECTION_NAMES.get(f["section"], f["section"]),
                           "priority": {"critical": "High", "warning": "Medium", "opportunity": "Low"}[f["level"]],
                           "effort": f.get("effort") or "Medium", "status": "To do", "section": f["section"],
                           "outcome": OUTCOME.get(f["section"], ""), "label": f.get("label", "")})
    kw = (s.get("keywords") or {}).get("keywords") or []
    if kw:
        top = ", ".join(r["keyword"] for r in kw[:5])
        phases[90].append({"title": "Track rankings for your top local searches", "action": f"Check monthly where you appear for: {top}.",
                           "target": "Local Rank Grid / Search Console", "priority": "Medium", "effort": "Low", "status": "To do",
                           "section": "keywords", "outcome": "Know which pages and areas are improving", "label": "heuristic"})
    g = s.get("gbp") or {}
    if any(c["id"] == "reviews" and c["passed"] is not True for c in g.get("checks") or []):
        phases[60].append({"title": "Start a steady review routine", "action": "Send your direct review link after every completed job; reply to every review.",
                           "target": "Business Profile: reviews", "priority": "Medium", "effort": "Low", "status": "To do",
                           "section": "gbp", "outcome": "More recent reviews, a key local ranking and conversion factor", "label": "heuristic"})
    comp = s.get("competitors") or {}
    if comp.get("status") == "ok" and not comp.get("you_on_map"):
        phases[60].append({"title": "Build consistent citations", "action": "List the business with the same name, address and phone on "
                           "OpenStreetMap, Bing Places, Apple Business Connect and the main local directories for your category.",
                           "target": "Citations", "priority": "Medium", "effort": "Medium", "status": "To do", "section": "competitors",
                           "outcome": "More places that confirm your business details", "label": "heuristic"})
    if (s.get("website") or {}).get("status") == "ok":
        phases[90].append({"title": "Measure results", "action": "Connect Google Search Console and compare clicks, calls and enquiries "
                           "with the start of this plan.", "target": "Search Console", "priority": "Medium", "effort": "Low",
                           "status": "To do", "section": "website", "outcome": "Evidence of what worked", "label": "heuristic"})
    for ph in phases.values():
        ph.sort(key=lambda t: {"High": 0, "Medium": 1, "Low": 2}[t["priority"]])
    return {"days_1_30": {"title": "Days 1-30: technical fixes, Business Profile and foundations", "tasks": phases[30][:15]},
            "days_31_60": {"title": "Days 31-60: competitor gaps, keyword pages, reviews and citations", "tasks": phases[60][:15]},
            "days_61_90": {"title": "Days 61-90: authority, content expansion, monitoring and conversions", "tasks": phases[90][:15]}}


def sources_used(s: dict) -> list[dict]:
    rows = []
    w, ps, loc, c, k, ai = (s.get(x) or {} for x in ("website", "pagespeed", "location", "competitors", "keywords", "ai"))
    rows.append({"name": "One-Stop SEO crawler", "status": w.get("status"),
                 "detail": w.get("why") or f"{(w.get('checks') or {}).get('pages_crawled', 0)} pages"})
    rows.append({"name": ps.get("provider") or "Google PageSpeed Insights / Lighthouse", "status": ps.get("status"),
                 "detail": ps.get("why") or ps.get("fallback_note") or ""})
    rows.append({"name": "OpenStreetMap Nominatim (location)", "status": loc.get("status"), "detail": loc.get("why") or loc.get("place") or ""})
    for x in c.get("sources") or [{"name": "Competitor sources", "status": c.get("status"), "detail": c.get("why", "")}]:
        rows.append({"name": x["name"], "status": x["status"], "detail": (x.get("detail") or "") + (f" ({x['count']} found)" if x.get("count") else "")})
    rows.append({"name": "Google search suggestions", "status": k.get("status"), "detail": k.get("why") or f"{k.get('count', 0)} keywords"})
    rows.append({"name": "Business Profile details you entered", "status": "ok", "detail": "Owner-provided; Google's API not connected"})
    rows.append({"name": "AI model", "status": ai.get("status"), "detail": ai.get("why") or ai.get("source", "")})
    now = _now()
    for r in rows:
        r["checked_at"] = now
    return rows


def finalize(s: dict, inputs: dict) -> dict:
    items = findings(s, inputs)
    s["findings"] = {lvl: [f for f in items if f["level"] == lvl] for lvl in ("critical", "warning", "opportunity")}
    s["overall"] = overall(s)
    s["action_plan"] = action_plan(items)
    s["plan_90"] = plan_90(items, s)
    s["sources_used"] = sources_used(s)
    s["audit"] = audit_status(s)
    s["finished_at"] = _now()
    return s


# ------------------------------------------------------------------ the whole audit
def run(inputs: dict, on_step=None, geocode=None) -> dict:
    """Run every section; on_step(step_id, status) reports progress. Each section fails on its own."""
    step = on_step or (lambda *_: None)
    s: dict = {}

    step("website", "running")
    try:
        s["website"], pages = website_section(inputs["website"], inputs)
    except Exception as e:
        s["website"], pages = unavailable(f"Website crawl failed: {str(e)[:200]}", "One-Stop SEO crawler"), []
    local_sources.record("crawler", s["website"]["status"] == "ok", s["website"].get("why", ""))
    step("website", s["website"]["status"])

    step("pagespeed", "running")  # speed is tested in parallel with the map, competitor, area and keyword steps
    speed_pool = ThreadPoolExecutor(max_workers=1, thread_name_prefix="speed")
    speed = speed_pool.submit(pagespeed_section, (s["website"].get("url") if s["website"]["status"] == "ok" else None) or inputs["website"],
                              bool(s["website"].get("blocked")))

    step("location", "running")
    s["location"] = local_sources.locate(inputs.get("address", ""), inputs.get("location", ""), inputs.get("country", ""), geocode)
    step("location", s["location"]["status"])

    step("competitors", "running")
    _competitors(s, inputs)
    step("competitors", s["competitors"]["status"])

    step("gbp", "running")
    s["gbp"] = gbp_section(inputs)
    step("gbp", s["gbp"]["status"])

    step("areas", "running")
    s["areas"] = _areas(s, inputs, pages, geocode)
    step("areas", s["areas"]["status"])

    step("keywords", "running")
    s["keywords"] = _keywords(s, inputs)
    step("keywords", s["keywords"]["status"])

    try:
        s["pagespeed"] = speed.result(timeout=240)
    except Exception as e:
        s["pagespeed"] = unavailable(f"Speed test did not finish: {str(e)[:200]}", "Google PageSpeed Insights / Lighthouse")
    speed_pool.shutdown(wait=False)
    step("pagespeed", s["pagespeed"]["status"])

    step("ai", "running")
    s["ai"] = ai_section(s, inputs)
    step("ai", s["ai"]["status"])

    step("score", "running")
    finalize(s, inputs)
    step("score", "ok")
    return s


def _competitors(s: dict, inputs: dict) -> None:
    loc = s.get("location") or {}
    if loc.get("status") != "ok":
        s["competitors"] = unavailable(loc.get("why") or "Competitors need the business location on the map, which was not found.",
                                       "OpenStreetMap")
        return
    try:
        own = s["website"].get("home_signals") if s["website"]["status"] == "ok" else None
        s["competitors"] = competitors_section(inputs, loc["lat"], loc["lng"], own)
    except Exception as e:
        s["competitors"] = unavailable(f"Competitor search failed: {str(e)[:200]}", "OpenStreetMap")


def _areas(s: dict, inputs: dict, pages: list[dict], geocode=None) -> dict:
    loc = s.get("location") or {}
    try:
        return areas_section(pages, inputs, s["website"]["status"] == "ok", loc.get("lat"), loc.get("lng"),
                             (s.get("competitors") or {}).get("competitors"), s["website"].get("page_index"), geocode)
    except Exception as e:
        return unavailable(f"Target-area analysis failed: {str(e)[:200]}")


def _keywords(s: dict, inputs: dict) -> dict:
    a = s.get("areas") or {}
    names = list(inputs.get("areas") or []) or [x["name"] for x in ((a.get("suggested") or {}).get("areas") or [])[:3]]
    try:
        return keywords_section(inputs, s["website"].get("page_index"), (s.get("competitors") or {}).get("competitors"), names)
    except Exception as e:
        return unavailable(f"Keyword research failed: {str(e)[:200]}", "Google search suggestions")


def rerun(s: dict, inputs: dict, section: str) -> dict:
    """Run one section again (a provider that was busy or out of quota) and rebuild scores, findings and plans."""
    if section == "pagespeed":
        w = s.get("website") or {}
        s["pagespeed"] = pagespeed_section(w.get("url") or inputs["website"], bool(w.get("blocked")))
    elif section == "competitors":
        if (s.get("location") or {}).get("status") != "ok":
            s["location"] = local_sources.locate(inputs.get("address", ""), inputs.get("location", ""), inputs.get("country", ""))
        _competitors(s, inputs)
    elif section == "areas":
        s["areas"] = _areas(s, inputs, [], None)
    elif section == "keywords":
        s["keywords"] = _keywords(s, inputs)
    elif section == "ai":
        s["ai"] = ai_section(s, inputs)
    else:
        raise ValueError(f"'{section}' cannot be run again on its own")
    return finalize(s, inputs)
