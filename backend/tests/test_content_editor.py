"""Content Writer engine: competitor term ranges, entities, live analysis, editor endpoints, outline reuse."""
from app.agents import content_pipeline as cp
from app.db import SessionLocal
from app.models import AgentResult, Approval, Task
from app.services import content_editor as ce

from .conftest import register

FILLER = " ".join(["Visitors enjoy the evening programme with dinner and music under the stars."] * 20)
TEXTS = {
    "https://a.example/": "Desert safari Dubai with dune bashing and camel ride. The Al Marmoom reserve hosts the "
                          "desert safari Dubai tours. Dune bashing lasts 30 minutes. " + FILLER,
    "https://b.example/": "Book a desert safari Dubai package. Dune bashing, camel ride and sandboarding near Al Marmoom. "
                          "Dune bashing is optional. Camel ride at sunset. " + FILLER,
    "https://c.example/": "Our desert safari Dubai includes dune bashing and a camel ride. Al Marmoom conservation area. "
                          + FILLER,
}
TOP = [{"url": u, "rank": n + 1, "title": f"Safari {n}", "h1": [f"Desert safari {n}"], "h2": ["Prices", "What to wear"],
        "h3": [], "word_count": 260, "lists_tables": {"lists": 1, "tables": 0}} for n, u in enumerate(TEXTS)]
RESEARCH = {"keyword": "desert safari dubai", "country": "UAE", "top_pages": TOP,
            "faqs": [{"question": "How long does dune bashing last?"}, {"question": "What should I wear on a desert safari?"}],
            "common_headings": [{"topic": "prices"}, {"topic": "what to wear"}],
            "site_pages": {"pages": [{"url": "https://me.example/camel-ride-tours", "title": "Camel ride tours at sunset",
                                      "h1": ["Camel ride tours at sunset"]}]}}


def test_competitor_terms_ranges_and_entities():
    tr = ce.competitor_terms(TEXTS, "desert safari dubai", 1000)
    assert tr["status"] == "ok" and tr["pages"] == 3
    terms = {t["term"]: t for t in tr["terms"]}
    assert "dune bashing" in terms and terms["dune bashing"]["pages"] == 3
    assert 1 <= terms["dune bashing"]["min"] <= terms["dune bashing"]["max"]
    assert "the" not in terms and "and" not in terms  # stop words ignored
    assert ce.competitor_terms({"https://a.example/": TEXTS["https://a.example/"]}, "x", 1000)["status"] == "insufficient"
    names = [e["name"] for e in ce.candidate_entities(TEXTS, "desert safari dubai")]
    assert "Al Marmoom" in names


def test_analyze_scores_alerts_and_links():
    pre = ce.prepare("desert safari dubai", RESEARCH, TEXTS, [], 600)
    assert len(pre["competitors"]) == 3 and pre["average"] is not None
    thin = ce.analyze("# Safari\n\nHello there.", "desert safari dubai", RESEARCH, pre)
    good_md = ("# Desert safari Dubai guide\n\nA desert safari Dubai trip is an evening tour with dune bashing and a camel ride.\n\n"
               "## Prices\n\nDune bashing and a camel ride near Al Marmoom. [Camel ride tours](https://me.example/camel-ride-tours)\n\n"
               "## What to wear\n\n- Light clothes\n- Closed shoes\n\n| Item | Note |\n|---|---|\n| Hat | Sun |\n\n"
               "## FAQ\n\n### How long does dune bashing last?\n\nAbout 30 minutes of dune bashing.\n\n" + FILLER)
    good = ce.analyze(good_md, "desert safari dubai", RESEARCH, pre, RESEARCH["site_pages"]["pages"])
    assert good["scores"]["content"] > thin["scores"]["content"]
    assert good["keyword"]["placement"]["h1"] and good["keyword"]["placement"]["first_100_words"]
    assert any(q["covered"] for q in good["questions"])
    assert any(e["name"] == "Al Marmoom" and e["present"] for e in good["entities"])
    assert good["internal_links"] and good["internal_links"][0]["linked"]
    assert {p["name"] for p in good["scores"]["seo_parts"]} >= {"Term coverage", "Keyword placement"}
    stuffed = ce.analyze("# desert safari dubai\n\n" + "desert safari dubai " * 40, "desert safari dubai", RESEARCH, pre)
    assert any("density" in a for a in stuffed["alerts"])
    # excluding a competitor changes what the analysis is based on
    pre2 = ce.prepare("desert safari dubai", RESEARCH, TEXTS, ["https://c.example/"], 600)
    assert len(pre2["competitors"]) == 2 and pre2["tr"]["pages"] == 2


def _draft(client, email):
    h = register(client, email)
    pid = client.post("/api/projects/default", headers=h).json()["id"]
    db = SessionLocal()
    wf = Task(project_id=pid, task_type="content_research_write", status="awaiting_approval",
              input={"keyword": "desert safari dubai", "min_words": 500, "max_words": 700})
    db.add(wf)
    db.commit()
    step = Task(project_id=pid, parent_id=wf.id, task_type="content_research_write", agent_name="Content Research Agent",
                status="completed")
    db.add(step)
    db.commit()
    db.add_all([AgentResult(task_id=step.id, project_id=pid, agent_name="r", result_type="content_research",
                            data_label="provider", output=RESEARCH),
                AgentResult(task_id=step.id, project_id=pid, agent_name="r", result_type="content_research_raw",
                            data_label="provider", output={"top_pages_text": TEXTS}),
                AgentResult(task_id=step.id, project_id=pid, agent_name="a", result_type="research_analysis",
                            data_label="heuristic", output={"analysis": {"recommended_outline": {"h1": "X", "h2": ["A"]}}})])
    a = Approval(project_id=pid, task_id=wf.id, action_type="approve_content", target="desert safari dubai",
                 payload={"draft": {"h1": "Desert safari Dubai", "title_tag": "T", "body_markdown": "## Prices\n\nText."}})
    db.add(a)
    db.commit()
    ids = (pid, wf.id, a.id)
    db.close()
    return h, ids


