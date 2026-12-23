"""Phase 0: organisations, roles and strict tenant isolation."""
import re

from sqlalchemy import create_engine, text

from app.main import app

from .conftest import register

ID_PARAM = re.compile(r"\{(\w+)\}")


def _setup(client):
    owner = register(client, "t-owner@example.com")
    stranger = register(client, "t-stranger@example.com")
    pid = client.post("/api/projects", headers=owner, json={"project_name": "Private", "niche": "dentist"}).json()["id"]
    cid = client.post(f"/api/projects/{pid}/contacts", headers=owner,
                      json={"name": "A", "email": "a@x.com", "email_consent": True, "consent_source": "form"}).json()["id"]
    return owner, stranger, pid, cid


def test_every_project_route_hides_foreign_data(client):
    """Route sweep: a user from another organisation gets 404 (or a validation error) on EVERY route that
    takes a project / contact / approval / page / task id — never data, never a 500."""
    owner, stranger, pid, cid = _setup(client)
    lead = client.post(f"/api/projects/{pid}/leads", headers=owner, json={"name": "Prospect", "website": "https://p.com"}).json()["id"]
    from app.db import SessionLocal
    from app.models import AgentResult, Task
    with SessionLocal() as db:  # the owner's content brief: a stranger must not be able to download it
        t = Task(project_id=pid, task_type="content_brief", agent_name="Human-Written Content Agent", status="completed", input={})
        db.add(t)
        db.flush()
        brief = AgentResult(task_id=t.id, project_id=pid, agent_name="Human-Written Content Agent", result_type="content_brief",
                            data_label="ai", source="test", output={"title": "Private brief", "draft_markdown": "secret"})
        db.add(brief)
        db.commit()
        result_id = brief.id
        from app.models import LocalAudit, Project
        audit = LocalAudit(user_id=db.get(Project, pid).user_id, business_name="Private shop", website="https://p.com",
                           status="done", inputs={"gbp_name": "Private shop"}, result={"overall": {"score": 50}})
        db.add(audit)
        db.commit()
        audit_id = audit.id
        from app.models import HuntCampaign, OutreachMessage
        camp = HuntCampaign(project_id=pid, user_id=db.get(Project, pid).user_id, prompt="Find 5 plumbers in Lahore",
                            intent="find", plan={"ready": True, "parsed": {}}, status="awaiting_approval")
        msg = OutreachMessage(project_id=pid, lead_id=lead, body="Private draft")
        db.add_all([camp, msg])
        db.commit()
        camp_id, msg_id = camp.id, msg.id
        po = Task(project_id=pid, task_type="page_optimization", agent_name="Main Orchestrator", status="completed",
                  input={"rewrite_url": "https://p.com/private", "keyword": "secret"})
        db.add(po)
        db.commit()
        po_id = po.id
    ids = {"project_id": pid, "contact_id": cid, "approval_id": 1, "page_id": 1, "task_id": 1, "slug": "home",
           "lead_id": lead, "n": 0, "item_id": 1, "result_id": result_id,
           "audit_id": audit_id, "section": "pagespeed", "cid": camp_id, "mid": msg_id, "action": "approve",
           "list_id": 1, "workflow_id": po_id}
    checked = 0
    for path, ops in app.openapi()["paths"].items():
        params = ID_PARAM.findall(path)
        if not params or path.startswith(("/api/orgs", "/api/connections")):  # act on the caller's own workspace
            continue
        if path.startswith("/api/ceo"):  # platform-owner only (403 for everyone else): test_ceo_readonly.py
            continue
        if not set(params) <= set(ids):
            raise AssertionError(f"New id parameter in {path}: add it to this test")
        url = ID_PARAM.sub(lambda m: str(ids[m.group(1)]), path)
        for method in ops:
            r = client.request(method.upper(), url, headers=stranger, json={})
            assert r.status_code in (404, 422), f"{method} {path} -> {r.status_code}: {r.text[:200]}"
            checked += 1
    assert checked >= 25
    # And the stranger's lists stay empty.
    assert client.get("/api/projects", headers=stranger).json() == []
    assert client.get("/api/dashboard", headers=stranger).json()["totals"]["projects"] == 0


