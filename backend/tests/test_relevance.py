"""Keyword research stays on the user's service area and business (services/relevance.py)."""
from app.services import keyword_explorer, keyword_studio, relevance as rel

SITE = [{"url": "https://example.ae/", "title": "Desert Safari Dubai | Evening Safari from Dubai and Sharjah",
         "h1": ["Desert Safari in Dubai"], "h2": ["Pickup from Dubai Marina", "Sharjah safari", "Ajman safari"],
         "text": "We run desert safaris from Dubai, Sharjah and Ajman. Dubai pickup included. Book online. London office."}]


def test_place_names_are_found_but_ordinary_words_are_not():
    names = [n for n, _ in rel.find_places("best desert safari price in ras al khaimah near me")]
    assert names == ["ras al khaimah"]  # "best", "price", "desert", "safari" are not places
    assert [n for n, _ in rel.find_places("nice reading mobile victoria tour")] == []


def test_service_area_comes_from_the_city_field_first_then_the_website():
    a = rel.service_area(["Dubai"], SITE, "United States")
    assert a["source"] == "your City / area field" and a["countries"] == ["AE"]
    b = rel.service_area([], SITE, "United States")
    assert b["source"] == "places your website mentions"
    assert {p["name"] for p in b["places"]} >= {"dubai", "sharjah"} and b["countries"] == ["AE"]  # one London mention ignored
    c = rel.service_area(["USA"], [], "United States")  # the target country is the audience, not an area
    assert c["places"] == [] and "audience" in c["notes"][0]


def test_keywords_are_sorted_by_place_and_topic_with_reasons():
    area = rel.service_area([], SITE, "United States")
    rows = [{"keyword": k} for k in ["desert safari", "desert safari dubai price", "desert safari abu dhabi",
                                     "desert safari jaisalmer", "desert safari egypt", "desert safari captions",
                                     "desert safari jobs in dubai", "desert safari kya hota hai", "desert safari for kids",
                                     "desert safari uae"]]
    kept, excluded, counts = rel.sort_keywords(rows, "desert safari", area, [], SITE)
    status = {r["keyword"]: r["location"]["status"] for r in kept}
    assert status == {"desert safari": "none", "desert safari dubai price": "in_area", "desert safari abu dhabi": "nearby",
                      "desert safari for kids": "none", "desert safari uae": "in_area"}
    why = {e["keyword"]: e["reason"] for e in excluded}
    assert why["desert safari jaisalmer"].startswith("Other location: Jaisalmer")
    assert why["desert safari egypt"] == "Other location: Egypt"
    assert why["desert safari captions"].startswith("Off-topic") and why["desert safari jobs in dubai"].startswith("Off-topic")
    assert why["desert safari kya hota hai"].startswith("Off-topic")
    assert counts["other_location"] == 2 and counts["off_topic"] == 3


def test_without_any_area_nothing_is_hidden_for_location():
    area = rel.service_area([], [], "United States")
    kept, excluded, _ = rel.sort_keywords([{"keyword": "desert safari jaisalmer"}], "desert safari", area, [], [])
    assert len(kept) == 1 and kept[0]["location"]["status"] == "unknown_area" and not excluded


def test_research_run_uses_the_area_for_queries_ai_and_results(monkeypatch):
    seen = {}

    def fake_expand(seed, country, language, suggest=None, extra=None):
        seen["extra"] = extra
        kws = ["desert safari dubai", "desert safari jaisalmer", "desert safari dubai tickets", "desert safari game",
               "desert safari dubai price", "desert safari sharjah"]
        return {"rows": [{"keyword": k, "source": "Google Autocomplete (autocomplete)"} for k in kws], "queries": 1,
                "failed": 0, "errors": [], "fetched_at": "now"}
    monkeypatch.setattr(keyword_explorer.keyword_free, "expand", fake_expand)
    monkeypatch.setattr(keyword_explorer, "_free_metrics", lambda *a, **k: None)
    out = keyword_explorer.explore("desert safari", "United States", "English", [], "", site_pages=SITE)
    assert seen["extra"][0] == "desert safari dubai" and len(seen["extra"]) == 1 + 26 + 2  # main place a-z + 2 more
    kws = {r["keyword"] for r in out["rows"]}
    assert "desert safari jaisalmer" not in kws and "desert safari game" not in kws and "desert safari dubai tickets" in kws
    r = out["relevance"]
    assert r["area"]["countries"] == ["AE"] and r["excluded_total"] == 2 and out["summary"]["hidden"] == 2
    assert out["topical_map"]["pillar"] == "desert safari"
    assert keyword_studio.LOCATION_FIT["in_area"] > keyword_studio.LOCATION_FIT["nearby"]
