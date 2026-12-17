"""Live Local SEO audit: every section says where its data came from; a section without data is 'unavailable' and is
left out of the overall score (never estimated); the API keeps audits private, and the PDF report is generated."""
import pytest

from app.routers import local_audits as route
from app.services import local_audit, local_seo, pagespeed

from .conftest import register


def _no_pagespeed(url, strategy="mobile"):
    raise RuntimeError('PageSpeed Insights error 429: {"error": {"message": "Quota exceeded"}}')


def test_audit_of_a_real_crawl(seeded_site, monkeypatch):
    monkeypatch.setattr(pagespeed, "run", _no_pagespeed)
    inputs = {"gbp_name": "Lahore Plumbing Services", "website": seeded_site, "primary_category": "plumber",
              "location": "Lahore, Pakistan", "areas": ["Lahore", "Gulberg", "DHA"], "radius_km": 5}
    steps = []
    r = local_audit.run(inputs, lambda s, st: steps.append((s, st)), geocode=lambda q: [])
    assert [s for s, st in steps if st == "running"] == local_audit.STEPS
    assert r["website"]["status"] == "ok" and r["website"]["label"] == "measured" and r["website"]["score"] is not None
    assert r["website"]["home_signals"]["title_mentions_city"]
    # PageSpeed quota: unavailable with a way to fix it, no number made up
    assert r["pagespeed"]["status"] == "unavailable" and "PAGESPEED_API_KEY" in r["pagespeed"]["why"]
    # no map location -> no competitors, and the competitor score is left out of the overall score
    assert r["location"]["status"] == "unavailable" and r["competitors"]["status"] == "unavailable"
    assert "competitors" in r["overall"]["left_out"]
    # only name, categories and website entered: profile listed but not scored; hours/phone not entered = not checked
    g = r["gbp"]
    assert g["score"] is None and "not scored" in g["why"]
    assert all(c["passed"] is None for c in g["checks"] if c["id"] in ("hours", "phone", "services"))
    assert "gbp" in r["overall"]["left_out"]
    areas = {a["area"]: a["status"] for a in r["areas"]["areas"]}
    assert areas["Lahore"] != "missing" and areas["Gulberg"] == "missing"
    assert any(f["title"] == "No landing page for Gulberg" for f in r["findings"]["critical"] + r["findings"]["warning"])
    used = {k: r[k]["score"] for k in r["overall"]["used"]}
    expected = round(sum(local_audit.WEIGHTS[k] * v for k, v in used.items()) / sum(local_audit.WEIGHTS[k] for k in used))
    assert r["overall"]["score"] == expected
    assert r["action_plan"] and r["action_plan"][0]["priority"] == 1
    # competitors and the map location are missing: the audit must not call itself complete
    assert r["audit"]["status"] in ("partial", "incomplete") and r["audit"]["label"] != "Complete"
    assert "Competitor positioning" in r["audit"]["missing_core"] and 0 < r["audit"]["coverage"] < 100
    assert r["ai"]["status"] == "unavailable"  # no AI model in tests: said so, nothing written
    assert set(r["plan_90"]) == {"days_1_30", "days_31_60", "days_61_90"}
    assert all(t["status"] == "To do" and t["priority"] in ("High", "Medium", "Low") for p in r["plan_90"].values() for t in p["tasks"])
    assert r["website"]["page_index"] and r["website"]["top_issues"][0]["why"]


