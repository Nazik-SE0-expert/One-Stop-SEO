"""Keyword explorer, competitor gap and local rank grid with a fake DataForSEO (no cost, no network)."""
import pytest

from app.agents import orchestrator
from app.db import SessionLocal
from app.models import AgentResult, Project, Task, User
from app.services import competitor_gap, keyword_explorer as ke, rank_grid, seo_provider

from .conftest import register


def _kw(keyword, vol, kd, intent=None, trend=None):
    return {"keyword": keyword, "keyword_info": {"search_volume": vol, "cpc": 1.5, "competition_level": "LOW" if kd < 30 else "HIGH",
                                                 "monthly_searches": [{"search_volume": v} for v in reversed(trend or [])]},
            "keyword_properties": {"keyword_difficulty": kd},
            "search_intent_info": {"main_intent": intent} if intent else None}


def _ranked(keyword, vol, kd, pos, url):
    return {"keyword_data": _kw(keyword, vol, kd, "commercial"),
            "ranked_serp_element": {"serp_item": {"rank_group": pos, "url": url, "etv": vol * 0.1}}}


RANKS = {
    "me.com": [_ranked("desert safari dubai", 9000, 60, 8, "https://me.com/safari"),
               _ranked("evening desert safari", 2000, 40, 2, "https://me.com/evening")],
    "rival.com": [_ranked("desert safari dubai", 9000, 60, 1, "https://rival.com/"),
                  _ranked("group desert safari dubai", 1500, 25, 3, "https://rival.com/group"),
                  _ranked("evening desert safari", 2000, 40, 5, "https://rival.com/evening")],
}


def fake_post(path, payload):
    p = payload[0]
    items = []
    if path.endswith("keyword_ideas/live"):
        items = [_kw("desert safari dubai", 9000, 60, "commercial", [100] * 9 + [150, 150, 150]),
                 _kw("desert safari dubai price", 2400, 35, "transactional"),
                 _kw("how long is a desert safari in dubai", 300, 12)]
    elif path.endswith("keyword_suggestions/live"):
        items = [_kw("desert safari dubai with dinner", 800, 20, "transactional")]
    elif path.endswith("keyword_overview/live"):
        items = [_kw(k, 50, 10) for k in p["keywords"]]
    elif path.endswith("autocomplete/live/advanced"):
        items = [{"suggestion": "desert safari dubai deals"}]
    elif path.endswith("ranked_keywords/live"):
        items = RANKS.get(p["target"], [])
    elif path.endswith("competitors_domain/live"):
        items = [{"domain": "rival.com", "avg_position": 4.2, "intersections": 2, "metrics": {"organic": {"count": 3, "etv": 900}}}]
    elif path.endswith("relevant_pages/live"):
        items = [{"page_address": f"https://{p['target']}/", "metrics": {"organic": {"etv": 100, "count": 3, "pos_1": 1}}}]
    elif path.endswith("maps/live/advanced"):
        lat, lng, _ = p["location_coordinate"].split(",")
        near_centre = abs(float(lat) - 25.0) < 0.01 and abs(float(lng) - 55.0) < 0.01
        biz = [{"type": "maps_search", "rank_group": 1, "title": "Rival Safaris", "place_id": "R1", "rating": {"value": 4.8, "votes_count": 900}},
               {"type": "maps_search", "rank_group": 2 if near_centre else 9, "title": "Sunny Desert Tours LLC", "place_id": "S1",
                "domain": "sunny.ae", "rating": {"value": 4.6, "votes_count": 120}}]
        items = sorted(biz, key=lambda b: b["rank_group"])
    return {"status_code": 20000, "tasks": [{"result": [{"items": items}]}]}


@pytest.fixture
def provider(monkeypatch):
    monkeypatch.setattr(seo_provider.settings, "dataforseo_login", "l")
    monkeypatch.setattr(seo_provider.settings, "dataforseo_password", "p")
    monkeypatch.setattr(seo_provider, "_post", fake_post)
    monkeypatch.setattr(competitor_gap, "crawl_top_pages", lambda urls, max_text=2000: [
        {"url": u, "word_count": 1500 if "rival" in u else 400, "h2": ["A"], "h3": [], "jsonld_types": ["FAQPage"] if "rival" in u else [],
         "faq_questions": ["q?"] if "rival" in u else [], "lists_tables": 2} for u in urls])


def test_keyword_explorer_enriches_and_maps(provider):
    out = ke.explore("Desert Safari Dubai", "UAE", "English", ["Dubai Marina"], domain="https://www.me.com/")
    rows = {r["keyword"]: r for r in out["rows"]}
    main = rows["desert safari dubai"]
    assert main["volume"] == 9000 and main["intent"] == "commercial" and main["intent_label"] == "provider"
    assert main["position"] == 8 and main["trend_change"] == 50.0 and main["opportunity"] is not None
    q = rows["how long is a desert safari in dubai"]
    assert q["long_tail"] and q["question"] and q["low_competition"] and q["intent_label"] == "heuristic"
    assert rows["desert safari dubai dubai marina"]["local"]  # local variant from keyword_overview
    assert rows["desert safari dubai deals"]["volume"] is None  # autocomplete: no metric invented
    assert out["summary"]["ranking"] == 1 and out["clusters"] and out["topical_map"]["pages"]
    assert any(r["role"] == "primary" for r in out["rows"])
    assert out["striking_distance"][0]["keyword"] == "desert safari dubai"
    assert all(g["keyword"] not in ("desert safari dubai", "evening desert safari") for g in out["content_gaps"])


