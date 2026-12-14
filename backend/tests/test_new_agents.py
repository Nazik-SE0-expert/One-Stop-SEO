"""Orchestrator planning, GEO, Monitoring, Validation and Backlink Checker agents (no AI model needed)."""
from datetime import datetime, timedelta, timezone

from app.agents import monitoring, orchestrator
from app.agents.backlinks import verify_backlink
from app.agents.geo import readiness, readiness_score
from app.agents.validation import readability, text_checks
from app.db import SessionLocal
from app.models import MonitorSchedule, Project, Task
from app.services.crawler import Crawler

from .conftest import register
from .test_api import wait_for


def test_catalog_lists_orchestrator_and_all_agents(client):
    names = [a["name"] for a in client.get("/api/agents").json()]
    assert names[0] == "Main AI Orchestrator"
    for expected in ["Website Design & Development Agent", "Keyword Research Agent", "Competitor Analysis Agent",
                     "Website Audit Agent", "Human-Written Content Agent", "Backlink Checker & Suggestion Agent",
                     "Local SEO Agent", "GEO Agent", "Full SEO Strategy Agent", "Monitoring Agent",
                     "Validation Agent", "WhatsApp Agent", "Email Agent"]:
        assert expected in names


def test_orchestrator_understands_requests_without_ai(client):
    h = register(client, "orch@example.com")
    pid = client.post("/api/projects", headers=h, json={"project_name": "P", "website_url": "https://acme.com",
                                                        "main_keyword": "plumber"}).json()["id"]

    def plan(text):
        r = client.post(f"/api/projects/{pid}/orchestrate", headers=h, json={"request": text})
        assert r.status_code == 200, r.text
        return r.json()

    p = plan("Audit my website and check page speed")
    assert p["method"] == "rules" and p["steps"][0]["workflow"] == "site_audit"
    assert p["steps"][0]["inputs"] == {"pagespeed": True}
    assert [s["workflow"] for s in plan("Compare me with rival.com and bestpipes.co.uk")["steps"]] == ["competitor_analysis"]
    assert plan("Compare me with rival.com")["steps"][0]["inputs"]["competitors"] == ["rival.com"]
    assert plan("Am I mentioned in ChatGPT answers?")["steps"][0]["workflow"] == "geo_analysis"
    assert plan("Send a WhatsApp offer for Eid")["steps"][0]["inputs"]["objective"].startswith("Send a WhatsApp")
    assert plan("Write a blog article about fixing leaks")["steps"][0]["inputs"]["topic"] == "fixing leaks"
    assert plan("hello there")["steps"] == []
    # Nothing was started: planning only.
    assert client.get(f"/api/projects/{pid}/tasks", headers=h).json() == []


def test_validation_flags_invented_facts_and_style():
    facts = "Sweet Crumbs bakery Lahore custom cakes 0300 1234567"
    text = ("We are the #1 bakery in Lahore, established in 1998, with 20 years of experience. Call 0321 7654321 or "
            "0300 1234567. Cakes from Rs. 4,500. Let's delve into our seamless ordering. 95% of customers return.")
    rules = {c["rule"]: c for c in text_checks(text, facts)}
    assert rules["invented_contact"]["detail"].endswith("0321 7654321")  # the supplied number is not flagged
    assert {"invented_price", "invented_history", "unverifiable_claim", "ai_style_phrases",
            "unsourced_statistic"} <= set(rules)
    assert text_checks("Fresh cakes made to order in Lahore. Ask us about delivery.", facts) == []
    assert readability("Short text.")["flesch"] is None


def test_geo_readiness_from_measured_signals():
    page = {"url": "https://a.com/", "status_code": 200, "word_count": 400, "meta_robots": "",
            "jsonld_types": ["LocalBusiness", "FAQPage"], "jsonld_same_as": 2, "question_headings": 3,
            "lists_tables": 2, "has_author": True, "has_date": True, "meta_description": "x", "title": "About us"}
    robots = "User-agent: GPTBot\nDisallow: /\n\nUser-agent: PerplexityBot\nDisallow: /\n"
    checks, access = readiness([page], "https://a.com/", robots, llms_txt=False)
    by_id = {c["id"]: c for c in checks}
    assert access["GPTBot"] is False and access["Googlebot"] is True
    assert by_id["ai_search_bots"]["passed"] is False and "PerplexityBot: blocked" in by_id["ai_search_bots"]["evidence"]
    assert by_id["entity_schema"]["passed"] and by_id["faq_content"]["passed"]
    assert by_id["contact_page"]["passed"] is False
    assert 0 < readiness_score(checks) < 100


