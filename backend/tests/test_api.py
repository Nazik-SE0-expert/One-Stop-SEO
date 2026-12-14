"""Functional tests mapped to report Section 6.4 test cases."""
import time

from app.db import SessionLocal
from app.models import Approval, GeneratedPage, Task
from app.services.heuristics import backlink_score, classify_intent, cluster_keywords

from .conftest import register


def wait_for(client, headers, pid, task_id, timeout=60):
    end = time.time() + timeout
    while time.time() < end:
        tasks = client.get(f"/api/projects/{pid}/tasks", headers=headers).json()
        t = next(t for t in tasks if t["id"] == task_id)
        if t["status"] in ("completed", "failed", "awaiting_approval"):
            return t, tasks
        time.sleep(0.3)
    raise AssertionError("workflow did not finish")


def test_tc01_registration(client):
    register(client, "a@example.com")
    dup = client.post("/api/auth/register", json={"name": "A", "email": "a@example.com", "password": "password123"})
    assert dup.status_code == 409
    bad = client.post("/api/auth/register", json={"name": "A", "email": "not-an-email", "password": "password123"})
    assert bad.status_code == 422
    short = client.post("/api/auth/register", json={"name": "A", "email": "b@example.com", "password": "short"})
    assert short.status_code == 422
    login = client.post("/api/auth/login", data={"username": "a@example.com", "password": "wrong-password"})
    assert login.status_code == 401


def test_tc02_projects_and_isolation(client):
    h1 = register(client, "owner@example.com")
    h2 = register(client, "other@example.com")
    r = client.post("/api/projects", headers=h1, json={"project_name": "Shop", "niche": "plumbing"})
    assert r.status_code == 201
    pid = r.json()["id"]
    upd = client.put(f"/api/projects/{pid}", headers=h1, json={"project_name": "Shop 2", "niche": "plumbing"})
    assert upd.json()["project_name"] == "Shop 2"
    # Security test: another user cannot open this project.
    assert client.get(f"/api/projects/{pid}", headers=h2).status_code == 404
    assert client.get(f"/api/projects/{pid}/audit", headers=h2).status_code == 404
    assert client.get(f"/api/projects/{pid}").status_code == 401


def test_tc04_audit_workflow(client, seeded_site):
    h = register(client, "audit@example.com")
    pid = client.post("/api/projects", headers=h, json={"project_name": "Seeded", "website_url": seeded_site}).json()["id"]
    task = client.post(f"/api/projects/{pid}/workflows", headers=h, json={"workflow": "site_audit"}).json()
    t, tasks = wait_for(client, h, pid, task["id"])
    assert t["status"] == "completed", t
    steps = [s for s in tasks if s["parent_id"] == task["id"]]
    assert [s["agent_name"] for s in steps] == ["Website Audit Agent"]
    audit = client.get(f"/api/projects/{pid}/audit", headers=h).json()
    assert any(i["issue_type"] == "missing_title" for i in audit["issues"])
    results = client.get(f"/api/projects/{pid}/results?result_type=audit_summary", headers=h).json()
    assert results[0]["data_label"] == "measured"

    # Roadmap without an AI model falls back to the rule-based planner, labelled as such.
    task = client.post(f"/api/projects/{pid}/workflows", headers=h, json={"workflow": "roadmap"}).json()
    t, _ = wait_for(client, h, pid, task["id"])
    assert t["status"] == "completed", t
    roadmap = client.get(f"/api/projects/{pid}/results?result_type=roadmap", headers=h).json()[0]
    assert roadmap["data_label"] == "heuristic"
    assert roadmap["output"]["days_30"]

    report = client.get(f"/api/projects/{pid}/report", headers=h)
    assert report.status_code == 200 and "Website audit" in report.text


def test_ai_workflow_fails_clearly_without_model(client):
    h = register(client, "noai@example.com")
    pid = client.post("/api/projects", headers=h, json={"project_name": "X", "niche": "bakery"}).json()["id"]
    task = client.post(f"/api/projects/{pid}/workflows", headers=h, json={"workflow": "keyword_research"}).json()
    t, tasks = wait_for(client, h, pid, task["id"])
    assert t["status"] == "failed"
    step = next(s for s in tasks if s["parent_id"] == task["id"])
    assert "Neither is configured" in step["error"]


