"""Live Local SEO audit for any business: website crawl, PageSpeed, nearby competitors (OpenStreetMap), Business
Profile checklist and target-area coverage, scored and turned into a priority action plan.

Honesty rules: every section says where its data came from and how it is labelled (measured / provider /
heuristic). A section whose source is unavailable gets status "unavailable" and no score; the overall score is
the weighted average of the sections that did run, and says which ones were left out. Nothing is estimated in
place of missing data.
"""
from __future__ import annotations

import re
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from urllib.parse import urlparse

from . import audit_rules, local_seo
from .crawler import Crawler

GBP_MIN_CHECKS = 6  # fewer checked items than this is too little to score a profile
MIN_COMPETITORS_COMPARED = 2
WEIGHTS = {"gbp": 25, "website": 35, "competitors": 20, "areas": 20}
SECTION_NAMES = {"gbp": "Google Business Profile", "website": "Website SEO", "competitors": "Competitor positioning",
                 "areas": "Target area coverage"}
STEPS = ["website", "pagespeed", "location", "competitors", "gbp", "areas", "score"]
STEP_LABELS = {"website": "Crawling the website", "pagespeed": "Measuring speed and Core Web Vitals (Google PageSpeed)",
               "location": "Locating the business on the map", "competitors": "Finding nearby competitors",
               "gbp": "Checking the Business Profile", "areas": "Checking target service areas",
               "score": "Scoring and building the action plan"}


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


def unavailable(why: str, source: str = "") -> dict:
    return {"status": "unavailable", "why": why, "source": source, "score": None}


def finding(level: str, section: str, title: str, detail: str = "", fix: str = "", label: str = "measured") -> dict:
    """level: critical | warning | opportunity."""
    return {"level": level, "section": section, "title": title, "detail": detail, "fix": fix, "label": label}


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


def website_section(url: str, inputs: dict, max_pages: int = 60, time_budget: float = 100) -> tuple[dict, list[dict]]:
    """Crawl the site and check technical, on-page and local signals. Returns (section, crawled page dicts)."""
    started = time.time()
    result = Crawler(max_pages=max_pages, time_budget=time_budget).crawl(url)
    if result.block_reason:
        return unavailable(f"The website could not be crawled: {result.block_reason}", "One-Stop SEO crawler"), []
    pages = [p.to_dict() for p in result.pages]
    ok = [p for p in pages if p.get("status_code") == 200 and "html" in (p.get("content_type") or "html")]
    if not ok:
        return unavailable("No HTML page answered with HTTP 200, so there was nothing to audit.", "One-Stop SEO crawler"), pages
    issues = audit_rules.run_audit(result)
    score = audit_rules.audit_score(issues, len(pages))
    city, category = inputs.get("location", ""), inputs.get("primary_category", "")
    home = next((p for p in ok if (p.get("final_url") or p["url"]).rstrip("/") == (result.pages[0].final_url or url).rstrip("/")), ok[0])

    broken = sorted(u for u, st in result.link_status.items() if audit_rules._broken(st))  # unique addresses
    titles = [p.get("title") or "" for p in ok]
    dup_titles = sum(1 for t in titles if t and titles.count(t) > 1)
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
        "titles_missing": sum(1 for t in titles if not t), "titles_duplicate": dup_titles,
        "titles_too_long": sum(1 for t in titles if len(t) > 60),
        "meta_missing": sum(1 for p in ok if not p.get("meta_description")),
        "h1_missing": sum(1 for p in ok if not p.get("h1")), "h1_multiple": sum(1 for p in ok if len(p.get("h1") or []) > 1),
        "no_h2": sum(1 for p in ok if not p.get("h2")),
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
        "seconds": round(time.time() - started), "measured_at": _now(),
    }
    return section, pages


def _top_issues(issues: list[dict], n: int = 12) -> list[dict]:
    rows: dict[str, dict] = {}
    for i in issues:
        r = rows.setdefault(i["issue_type"], {"type": i["issue_type"], "severity": i["severity"],
                                              "label": audit_rules.ISSUE_TYPES[i["issue_type"]][2], "pages": 0, "example": i["url"]})
        r["pages"] += 1
    rank = {"high": 0, "medium": 1, "low": 2}
    return sorted(rows.values(), key=lambda r: (rank[r["severity"]], -r["pages"]))[:n]