def test_keyword_explorer_without_provider_invents_nothing(monkeypatch):
    monkeypatch.setattr(seo_provider.settings, "dataforseo_login", "")
    out = ke.explore("ac repair", "UAE", "English", ["Dubai"])
    assert out["mode"] == "no_provider" and out["rows"]
    assert all(r["volume"] is None and r["difficulty"] is None and r["opportunity"] is None for r in out["rows"])
    assert "ac repair near me" in {r["keyword"] for r in out["rows"]}


def test_competitor_gap_classifies_and_recommends(provider):
    out = competitor_gap.analyse("me.com", [], "UAE", "English")
    rows = {r["keyword"]: r for r in out["rows"]}
    assert out["competitors"][0]["domain"] == "rival.com"  # discovered automatically
    assert rows["group desert safari dubai"]["gap"] == "missing"
    assert rows["desert safari dubai"]["gap"] == "weak"  # me #8 vs rival #1
    assert rows["evening desert safari"]["gap"] == "strength"
    assert out["summary"]["missing_volume"] == 1500
    types = {r["type"] for r in out["recommendations"]}
    assert {"create_content", "improve_content", "schema", "depth"} <= types


def test_grid_geometry_and_metrics(provider):
    pts = rank_grid.grid_points(25.0, 55.0, 3, 2)
    assert len(pts) == 9 and pts[4]["distance_km"] == 0 and abs(pts[5]["distance_km"] - 2) < 0.01
    out = rank_grid.scan("desert safari", 25.0, 55.0, 3, 2, {"name": "Sunny Desert Tours"}, "English")
    m = out["metrics"]
    assert m["target_found"] and round(m["top3_share"], 1) == 11.1  # only the centre point is top 3
    assert m["avg_rank_found"] == pytest.approx((2 + 9 * 8) / 9, 0.01)
    leader = out["leaderboard"][0]
    assert leader["title"] == "Rival Safaris" and leader["top3_share"] == 100.0 and not leader["is_target"]


def test_workflows_and_dashboard(client, provider):
    h = register(client, "insights@example.com")
    pid = client.post("/api/projects", headers=h, json={"project_name": "Safari", "business_name": "Sunny Desert Tours",
                                                        "website_url": "https://me.com", "main_keyword": "desert safari dubai",
                                                        "target_country": "UAE"}).json()["id"]
    db = SessionLocal()
    project = db.get(Project, pid)
    ids = [orchestrator.create_workflow(db, project, wf, inp).id for wf, inp in (
        ("keyword_explorer", {"locations": ["Dubai Marina"]}), ("competitor_gap", {}),
        ("rank_grid", {"lat": 25.0, "lng": 55.0, "size": 3, "radius_km": 2}))]
    db.close()
    for i in ids:
        orchestrator.run_workflow(i)
    db = SessionLocal()
    for i in ids:
        step = db.query(Task).filter(Task.parent_id == i).first()
        assert step.status == "completed" and not step.error, step.error
    db.close()
    d = client.get("/api/dashboard", headers=h).json()
    card = d["projects"][0]
    assert card["keywords"]["count"] > 0 and card["competitors"]["missing"] >= 1 and card["rank_grid"]["top3_share"] > 0
    assert d["totals"]["grid_scans"] == 1
    plan = client.post(f"/api/projects/{pid}/orchestrate", headers=h, json={"request": "Check my map rankings around Dubai"}).json()
    assert plan["steps"][0]["workflow"] == "rank_grid"


def test_rank_grid_requires_provider_and_centre(client, monkeypatch):
    monkeypatch.setattr(seo_provider.settings, "dataforseo_login", "")
    with pytest.raises(RuntimeError):
        rank_grid.scan("x", 1, 1, 3, 1, {"name": "x"}, "English")


# ---------------------------------------------------------------- local keyword research (free sources, no provider)
from app.services import local_keywords as lk  # noqa: E402


