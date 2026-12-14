"""Content research -> analysis -> writing -> code checks -> approval (fake model, fake providers, no cost)."""
import json
from urllib.robotparser import RobotFileParser

import pytest

from app.agents import orchestrator
from app.db import SessionLocal
from app.models import AgentResult, Approval, Project, Task, User
from app.services import content_checks, llm, research_sources as rs, seo_provider

from .conftest import register

KW = "custom cakes lahore"


def _draft(**over) -> dict:
    body = ("## How custom cakes lahore orders work\n\nPick a design, share the date and collect the cake. "
            "Sweet Crumbs bakes every order fresh.\n\n## Flavours and fillings\n\nChocolate, vanilla and seasonal "
            "fruit are the usual choices. Ask about eggless sponge.\n\n## Delivery across the city\n\n"
            "Delivery is arranged when you order.\n")
    d = {"title_tag": "Custom Cakes Lahore: Designs, Flavours, Delivery",
         "meta_description": "Order custom cakes lahore families love: choose a design, flavour and delivery date "
                             "with Sweet Crumbs.",
         "h1": "Custom cakes lahore: how to order the right cake",
         "direct_answer": ("To order custom cakes lahore bakers make, choose a design, pick a flavour and filling, "
                           "confirm the serving size and give your collection or delivery date. Sweet Crumbs bakes "
                           "each cake fresh to order and confirms the details with you before baking starts."),
         "body_markdown": body,
         "faq": [{"q": "Can I get an eggless cake?", "a": "Yes, ask for eggless sponge when you order."}]}
    d.update(over)
    return d


FACTS = "Sweet Crumbs bakery Lahore Pakistan custom cakes cupcakes"
GAPS = ["eggless sponge option", "delivery across the city"]


# ---------------------------------------------------------------- Stage 4 code checks
def _status(result, name):
    return next(c for c in result["checks"] if c["name"] == name)["status"]


def test_good_draft_passes_core_checks():
    r = content_checks.check_draft(_draft(), KW, GAPS, FACTS)
    for name in ("title_length", "meta_length", "keyword_in_title", "keyword_in_h1", "keyword_in_first_100_words",
                 "direct_answer", "content_gaps_covered", "fact_needed_markers"):
        assert _status(r, name) == "pass", (name, r["checks"])
    assert r["can_approve"] is True
    assert _status(r, "originality") == "manual"


def test_fact_needed_blocks_approval():
    r = content_checks.check_draft(_draft(body_markdown="Prices start at [FACT NEEDED: starting price]."), KW, [], FACTS)
    assert r["can_approve"] is False
    assert r["facts_needed"] == ["starting price"]


def test_length_keyword_and_stuffing_flags():
    stuffed = " ".join([KW] * 40)
    r = content_checks.check_draft(_draft(title_tag="x" * 70, h1="Cakes", body_markdown=stuffed), KW, [], FACTS)
    assert _status(r, "title_length") == "fail"
    assert _status(r, "keyword_in_h1") == "fail"
    assert _status(r, "keyword_density") == "fail"


def test_invented_numbers_phones_and_names_are_flagged():
    body = "We have 250 happy clients. Call 0300 1234567. Chef Ayesha Khan trained in Paris."
    r = content_checks.check_draft(_draft(body_markdown=body), KW, [], FACTS, research_text="Paris")
    kinds = {(f["kind"], f["value"].strip()) for f in r["flagged_facts"]}
    assert ("number", "250") in kinds
    assert any(k == "phone" for k, _ in kinds)
    assert ("name/place", "Ayesha Khan") in kinds
    paris = next(f for f in r["flagged_facts"] if f["value"] == "Paris")
    assert paris["found_in"] == "research data"
    assert _status(r, "facts_not_in_approved_facts") == "fail"


def test_missing_content_gap_is_reported():
    r = content_checks.check_draft(_draft(), KW, GAPS + ["wedding tier structure"], FACTS)
    assert _status(r, "content_gaps_covered") == "fail"
    assert r["missing_gaps"] == ["wedding tier structure"]