def test_profile_details_are_scored_and_competitors_compared(monkeypatch):
    inputs = {"gbp_name": "Shop", "website": "https://shop.example.com", "primary_category": "bakery", "location": "Lahore",
              "secondary_categories": ["cake shop"],
              "gbp_details": {"description": "x" * 300 + " Lahore", "hours": "Mo-Su 08:00-20:00", "phone": "+92 300 0000000",
                              "photos": 25, "reviews": 4, "rating": 4.6, "review_reply_rate": 50, "days_since_last_post": 10,
                              "services": ["Cakes"], "qa_answered": 2}}
    g = local_audit.gbp_section(inputs)
    assert g["score"] is not None and g["checked"] >= 12
    assert {c["id"] for c in g["checks"] if c["passed"] is False} == {"reviews", "review_replies"}

    def comp(name, signals):
        return {"name": name, "website": f"https://{name}.example", "domain": f"{name}.example", "is_you": False,
                "distance_km": 1.0, "fields": {"website": True, "phone": False, "opening_hours": True, "address": True}, "_s": signals}
    places = [comp("a", 3), comp("b", 6), comp("c", 8)]
    monkeypatch.setattr(local_seo, "osm_competitors", lambda *a, **k: {"status": "ok", "places": places, "source": "test"})
    keys = list(local_audit.SIGNAL_LABELS)
    monkeypatch.setattr(local_audit, "_home_read", lambda url, i: {"signals": {k: n < next(p["_s"] for p in places if p["website"] == url) for n, k in enumerate(keys)},
                                                                   "page": {"title": f"Bakery {url}", "h1": "Cakes", "h2": ["Wedding cakes Lahore"], "words": 400}})
    own = {k: n < 6 for n, k in enumerate(keys)}  # 6 of 8 signals
    c = local_audit.competitors_section(inputs, 31.5, 74.3, own)
    assert c["score"] == 67 and "2 of 3" in c["score_note"]  # beats a (3) and ties b (6), behind c (8)
    assert c["reviews_note"] and c["competitors"][0]["strengths"]
    # one readable competitor site is too few to score
    monkeypatch.setattr(local_seo, "osm_competitors", lambda *a, **k: {"status": "ok", "places": places[:1], "source": "test"})
    one = local_audit.competitors_section(inputs, 31.5, 74.3, own)
    assert one["score"] is None and "too few" in one["why"]


def test_api_private_history_pdf_and_delete(client, monkeypatch):
    canned = {"overall": {"score": 61, "used": ["website"], "left_out": ["gbp", "competitors", "areas"], "note": "n"},
              "website": local_audit.unavailable("blocked"), "pagespeed": local_audit.unavailable("quota"),
              "location": local_audit.unavailable("x"), "competitors": local_audit.unavailable("x"),
              "gbp": {"status": "ok", "label": "heuristic", "score": None, "checks": [], "live_note": "n"},
              "areas": local_audit.unavailable("x"), "findings": {"critical": [], "warning": [], "opportunity": []},
              "action_plan": []}
    monkeypatch.setattr(local_audit, "run", lambda inputs, on_step=None, geocode=None: canned)
    monkeypatch.setattr(route._executor, "submit", lambda fn, *a: fn(*a))  # run now, not in the background
    me, other = register(client, "la-owner@example.com"), register(client, "la-other@example.com")
    bad = client.post("/api/local-audits", headers=me, json={"gbp_name": "Shop", "website": "not a site",
                                                             "primary_category": "bakery", "location": "Lahore"})
    assert bad.status_code == 422
    r = client.post("/api/local-audits", headers=me, json={"gbp_name": "Shop & Co", "website": "shop.example.com",
                                                           "primary_category": "bakery", "location": "Lahore",
                                                           "areas": ["Gulberg", " ", "Gulberg"], "radius_km": 5})
    assert r.status_code == 201
    aid = r.json()["id"]
    got = client.get(f"/api/local-audits/{aid}", headers=me).json()
    assert got["status"] == "done" and got["inputs"]["website"] == "https://shop.example.com"
    assert got["inputs"]["areas"] == ["Gulberg"] and got["result"]["overall"]["score"] == 61
    assert [a["id"] for a in client.get("/api/local-audits", headers=me).json()] == [aid]
    assert client.get("/api/local-audits", headers=other).json() == []
    assert client.get(f"/api/local-audits/{aid}", headers=other).status_code == 404
    pdf = client.get(f"/api/local-audits/{aid}/report.pdf", headers=me)
    assert pdf.status_code == 200 and pdf.content.startswith(b"%PDF") and "shop-co" in pdf.headers["content-disposition"]
    assert client.delete(f"/api/local-audits/{aid}", headers=other).status_code == 404
    assert client.delete(f"/api/local-audits/{aid}", headers=me).status_code == 204
    assert client.get(f"/api/local-audits/{aid}", headers=me).status_code == 404