def test_team_members_and_roles(client):
    owner = register(client, "agency-owner@example.com")
    viewer = register(client, "client-viewer@example.com")
    teammate = register(client, "teammate@example.com")
    org = client.get("/api/orgs", headers=owner).json()[0]
    assert org["role"] == "owner"
    pid = client.post("/api/projects", headers=owner, json={"project_name": "Client site"}).json()["id"]

    assert client.post(f"/api/orgs/{org['id']}/members", headers=owner,
                       json={"email": "nobody@example.com"}).status_code == 404
    assert client.post(f"/api/orgs/{org['id']}/members", headers=owner,
                       json={"email": "client-viewer@example.com", "role": "client_viewer"}).status_code == 201
    assert client.post(f"/api/orgs/{org['id']}/members", headers=owner,
                       json={"email": "teammate@example.com", "role": "member"}).status_code == 201
    assert client.post(f"/api/orgs/{org['id']}/members", headers=owner,
                       json={"email": "teammate@example.com"}).status_code == 409
    assert client.post(f"/api/orgs/{org['id']}/members", headers=owner,
                       json={"email": "x@example.com", "role": "god"}).status_code == 422

    h_org = {"X-Org-Id": str(org["id"])}
    # Viewer: can read the project, cannot change anything.
    assert client.get(f"/api/projects/{pid}", headers=viewer).status_code == 200
    assert client.get("/api/projects", headers={**viewer, **h_org}).json()[0]["id"] == pid
    assert client.put(f"/api/projects/{pid}", headers=viewer, json={"project_name": "Hacked"}).status_code == 403
    assert client.post(f"/api/projects/{pid}/workflows", headers=viewer, json={"workflow": "roadmap"}).status_code == 403
    assert client.post("/api/projects", headers={**viewer, **h_org}, json={"project_name": "X"}).status_code == 403
    # Member: can work on projects, cannot manage the team.
    assert client.put(f"/api/projects/{pid}", headers=teammate, json={"project_name": "Renamed"}).status_code == 200
    assert client.post(f"/api/orgs/{org['id']}/members", headers=teammate,
                       json={"email": "client-viewer@example.com"}).status_code == 403
    # Members list, role change, last-owner protection.
    members = client.get(f"/api/orgs/{org['id']}/members", headers=viewer).json()
    assert {m["role"] for m in members} == {"owner", "client_viewer", "member"}
    owner_id = next(m["user_id"] for m in members if m["role"] == "owner")
    assert client.patch(f"/api/orgs/{org['id']}/members/{owner_id}", headers=owner,
                        json={"role": "admin"}).status_code == 409
    assert client.delete(f"/api/orgs/{org['id']}/members/{owner_id}", headers=owner).status_code == 409
    viewer_id = next(m["user_id"] for m in members if m["role"] == "client_viewer")
    assert client.delete(f"/api/orgs/{org['id']}/members/{viewer_id}", headers=owner).status_code == 204
    assert client.get(f"/api/projects/{pid}", headers=viewer).status_code == 404
    # Another organisation the stranger cannot see.
    assert client.get(f"/api/orgs/{org['id']}/members", headers=register(client, "z@example.com")).status_code == 404


def test_owner_cannot_delete_account_leaving_org_without_owner(client):
    owner = register(client, "solo-owner@example.com")
    register(client, "helper@example.com")
    org = client.get("/api/orgs", headers=owner).json()[0]
    client.post(f"/api/orgs/{org['id']}/members", headers=owner, json={"email": "helper@example.com"})
    assert client.delete("/api/auth/me", headers=owner).status_code == 409


def test_migration_moves_old_projects_into_personal_orgs(tmp_path):
    """An old database (projects without org_id, no organisations) is upgraded in place."""
    from app.migrations import run_migrations
    url = f"sqlite:///{tmp_path}/old.db"
    eng = create_engine(url)
    with eng.begin() as c:
        c.execute(text("CREATE TABLE users (id INTEGER PRIMARY KEY, name VARCHAR(120), email VARCHAR(255), "
                       "password_hash VARCHAR(255), is_admin BOOLEAN, created_at DATETIME)"))
        c.execute(text("CREATE TABLE projects (id INTEGER PRIMARY KEY, user_id INTEGER, project_name VARCHAR(200), "
                       "business_name VARCHAR(200), niche VARCHAR(200), target_country VARCHAR(100), "
                       "main_keyword VARCHAR(200), services JSON, audience TEXT, description TEXT, "
                       "website_url VARCHAR(500), created_at DATETIME)"))
        c.execute(text("INSERT INTO users VALUES (1, 'Old', 'old@example.com', 'x', 0, '2026-01-01')"))
        c.execute(text("INSERT INTO projects (id, user_id, project_name) VALUES (7, 1, 'Legacy')"))
    from app.db import Base
    Base.metadata.create_all(bind=eng)  # what startup does: new tables only
    assert run_migrations(eng) == [1, 2, 3, 4, 5, 6]
    assert run_migrations(eng) == []  # idempotent
    with eng.begin() as c:
        org_id = c.execute(text("SELECT org_id FROM projects WHERE id = 7")).scalar()
        role = c.execute(text("SELECT role FROM memberships WHERE user_id = 1 AND org_id = :o"), {"o": org_id}).scalar()
    assert org_id and role == "owner"