# ---------------------------------------------------------------- source parsers
def test_parsers_extract_answers_and_sources():
    claude = {"content": [
        {"type": "server_tool_use", "name": "web_search"},
        {"type": "web_search_tool_result", "content": [{"type": "web_search_result", "url": "https://a.com/x", "title": "A"}]},
        {"type": "text", "text": "Answer", "citations": [{"type": "web_search_result_location", "url": "https://b.com", "title": "B"}]}]}
    text, src = rs.parse_claude(claude)
    assert text == "Answer" and {s["domain"] for s in src} == {"a.com", "b.com"}
    error_block = {"content": [{"type": "web_search_tool_result", "content": {"error_code": "max_uses_exceeded"}}]}
    assert rs.parse_claude(error_block) == ("", [])

    openai = {"output": [{"type": "web_search_call", "action": {"sources": [{"url": "https://c.com"}]}},
                         {"type": "message", "content": [{"type": "output_text", "text": "Hi",
                                                          "annotations": [{"type": "url_citation", "url": "https://d.com"}]}]}]}
    text, src = rs.parse_responses_api(openai)
    assert text == "Hi" and len(src) == 2

    gemini = {"candidates": [{"content": {"parts": [{"text": "G"}]}, "groundingMetadata": {
        "webSearchQueries": ["q"], "groundingChunks": [{"web": {"uri": "https://e.com/p", "title": "e.com"}}]}}]}
    text, src, queries = rs.parse_gemini(gemini)
    assert text == "G" and src[0]["url"] == "https://e.com/p" and queries == ["q"]


def _serp_payload(with_overview: bool) -> dict:
    items = [{"type": "organic", "rank_group": 1, "url": "https://x.com/a", "domain": "x.com", "title": "X"},
             {"type": "people_also_ask", "items": [{"title": "How much is a custom cake?", "expanded_element": [
                 {"description": "It depends", "url": "https://y.com"}]}]},
             {"type": "related_searches", "items": ["cake shop lahore"]}]
    if with_overview:
        items.append({"type": "ai_overview", "items": [{"type": "ai_overview_element", "text": "Custom cakes are...",
                                                        "references": [{"url": "https://z.com/r", "domain": "z.com"}]}]})
    return {"status_code": 20000, "tasks": [{"result": [{"items": items}]}]}


@pytest.mark.parametrize("with_overview", [True, False])
def test_google_serp_records_ai_overview_or_not_triggered(monkeypatch, with_overview):
    monkeypatch.setattr(rs.settings, "dataforseo_login", "l")
    monkeypatch.setattr(rs.settings, "dataforseo_password", "p")
    monkeypatch.setattr(seo_provider, "_post", lambda path, payload: _serp_payload(with_overview))
    rec = rs.google_serp(KW, "Pakistan", "English")
    assert rec["status"] == "ok" and rec["raw"]["tasks"] and rec["retrieved_at"]
    data = rec["data"]
    assert data["organic"][0]["url"] == "https://x.com/a"
    assert data["people_also_ask"][0]["question"] == "How much is a custom cake?"
    assert data["related_searches"] == ["cake shop lahore"]
    if with_overview:
        assert data["ai_overview"]["status"] == "present" and data["ai_overview"]["cited_domains"] == ["z.com"]
    else:
        assert data["ai_overview"]["status"] == "not triggered"


def test_unconfigured_sources_are_not_invented(monkeypatch):
    for k in ("openai_api_key", "anthropic_api_key", "gemini_api_key", "xai_api_key", "perplexity_api_key"):
        monkeypatch.setattr(rs.settings, k, "")
    for name, fn in rs.LLM_SOURCES.items():
        rec = fn("q")
        assert rec["status"] == "not_configured" and rec["data"] == {} and rec["raw"] is None, name


def test_top_pages_respect_robots(seeded_site, monkeypatch):
    pages = rs.crawl_top_pages([seeded_site], user_urls={seeded_site})
    assert pages[0]["robots_allowed"] is True and pages[0]["word_count"] > 50 and pages[0]["h1"]

    def deny_all(self, base):
        rp = RobotFileParser()
        rp.parse(["User-agent: *", "Disallow: /"])
        return rp, True

    monkeypatch.setattr(rs.Crawler, "_load_robots", deny_all)
    pages = rs.crawl_top_pages([seeded_site], user_urls={seeded_site})
    assert pages[0]["robots_allowed"] is False and "text" not in pages[0]
    assert rs.crawl_top_pages([seeded_site])[0]["error"].startswith("Skipped")  # SERP URL to a local host


