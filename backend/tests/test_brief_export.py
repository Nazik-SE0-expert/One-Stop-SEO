"""Content brief and draft download: PDF, Word, HTML and Markdown, only for the project's owner."""
from app.db import SessionLocal
from app.models import AgentResult, Task

from .conftest import register

BRIEF = {"topic": "desert safari cost", "title": "How Much Does a Desert Safari Cost in Dubai?",
         "meta_description": "Prices and what is included.", "intent": "informational",
         "related_keywords": ["evening desert safari"], "outline": ["What affects the price", "What is included"],
         "questions": ["Is dinner included?"], "internal_links": ["/evening-safari"],
         "draft_markdown": "# How Much Does a Desert Safari Cost in Dubai?\n\nPrices depend on the trip. [CONFIRM] prices."}


def test_brief_downloads_as_pdf_word_html_and_markdown(client):
    h = register(client, "brief-export@example.com")
    pid = client.post("/api/projects", headers=h, json={"project_name": "Briefs"}).json()["id"]
    with SessionLocal() as db:
        t = Task(project_id=pid, task_type="content_brief", agent_name="Human-Written Content Agent",
                 status="completed", input={})
        db.add(t)
        db.flush()
        r = AgentResult(task_id=t.id, project_id=pid, agent_name="Human-Written Content Agent", result_type="content_brief",
                        data_label="ai", source="test", output=BRIEF)
        db.add(r)
        db.commit()
        rid = r.id
    pdf = client.get(f"/api/results/{rid}/export?format=pdf", headers=h)
    assert pdf.status_code == 200 and pdf.content[:4] == b"%PDF" and pdf.headers["content-type"] == "application/pdf"
    assert 'filename="how-much-does-a-desert-safari-cost-in-dubai.pdf"' in pdf.headers["content-disposition"]
    assert client.get(f"/api/results/{rid}/export?format=docx", headers=h).content[:2] == b"PK"
    md = client.get(f"/api/results/{rid}/export?format=md", headers=h).text
    assert "What affects the price" in md and "Is dinner included?" in md and "Prices depend on the trip" in md
    assert md.count("How Much Does a Desert Safari Cost in Dubai?") == 1  # the draft's own heading is not repeated
    assert "<html" in client.get(f"/api/results/{rid}/export?format=html", headers=h).text.lower()
    other = register(client, "brief-export-other@example.com")
    assert client.get(f"/api/results/{rid}/export?format=pdf", headers=other).status_code in (403, 404)


def test_delete_brief_and_article_owner_only(client):
    from app.models import Approval
    h = register(client, "content-delete@example.com")
    other = register(client, "content-delete-other@example.com")
    pid = client.post("/api/projects", headers=h, json={"project_name": "Delete"}).json()["id"]
    with SessionLocal() as db:
        t = Task(project_id=pid, task_type="content_research_write", agent_name="Main Orchestrator",
                 status="completed", input={})
        db.add(t)
        db.flush()
        brief = AgentResult(task_id=t.id, project_id=pid, agent_name="Human-Written Content Agent",
                            result_type="content_brief", data_label="ai", source="test", output=BRIEF)
        research = AgentResult(task_id=t.id, project_id=pid, agent_name="Content Research Agent",
                               result_type="content_research", data_label="provider", source="test", output={"keyword": "x"})
        draft = Approval(project_id=pid, task_id=t.id, action_type="approve_content", target="desert safari cost",
                         payload={"draft": {"title_tag": "Safari prices", "h1": "Safari prices", "body_markdown": "Text",
                                            "direct_answer": "", "meta_description": "", "faq": []}},
                         decision="approved", execution_status="applied")
        db.add_all([brief, research, draft])
        db.commit()
        bid, aid, rid = brief.id, draft.id, research.id
    assert client.delete(f"/api/results/{bid}", headers=other).status_code == 404  # not the stranger's
    assert client.delete(f"/api/approvals/{aid}/content", headers=other).status_code == 404
    assert client.delete(f"/api/results/{bid}", headers=h).status_code == 204
    assert client.get(f"/api/results/{bid}/export?format=pdf", headers=h).status_code == 404
    assert client.delete(f"/api/approvals/{aid}/content", headers=h).status_code == 204  # approved drafts too
    assert client.get(f"/api/approvals/{aid}/export.pdf", headers=h).status_code == 404
    assert client.delete(f"/api/results/{rid}", headers=h).status_code == 404  # only briefs, never research
    with SessionLocal() as db:
        assert db.get(AgentResult, rid) is not None  # the research the article came from is kept
