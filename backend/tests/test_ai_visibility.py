"""AI visibility: detection, rates over repeated runs, honest 'not checked' engines and reasons (no network)."""
from app.services import ai_visibility as av


def test_mentions_brand_domain_and_squashed_names():
    assert av.mentions("Try Desert Elite Safaris for dunes.", "Desert Elite Safaris", "desertelitesafaris.com")
    assert av.mentions("see desertelitesafaris.com", "", "desertelitesafaris.com")
    assert av.mentions("Book with DesertEliteSafaris today", "Desert Elite Safaris", "")
    assert not av.mentions("Try Arabian Adventures.", "Desert Elite Safaris", "desertelitesafaris.com")
    # Brand names match as whole words only.
    assert not av.mentions("elitesafaris", "Elite", "")


def test_analyse_answer_mention_citation_and_competitors():
    r = av.analyse_answer("Top picks: Arabian Adventures, then Desert Elite Safaris.",
                          [{"url": "https://www.desertelitesafaris.com/tours"}, {"url": "https://tripadvisor.com/x"}],
                          "Desert Elite Safaris", "desertelitesafaris.com", ["arabian-adventures.com", "platinum-heritage.com"])
    assert r["mentioned"] and r["cited"] and r["visible"]
    assert r["competitors"] == ["arabian-adventures.com"]  # written as 'Arabian Adventures' in the answer
    assert r["position"] == 2  # named after the competitor
    r2 = av.analyse_answer("Platinum-heritage.com is great.", [], "Desert Elite Safaris", "desertelitesafaris.com",
                           ["platinum-heritage.com"])
    assert not r2["visible"] and r2["competitors"] == ["platinum-heritage.com"] and r2["position"] is None


def test_aggregate_rates_consistency_and_share_of_voice():
    runs = [
        {"engine": "model_knowledge", "question": "q1", "status": "ok", "visible": True, "mentioned": True, "cited": False,
         "position": 2, "competitors": ["a.com"], "cited_domains": []},
        {"engine": "model_knowledge", "question": "q1", "status": "ok", "visible": False, "mentioned": False, "cited": False,
         "position": None, "competitors": ["a.com"], "cited_domains": []},
        {"engine": "search_grounded", "question": "q2", "status": "ok", "visible": True, "mentioned": False, "cited": True,
         "position": None, "competitors": [], "cited_domains": ["me.com", "a.com"]},
        {"engine": "search_grounded", "question": "q2", "status": "error", "error": "429"},
    ]
    agg = av.aggregate(runs, ["a.com"])
    assert agg["answers"] == 3 and agg["failed"] == 1 and agg["visibility_rate"] == 67
    assert agg["by_engine"]["model_knowledge"]["rate"] == 50 and agg["by_engine"]["search_grounded"]["rate"] == 100
    assert agg["by_question"]["q1"]["consistency"] == "sometimes" and agg["by_question"]["q2"]["consistency"] == "always"
    assert agg["share_of_voice"][0] == {"name": "You", "answers": 2, "share": 50}
    assert agg["avg_position"] == 2.0 and agg["top_cited_domains"][0]["answers"] == 1