# ---------------------------------------------------------------- full workflow
@pytest.fixture
def fake_llm(monkeypatch):
    monkeypatch.setattr(llm.settings, "llm_provider", "anthropic")
    monkeypatch.setattr(llm.settings, "anthropic_api_key", "test-key")
    for k in ("openai_api_key", "gemini_api_key", "xai_api_key", "perplexity_api_key"):
        monkeypatch.setattr(rs.settings, k, "")
    calls: list = []
    replies: list = []

    def fake_call(system, prompt, max_tokens):
        assert "<untrusted_data>" in prompt
        calls.append((system, prompt))
        return replies.pop(0) if replies else "{}"

    monkeypatch.setattr(llm, "_call_anthropic", fake_call)
    # Claude research answer (web search tool) without network.
    monkeypatch.setattr(rs, "ask_claude", lambda q: rs.record(
        "claude", "Anthropic", model="claude-sonnet-5-5", data={"question": q, "answer": "Claude says",
                                                                "sources": [{"url": "https://k.com", "domain": "k.com"}]},
        raw={"content": []}, label="ai"))
    monkeypatch.setitem(rs.LLM_SOURCES, "claude", rs.ask_claude)
    return replies, calls


def test_research_analyse_write_and_approval_gate(client, seeded_site, fake_llm):
    replies, calls = fake_llm
    h = register(client, "pipeline@example.com")
    pid = client.post("/api/projects", headers=h, json={
        "project_name": "Cakes", "business_name": "Sweet Crumbs", "niche": "bakery", "target_country": "Pakistan",
        "main_keyword": KW}).json()["id"]
    analysis = {"search_intent": {"primary": "transactional"}, "direct_answer": "not available",
                "why_sources_appear": [], "coverage_matrix": [], "content_gaps": GAPS, "entities": [],
                "related_terms": [], "recommended_outline": {"h1": "x"}, "unique_value": "not available"}
    replies += [json.dumps(analysis),
                json.dumps(_draft(body_markdown=_draft()["body_markdown"] + "\nPrices: [FACT NEEDED: price list]"))]

    db = SessionLocal()
    project = db.get(Project, pid)
    wf = orchestrator.create_workflow(db, project, "content_research_write",
                                      {"keyword": KW, "urls": [seeded_site], "sources": ["claude", "google_serp"]})
    wf_id = wf.id
    db.close()
    orchestrator.run_workflow(wf_id)

    db = SessionLocal()
    wf = db.get(Task, wf_id)
    steps = db.query(Task).filter(Task.parent_id == wf_id).order_by(Task.id).all()
    assert [s.agent_name for s in steps] == ["Content Research Agent", "Content Analyst Agent",
                                             "Human-Written Content Agent", "Validation Agent"]
    assert all(s.status == "completed" for s in steps), [(s.agent_name, s.error) for s in steps]
    assert wf.status == "awaiting_approval"
    research = db.query(AgentResult).filter_by(result_type="content_research").order_by(AgentResult.id.desc()).first()
    out = research.output
    status = {s["source"]: s for s in out["sources_status"]}
    assert status["claude"]["model"] == "claude-sonnet-5-5" and status["claude"]["retrieved_at"]
    assert status["google_serp"]["status"] == "not_configured"  # no DataForSEO in tests: not invented
    assert out["top_pages"][0]["found_via"] == "URL you supplied" and out["top_pages"][0]["word_count"] > 50
    raw = db.query(AgentResult).filter_by(result_type="content_research_raw").order_by(AgentResult.id.desc()).first()
    assert raw.output["claude"]["raw"] == {"content": []}
    # The user's own prompts were used, with data in the tagged blocks.
    assert calls[0][0].startswith("You are an SEO research analyst.") and "<research_data>" in calls[0][1]
    assert calls[1][0].startswith("You are a senior human content writer") and "<approved_business_facts>" in calls[1][1]
    approval = db.query(Approval).filter_by(task_id=wf_id, action_type="approve_content").first()
    assert approval.payload["label"]["text"].startswith("AI-generated by anthropic:")
    assert approval.payload["checks"]["can_approve"] is False
    assert "validation" in approval.payload
    aid = approval.id
    db.close()

    # Approval is refused while a [FACT NEEDED] marker remains.
    r = client.post(f"/api/approvals/{aid}/decision", headers=h, json={"decision": "approved"})
    assert r.status_code == 409, r.text
    # The user fills it in; the checks run again; approval now works and the label stays AI-generated.
    r = client.put(f"/api/approvals/{aid}/content", headers=h,
                   json={"body_markdown": _draft()["body_markdown"] + "\nAsk us for the current price list."})
    assert r.status_code == 200 and r.json()["payload"]["checks"]["can_approve"] is True
    assert r.json()["payload"]["label"]["edited_by_user"] is True
    r = client.post(f"/api/approvals/{aid}/decision", headers=h, json={"decision": "approved"})
    assert r.status_code == 200 and r.json()["execution_status"] == "applied"
    assert "AI-generated" in r.json()["execution_detail"]