def pagespeed_section(url: str) -> dict:
    from . import pagespeed
    try:
        out = pagespeed.run(url, "mobile")
    except Exception as e:  # quota, timeouts, site errors: shown, never estimated
        msg = str(e)
        if "429" in msg or "Quota" in msg:
            return unavailable("Google PageSpeed Insights' shared free quota is used up right now. Add your own free "
                               "API key (PAGESPEED_API_KEY in backend/.env, from Google Cloud Console > APIs > PageSpeed "
                               "Insights API; no billing needed) and run the audit again.", "Google PageSpeed Insights")
        return unavailable(f"Google PageSpeed Insights did not answer: {msg[:200]}", "Google PageSpeed Insights")
    return {"status": "ok", "label": "provider", **out}


# ------------------------------------------------------------------ competitors
def competitors_section(inputs: dict, lat: float, lng: float, own_signals: dict | None,
                        fetch_sites: bool = True) -> dict:
    radius, own_domain = float(inputs.get("radius_km") or 5), _domain(inputs["website"])
    tried = [c for c in dict.fromkeys([inputs["primary_category"], *(inputs.get("secondary_categories") or [])]) if c][:4]
    for category in tried:  # the primary category first; secondary ones only when the map has nothing for it
        found = local_seo.osm_competitors(category, lat, lng, radius, own_domain)
        if found["status"] == "error":
            return unavailable(found["error"], "OpenStreetMap")
        if found["places"]:
            break
    places = found["places"]
    you = next((p for p in places if p["is_you"] or _norm(p["name"]) == _norm(inputs.get("gbp_name", ""))), None)
    rivals = [p for p in places if p is not you]
    section = {"status": "ok" if rivals else "no_data", "label": "provider", "source": found["source"],
               "radius_km": radius, "center": {"lat": lat, "lng": lng}, "keyword": category,
               "count": len(rivals), "categories_tried": tried[:tried.index(category) + 1], "you_on_map": bool(you), "your_listing": you,
               "competitors": rivals[:15], "note": found.get("note", ""),
               "reviews_note": ("Ratings and review counts are not available: OpenStreetMap has none, and Google's "
                                "data may only be read through its paid API, which is not connected."),
               "score": None}
    if not rivals:
        section["why"] = (f"No {' / '.join(repr(c) for c in tried)} businesses within {radius:g} km on OpenStreetMap. Map "
                          "coverage varies by area; try a broader category or a bigger radius.")
        return section
    if fetch_sites and own_signals:
        sites = [c for c in rivals if c.get("website")][:6]
        with ThreadPoolExecutor(max_workers=6) as ex:
            signals = list(ex.map(lambda c: _home_signals(c["website"], inputs), sites))
        for c, s in zip(sites, signals):
            c["signals"] = s
        compared = [c for c in sites if c.get("signals")]
        own = sum(own_signals.values())
        if not sites:
            section["why"] = (f"None of the {len(rivals)} nearby competitors list a website on OpenStreetMap, so there were no "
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
        for c in rivals:
            strengths, weaknesses = [], []
            for k, has in (c.get("signals") or {}).items():
                (strengths if has else weaknesses).append(SIGNAL_LABELS[k])
            for k, has in c["fields"].items():
                (strengths if has else weaknesses).append(f"map listing {'has' if has else 'lacks'} {k.replace('_', ' ')}")
            c["strengths"], c["weaknesses"] = strengths[:6], weaknesses[:6]
    return section


def _home_signals(url: str, inputs: dict) -> dict | None:
    try:
        r = Crawler(max_pages=1, check_links=False, time_budget=25, workers=1).crawl(url)
    except Exception:
        return None
    p = next((x for x in r.pages if x.status_code == 200), None)
    return page_signals(p.to_dict(), inputs.get("location", ""), inputs.get("primary_category", "")) if p and not r.block_reason else None


# ------------------------------------------------------------------ Business Profile
def gbp_section(inputs: dict) -> dict:
    d = inputs.get("gbp_details") or {}
    profile = {"name": inputs.get("gbp_name"), "primary_category": inputs.get("primary_category"),
               "secondary_categories": inputs.get("secondary_categories") or [], "website": inputs.get("website"),
               **{k: v for k, v in d.items() if v not in (None, "")}}
    g = local_seo.gbp_audit(profile, inputs.get("gbp_name", ""), _domain(inputs["website"]), inputs.get("location", ""))
    for chk in g["checks"]:  # not entered is 'not checked', never 'failed'
        if chk["id"] in ("hours", "phone", "services") and not d.get(chk["id"]):
            chk.update(passed=None, evidence="not entered", fix="")
    scored = [c for c in g["checks"] if c["passed"] is not None]
    total = sum(c["weight"] for c in scored)
    g["checked"], g["not_checked"] = len(scored), len(g["checks"]) - len(scored)
    g["fixes"] = [c["fix"] for c in sorted(g["checks"], key=lambda c: -c["weight"]) if c["passed"] is False]
    g["score"] = round(100 * sum(c["weight"] for c in scored if c["passed"]) / total) if total and len(scored) >= GBP_MIN_CHECKS else None
    url = (inputs.get("gbp_url") or "").strip()
    url_ok = bool(re.match(r"https://(www\.)?(google\.[a-z.]+/maps|maps\.google\.[a-z.]+|maps\.app\.goo\.gl|g\.page|goo\.gl/maps|share\.google)", url))
    return {"status": "ok", "label": "heuristic", "source": "Business Profile details you entered (Google's API is not connected)",
            "why": "" if g["score"] is not None else (f"Only {g['checked']} of {len(g['checks'])} profile checks had data, so the "
                   f"profile is not scored. Add the details from your Business Profile dashboard to score it."),
            "score": g["score"], "score_note": g["score_note"], "checks": g["checks"], "checked": g["checked"],
            "not_checked": g["not_checked"], "fixes": g["fixes"], "profile_url": url or None,
            "profile_url_ok": url_ok if url else None,
            "live_note": ("Live profile data (reviews, photos, posts, Q&A) needs the owner to connect the Google Business "
                          "Profile API, which Google grants only after an access review. Items you did not enter are "
                          "shown as 'not checked' and are not counted in the score.")}


# ------------------------------------------------------------------ target areas
def areas_section(pages: list[dict], inputs: dict, website_ok: bool) -> dict:
    areas = [a for a in inputs.get("areas") or [] if a.strip()]
    if not areas:
        return unavailable("No target service areas were entered.")
    if not website_ok:
        return unavailable("The website could not be crawled, so its location pages could not be checked.")
    lp = local_seo.location_pages(pages, areas)
    ok = sum(1 for a in lp["areas"] if a["status"] == "ok")
    thin = sum(1 for a in lp["areas"] if a["status"] == "thin")
    score = round(100 * (ok + 0.5 * thin) / len(lp["areas"]))
    category = inputs["primary_category"]
    for a in lp["areas"]:
        slug = re.sub(r"[^a-z0-9]+", "-", a["area"].lower()).strip("-")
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
    return {"status": "ok", "label": "measured", "source": "Pages found on your website by the crawl",
            "score": score, "score_note": "Share of target areas with their own page (a thin page counts half).",
            "areas": lp["areas"], "covered": lp["covered"], "missing": lp["missing"], "thin": lp["thin"],
            "note": lp["note"], "keyword_ideas": _keyword_ideas(category, areas, inputs.get("country", ""))}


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


# ------------------------------------------------------------------ scores and plan
def overall(sections: dict) -> dict:
    used = {k: sections[k]["score"] for k in WEIGHTS if (sections.get(k) or {}).get("score") is not None}
    if not used:
        return {"score": None, "used": [], "left_out": list(WEIGHTS),
                "note": "No section could be scored, so there is no overall score."}
    total = sum(WEIGHTS[k] for k in used)
    return {"score": round(sum(WEIGHTS[k] * v for k, v in used.items()) / total), "used": list(used),
            "left_out": [k for k in WEIGHTS if k not in used],
            "weights": {k: WEIGHTS[k] for k in used},
            "note": "Weighted average of the sections that could be scored (weights: Business Profile 25, website 35, "
                    "competitors 20, target areas 20). Sections without data are left out, never guessed."}


def findings(s: dict) -> list[dict]:
    out: list[dict] = []
    w = s.get("website") or {}
    if w.get("status") == "ok":
        c = w["checks"]
        if not c["https"]:
            out.append(finding("critical", "website", "Site is not on https", fix="Install an SSL certificate and redirect http to https."))
        if c["noindex_pages"]:
            out.append(finding("critical", "website", f"{c['noindex_pages']} pages are set to noindex",
                               fix="Remove noindex from pages that should appear in Google."))
        if c["broken_links"]:
            out.append(finding("critical", "website", f"{c['broken_links']} broken internal link{'s' if c['broken_links'] != 1 else ''}",
                               f"Linked from {c['pages_linking_to_broken']} pages, e.g. {', '.join(w.get('broken_examples') or [])}",
                               "Fix or redirect each broken address (one fix in a menu or footer often repairs every page)."))
        if not w["schema"]["pages_with_local_business"]:
            out.append(finding("critical", "website", "No LocalBusiness schema on the site",
                               fix="Add LocalBusiness JSON-LD with name, address, phone, hours and geo to the home and contact pages."))
        if c["mobile_viewport_missing"]:
            out.append(finding("warning", "website", f"{c['mobile_viewport_missing']} pages lack a mobile viewport",
                               fix='Add <meta name="viewport" content="width=device-width, initial-scale=1">.'))
        for key, title, fix in (("titles_missing", "pages have no title", "Write a unique title per page with service + city."),
                                ("titles_duplicate", "pages share a duplicate title", "Make every title unique."),
                                ("meta_missing", "pages have no meta description", "Write a 140-160 character description per page."),
                                ("h1_missing", "pages have no H1", "Give every page one H1 naming its topic."),
                                ("h1_multiple", "pages have more than one H1", "Keep one H1 per page.")):
            if c[key]:
                out.append(finding("warning", "website", f"{c[key]} {title}", fix=fix))
        hs = w["home_signals"]
        if not hs["title_mentions_city"]:
            out.append(finding("warning", "website", "Home page title does not mention your city",
                               fix="Put your main service and city in the home page title."))
        if not c["sitemap"]:
            out.append(finding("opportunity", "website", "No XML sitemap found", fix="Publish /sitemap.xml and submit it in Search Console."))
        if c["weak_internal_links"]:
            out.append(finding("opportunity", "website", f"{c['weak_internal_links']} pages have 0-1 internal links pointing to them",
                               fix="Link to them from related pages and the menu."))
        for n in w["nap"]["issues"][:3]:
            out.append(finding("critical" if n.get("severity") == "high" else "warning", "website", n.get("issue", "NAP issue"),
                               "Name, address and phone (NAP) consistency", n.get("fix") or "Use exactly the same name, address and phone everywhere."))
    ps = s.get("pagespeed") or {}
    if ps.get("status") == "ok":
        perf = (ps.get("scores") or {}).get("performance")
        if perf is not None and perf < 50:
            out.append(finding("critical", "website", f"Mobile performance score {perf}/100", label="provider",
                               fix="Compress images, remove unused scripts and defer non-critical JavaScript."))
        elif perf is not None and perf < 90:
            out.append(finding("warning", "website", f"Mobile performance score {perf}/100", label="provider",
                               fix="Work through the PageSpeed opportunities listed in the report."))
    g = s.get("gbp") or {}
    for chk in g.get("checks") or []:
        if chk["passed"] is False:
            lvl = "critical" if chk["weight"] >= 3 else "warning" if chk["weight"] == 2 else "opportunity"
            out.append(finding(lvl, "gbp", chk["label"], chk["evidence"], chk["fix"], "heuristic"))
    if g.get("profile_url_ok") is False:
        out.append(finding("warning", "gbp", "Business Profile link does not look like a Google Maps link",
                           g.get("profile_url") or "", "Copy the 'Share' link from your profile on Google Maps."))
    a = s.get("areas") or {}
    for row in a.get("areas") or []:
        if row["status"] == "missing":
            out.append(finding("critical" if len(a["areas"]) <= 3 else "warning", "areas",
                               f"No landing page for {row['area']}", fix=f"Create {row['recommendation']['url']} with unique local content."))
        elif row["status"] == "thin":
            out.append(finding("opportunity", "areas", f"Thin page for {row['area']} ({row['words']} words)", row["url"],
                               row["recommendation"]["note"]))
    comp = s.get("competitors") or {}
    for k, v in (comp.get("signal_table") or {}).items():
        if not v["you"] and v["competitors_with_it"] * 2 >= v["compared"]:
            out.append(finding("warning", "competitors", f"Most nearby competitors have: {SIGNAL_LABELS[k]}",
                               f"{v['competitors_with_it']} of {v['compared']} competitor home pages; yours does not.",
                               "Add it to your home page.", "heuristic"))
    if comp.get("status") == "ok" and not comp.get("you_on_map"):
        out.append(finding("opportunity", "competitors", "Your business was not found on OpenStreetMap",
                           fix="Add it at openstreetmap.org (free): many apps and maps use this data.", label="provider"))
    return out


def action_plan(items: list[dict]) -> list[dict]:
    rank = {"critical": 0, "warning": 1, "opportunity": 2}
    impact = {"gbp": 0, "areas": 1, "website": 2, "competitors": 3}
    plan = sorted([f for f in items if f.get("fix")], key=lambda f: (rank[f["level"]], impact.get(f["section"], 9)))
    return [{"priority": i + 1, "when": "This week" if f["level"] == "critical" else "This month" if f["level"] == "warning" else "Next",
             **f} for i, f in enumerate(plan[:25])]


# ------------------------------------------------------------------ the whole audit
def run(inputs: dict, on_step=None, geocode=None) -> dict:
    """Run every section; on_step(step_id, status) reports progress. Each section fails on its own."""
    from . import rank_grid
    geocode = geocode or rank_grid.geocode
    step = on_step or (lambda *_: None)
    s: dict = {}

    step("website", "running")
    try:
        s["website"], pages = website_section(inputs["website"], inputs)
    except Exception as e:
        s["website"], pages = unavailable(f"Website crawl failed: {str(e)[:200]}", "One-Stop SEO crawler"), []
    step("website", s["website"]["status"])

    step("pagespeed", "running")
    s["pagespeed"] = pagespeed_section((s["website"].get("url") if s["website"]["status"] == "ok" else None) or inputs["website"])
    step("pagespeed", s["pagespeed"]["status"])

    step("location", "running")
    place, lat, lng = None, None, None
    for q in [x for x in (inputs.get("address"), inputs.get("location")) if x]:
        try:
            hits = geocode(q)
        except Exception:
            hits = []
        if hits:
            place, lat, lng = hits[0]["name"], hits[0]["lat"], hits[0]["lng"]
            break
    s["location"] = ({"status": "ok", "label": "provider", "source": "OpenStreetMap Nominatim", "place": place, "lat": lat, "lng": lng}
                     if place else unavailable("The address and location could not be found on the map.", "OpenStreetMap Nominatim"))
    step("location", s["location"]["status"])

    step("competitors", "running")
    if lat is None:
        s["competitors"] = unavailable("Competitors need the business location on the map, which was not found.", "OpenStreetMap")
    else:
        try:
            own = s["website"].get("home_signals") if s["website"]["status"] == "ok" else None
            s["competitors"] = competitors_section(inputs, lat, lng, own)
        except Exception as e:
            s["competitors"] = unavailable(f"Competitor search failed: {str(e)[:200]}", "OpenStreetMap")
    step("competitors", s["competitors"]["status"])

    step("gbp", "running")
    s["gbp"] = gbp_section(inputs)
    step("gbp", s["gbp"]["status"])

    step("areas", "running")
    s["areas"] = areas_section(pages, inputs, s["website"]["status"] == "ok")
    step("areas", s["areas"]["status"])

    step("score", "running")
    items = findings(s)
    s["overall"] = overall(s)
    s["findings"] = {lvl: [f for f in items if f["level"] == lvl] for lvl in ("critical", "warning", "opportunity")}
    s["action_plan"] = action_plan(items)
    s["finished_at"] = _now()
    step("score", "ok")
    return s
