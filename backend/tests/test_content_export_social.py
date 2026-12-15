"""M3: content exports (Markdown, HTML, DOCX), social assets, originality and the extended score."""
import io
import json
import zipfile

from app.db import SessionLocal
from app.models import Approval, Task
from app.services import content_checks, content_export, llm

from .conftest import register

DRAFT = {
    "title_tag": "Desert Safari Dubai Prices 2026 | Example", "meta_description": "What a desert safari costs & why.",
    "h1": "Desert Safari Dubai Prices", "direct_answer": "A shared evening safari usually includes dune bashing.",
    "body_markdown": ("## What is included?\n\nDune bashing, **camel rides** and a [BBQ dinner](https://example.com/bbq).\n\n"
                      "- Hotel pickup\n- Sandboarding\n\n1. Book\n2. Ride\n\n"
                      "| Tour | Includes |\n|---|---|\n| Evening | Dinner |\n| Morning | Quad bike |\n\n"
                      "### Is it safe?\n\nYes <script>alert(1)</script> with trained drivers."),
    "faq": [{"q": "How long is it?", "a": "About six hours."}],
    "schema_jsonld": '{"@context": "https://schema.org", "@type": "Article"}',
}


def test_markdown_html_and_docx_exports():
    md = content_export.to_markdown(DRAFT)
    assert md.startswith("# Desert Safari Dubai Prices") and "### How long is it?" in md
    html = content_export.to_html(DRAFT)
    assert "<title>Desert Safari Dubai Prices 2026 | Example</title>" in html
    assert '<a href="https://example.com/bbq">BBQ dinner</a>' in html and "<strong>camel rides</strong>" in html
    assert "<ul><li>Hotel pickup</li>" in html and "<ol><li>Book</li>" in html
    assert "<th>Tour</th>" in html and "<td>Quad bike</td>" in html
    assert "<script>alert(1)</script>" not in html and "&lt;script&gt;" in html  # article text is escaped
    assert 'property="og:title"' in html and 'name="twitter:card"' in html and "application/ld+json" in html
    assert "&amp; why" in html  # attribute escaped
    docx = content_export.to_docx(DRAFT)
    xml = zipfile.ZipFile(io.BytesIO(docx)).read("word/document.xml").decode()
    assert "Desert Safari Dubai Prices" in xml and "Quad bike" in xml and "Heading" in xml


def test_originality_uses_competitor_fingerprints():
    competitor = "Dune bashing camel rides and a BBQ dinner under the stars in the Dubai desert. " * 20
    own = ("Our guides plan each evening around your hotel, the weather and how adventurous your group feels, "
           "so families and thrill seekers both enjoy the dunes at their own pace and budget. ") * 8
    research = {"top_pages": [{"url": "https://rival.example/safari", "fingerprint": content_checks.fingerprint(competitor)}]}
    copied = content_checks.originality({"body_markdown": competitor}, research)
    fresh = content_checks.originality({"body_markdown": own}, research)
    assert copied["max_share"] > 0.9 and copied["url"] == "https://rival.example/safari"
    assert fresh["max_share"] < 0.05
    assert content_checks.originality({"body_markdown": own}, {"top_pages": []}) is None
    score = content_checks.content_score({"body_markdown": own, "internal_links_source": {"website": "https://me.example"}},
                                         research, [{"name": "author_byline", "status": "pass"}])
    names = {p["name"] for p in score["parts"]}
    assert {"Readability", "Internal links", "E-E-A-T signals", "Originality"} <= names


def _approval(client, email):
    h = register(client, email)
    pid = client.post("/api/projects", headers=h, json={"project_name": "Export"}).json()["id"]
    db = SessionLocal()
    t = Task(project_id=pid, task_type="content_research_write", status="awaiting_approval")
    db.add(t)
    db.commit()
    a = Approval(project_id=pid, task_id=t.id, action_type="approve_content", target="desert safari",
                 payload={"draft": DRAFT, "checks": {}, "label": {}})
    db.add(a)
    db.commit()
    return h, a.id


def test_export_endpoints_and_isolation(client):
    h, aid = _approval(client, "export@example.com")
    r = client.get(f"/api/approvals/{aid}/export?format=docx", headers=h)
    assert r.status_code == 200 and r.content[:2] == b"PK"
    assert 'filename="desert-safari-dubai-prices.docx"' in r.headers["content-disposition"]
    assert client.get(f"/api/approvals/{aid}/export?format=md", headers=h).text.startswith("# Desert")
    assert "<article>" in client.get(f"/api/approvals/{aid}/export", headers=h).text
    assert client.get(f"/api/approvals/{aid}/export?format=pdf", headers=h).status_code == 422
    other = register(client, "export-other@example.com")
    assert client.get(f"/api/approvals/{aid}/export", headers=other).status_code == 404


def test_social_assets_with_fake_model(client, monkeypatch):
    h, aid = _approval(client, "social@example.com")
    monkeypatch.setattr(llm.settings, "llm_provider", "none")
    assert client.post(f"/api/approvals/{aid}/social", headers=h).status_code == 503  # no model: honest error
    monkeypatch.setattr(llm.settings, "llm_provider", "anthropic")
    monkeypatch.setattr(llm.settings, "anthropic_api_key", "test-key")
    seen = {}

    def fake_call(system, prompt, max_tokens):
        seen["prompt"] = prompt
        return json.dumps({"facebook_post": "Ever tried dune bashing? Book now. #Dubai",
                           "x_thread": ["Desert safari prices, explained 🧵", "Read more: {URL}"],
                           "linkedin_post": "What tourists pay for a desert safari...",
                           "youtube": {"title": "Desert Safari Dubai Prices", "description": "...", "tags": ["dubai"],
                                       "script_outline": ["Hook"], "shorts_ideas": ["Dune bashing in 30s"]}})
    monkeypatch.setattr(llm, "_call_anthropic", fake_call)
    r = client.post(f"/api/approvals/{aid}/social", headers=h)
    assert r.status_code == 200, r.text
    out = r.json()
    assert out["label"] == "ai" and len(out["x_thread"]) == 2 and 'og:title' in out["og_twitter_tags"]
    assert "Never invent statistics" in seen["prompt"] and "camel rides" in seen["prompt"]
    stored = client.get(f"/api/projects/{SessionLocal().get(Approval, aid).project_id}/approvals", headers=h).json()
    assert stored[0]["payload"]["social"]["facebook_post"].startswith("Ever tried")