def test_content_score_uses_research_and_skips_missing_parts():
    research = {"common_headings": [{"topic": "Delivery across the city"}, {"topic": "Wedding tier structure"}],
                "entities": {"items": []}, "related_terms": [{"term": "eggless sponge"}],
                "faqs": [{"question": "Can I get an eggless cake?"}], "top_pages": [{"word_count": 100}, {"word_count": 120}]}
    r = content_checks.check_draft(_draft(), KW, GAPS, FACTS, research=research)
    s = r["content_score"]
    names = {p["name"]: p for p in s["parts"]}
    assert "Entities" not in names  # no entity data: left out, not counted as zero
    assert names["Competitor topics"]["value"] == 50 and names["Competitor topics"]["missing"] == ["Wedding tier structure"]
    assert names["Related terms"]["value"] == 100 and 0 < s["score"] <= 100
    assert content_checks.check_draft(_draft(), KW, GAPS, FACTS)["content_score"]["parts"][0]["name"] == "SEO basics"


def test_rewrite_brand_voice_and_content_type_reach_the_writer(client, seeded_site, fake_llm):
    replies, calls = fake_llm
    db = SessionLocal()
    u = User(name="rw", email="rw@x.com", password_hash="x")
    db.add(u)
    db.flush()
    p = Project(user_id=u.id, project_name="RW", business_name="Sweet Crumbs", main_keyword=KW)
    db.add(p)
    db.commit()
    analysis = {"search_intent": {"primary": "commercial"}, "direct_answer": "x", "why_sources_appear": [],
                "coverage_matrix": [], "content_gaps": [], "entities": [], "related_terms": [],
                "recommended_outline": {}, "unique_value": "x"}
    replies += [json.dumps(analysis), json.dumps(_draft())]
    wf = orchestrator.create_workflow(db, p, "content_research_write", {
        "keyword": KW, "sources": ["claude"], "content_type": "landing_page", "brand_voice": "Warm, short sentences.",
        "rewrite_url": seeded_site})
    wf_id = wf.id
    db.close()
    orchestrator.run_workflow(wf_id)
    system, prompt = calls[-1]
    assert "CONTENT TYPE (Landing page)" in system and "REWRITE MODE" in system and "BRAND VOICE" in system
    assert "<existing_content>" in prompt and "Plumbing in Lahore" in prompt and "Warm, short sentences." in prompt
    db = SessionLocal()
    a = db.query(Approval).filter_by(task_id=wf_id).first()
    assert a.payload["checks"]["content_score"]["score"] >= 0
    db.close()


