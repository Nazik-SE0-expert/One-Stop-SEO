"""Connected flows: a finished Local SEO audit feeds the keyword list and the lead of the same website; a won lead
becomes a client site; opt-in / opt-out reach Contacts; nothing is duplicated; open screens see a new change stamp."""
from app.db import SessionLocal
from app.models import Contact, Lead, LocalAudit, Project, SavedKeyword
from app.services import flows

from .conftest import register


def _project(client, headers, website):
    pid = client.post("/api/projects/default", headers=headers).json()["id"]
    with SessionLocal() as db:
        p = db.get(Project, pid)
        p.website_url = website
        db.commit()
        return pid, p.user_id


def test_local_audit_feeds_keyword_list_and_lead_once(client):
    me = register(client, "flow-audit@example.com")
    pid, uid = _project(client, me, "https://www.shop-flow.example.com/")
    with SessionLocal() as db:
        db.add(Lead(project_id=pid, name="Shop Flow", website="https://shop-flow.example.com", domain="shop-flow.example.com",
                    audit={}, analysis="Website checked."))
        a = LocalAudit(user_id=uid, business_name="Shop Flow", website="https://shop-flow.example.com", status="done", inputs={},
                       result={"overall": {"score": 61}, "audit": {"label": "Partially complete"},
                               "keywords": {"keywords": [
                                   {"keyword": "bakery in lahore", "priority": "High", "intent": "transactional", "landing_page": "https://shop-flow.example.com/"},
                                   {"keyword": "best bakery lahore", "priority": "High", "intent": "commercial", "landing_page": None,
                                    "recommended_page": "/bakery-lahore"},
                                   {"keyword": "history of bread", "priority": "Low", "intent": "informational"}]}})
        db.add(a)
        db.commit()
        aid = a.id
        out = flows.local_audit_done(db, aid)
        assert out["keywords_added"] == 2 and out["projects"] == [pid] and len(out["leads"]) == 1
        assert flows.local_audit_done(db, aid)["keywords_added"] == 0  # idempotent
        saved = db.query(SavedKeyword).filter_by(project_id=pid).all()
        assert {k.phrase for k in saved} == {"bakery in lahore", "best bakery lahore"}
        assert next(k for k in saved if k.phrase == "best bakery lahore").target_url == "/bakery-lahore"
        lead = db.query(Lead).filter_by(project_id=pid).one()
        assert lead.analysis.count("Full Local SEO audit") == 1 and "61/100" in lead.analysis
    kws = client.get(f"/api/projects/{pid}/saved-keywords", headers=me).json()
    assert any(k["note"].startswith("From Local SEO audit") for k in kws)
    conns = {c["id"]: c for c in client.get(f"/api/projects/{pid}/connections", headers=me).json()}
    assert conns["local_audit_keywords"]["runs"] == 2 and conns["local_audit_lead"]["runs"] == 2


def test_won_lead_becomes_a_client_site_and_consent_reaches_contacts(client):
    me = register(client, "flow-lead@example.com")
    pid, _ = _project(client, me, "https://agency.example.com")
    with SessionLocal() as db:
        lead = Lead(project_id=pid, name="Alpha Plumbing", website="https://alpha-plumbing.example.com",
                    domain="alpha-plumbing.example.com", phone="+1 312 555 0100", wa_number="13125550100", audit={})
        db.add(lead)
        db.commit()
        lid = lead.id
    stamp0 = client.get(f"/api/sync/stamp?project_id={pid}", headers=me).json()["stamp"]
    r = client.patch(f"/api/hunt/leads/{lid}", headers=me, json={"stage": "won"}).json()
    new_pid = r["flows"]["project_id"]
    names = {p["project_name"]: p for p in client.get("/api/projects", headers=me).json()}
    assert "Alpha Plumbing" in names and names["Alpha Plumbing"]["id"] == new_pid
    client.patch(f"/api/hunt/leads/{lid}", headers=me, json={"stage": "meeting"})
    again = client.patch(f"/api/hunt/leads/{lid}", headers=me, json={"stage": "won"}).json()["flows"]["project_id"]
    assert again == new_pid and sum(1 for p in client.get("/api/projects", headers=me).json() if p["project_name"] == "Alpha Plumbing") == 1
    assert client.get(f"/api/sync/stamp?project_id={pid}", headers=me).json()["stamp"] != stamp0
    client.patch(f"/api/hunt/leads/{lid}", headers=me, json={"wa_optin": True, "wa_optin_source": "Asked on our site form"})
    with SessionLocal() as db:
        c = db.query(Contact).filter_by(project_id=pid).one()
        assert c.whatsapp_consent and "lead #" in c.consent_source and not c.unsubscribed
    client.patch(f"/api/leads/{lid}", headers=me, json={"do_not_contact": True})  # the old Leads & CRM screen too
    with SessionLocal() as db:
        c = db.query(Contact).filter_by(project_id=pid).one()
        assert c.unsubscribed and not c.whatsapp_consent
    acts = [a["action"] for a in client.get(f"/api/projects/{pid}/hunt/activity", headers=me).json()]
    assert {"flow_lead_won_project", "flow_lead_optin_contact", "flow_lead_optout_contact"} <= set(acts)
    conns = {c["id"]: c["runs"] for c in client.get(f"/api/projects/{pid}/connections", headers=me).json()}
    assert conns["lead_won_project"] >= 1 and conns["lead_optin_contact"] == 1 and conns["lead_optout_contact"] == 1


def test_sync_stamp_hides_foreign_projects(client):
    me, other = register(client, "flow-sync-a@example.com"), register(client, "flow-sync-b@example.com")
    pid, _ = _project(client, me, "")
    a = client.get(f"/api/sync/stamp?project_id={pid}", headers=other)
    assert a.status_code == 200  # a foreign id is ignored, not revealed
    assert client.get(f"/api/projects/{pid}/connections", headers=other).status_code == 404