def test_competitors_search_every_category_and_map_synonym_in_one_request(monkeypatch):
    asked = []

    def osm(category, *a, **k):
        asked.append(category)
        places = [{"name": "Rival Tours", "website": "", "domain": "", "is_you": False, "distance_km": 2.0, "category": "travel_agency",
                   "osm_url": "https://www.openstreetmap.org/node/1", "fields": {"website": False, "phone": True, "opening_hours": False, "address": True},
                   "listing_completeness": 50}] if "travel agency" in category.split("|") else []
        return {"status": "ok" if places else "no_data", "places": places, "source": "test"}
    monkeypatch.setattr(local_seo, "osm_competitors", osm)
    c = local_audit.competitors_section({"gbp_name": "Me", "website": "https://me.example", "primary_category": "tour operator",
                                         "secondary_categories": ["boat tours"]}, 25.2, 55.3, None)
    assert asked == ["tour operator|boat tours|travel agency"] and c["count"] == 1  # 'travel agency' = how the map tags tour operators
    assert c["categories_tried"] == ["tour operator", "boat tours", "travel agency"]
    q = local_seo.overpass_query("liquor store|alcohol", 39.5, -119.7, 5)
    assert q.count('nwr.a["shop"') == 2 and "alcohol" in q


def test_a_whole_country_is_too_broad_and_messy_addresses_are_split():
    from app.services import local_sources as ls
    asked = []

    def geo(q):
        asked.append(q)
        if q == "Morocco":
            return [{"name": "Morocco", "lat": 31.17, "lng": -7.33, "place_rank": 4}]
        if q.startswith("marrakech"):
            return [{"name": "Marrakesh, Morocco", "lat": 31.62, "lng": -7.99, "place_rank": 16}]
        return []
    loc = ls.locate("Kiadate NKob 47702, marrakech 40000, Morocco", "Morocco", "Morocco", geo)
    assert loc["status"] == "ok" and loc["place"].startswith("Marrakesh") and loc["precision"] == "city"
    assert asked[0].startswith("Kiadate NKob 47702") and "40000" not in asked[-1]
    broad = ls.locate("", "Morocco", "Morocco", geo)
    assert broad["status"] == "too_broad" and "whole country" in broad["why"]


def test_blocked_site_is_explained_and_not_measured_another_way(monkeypatch):
    from app.services import crawler
    from app.services.crawler import CrawlResult
    monkeypatch.setattr(crawler.Crawler, "crawl", lambda self, url: CrawlResult(
        start_url=url, pages=[], robots_txt_found=True, sitemap_found=False, blocked_by_robots=[], link_status={},
        block_reason="the site refused the crawler (a bot check by Cloudflare)"))
    monkeypatch.setattr(local_audit.pagespeed_section.__globals__["local_sources"], "lighthouse_run",
                        lambda *a, **k: (_ for _ in ()).throw(AssertionError("must not run Lighthouse on a bot-checked site")))
    from app.services import pagespeed
    monkeypatch.setattr(pagespeed, "run", _no_pagespeed)
    r = local_audit.run({"gbp_name": "Tilila Travel", "website": "https://tilila.example", "primary_category": "Travel Agent",
                         "location": "Morocco", "country": "Morocco", "radius_km": 10},
                        geocode=lambda q: [{"name": "Morocco", "lat": 31.1, "lng": -7.3, "place_rank": 4}])
    w = r["website"]
    assert w["status"] == "unavailable" and w["blocked"] and "OneStopSEO-Bot" in w["how_to_allow"]
    assert r["pagespeed"]["status"] == "unavailable" and "bot check" in r["pagespeed"]["why"]
    assert r["location"]["status"] == "too_broad" and r["competitors"]["status"] == "unavailable"
    assert r["audit"]["status"] in ("incomplete", "failed") and r["audit"]["label"] != "Complete"
    titles = [f["title"] for lvl in r["findings"].values() for f in lvl]
    assert "Your site shows a bot check to automated visitors" in titles
    assert "Location is too broad to research competitors" in titles