def _project_with_page_change(client, email):
    h = register(client, email)
    pid = client.post("/api/projects", headers=h, json={"project_name": "Site", "business_name": "Acme"}).json()["id"]
    db = SessionLocal()
    wf = Task(project_id=pid, task_type="onpage_optimization", status="awaiting_approval")
    db.add(wf)
    db.flush()
    db.add(GeneratedPage(project_id=pid, slug="index", title="Old title", h1="Welcome", meta_description="d",
                         sections=[{"heading": "Intro", "body": "Hello"}]))
    ap = Approval(project_id=pid, task_id=wf.id, action_type="update_page_field", target="index", field="title",
                  current_value="Old title", proposed_value="New Better Title", reason="test")
    db.add(ap)
    db.commit()
    ids = ap.id, wf.id
    db.close()
    return h, pid, ids


def test_tc10_rejected_change_is_not_applied(client):
    h, pid, (aid, wfid) = _project_with_page_change(client, "reject@example.com")
    r = client.post(f"/api/approvals/{aid}/decision", headers=h, json={"decision": "rejected"})
    assert r.json()["decision"] == "rejected" and r.json()["execution_status"] == ""
    pages = client.get(f"/api/projects/{pid}/site/pages", headers=h).json()
    assert pages[0]["title"] == "Old title"
    t = next(t for t in client.get(f"/api/projects/{pid}/tasks", headers=h).json() if t["id"] == wfid)
    assert t["status"] == "completed"


def test_tc16_approved_change_applied_validated_and_rolled_back(client):
    h, pid, (aid, _) = _project_with_page_change(client, "approve@example.com")
    r = client.post(f"/api/approvals/{aid}/decision", headers=h, json={"decision": "approved"}).json()
    assert r["execution_status"] == "applied", r
    assert client.get(f"/api/projects/{pid}/site/pages", headers=h).json()[0]["title"] == "New Better Title"
    html = client.get(f"/api/projects/{pid}/site/preview/index", headers=h).text
    assert "<title>New Better Title</title>" in html
    # Decided items cannot be decided twice.
    assert client.post(f"/api/approvals/{aid}/decision", headers=h, json={"decision": "approved"}).status_code == 409
    rb = client.post(f"/api/approvals/{aid}/rollback", headers=h).json()
    assert rb["execution_status"] == "rolled_back"
    assert client.get(f"/api/projects/{pid}/site/pages", headers=h).json()[0]["title"] == "Old title"
    z = client.get(f"/api/projects/{pid}/site/export", headers=h)
    assert z.status_code == 200 and z.content[:2] == b"PK"


def test_backlink_score_handles_missing_factors():
    full = backlink_score({"R": 100, "C": 100, "T": 100, "Q": 100, "O": 100, "I": 100})
    assert full["score"] == 100 and full["unavailable"] == []
    partial = backlink_score({"R": 50, "C": None, "T": None, "Q": 100, "O": 100, "I": 100})
    # (0.3*50 + 0.15*100 + 0.1*100 + 0.1*100) / 0.65 = 76.9
    assert partial["score"] == 76.9 and set(partial["unavailable"]) == {"C", "T"}
    assert backlink_score({k: None for k in "RCTQOI"})["score"] is None


def test_intent_and_clusters():
    assert classify_intent("buy running shoes") == "transactional"
    assert classify_intent("best running shoes 2026") == "commercial"
    assert classify_intent("how to clean running shoes") == "informational"
    assert classify_intent("acme shoes login", ["acme"]) == "navigational"
    c = cluster_keywords(["plumber lahore price", "plumber price list", "emergency plumber"], "plumber")
    assert c["plumber lahore price"] == c["plumber price list"] == "price"


def test_contacts_consent(client):
    h = register(client, "mkt@example.com")
    pid = client.post("/api/projects", headers=h, json={"project_name": "M"}).json()["id"]
    csv_data = "name,email,phone,email_consent,whatsapp_consent\nAli,ali@x.com,+92300,yes,no\nSara,sara@x.com,,no,no\n"
    r = client.post(f"/api/projects/{pid}/contacts/import", headers=h, files={"file": ("c.csv", csv_data, "text/csv")})
    assert r.json()["imported"] == 2
    from app.agents.marketing import eligible_contacts
    db = SessionLocal()
    assert [c.name for c in eligible_contacts(db, pid, "email")] == ["Ali"]
    assert eligible_contacts(db, pid, "whatsapp") == []
    db.close()