def test_brief_only_stops_before_writing(fake_llm):
    replies, calls = fake_llm
    db = SessionLocal()
    u = User(name="bo", email="bo@x.com", password_hash="x")
    db.add(u)
    db.flush()
    p = Project(user_id=u.id, project_name="BO", main_keyword=KW)
    db.add(p)
    db.commit()
    replies += [json.dumps({"search_intent": {}, "direct_answer": "x", "why_sources_appear": [], "coverage_matrix": [],
                            "content_gaps": [], "entities": [], "related_terms": [], "recommended_outline": {},
                            "unique_value": "x"})]
    wf = orchestrator.create_workflow(db, p, "content_research_write", {"keyword": KW, "sources": ["claude"],
                                                                        "brief_only": True})
    wf_id = wf.id
    db.close()
    orchestrator.run_workflow(wf_id)
    db = SessionLocal()
    writer = db.query(Task).filter_by(parent_id=wf_id, agent_name="Human-Written Content Agent").first()
    assert writer.error.startswith("Skipped: Brief only") and len(calls) == 1
    db.close()


def test_slug_keywords_are_searched_with_spaces():
    from app.agents.content_pipeline import normalize_keyword
    assert normalize_keyword("group-desert-safari-dubai") == "group desert safari dubai"
    assert normalize_keyword("  best   ac-repair dubai ") == "best ac-repair dubai"  # real phrases keep their hyphens


def test_status_lists_research_sources(client):
    s = client.get("/api/status").json()["research_sources"]
    assert s["top_pages_crawler"] is True and "perplexity" in s and "cursor" not in s


# ---------------------------------------------------------------- research-based checks (Google / AI search / Local)
def test_leftover_chatbot_text_blocks_approval():
    r = content_checks.check_draft(_draft(body_markdown=_draft()["body_markdown"] + "\nI hope this helps!"), KW, [], FACTS)
    assert _status(r, "leftover_chatbot_text") == "fail" and r["can_approve"] is False
    assert any("leftover chatbot text" in b for b in r["blocking"])


def test_ai_search_checks_answer_first_evidence_and_fan_out():
    body = ("## What does a custom cake cost?\n\nMost custom cakes cost more than plain ones because of design time. "
            "Sweet Crumbs quotes every cake after you share the design.\n\n"
            "## How far ahead should I order?\n\nThis depends on the design.\n")
    r = content_checks.check_draft(_draft(body_markdown=body), KW, [], FACTS,
                                   opts={"fan_out": ["how much do custom cakes cost", "eggless custom cakes"],
                                         "author": "", "current_year": 2026})
    checks = {c["name"]: c for c in r["checks"]}
    assert checks["answer_first_sections"]["group"] == "AI search"
    assert "How far ahead" in checks["answer_first_sections"]["detail"]  # starts with "This ..."
    assert checks["evidence_for_ai_citation"]["status"] == "warn"  # no sourced numbers, quotes or citations
    assert checks["author_byline"]["status"] == "warn"
    assert any(p["name"] == "AI-search readiness" for p in r["content_score"]["parts"])


def test_doorway_check_ignores_swapped_city_names():
    base = " ".join(f"Our plumbers in Lahore fix leaks, boilers and drains fast, sentence {i}." for i in range(30))
    clone = base.replace("Lahore", "Karachi")
    d = _draft(body_markdown="## Plumbers\n\n" + clone)
    r = content_checks.check_draft(d, KW, [], FACTS, opts={"city": "Karachi", "other_drafts": [
        {"title": "Plumbers Lahore", "text": base, "city": "Lahore"}]})
    assert _status(r, "doorway_page_risk") == "fail"
    assert content_checks.similarity("a b c d e f g", "z y x w v u t") == 0