def test_keywords_are_grouped_matched_to_pages_and_never_given_volumes(monkeypatch):
    from app.services import local_keywords
    sugg = {"travel agency marrakech": ["travel agency marrakech", "travel agency marrakech desert tour price",
                                        "best travel agency marrakech reviews"],
            "travel agency near me": ["travel agency near me", "travel agency near me open now"]}
    monkeypatch.setattr(local_keywords, "autocomplete", lambda q, c, l: sugg.get(q, []))
    monkeypatch.setattr(local_audit.time, "sleep", lambda s: None)
    index = [{"url": "https://t.example/", "title": "Tilila Travel | Travel agency in Marrakech", "h1": "Travel agency", "words": 500, "h2": []},
             {"url": "https://t.example/desert-tours/", "title": "Desert tours", "h1": "Desert tours", "words": 800, "h2": []}]
    k = local_audit.keywords_section({"primary_category": "Travel agency", "location": "Marrakech", "country": "Morocco",
                                      "website": "https://t.example"}, index)
    rows = {r["keyword"]: r for r in k["keywords"]}
    assert rows["travel agency near me"]["intent"] == "near_me" and rows["travel agency near me"]["priority"] == "High"
    assert rows["travel agency marrakech desert tour price"]["intent"] == "transactional"
    assert rows["best travel agency marrakech reviews"]["intent"] == "commercial"
    assert rows["travel agency marrakech"]["landing_page"] == "https://t.example/"
    assert all(r["volume"] is None and r["difficulty"] is None for r in k["keywords"]) and "not shown" in k["volume_note"]
    assert "travel agency marrakech" in k["groups"]["city"] and k["score"] is not None


def test_sources_are_merged_without_duplicates():
    from app.services import local_sources as ls
    g = [ls._place("Atlas Tours", "Travel agency", "https://atlas.example", "+212 1", "Rue 1", 31.6, -7.9, 31.6, -7.9,
                   "Google Places", 4.7, 120, "https://maps.google.com/?cid=1")]
    osm = [{"name": "Atlas Tours", "website": "", "domain": "", "is_you": False, "distance_km": 0.1, "category": "travel_agency",
            "osm_url": "https://www.openstreetmap.org/node/1", "fields": {"website": False, "phone": False, "opening_hours": True,
            "address": True}, "listing_completeness": 50, "sources": ["OpenStreetMap"]},
           {"name": "Sahara Trips", "website": "", "domain": "", "is_you": False, "distance_km": 2.0, "category": "travel_agency",
            "osm_url": "", "fields": {"website": False, "phone": True, "opening_hours": False, "address": False},
            "listing_completeness": 25, "sources": ["OpenStreetMap"]}]
    merged = ls.merge_places(g, osm)
    assert [m["name"] for m in merged] == ["Atlas Tours", "Sahara Trips"]
    assert merged[0]["sources"] == ["Google Places", "OpenStreetMap"] and merged[0]["reviews"] == 120


def test_retry_one_section_rebuilds_scores(client, monkeypatch):
    base = local_audit.finalize({"website": local_audit.unavailable("x"), "pagespeed": local_audit.unavailable("quota"),
                                 "location": local_audit.unavailable("x"), "competitors": local_audit.unavailable("x"),
                                 "gbp": local_audit.gbp_section({"gbp_name": "Shop", "website": "https://s.example",
                                                                 "primary_category": "bakery"}),
                                 "areas": local_audit.unavailable("x"), "keywords": local_audit.unavailable("x"),
                                 "ai": local_audit.unavailable("x")}, {"website": "https://s.example"})
    monkeypatch.setattr(local_audit, "run", lambda inputs, on_step=None, geocode=None: base)
    monkeypatch.setattr(route._executor, "submit", lambda fn, *a: fn(*a))
    monkeypatch.setattr(local_audit, "pagespeed_section", lambda url, blocked=False: {
        "status": "ok", "label": "measured", "score": 72, "scores": {"performance": 72}, "lab": {}, "provider": "Lighthouse (run locally)"})
    me = register(client, "la-retry@example.com")
    aid = client.post("/api/local-audits", headers=me, json={"gbp_name": "Shop", "website": "s.example",
                                                             "primary_category": "bakery", "location": "Lahore"}).json()["id"]
    assert client.get(f"/api/local-audits/{aid}", headers=me).json()["result"]["overall"]["score"] is None
    assert client.post(f"/api/local-audits/{aid}/retry/website", headers=me).status_code == 422
    assert client.post(f"/api/local-audits/{aid}/retry/pagespeed", headers=me).status_code == 202
    got = client.get(f"/api/local-audits/{aid}", headers=me).json()
    assert got["status"] == "done" and got["result"]["pagespeed"]["score"] == 72
    assert got["result"]["overall"]["score"] == 72 and got["result"]["overall"]["used"] == ["pagespeed"]
    prov = client.get("/api/local-audit-providers", headers=me).json()["providers"]
    assert any(p["id"] == "google_places" and "billing" in p["cost"] for p in prov)
    assert all("key" not in k or k == "key_setting" for p in prov for k in p)  # names of settings only, never values
