"""Page Optimizer: analyse an existing page, research, rewrite, then validate independently (fake model, local site)."""
import json
import time

import pytest

from app.agents import orchestrator, page_optimizer as po
from app.db import SessionLocal
from app.models import AgentResult, Approval, Project, Task, User
from app.services import llm, research_sources as rs

from .conftest import register

PAGE = """<!DOCTYPE html><html lang="en"><head><meta name="viewport" content="width=device-width">
<title>Desert Safari Dubai</title><link rel="canonical" href="https://other.example/safari">
<meta name="robots" content="noindex"></head><body>
<h1>Welcome to our website</h1><p>We are a friendly company. We love our guests and our team.</p>
<p>We are the best tour company in Dubai, guaranteed. Prices in 2019 started at AED 150 per person.</p>
<p>We love our guests and our team very much indeed.</p><p>We love our guests and our team very much indeed.</p>
<h3>Skipped level</h3>
<img src="/wp-content/uploads/IMG_1234.jpg"><img src="https://images.unsplash.com/photo-abc.jpg" alt="dunes at sunset" width="10" height="10">
<a href="tel:+971500000000">Call</a> <a href="https://wa.me/971500000000">WhatsApp us</a>
</body></html>"""


def test_page_analysis_measures_images_ctas_claims_and_opening():
    p = po.analyse_page("https://safari.example/desert-safari/", PAGE, "desert safari dubai", ["evening safari"], year=2026)
    assert p["page_type"] == "service / landing page"
    imgs = {i["file"]: i for i in p["images"]}
    assert "no alt attribute" in imgs["IMG_1234.jpg"]["problems"]
    assert "file name does not describe the image" in imgs["IMG_1234.jpg"]["problems"]
    assert imgs["photo-abc.jpg"]["possible_stock"] is True
    conv = p["conversion"]
    assert "+971500000000" in conv["phones"] and conv["whatsapp"] and "AED 150" in conv["prices"][0]
    assert p["answers_first"] is False  # the opening is a greeting, not an answer
    assert p["repeated_sentences"] and p["claims_to_verify"] and p["outdated_years"] == [2019]
    assert p["secondary_keywords_found"] == {"evening safari": False}
    ids = {x["id"] for x in po.page_problems(p, {"status_code": 200, "final_url": p["url"], "in_sitemap": False})}
    assert {"tech.noindex", "tech.canonical", "headings.skip", "intent.answer_first", "content.repetition",
            "facts.claims", "facts.outdated", "images.alt", "images.stock", "tech.sitemap"} <= ids


def test_cannibalisation_and_length_come_from_the_data():
    pages = [{"url": "https://s.example/a", "title": "Desert Safari Dubai Deals", "h1": []},
             {"url": "https://s.example/b", "title": "About us", "h1": ["Our story"]},
             {"url": "https://s.example/target", "title": "Desert safari Dubai", "h1": []}]
    found = po.cannibalisation("desert safari dubai", "https://s.example/target/", pages)
    assert [x["url"] for x in found] == ["https://s.example/a"]
    lo, hi = po.rewrite_length(500, {"nlp": {"structure": {"status": "ok", "words": {"min": 800, "median": 1200, "max": 1900}}}})
    assert lo == 400 and hi == 1900
    assert po.rewrite_length(500, {}) == (400, 700)  # no competitors: based on the page alone


def _ctx(phones=("+971500000000",)):
    return {"keyword": "desert safari dubai", "website": "https://safari.example",
            "page": {"page_type": "service / landing page", "url": "https://safari.example/x"},
            "technical": {"final_url": "https://safari.example/x"},
            "business": {"contact_on_page": {"phones": list(phones), "emails": []}, "not_verified": []},
            "site": {"pages": []}, "cannibalisation": [], "problems": []}


def _draft(**over):
    d = {"title_tag": "Desert Safari Dubai", "meta_description": "x", "h1": "Desert safari Dubai",
         "direct_answer": "A desert safari in Dubai is an evening trip into the dunes with a camp dinner. "
                          "Call +971500000000 to book.",
         "body_markdown": "## What is included?\n\n- Dune drive\n- Camp dinner\n\nSee [our tours](https://safari.example/tours).\n",
         "faq": [{"q": "How long is it?", "a": "About six hours."}]}
    d.update(over)
    return d