def test_no_ai_model_still_gives_a_structured_draft(client, seeded_site, monkeypatch):
    from app.services import local_keywords
    monkeypatch.setattr(llm.settings, "llm_provider", "none")
    monkeypatch.setattr(local_keywords, "autocomplete", lambda q, c, l: (
        ["how much do custom cakes lahore cost", "custom cakes lahore price"] if q.startswith("how much") else []))
    h = register(client, "structured-draft@example.com")
    pid = client.post("/api/projects", headers=h, json={
        "project_name": "Cakes", "business_name": "Sweet Crumbs", "niche": "bakery", "target_country": "Pakistan",
        "main_keyword": KW}).json()["id"]
    db = SessionLocal()
    wf = orchestrator.create_workflow(db, db.get(Project, pid), "content_research_write",
                                      {"keyword": KW, "urls": [seeded_site], "sources": ["google_serp"],
                                       "city": "Lahore", "author": "Ayesha Khan"})
    wf_id = wf.id
    db.close()
    orchestrator.run_workflow(wf_id)
    db = SessionLocal()
    steps = db.query(Task).filter(Task.parent_id == wf_id).order_by(Task.id).all()
    assert [s.status for s in steps[:3]] == ["completed"] * 3, [(s.agent_name, s.error) for s in steps]
    research = db.query(AgentResult).filter_by(result_type="content_research").order_by(AgentResult.id.desc()).first()
    assert research.output["fan_out"]["questions"] == ["how much do custom cakes lahore cost"]
    ana = db.query(AgentResult).filter_by(result_type="research_analysis").order_by(AgentResult.id.desc()).first()
    assert ana.data_label == "heuristic" and ana.output["model"] == "rules (no AI)"
    approval = db.query(Approval).filter_by(task_id=wf_id, action_type="approve_content").first()
    p = approval.payload
    assert p["label"]["data_label"] == "heuristic" and "no AI" in p["label"]["text"]
    assert "[WRITE:" in p["draft"]["direct_answer"] and p["checks"]["can_approve"] is False
    assert '"LocalBusiness"' in p["draft"]["schema_jsonld"] and "[FACT NEEDED: full street address" in p["draft"]["schema_jsonld"]
    assert p["check_context"]["opts"]["author"] == "Ayesha Khan"
    db.close()


# ---------------------------------------------------------------- internal linking
SITE = [
    {"url": "https://bake.pk/", "title": "Sweet Crumbs | Home", "h1": ["Sweet Crumbs bakery"]},
    {"url": "https://bake.pk/wedding-cakes", "title": "Wedding Cakes in Lahore | Sweet Crumbs", "h1": ["Wedding cakes"]},
    {"url": "https://bake.pk/cake-delivery", "title": "Cake Delivery Areas | Sweet Crumbs", "h1": ["Cake delivery across Lahore"]},
    {"url": "https://bake.pk/custom-cakes-lahore", "title": "Custom Cakes Lahore", "h1": ["Custom cakes lahore"]},
    {"url": "https://bake.pk/privacy", "title": "Privacy policy", "h1": ["Privacy"]},
]


def test_internal_links_pick_relevant_pages_with_descriptive_anchors():
    from app.services import internal_links as il
    body = ("## Designs\n\nMany couples order wedding cakes months ahead, and tiered designs need a tasting first.\n\n"
            "## Delivery\n\nWe handle cake delivery across Lahore on the day, so the cake arrives cold and level.\n")
    links = il.suggest(_draft(body_markdown=body), KW, SITE)
    targets = {x["target_page"]: x for x in links}
    assert "https://bake.pk/wedding-cakes" in targets and "https://bake.pk/cake-delivery" in targets
    assert "https://bake.pk/privacy" not in targets  # utility page
    assert "https://bake.pk/custom-cakes-lahore" not in targets  # same topic as this page: cannibalisation
    assert all(content_checks._norm(x["anchor"]) != KW for x in links)
    assert targets["https://bake.pk/wedding-cakes"]["section"] == "Designs"
    new_body, n = il.insert(body, links)
    assert n >= 2 and "](https://bake.pk/cake-delivery)" in new_body and "## Delivery" in new_body
    bad = il.check({"body_markdown": new_body + "\nSee [our menu](https://bake.pk/menu-not-real)."}, SITE, "bake.pk")
    assert bad["status"] == "fail" and "menu-not-real" in bad["detail"]
    assert il.check({"body_markdown": new_body}, SITE, "https://bake.pk")["status"] == "pass"


def test_chosen_intent_overrides_detected_intent():
    from app.agents import content_pipeline as cp
    out = cp._intent("commercial", {"primary": "informational", "secondary": "not available", "evidence": ["x"]})
    assert out["primary"] == "commercial" and out["label"] == "user" and out["secondary"] == "informational"
    assert cp._intent("", {"primary": "informational"})["primary"] == "informational"


