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
    monkeypatch.setattr(local_audit, "_home_signals", lambda url, i: {k: n < next(p["_s"] for p in places if p["website"] == url) for n, k in enumerate(keys)})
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


def test_competitors_fall_back_to_secondary_categories(monkeypatch):
    asked = []

    def osm(category, *a, **k):
        asked.append(category)
        places = [{"name": "Rival Tours", "website": "", "domain": "", "is_you": False, "distance_km": 2.0, "category": "travel_agency",
                   "osm_url": "https://www.openstreetmap.org/node/1", "fields": {"website": False, "phone": True, "opening_hours": False, "address": True},
                   "listing_completeness": 50}] if category == "travel agency" else []
        return {"status": "ok" if places else "no_data", "places": places, "source": "test"}
    monkeypatch.setattr(local_seo, "osm_competitors", osm)
    c = local_audit.competitors_section({"gbp_name": "Me", "website": "https://me.example", "primary_category": "tour operator",
                                         "secondary_categories": ["travel agency", "boat tours"]}, 25.2, 55.3, None)
    assert asked == ["tour operator", "travel agency"] and c["count"] == 1
    assert c["categories_tried"] == ["tour operator", "travel agency"]