def test_independent_validation_passes_a_clean_draft_and_flags_problems():
    ok = lambda url: 200  # noqa: E731
    links = po.check_links(_draft(), "https://safari.example", {}, status_of=ok)
    checks = po.validate(_ctx(), {}, {}, _draft(), "Desert safari Dubai. Call +971500000000.", links)
    fails = {c["id"] for c in checks if c["status"] == "fail"}
    assert not fails, checks
    assert {c["id"] for c in checks if c["status"] == "not_available"} >= {"B.copy", "E.topics"}

    bad = _draft(direct_answer="Welcome! We are glad you are here. Read on.",
                 body_markdown="## Prices\n\nTrips cost AED 999 and we are the best, guaranteed. [FACT NEEDED: pickup]\n\n"
                               "Read [this study](https://made-up.example/study) and [old](https://safari.example/gone).\n")
    links = po.check_links(bad, "https://safari.example", {}, status_of=lambda u: 404 if "gone" in u else 200)
    checks = po.validate(_ctx(), {}, {}, bad, "Desert safari Dubai. Our camp is in Al Marmoom. Call +971500000000.",
                         links)
    fails = {c["id"] for c in checks if c["status"] == "fail"}
    assert {"A.answer_first", "C.fact_needed", "C.numbers", "C.claims", "H.working", "H.sourced", "G.contact"} <= fails
    assert all(c["problem"] and c["why"] and c["fix"] for c in checks if c["status"] == "fail")


def test_workflow_needs_a_page_and_a_keyword():
    db = SessionLocal()
    try:
        p = db.query(Project).first() or Project(user_id=1, project_name="x")
        with pytest.raises(ValueError):
            orchestrator.create_workflow(db, p, "page_optimization", {"keyword": "x"})
        with pytest.raises(ValueError):
            orchestrator.create_workflow(db, p, "page_optimization", {"rewrite_url": "https://a.example/"})
    finally:
        db.rollback()
        db.close()


@pytest.fixture
def fake_llm(monkeypatch):
    monkeypatch.setattr(llm.settings, "llm_provider", "anthropic")
    monkeypatch.setattr(llm.settings, "anthropic_api_key", "test-key")
    for k in ("openai_api_key", "gemini_api_key", "xai_api_key", "perplexity_api_key"):
        monkeypatch.setattr(rs.settings, k, "")
    calls, replies = [], []

    def fake_call(system, prompt, max_tokens):
        calls.append((system, prompt))
        return replies.pop(0) if replies else "{}"

    monkeypatch.setattr(llm, "_call_anthropic", fake_call)
    monkeypatch.setitem(rs.LLM_SOURCES, "claude", lambda q: rs.record("claude", "Anthropic", status="not_configured"))
    monkeypatch.setattr(po.pagespeed, "run", lambda url, strategy="mobile": (_ for _ in ()).throw(RuntimeError("quota")))
    return replies, calls