def test_editor_endpoints_versions_and_pdf(client):
    h, (pid, wid, aid) = _draft(client, "editor1@example.com")
    st = client.get(f"/api/approvals/{aid}/editor", headers=h).json()
    assert st["markdown"].startswith("# Desert safari Dubai") and st["keyword"] == "desert safari dubai"
    out = client.post(f"/api/approvals/{aid}/analyze", headers=h, json={"markdown": st["markdown"], "excluded": []}).json()
    assert out["research"]["pages_analysed"] == 3 and out["scores"]["content"] is not None and out["terms"]
    ex = client.post(f"/api/approvals/{aid}/analyze", headers=h,
                     json={"markdown": st["markdown"], "excluded": ["https://a.example/"]}).json()
    assert ex["excluded"] == ["https://a.example/"] and len(ex["competitors"]) == 2
    assert client.get(f"/api/approvals/{aid}/editor", headers=h).json()["excluded"] == ["https://a.example/"]
    client.post(f"/api/approvals/{aid}/analyze", headers=h, json={"markdown": st["markdown"], "excluded": []})  # cached set
    assert client.get(f"/api/approvals/{aid}/editor", headers=h).json()["excluded"] == []
    assert client.put(f"/api/approvals/{aid}/markdown", headers=h, json={"markdown": "# New title\n\n## Prices\n\nMore text."}).json()["versions"] == 1
    assert client.get(f"/api/approvals/{aid}/editor", headers=h).json()["markdown"].startswith("# New title")
    v = client.get(f"/api/approvals/{aid}/versions", headers=h).json()
    assert v[0]["h1"] == "Desert safari Dubai"
    assert client.post(f"/api/approvals/{aid}/versions/0/restore", headers=h).json()["markdown"].startswith("# Desert safari Dubai")
    assert client.get(f"/api/approvals/{aid}/export.pdf", headers=h).content[:5] == b"%PDF-"
    other = register(client, "editor2@example.com")
    assert client.get(f"/api/approvals/{aid}/editor", headers=other).status_code == 404


def test_outline_is_followed_and_research_reused(client):
    h, (pid, wid, aid) = _draft(client, "editor3@example.com")
    outline = {"h1": "My H1", "sections": [{"h2": "Prices and packages", "h3": ["Evening", "Morning"]}, {"h2": "What to wear"}],
               "faq": ["Is it safe?"]}
    a = cp.apply_outline({"recommended_outline": {"h1": "X", "h2": ["A"]}}, outline)
    assert a["recommended_outline"]["h2"] == ["Prices and packages", "What to wear"] and a["recommended_outline"]["h1"] == "My H1"
    assert cp.approved_sections(outline)[0]["h3"] == ["Evening", "Morning"]
    assert cp.approved_sections("nonsense") == []
    from app.agents import orchestrator
    t = client.post(f"/api/projects/{pid}/workflows", headers=h, json={"workflow": "content_research_write", "inputs": {
        "keyword": "desert safari dubai", "reuse_research_from": wid, "outline": outline, "brief_only": True}}).json()
    orchestrator.run_workflow(t["id"])
    db = SessionLocal()
    steps = {s.agent_name: s for s in db.query(Task).filter(Task.parent_id == t["id"])}
    research = db.query(AgentResult).filter(AgentResult.task_id == steps["Content Research Agent"].id,
                                            AgentResult.result_type == "content_research").one()
    assert research.output["keyword"] == "desert safari dubai" and f"#{wid}" in research.source
    assert "Reused" in steps["Content Analyst Agent"].error
    assert db.get(Task, t["id"]).input["outline"]["sections"][0] == {"h2": "Prices and packages", "h3": ["Evening", "Morning"]}
    db.close()
    # the editor's "write from this outline" copies the reviewed run's settings and adds the outline
    r = client.post("/api/content/write-from-outline", headers=h, json={"task_id": wid, "outline": outline})
    assert r.status_code == 202, r.text
    new = SessionLocal().get(Task, r.json()["id"])
    assert new.input["reuse_research_from"] == wid and new.input["outline"]["h1"] == "My H1" and not new.input.get("brief_only")
    assert client.post("/api/content/write-from-outline", headers=h, json={"task_id": wid, "outline": {"sections": []}}).status_code == 400


def test_auto_optimize_inserts_under_existing_headings(client, monkeypatch):
    from app.services import llm
    monkeypatch.setattr(llm.settings, "llm_provider", "anthropic")
    monkeypatch.setattr(llm.settings, "anthropic_api_key", "test-key")
    monkeypatch.setattr(llm, "_call_anthropic", lambda s, p, m: '{"additions": [{"after_heading": "Prices", "text": '
                        '"Most tours include dune bashing.", "covers": "dune bashing"}, {"after_heading": "Nope", "text": "x"}]}')
    h, (pid, wid, aid) = _draft(client, "editor4@example.com")
    md = client.get(f"/api/approvals/{aid}/editor", headers=h).json()["markdown"]
    out = client.post(f"/api/approvals/{aid}/optimize", headers=h, json={"markdown": md}).json()
    assert len(out["applied"]) == 1 and "## Prices\n\nText.\n\nMost tours include dune bashing." in out["markdown"]
    assert client.get(f"/api/approvals/{aid}/versions", headers=h).json()[-1]["note"] == "before Auto-Optimize"