def test_backlink_checker_verifies_live_links(seeded_site):
    own = seeded_site.split("/")[2]
    crawler = Crawler(max_pages=1, check_links=False)
    try:
        found = verify_backlink(crawler, seeded_site, own)
        none = verify_backlink(crawler, seeded_site, "not-linked.example")
        gone = verify_backlink(crawler, seeded_site.replace("index.html", "missing-page.html"), own)
    finally:
        crawler.close()
    assert found["found"] and found["follow"] and found["page_indexable"]
    assert {link["anchor"] for link in found["links"]} >= {"About", "Services"}
    assert none["status"] == 200 and not none["found"]
    assert gone["status"] == 404 and gone["error"] == "Status 404"


def test_monitoring_baseline_then_diff_and_schedule(client, seeded_site):
    h = register(client, "monitor@example.com")
    pid = client.post("/api/projects", headers=h, json={"project_name": "Mon", "website_url": seeded_site}).json()["id"]
    first = client.post(f"/api/projects/{pid}/workflows", headers=h, json={"workflow": "monitoring"}).json()
    t, _ = wait_for(client, h, pid, first["id"])
    assert t["status"] == "completed", t
    report = client.get(f"/api/projects/{pid}/results?result_type=monitoring_report", headers=h).json()[0]
    assert report["data_label"] == "measured" and report["output"]["has_baseline"] is False

    second = client.post(f"/api/projects/{pid}/workflows", headers=h, json={"workflow": "monitoring"}).json()
    t, _ = wait_for(client, h, pid, second["id"])
    out = client.get(f"/api/projects/{pid}/results?result_type=monitoring_report", headers=h).json()[0]["output"]
    assert out["has_baseline"] and out["new_issues_total"] == 0 and out["resolved_issues_total"] == 0
    assert out["start_page"]["status"] == 200

    # Schedule: enabling makes it due now; the scheduler starts a monitoring workflow and sets the next run.
    s = client.put(f"/api/projects/{pid}/monitoring/schedule", headers=h,
                   json={"enabled": True, "interval_hours": 12, "email_alerts": False}).json()
    assert s["enabled"] and s["interval_hours"] == 12
    assert monitoring.run_due_once() >= 1
    db = SessionLocal()
    sched = db.query(MonitorSchedule).filter_by(project_id=pid).one()
    nxt = sched.next_run_at.replace(tzinfo=timezone.utc) if sched.next_run_at.tzinfo is None else sched.next_run_at
    assert nxt > datetime.now(timezone.utc) + timedelta(hours=11)
    assert db.query(Task).filter_by(project_id=pid, task_type="monitoring", parent_id=None).count() == 3
    db.close()


def test_geo_workflow_on_seeded_site(client, seeded_site):
    h = register(client, "geo@example.com")
    pid = client.post("/api/projects", headers=h, json={"project_name": "G", "website_url": seeded_site}).json()["id"]
    task = client.post(f"/api/projects/{pid}/workflows", headers=h, json={"workflow": "geo_analysis"}).json()
    t, _ = wait_for(client, h, pid, task["id"])
    assert t["status"] == "completed", t
    geo = client.get(f"/api/projects/{pid}/results?result_type=geo_readiness", headers=h).json()[0]
    assert geo["data_label"] == "measured"
    by_id = {c["id"]: c for c in geo["output"]["checks"]}
    assert by_id["search_bots"]["passed"] is True  # no robots.txt: everything allowed
    assert by_id["entity_schema"]["passed"] is False  # seeded site has no structured data
    assert by_id["contact_page"]["passed"] is True and by_id["about_page"]["passed"] is True
    # No AI model configured: no visibility simulation is produced (nothing invented).
    assert client.get(f"/api/projects/{pid}/results?result_type=geo_visibility", headers=h).json() == []


def test_full_analysis_runs_all_research_agents(client, seeded_site):
    db = SessionLocal()
    names = [a.name for a in orchestrator.WORKFLOWS["existing_site_seo"]["steps"]({})]
    db.close()
    assert names == ["Website Audit Agent", "Keyword Research Agent", "Competitor Analysis Agent", "Local SEO Agent",
                     "GEO Agent", "Backlink Checker & Suggestion Agent", "Full SEO Strategy Agent"]
    assert Project  # imported for type clarity