def test_full_run_saves_backup_draft_and_fourteen_part_report(client, seeded_site, fake_llm):
    replies, calls = fake_llm
    h = register(client, "pageopt@example.com")
    pid = client.post("/api/projects", headers=h, json={"project_name": "PO", "business_name": "Lahore Plumbing",
                                                        "website_url": seeded_site.rsplit("/", 1)[0]}).json()["id"]
    analysis = {"search_intent": {"primary": "commercial"}, "direct_answer": "x", "why_sources_appear": [],
                "coverage_matrix": [], "content_gaps": [], "entities": [], "related_terms": [],
                "recommended_outline": {}, "unique_value": "x"}
    draft = {"title_tag": "Plumbing Services in Lahore", "meta_description": "Plumbing services in Lahore for homes "
             "and businesses: repairs and installations. Contact us to book.",
             "h1": "Plumbing services in Lahore", "direct_answer": "Lahore Plumbing provides plumbing services in "
             "Lahore for homes and businesses, including repairs and installations. Contact us to book a visit.",
             "body_markdown": "## Which plumbing services do you offer?\n\n- Repairs\n- Installations\n\n"
                              "Read more [about us](" + seeded_site.rsplit("/", 1)[0] + "/about.html).\n",
             "faq": [{"q": "Do you serve businesses?", "a": "Yes, homes and businesses."}]}
    replies += [json.dumps(analysis), json.dumps(draft), json.dumps({"issues": [
        {"area": "I", "quote": "Contact us to book a visit.", "problem": "No phone number", "why": "x", "fix": "y"},
        {"area": "C", "quote": "A sentence that is not in the draft", "problem": "invented", "why": "x", "fix": "y"}]})]
    r = client.post(f"/api/projects/{pid}/workflows", headers=h, json={"workflow": "page_optimization", "inputs": {
        "rewrite_url": seeded_site, "keyword": "plumbing services lahore", "secondary_keywords": ["pipe repair"],
        "sources": ["claude"], "pagespeed": True}})
    assert r.status_code == 202, r.text
    wf_id = r.json()["id"]
    deadline = time.monotonic() + 120  # the API runs the workflow in the background
    while client.get(f"/api/projects/{pid}/page-optimizer/runs", headers=h).json()[0]["status"] in ("queued", "running"):
        assert time.monotonic() < deadline
        time.sleep(0.3)
    db = SessionLocal()
    try:
        wf = db.get(Task, wf_id)
        assert wf.status == "awaiting_approval", wf.error
        steps = {s.agent_name: s for s in db.query(Task).filter_by(parent_id=wf_id)}
        assert list(steps)[0] == "Page Context Agent"
        assert all(s.status == "completed" for s in steps.values()), {k: s.error for k, s in steps.items()}
        backup = db.query(AgentResult).filter_by(result_type="page_original").filter(
            AgentResult.task_id.in_([s.id for s in steps.values()])).one()
        assert "Plumbing in Lahore" in backup.output["html"] and len(backup.output["sha256"]) == 64
        a = db.query(Approval).filter_by(task_id=wf_id, action_type="approve_content").one()
        assert a.decision == "pending"  # nothing is published by the workflow
    finally:
        db.close()
    # The writer was told it is a rewrite and got the original page.
    writer_system, writer_prompt = calls[1]
    assert "REWRITE MODE" in writer_system and "Plumbing in Lahore" in writer_prompt

    rep = client.get(f"/api/projects/{pid}/page-optimizer/{wf_id}/report", headers=h).json()
    assert [s["n"] for s in rep["sections"]] == list(range(1, 15))
    assert all(s["status"] in rep["statuses"] for s in rep["sections"])
    by_n = {s["n"]: s for s in rep["sections"]}
    assert by_n[3]["status"] == "NOT AVAILABLE"  # no search results in tests: said so, not invented
    assert by_n[7]["status"] == "PENDING" and by_n[13]["status"] == "COMPLETED"
    assert "PageSpeed" in json.dumps(by_n[10]["items"]) and "quota" in json.dumps(by_n[10]["items"])
    assert rep["links"]["links"] and rep["links"]["links"][0]["works"] is True
    assert len(rep["ai_review"]["issues"]) == 1 and rep["ai_review"]["dropped"] == 1  # unquotable issue dropped
    assert any(k["term"] == "pipe repair" and not k["mapped"] for k in rep["keyword_map"])

    # Edit the draft (as the editor does), then re-validate: the fixed problem is reported as verified.
    db = SessionLocal()
    try:
        a = db.query(Approval).filter_by(task_id=wf_id, action_type="approve_content").one()
        broken = {**a.payload["draft"], "body_markdown": a.payload["draft"]["body_markdown"] + "\n[FACT NEEDED: price]\n"}
        a.payload = {**a.payload, "draft": broken}
        db.commit()
    finally:
        db.close()
    r1 = client.post(f"/api/projects/{pid}/page-optimizer/{wf_id}/revalidate", headers=h).json()
    assert "C.fact_needed" in r1["new_failures"]
    db = SessionLocal()
    try:
        a = db.query(Approval).filter_by(task_id=wf_id, action_type="approve_content").one()
        a.payload = {**a.payload, "draft": draft}
        db.commit()
    finally:
        db.close()
    r2 = client.post(f"/api/projects/{pid}/page-optimizer/{wf_id}/revalidate", headers=h).json()
    assert "C.fact_needed" in r2["fixed_since_last_check"] and r2["versions"] == 3
    runs = client.get(f"/api/projects/{pid}/page-optimizer/runs", headers=h).json()
    assert runs[0]["id"] == wf_id and runs[0]["report_id"]
    other = register(client, "pageopt-other@example.com")
    assert client.get(f"/api/projects/{pid}/page-optimizer/{wf_id}/report", headers=other).status_code in (403, 404)


