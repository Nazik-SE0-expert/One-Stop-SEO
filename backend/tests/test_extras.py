"""M10: PDF report, llms.txt, robots.txt, content calendar (CSV/ICS) and bulk content queue."""
from datetime import date

from app.services import generators as g

PAGES = [
    {"url": "https://s.com/", "title": "Sweet Crumbs | Bakery Lahore", "h1": ["Sweet Crumbs Bakery"], "depth": 0,
     "status_code": 200, "meta_description": "Fresh cakes daily.", "image_urls": ["https://s.com/wp-content/a.jpg"]},
    {"url": "https://s.com/custom-cakes/", "title": "Custom Cakes in Lahore", "h1": ["Custom Cakes"], "depth": 1, "status_code": 200},
    {"url": "https://s.com/blog/how-to-store-cake/", "title": "How to store cake", "h1": [], "depth": 2, "status_code": 200},
    {"url": "https://s.com/private/", "title": "Hidden", "h1": [], "meta_robots": "noindex", "status_code": 200},
]
EXPLORER = {"seed": "cakes lahore", "clusters": [
    {"id": 0, "name": "custom cakes lahore", "keywords": ["custom cakes lahore", "custom cakes lahore price"], "size": 9},
    {"id": 1, "name": "birthday cake delivery lahore", "keywords": ["birthday cake delivery lahore", "same day cake delivery"], "size": 12},
    {"id": 2, "name": "wedding cake lahore", "keywords": ["wedding cake lahore"], "size": 4, "total_volume": 900}],
    "topical_map": {"pages": [{"cluster_id": 1, "page_type": "service", "role": "supporting"}]}}


def test_llms_txt_groups_indexable_pages():
    txt = g.llms_txt(PAGES, "Sweet Crumbs", "Bakery in Lahore.")
    assert txt.startswith("# Sweet Crumbs\n\n> Bakery in Lahore.")
    assert "## Main pages" in txt and "## Blog" in txt and "Hidden" not in txt
    assert "- [Sweet Crumbs Bakery](https://s.com/): Fresh cakes daily." in txt


def test_robots_generator_choices_and_wordpress():
    r = g.robots_txt(PAGES, "User-agent: *\nDisallow:", ["https://s.com/sitemap.xml"], allow_ai_search=True,
                     allow_ai_training=False, extra_disallow=["tmp/"])
    assert r["wordpress"] and "Disallow: /wp-admin/" in r["text"] and "Allow: /wp-admin/admin-ajax.php" in r["text"]
    assert "User-agent: GPTBot\nDisallow: /" in r["text"] and "OAI-SearchBot" not in r["text"]
    assert "Bingbot" not in r["text"] and "Disallow: /tmp/" in r["text"] and r["text"].rstrip().endswith("Sitemap: https://s.com/sitemap.xml")
    r2 = g.robots_txt([], "", [], allow_ai_search=False)
    assert "User-agent: PerplexityBot" in r2["text"] and "Bingbot" not in r2["blocked_bots"]


def test_calendar_skips_covered_topics_and_orders_by_evidence():
    cal = g.content_calendar(EXPLORER, PAGES, weeks=1, per_week=2, start=date(2027, 1, 4))
    assert [s["keyword"] for s in cal["skipped_existing"]] == ["custom cakes lahore"]  # page already exists
    assert [i["keyword"] for i in cal["items"]] == ["wedding cake lahore", "birthday cake delivery lahore"]
    assert cal["items"][0]["priority_basis"] == "900 monthly searches (provider)"
    assert cal["items"][1]["priority_basis"] == "12 related autocomplete searches" and cal["items"][1]["page_type"] == "service"
    assert [i["date"] for i in cal["items"]] == ["2027-01-04", "2027-01-08"]
    assert g.covered("cakes for kids", [{"url": "u", "title": "Kid cake ideas", "h1": []}]) == "u"
    ics = g.calendar_ics(cal, "Bakery")
    assert ics.count("BEGIN:VEVENT") == 2 and "DTSTART;VALUE=DATE:20270104" in ics and "\r\n" in ics


def test_report_pdf_calendar_and_bulk_endpoints(client, monkeypatch):
    from app.db import SessionLocal
    from app.models import AgentResult, CrawledPage, Task
    from app.routers import extras
    from .conftest import register
    h = register(client, "extras@example.com")
    pid = client.post("/api/projects", headers=h, json={"project_name": "Bakery", "website_url": "https://s.com",
                                                         "niche": "bakery"}).json()["id"]
    assert client.post(f"/api/projects/{pid}/content-calendar", headers=h, json={}).status_code == 400
    db = SessionLocal()
    t = Task(project_id=pid, task_type="keyword_explorer", status="completed")
    db.add(t)
    db.flush()
    db.add(AgentResult(task_id=t.id, project_id=pid, agent_name="x", result_type="keyword_explorer", data_label="provider", output=EXPLORER))
    for p in PAGES:
        db.add(CrawledPage(project_id=pid, task_id=t.id, url=p["url"], data=p))
    db.commit()
    db.close()
    cal = client.post(f"/api/projects/{pid}/content-calendar", headers=h, json={"weeks": 2, "per_week": 1, "start": "2027-01-04"}).json()
    assert len(cal["items"]) == 2
    assert "wedding cake lahore" in client.get(f"/api/projects/{pid}/content-calendar.csv", headers=h).text
    assert client.get(f"/api/projects/{pid}/content-calendar.ics", headers=h).headers["content-type"].startswith("text/calendar")
    assert client.get(f"/api/projects/{pid}/generate/llms.txt", headers=h).text.startswith("# Bakery")
    pdf = client.get(f"/api/projects/{pid}/report.pdf", headers=h)
    assert pdf.status_code == 200 and pdf.content[:5] == b"%PDF-"
    ran = []
    from app.agents import orchestrator
    monkeypatch.setattr(orchestrator, "submit", lambda tid, queue="default", **_k: ran.append((tid, queue)))
    out = client.post(f"/api/projects/{pid}/content/bulk", headers=h,
                      json={"keywords": ["wedding cake lahore", "wedding cake lahore", "birthday cake"], "settings": {"min_words": 900}}).json()
    assert out["keywords"] == ["wedding cake lahore", "birthday cake"] and ran == [(t, "bulk") for t in out["tasks"]]
    tasks = {x["id"]: x for x in client.get(f"/api/projects/{pid}/tasks", headers=h).json()}
    assert tasks[out["tasks"][0]]["task_type"] == "content_research_write" and tasks[out["tasks"][0]]["status"] == "queued"
    other = register(client, "extras2@example.com")
    assert client.get(f"/api/projects/{pid}/report.pdf", headers=other).status_code == 404
