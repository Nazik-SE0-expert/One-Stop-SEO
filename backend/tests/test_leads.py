"""Leads + CRM: transparent scoring, discovery from OSM (patched), pipeline, outreach approval, do-not-contact, CSV."""
import json
import time

from app.services import leads as L
from app.services.crawler import parse_html

GOOD = """<html lang="en"><head><title>Cake Corner Bakery in Lahore | Fresh Cakes</title>
<meta name="description" content="Fresh cakes"><meta name="viewport" content="width=device-width">
<meta property="og:title" content="Cake Corner"><script type="application/ld+json">{"@type":"Bakery","name":"Cake Corner","telephone":"+92 42 111 2222"}</script>
</head><body><h1>Cakes</h1><p>""" + "fresh cake " * 200 + """</p><img src="a.jpg" alt="cake"></body></html>"""
BAD = "<html><head><title>Home</title></head><body><h1>A</h1><h1>B</h1><img src=x.jpg></body></html>"


def _page(html, url):
    d = parse_html(url, html, "x.com")
    d.update({"url": url, "final_url": url, "status_code": 200})
    return d


def test_score_is_sum_of_failed_check_points():
    good = L.evaluate(_page(GOOD, "https://cakecorner.pk/"), 400)
    assert good["opportunity_score"] == 0 and good["checked"] == len(L.CHECKS)
    bad = L.evaluate(_page(BAD, "http://bad.pk/"), 2500)
    failed = {c["id"] for c in bad["checks"] if c["passed"] is False}
    assert failed == {"https", "title", "meta_description", "h1", "viewport", "speed", "content", "schema", "phone", "alt", "social"}
    assert bad["opportunity_score"] == sum(c["points"] for c in bad["checks"] if c["passed"] is False)
    down = L.evaluate(None, None)
    assert down["opportunity_score"] == 15 and down["checked"] == 1  # unmeasured checks add nothing
    assert sum(c[2] for c in L.CHECKS) == 100
    blocked = L.not_checked("HTTP 403: the site blocks automated checkers")
    assert blocked["opportunity_score"] is None and all(c["passed"] is None for c in blocked["checks"])


def test_discovery_pipeline_outreach_and_csv(client, monkeypatch):
    from app.services import llm, local_seo, rank_grid
    from .conftest import register
    monkeypatch.setattr(rank_grid, "geocode", lambda q: [{"lat": 31.5, "lng": 74.3, "name": q}])
    monkeypatch.setattr(local_seo, "osm_competitors", lambda kw, lat, lng, r, dom: {"status": "ok", "source": "OpenStreetMap", "places": [
        {"name": "Cake Corner", "website": "https://cakecorner.pk", "email": "hi@cakecorner.pk", "phone": "1", "address": "", "category": "bakery",
         "osm_url": "https://osm.org/node/1", "is_you": False},
        {"name": "No Site Bakery", "website": "", "email": "", "phone": "", "address": "", "category": "bakery", "osm_url": "u2", "is_you": False},
        {"name": "Me", "website": "https://mine.pk", "is_you": True, "osm_url": "u3", "category": ""}]})
    monkeypatch.setattr(L, "audit_many", lambda urls, workers=4: [L.evaluate(_page(BAD, "http://cakecorner.pk/"), 3000) for _ in urls])
    h = register(client, "leads@example.com")
    pid = client.post("/api/projects", headers=h, json={"project_name": "Agency", "website_url": "https://mine.pk"}).json()["id"]
    task = client.post(f"/api/projects/{pid}/workflows", headers=h,
                       json={"workflow": "lead_discovery", "inputs": {"category": "bakery", "city": "Lahore"}}).json()
    for _ in range(100):
        st = next(x for x in client.get(f"/api/projects/{pid}/tasks", headers=h).json() if x["id"] == task["id"])
        if st["status"] in ("completed", "failed"):
            break
        time.sleep(0.2)
    assert st["status"] == "completed", st
    data = client.get(f"/api/projects/{pid}/leads", headers=h).json()
    names = [l["name"] for l in data["leads"]]
    assert sorted(names) == ["Cake Corner", "No Site Bakery"] and data["stages"]["new"] == 2
    cake = next(l for l in data["leads"] if l["name"] == "Cake Corner")
    assert cake["score"] > 50 and cake["email"] == "hi@cakecorner.pk" and "Uses HTTPS" in cake["audit"]["top_issues"]
    # Running again adds no duplicates.
    client.post(f"/api/projects/{pid}/workflows", headers=h, json={"workflow": "lead_discovery", "inputs": {"category": "bakery", "city": "Lahore"}})
    time.sleep(1.5)
    assert len(client.get(f"/api/projects/{pid}/leads", headers=h).json()["leads"]) == 2

    assert client.patch(f"/api/leads/{cake['id']}", headers=h, json={"stage": "bogus"}).status_code == 422
    # Outreach: drafted by AI, waits for approval, SMTP not configured -> manual_required (nothing sent).
    monkeypatch.setattr(llm.settings, "llm_provider", "anthropic")
    monkeypatch.setattr(llm.settings, "anthropic_api_key", "k")
    monkeypatch.setattr(llm, "_call_anthropic", lambda s, p, m: json.dumps({"subject": "Your site", "body": "Hi, we noticed..."}))
    d = client.post(f"/api/leads/{cake['id']}/outreach", headers=h).json()
    a = client.post(f"/api/approvals/{d['approval_id']}/decision", headers=h, json={"decision": "approved"}).json()
    assert a["execution_status"] == "manual_required" and "SMTP" in a["execution_detail"]
    client.patch(f"/api/leads/{cake['id']}", headers=h, json={"do_not_contact": True, "stage": "lost", "notes": "said no"})
    assert client.post(f"/api/leads/{cake['id']}/outreach", headers=h).status_code == 400
    csv_text = client.get(f"/api/projects/{pid}/leads.csv", headers=h).text
    assert "Cake Corner" in csv_text and ",lost," in csv_text and "said no" in csv_text
    other = register(client, "leads2@example.com")
    assert client.get(f"/api/projects/{pid}/leads", headers=other).status_code == 404
    assert client.delete(f"/api/leads/{cake['id']}", headers=other).status_code == 404