def test_no_false_positives_from_a_real_service_page():
    """Found on a real page: 'Best for:' labels are not claims, 'hours 3.5' is not a price, a WordPress date plus
    Service schema is still a service page, and a phone kept in another format is not 'lost'."""
    html = """<html><head><script type="application/ld+json">{"@type": ["Article", "Service"]}</script></head><body>
    <time>2026-01-01</time><h1>Family desert safari Dubai</h1><p>A family desert safari Dubai trip is an evening in the dunes.
    Best for: families with toddlers. The best time to go is winter. Trip about 3.5 hours 3.5 in total.
    We are the best safari company in Dubai. Classic AED 98 per person.</p><a href="https://wa.me/971545894902">Book</a></body></html>"""
    p = po.analyse_page("https://s.example/family-desert-safari-dubai/", html, "family desert safari dubai")
    assert p["page_type"] == "service / landing page"
    assert p["claims_to_verify"] == ["We are the best safari company in Dubai."]
    assert all("rs 3.5" not in x.lower() for x in p["conversion"]["prices"]) and p["conversion"]["prices"] == ["AED 98"]
    facts = po._facts_from_original("Call +971 54 589 4902 today. Classic AED 98.")
    assert po._kept("+971 54 589 4902", "", "971545894902") and "AED 98" in facts
    intent = po.page_intent({"search_intent": {"primary": "not available"}},
                            {"keyword": "family desert safari dubai", "page": {"page_type": p["page_type"]}})
    assert intent["primary"] == "commercial" and "no search results" in intent["basis"]
    assert po.page_intent({}, {"keyword": "how to dress for a safari", "page": {"page_type": "x"}})["primary"] == "informational"


def test_keyword_map_needs_the_phrase_or_its_words_together():
    d = _draft(body_markdown="## Prices\n\nDesert trips start low.\n\n## Kids\n\nA safari with kids in Dubai is gentle.\n")
    m = {k["term"]: k for k in po.keyword_map("desert safari dubai", ["safari with kids"], [], d)}
    assert m["safari with kids"]["exact_in"] == ["Kids"]
    assert "Prices" not in m["desert safari dubai"]["sections"]  # 'desert' alone is not the keyword


def test_prices_with_thousand_separators_and_ordinary_best_are_handled():
    from app.agents.content_pipeline import unapproved_prices
    assert unapproved_prices("The VIP trip is AED 1,149.", "Private 4x4 AED 1149 per car") == "The VIP trip is AED 1,149."
    assert "FACT NEEDED" in unapproved_prices("Only AED 999.", "Private 4x4 AED 1149 per car")
    html = ("<html><body><h1>Safari</h1><p>Dune bashing and camel rides are best for kids aged 4 and over. "
            "This is the best moment for a photo. Our camp is the best in Dubai. Private 4x4 from AED 1,149 per car.</p>"
            "<a href='tel:+971500000000'>Call</a></body></html>")
    p = po.analyse_page("https://s.example/private/", html, "private safari")
    assert p["claims_to_verify"] == ["Our camp is the best in Dubai."]
    assert p["conversion"]["prices"] == ["AED 1,149"] and "Private 4x4 from AED 1,149" in p["conversion"]["price_context"][0]


def test_the_pages_own_whatsapp_link_counts_as_sourced():
    d = _draft(body_markdown="## Book\n\nMessage us on [WhatsApp](https://wa.me/971500000000).\n")
    links = po.check_links(d, "https://safari.example", {}, status_of=lambda u: 200, known=["https://wa.me/971500000000"])
    assert links["links"][0]["from_research"] and not links["unsourced_external"]
    assert not po.CLAIM_RE.search("Book early to lock in the lowest price.")