def test_run_check_repeats_runs_and_marks_unconfigured_engines(monkeypatch):
    monkeypatch.setattr(av.llm, "enabled", lambda: True)
    monkeypatch.setattr(av.llm, "model_name", lambda: "fake:model")
    answers = iter(["Desert Elite Safaris is popular.", "Try Arabian Adventures.", "Desert Elite Safaris again."] * 4)
    monkeypatch.setattr(av, "_model_knowledge", lambda q: {"answer": next(answers), "sources": [], "model": "fake"})
    serp = {"status": "ok", "data": {"organic": [{"rank": 1, "url": "https://other.com/a", "title": "x"},
                                                 {"rank": 2, "url": "https://www.desertelitesafaris.com/", "title": "y"}]}}
    monkeypatch.setattr(av.research_sources, "free_serp", lambda q, c, limit=10: serp)
    monkeypatch.setattr(av, "_search_grounded",
                        lambda q, s: {"answer": "See result 2.", "sources": [{"url": s[1]["url"]}], "model": "fake"})
    out = av.run_check(["q one", "q two"], "Desert Elite Safaris", "desertelitesafaris.com", [],
                       engines=["model_knowledge", "search_grounded", "gemini", "google_ai_overview"], runs=3, workers=1)
    assert out["runs_per_question"] == 3 and out["answers"] == 12
    assert out["by_engine"]["search_grounded"]["rate"] == 100 and out["by_engine"]["search_grounded"]["cited"] == 6
    assert out["by_engine"]["model_knowledge"]["answers"] == 6
    assert out["serp_presence"] == {"q one": 2, "q two": 2}
    # Engines without a key are reported, never run, never counted as 0%.
    assert out["engines"]["gemini"]["available"] is False and "GEMINI_API_KEY" in out["engines"]["gemini"]["reason"]
    assert out["engines"]["google_ai_overview"]["available"] is False
    assert all(r["engine"] in ("model_knowledge", "search_grounded") for r in out["runs"])


def test_why_not_visible_uses_measured_inputs_only():
    agg = {"by_engine": {"model_knowledge": {"answers": 3, "mentioned": 0}},
           "share_of_voice": [{"name": "You", "answers": 1}, {"name": "rival.com", "answers": 4}]}
    readiness = {"crawler_access": [{"bot": "PerplexityBot", "allowed": False}, {"bot": "GPTBot", "allowed": True}],
                 "checks": [{"label": "FAQ content", "passed": False, "weight": 3, "fix": "Add FAQs"},
                            {"label": "Minor", "passed": False, "weight": 1, "fix": "x"}]}
    reasons = av.why_not_visible(agg, readiness, {"best safari?": None, "cheap safari?": 4})
    text = " ".join(r["reason"] for r in reasons)
    assert "PerplexityBot" in text and "1 of 2 questions" in text and "rival.com" in text
    assert "own knowledge" in text and "FAQ content" in text and "Minor" not in text
    assert av.why_not_visible({"by_engine": {}, "share_of_voice": []}, None, {}) == []


def test_visibility_endpoint_lists_engines_and_history(client):
    from app.db import SessionLocal
    from app.models import AgentResult, Task
    from .conftest import register
    h = register(client, "vis@example.com")
    pid = client.post("/api/projects", json={"project_name": "V", "website_url": "https://v.com"}, headers=h).json()["id"]
    db = SessionLocal()
    t = Task(project_id=pid, task_type="geo_analysis", status="completed")
    db.add(t)
    db.flush()
    db.add(AgentResult(task_id=t.id, project_id=pid, agent_name="GEO Agent", result_type="geo_visibility", data_label="ai",
                       output={"visibility_rate": 40, "answers": 10, "runs_per_question": 3, "tested_at": "2026-12-15T00:00:00",
                               "by_engine": {"model_knowledge": {"rate": 20}}}))
    db.commit()
    db.close()
    out = client.get(f"/api/projects/{pid}/ai-visibility", headers=h).json()
    assert out["history"] == [{"tested_at": "2026-12-15T00:00:00", "visibility_rate": 40, "answers": 10,
                               "runs_per_question": 3, "by_engine": {"model_knowledge": 20}}]
    assert out["engines"]["google_ai_overview"]["available"] is False and out["max_runs"] == 5
    h2 = register(client, "vis2@example.com")
    assert client.get(f"/api/projects/{pid}/ai-visibility", headers=h2).status_code == 404


def test_hyphen_and_spacing_variants_of_competitor_domains_match():
    r = av.analyse_answer("Platinum Heritage runs vintage Land Rover tours.", [{"url": "https://platinum-heritage.com/x"}],
                          "Desert Elite Safaris", "desertelitesafaris.com", ["platinumheritage.com", "abc.com"])
    assert r["competitors"] == ["platinumheritage.com"]
    assert av.same_site("platinum-heritage.com", "platinumheritage.com") and not av.same_site("abc.com", "abd.com")
    assert not av.mentions("cheap tours", "", "abc.com")  # short stems never match loosely
