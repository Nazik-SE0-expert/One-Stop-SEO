"""M4: free keyword sources - autocomplete fan-out, SERP-based difficulty estimate, labels."""
from app.services import keyword_explorer, keyword_free, research_sources


def test_fanout_queries_cover_az_questions_prepositions_comparisons():
    qs = keyword_free.queries_for("Desert Safari")
    kinds = {k for _, k in qs}
    assert {"autocomplete", "autocomplete A-Z", "question", "preposition", "comparison"} == kinds
    assert ("desert safari z", "autocomplete A-Z") in qs and ("how desert safari", "question") in qs
    assert ("desert safari vs", "comparison") in qs and ("desert safari near", "preposition") in qs


def test_expand_dedupes_and_records_failures():
    def fake(q, country, language):
        if q.endswith(" x"):
            raise RuntimeError("rate limited")
        return [q, "desert safari dubai", "  Desert Safari   Dubai "]
    out = keyword_free.expand("desert safari", "UAE", "English", suggest=fake)
    kws = [r["keyword"] for r in out["rows"]]
    assert len(kws) == len(set(kws)) and "desert safari dubai" in kws
    assert out["failed"] == 1 and "rate limited" in out["errors"][0]
    assert all(r["source"].startswith("Google Autocomplete") for r in out["rows"])


def _serp(results):
    return lambda q, country: {"provider": "DuckDuckGo", "data": {"organic": results}}


def test_serp_difficulty_estimate_and_unavailable():
    strong = [{"url": f"https://{d}/x", "domain": d, "title": "Desert safari Dubai deals"} for d in
              ("tripadvisor.com", "en.wikipedia.org", "viator.com", "getyourguide.com", "booking.com")]
    weak = [{"url": f"https://small{i}.ae/", "domain": f"small{i}.ae", "title": "Tours"} for i in range(5)]
    hard = keyword_free.serp_difficulty("desert safari dubai", "UAE", serp=_serp(strong + weak))
    easy = keyword_free.serp_difficulty("desert safari dubai", "UAE", serp=_serp(
        [{"url": f"https://blog{i}.com/post", "domain": f"blog{i}.com", "title": "Tips"} for i in range(10)]))
    assert hard["label"] == "estimated" and hard["value"] == 50 and hard["evidence"]["strong_sites"][1] == "en.wikipedia.org"
    assert easy["value"] == 0
    none = keyword_free.serp_difficulty("x", "UAE", serp=lambda q, c: {"error": "blocked", "data": {}})
    assert none["value"] is None and none["label"] == "unavailable" and "blocked" in none["reason"]


def test_explore_free_mode_uses_autocomplete_and_labels_estimates(monkeypatch):
    from app.services import local_keywords
    monkeypatch.setattr(keyword_explorer.settings, "dataforseo_login", "")
    monkeypatch.setattr(keyword_explorer.settings, "llm_provider", "none")
    monkeypatch.setattr(local_keywords, "autocomplete",
                        lambda q, c, l: [f"{q} price", f"{q} tickets"] if q == "zoo tour" else [])
    monkeypatch.setattr(research_sources, "free_serp", _serp(
        [{"url": "https://en.wikipedia.org/wiki/Zoo", "domain": "en.wikipedia.org", "title": "Zoo tour"}]))
    out = keyword_explorer.explore("zoo tour", "United Kingdom", "English", [])
    kws = {r["keyword"]: r for r in out["rows"]}
    assert out["mode"] == "free_sources" and "zoo tour price" in kws
    assert "Google Autocomplete (autocomplete)" in kws["zoo tour price"]["sources"]
    assert kws["zoo tour"]["difficulty"] is None  # vendor KD stays unavailable...
    assert kws["zoo tour"]["difficulty_est"]["label"] == "estimated"  # ...the estimate is separate and labelled
    assert out["free_sources"]["autocomplete"]["queries"] == len(keyword_free.queries_for("zoo tour"))


def test_trends_weekly_points_become_monthly_averages():
    # 2026-01-04, 2026-01-11 (January) and 2026-02-01 (February), two keywords.
    pts = [{"time": "1767484800", "value": [10, 40]}, {"time": "1768089600", "value": [20, 60]},
           {"time": "1769904000", "value": [30, 0]}]
    months, series = keyword_free.monthly(pts, ["a", "b"])
    assert months == ["2026-01", "2026-02"]
    assert series == {"a": [15.0, 30.0], "b": [50.0, 0.0]}