@pytest.fixture
def free_sources(monkeypatch):
    calls = []

    def fake_ac(q, country, language):
        calls.append(q)
        base = {"carpenter": ["carpenter near me", "carpenter dubai", "carpenter jobs"],
                "who carpenter": ["who is the best carpenter in dubai"]}
        return base.get(q, [f"{q} services"])

    def fake_crawl(urls, max_text=20000, user_urls=None):
        out = []
        for u in urls:
            if "mysite" in u:
                out.append({"url": u, "title": "Carpenter in Dubai | Furniture Repair", "h1": ["Carpenter Dubai"],
                            "h2": ["Furniture Repair", "Door Installation"], "h3": [], "word_count": 300,
                            "text": "Carpenter Dubai furniture repair door installation Dubai Marina"})
            else:
                out.append({"url": u, "title": "Kitchen Cabinet Repair Dubai", "h1": ["Custom Wardrobe Installation"],
                            "h2": ["Kitchen Cabinet Repair", "Custom Wardrobe Installation"], "h3": [], "word_count": 900,
                            "jsonld_types": ["LocalBusiness"], "faq_questions": [],
                            "text": "Kitchen cabinet repair and custom wardrobe installation by Al Noor Carpentry. "
                                    "Al Noor Carpentry serves Jumeirah. kitchen cabinet repair"})
        return out

    monkeypatch.setattr(lk, "autocomplete", fake_ac)
    monkeypatch.setattr(lk, "crawl_top_pages", fake_crawl)
    monkeypatch.setattr(lk.time, "sleep", lambda s: None)
    monkeypatch.setattr(lk.settings, "dataforseo_login", "")
    monkeypatch.setattr(lk.settings, "llm_provider", "none")
    return calls


def test_local_keyword_research_free_mode(free_sources):
    out = lk.research("Carpenter", "Carpentry", "Dubai", ["Dubai Marina"], "United Arab Emirates", "English",
                      website="https://mysite.ae", competitors=["https://rival.ae"], services=["furniture repair"])
    rows = {r["keyword"]: r for r in out["rows"]}
    # discovery and expansion
    assert rows["carpenter near me"]["autocomplete_rank"] == 0 and "google autocomplete" in rows["carpenter near me"]["sources"]
    assert "carpenter dubai marina" in rows and rows["carpenter dubai marina"]["local"]
    assert rows["who offers carpenter in dubai"]["list"] == "ai_search"
    assert rows["carpenter near me"]["list"] == "traditional"
    # never invents volume; score still computed from the other components and the weights used are reported
    assert all(r["volume"] is None for r in out["rows"])
    near = rows["carpenter near me"]
    assert near["breakdown"]["competition"] is None and near["weight_used"] == 85 and near["score"] is not None
    assert rows["carpenter jobs"]["breakdown"]["lead_potential"] == 5
    assert rows["carpenter near me"]["score"] > rows["carpenter jobs"]["score"]
    # a generated phrase with no demand evidence never outranks a Google suggestion with the same profile
    assert rows["carpenter dubai marina"]["breakdown"]["demand"] == 0
    assert rows["carpenter dubai"]["score"] > rows["carpenter dubai marina"]["score"]
    # the city must not count as an off-topic word: a local variant beats the bare keyword
    assert rows["carpenter dubai"]["breakdown"]["business_relevance"] == 100
    assert rows["carpenter dubai"]["score"] > rows["carpenter"]["score"]
    # competitor gaps, entities and the report
    gaps = {g["phrase"] for g in out["competitor_analysis"]["topic_gaps"]}
    assert "kitchen cabinet repair" in gaps and "furniture repair" not in gaps
    assert any(e["name"] == "Al Noor Carpentry" for e in out["nlp"]["entities"])
    rep = out["report"]
    assert rep["primary_keyword"] and rep["locations"] == ["Dubai", "Dubai Marina"] and len(rep["gbp_posts"]) >= 1
    assert out["steps"]["ai"].startswith("not configured")


def test_local_keyword_workflow_registered():
    assert "local_keyword_research" in orchestrator.WORKFLOWS
    plan = orchestrator._rule_plan(Project(project_name="x", main_keyword="carpenter"), "find local keywords for my carpentry business")
    assert plan[0]["workflow"] == "local_keyword_research"


def test_ollama_provider_is_used_locally(monkeypatch):
    from app.services import llm
    seen = {}

    class R:
        status_code = 200

        def json(self):
            return {"message": {"content": '{"keywords": ["carpenter dubai"]}'}}

    def fake_post(url, json=None, timeout=None, **kw):
        seen["url"], seen["body"] = url, json
        return R()

    monkeypatch.setattr(llm.settings, "llm_provider", "ollama")
    monkeypatch.setattr(llm.httpx, "post", fake_post)
    out = llm.complete_json("r", "t", llm.wrap_untrusted({"a": 1}), "{}", {"keywords": list})
    assert out["keywords"] == ["carpenter dubai"] and seen["url"].endswith("/api/chat")
    assert seen["body"]["format"] == "json" and "<untrusted_data>" in seen["body"]["messages"][1]["content"]
    assert llm.model_name().startswith("ollama:")


def test_research_reports_real_stages_in_order(free_sources):
    """The live 'working' animation shows only stages the run reports, in the order it does them."""
    seen = []
    lk.research("Carpenter", "Carpentry", "Dubai", ["Dubai Marina"], "United Arab Emirates", "English",
                progress=lambda key, plan: seen.append((key, [p["key"] for p in plan])))
    keys = [k for k, _ in seen]
    plan = seen[0][1]
    assert keys == [k for k in plan if k in keys]  # never out of order
    assert keys[0] == "business" and keys[-1] == "report"
    assert "ai" not in plan and "metrics" not in plan  # no AI or provider configured: not promised
    lk.research("Carpenter", "Carpentry", "Dubai", [], "United Arab Emirates", "English",
                progress=lambda key, plan: 1 / 0)  # a broken progress display never breaks the research