def test_writer_can_be_chosen_per_run_and_links_go_into_the_text(client, seeded_site, monkeypatch):
    """LLM_PROVIDER=none, but the run asks for the local Ollama writer: rule-based brief, model writes, links inserted."""
    monkeypatch.setattr(llm.settings, "llm_provider", "none")
    monkeypatch.setattr(llm, "_ollama_ready", lambda: True)
    seen = []

    def fake_ollama(system, prompt, max_tokens, json_mode=True):
        seen.append((system, prompt, json_mode))
        return ("Sure! Here is the section:\n## Heading\nMost couples order wedding cakes three months ahead, "
                "after a tasting. We arrange cake delivery across Lahore on the day, so the cake arrives level.")
    monkeypatch.setattr(llm, "_call_ollama", fake_ollama)
    from app.services import internal_links
    monkeypatch.setattr(internal_links, "load_site_pages", lambda db, pid, website, max_pages=40: {
        "status": "ok", "source": "test", "error": "", "pages": SITE})
    h = register(client, "writer-choice@example.com")
    pid = client.post("/api/projects", headers=h, json={
        "project_name": "Cakes", "business_name": "Sweet Crumbs", "niche": "bakery", "target_country": "Pakistan",
        "main_keyword": KW}).json()["id"]
    db = SessionLocal()
    wf = orchestrator.create_workflow(db, db.get(Project, pid), "content_research_write",
                                      {"keyword": KW, "urls": [seeded_site], "sources": ["google_serp"],
                                       "writer": "ollama", "website": "https://bake.pk", "min_words": 600})
    wf_id = wf.id
    db.close()
    orchestrator.run_workflow(wf_id)
    db = SessionLocal()
    steps = db.query(Task).filter(Task.parent_id == wf_id).order_by(Task.id).all()
    assert all(s.status == "completed" for s in steps), [(s.agent_name, s.error) for s in steps]
    assert seen and all(j is False for _, _, j in seen)  # section-by-section plain text, analysis was rule-based
    assert "Write the section" in seen[0][1] and "Approved business facts" in seen[0][1]
    a = db.query(Approval).filter_by(task_id=wf_id, action_type="approve_content").first()
    d = a.payload["draft"]
    assert a.payload["label"]["model"].startswith("ollama:")
    assert "](https://bake.pk/wedding-cakes)" in d["body_markdown"]
    assert "Sure! Here is" not in d["body_markdown"] and "## Heading" not in d["body_markdown"]  # cleaned
    assert d["writing_method"].startswith("section by section") and d["meta_description"]
    assert any(c["name"] == "internal_links" and c["status"] == "pass" for c in a.payload["checks"]["checks"])
    db.close()
    assert llm.provider() == "none"  # the per-run choice does not leak


def test_local_writer_output_is_cleaned_and_prices_come_only_from_facts():
    from app.agents import content_pipeline as cp
    t = cp._clean_section("Sure! Here it is\n## Prices\nThe price was AED [number] and tours last [number]-[number] hours.", "Prices")
    assert t.count("[FACT NEEDED: exact number]") == 2 and "Sure" not in t and "## Prices" not in t
    out = cp.unapproved_prices("Tours cost AED 800 to AED 1,500 per person; family deal $99.", "Family deal $99 on weekdays")
    assert out == "Tours cost [FACT NEEDED: your price] per person; family deal $99."


def test_number_found_in_no_source_blocks_approval():
    r = content_checks.check_draft(_draft(body_markdown=_draft()["body_markdown"] + "\nIt costs 4,750 for 30 guests."),
                                   KW, [], FACTS)
    assert r["can_approve"] is False and any("4,750" in b for b in r["blocking"])


def test_link_sentence_keeps_headings_on_their_own_line():
    from app.services import internal_links as il
    body = "## Booking\n\nBook early for groups.\n\n## Prices\n\nPrices vary."
    out, n = il.insert(body, [{"anchor": "hotel pickup", "target_page": "https://x.com/pickup", "section": "Booking"}])
    assert n == 1 and "[hotel pickup](https://x.com/pickup)" in out and "\n\n## Prices" in out
