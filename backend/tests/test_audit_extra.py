"""Website Audit (R4): include/exclude patterns, live progress, site graph, Quick Wins, report and checklist."""
from app.agents import orchestrator
from app.agents.research import live_graph
from app.services.crawler import Crawler, url_matches

from .conftest import register


def test_patterns_limit_the_crawl(seeded_site):
    assert url_matches("https://x.com/blog/post", "/blog/") and not url_matches("https://x.com/about", "/blog/")
    assert url_matches("https://x.com/shop/a/reviews", "/shop/*/reviews") and url_matches("https://x.com/a.html", "*.html")
    seen = []
    c = Crawler(max_pages=10, delay=0, check_links=False, exclude=["contact"], on_page=lambda pages, q: seen.append(len(pages)))
    try:
        r = c.crawl(seeded_site)
    finally:
        c.close()
    urls = {p.url.rsplit("/", 1)[1] for p in r.pages}
    assert "contact.html" not in urls and "index.html" in urls and any(u.endswith("contact.html") for u in r.skipped_by_pattern)
    assert seen == list(range(1, len(r.pages) + 1))  # progress after every real page, never estimated
    c = Crawler(max_pages=10, delay=0, check_links=False, include=["about"])
    try:
        r = c.crawl(seeded_site)
    finally:
        c.close()
    assert {p.url.rsplit("/", 1)[1] for p in r.pages} == {"index.html", "about.html"}  # start page always crawled
    g = live_graph(r.pages)
    assert len(g["nodes"]) == 2 and [0, 1] in g["edges"] and [1, 0] in g["edges"]


def test_audit_graph_quick_wins_and_reports(client, seeded_site):
    h = register(client, "audit-extra@example.com")
    pid = client.post("/api/projects/default", headers=h).json()["id"]
    # the URL comes with the run (no project form), as from the Website Audit input card
    t = client.post(f"/api/projects/{pid}/workflows", headers=h, json={"workflow": "site_audit", "inputs": {
        "website_url": seeded_site, "max_pages": 20, "exclude": ["nothing-matches"]}}).json()
    orchestrator.run_workflow(t["id"])
    live = client.get(f"/api/projects/{pid}/audit/live", headers=h).json()
    assert live["task_id"] == t["id"] and live["status"] == "completed" and live["live"] is None
    assert live["input"]["exclude"] == ["nothing-matches"]

    g = client.get(f"/api/projects/{pid}/audit/graph", headers=h).json()
    paths = {n["path"]: n for n in g["nodes"]}
    assert paths["/index.html"]["inlinks"] >= 1 and g["edges"]
    assert all(n["issues"] >= 0 for n in g["nodes"]) and "orphan" in g["note"].lower()

    wins = client.get(f"/api/projects/{pid}/audit/quick-wins", headers=h).json()["items"]
    types = [w["issue_type"] for w in wins]
    assert "missing_title" in types and all(w["effort"] == "low" for w in wins)
    assert "missing_llms_txt" not in types  # optional proposal, never pushed as a win
    assert wins == sorted(wins, key=lambda w: -w["priority"])

    pdf = client.get(f"/api/projects/{pid}/audit/report.pdf", headers=h)
    assert pdf.status_code == 200 and pdf.content.startswith(b"%PDF")
    chk = client.get(f"/api/projects/{pid}/audit/report.pdf?kind=checklist", headers=h)
    assert chk.status_code == 200 and chk.content.startswith(b"%PDF") and "checklist" in chk.headers["content-disposition"]
    csv = client.get(f"/api/projects/{pid}/audit/checklist.csv", headers=h).text.splitlines()
    assert csv[0].startswith("priority,done,issue") and any("about.html" in row for row in csv[1:])

    other = register(client, "audit-extra2@example.com")
    assert client.get(f"/api/projects/{pid}/audit/graph", headers=other).status_code in (403, 404)


def test_whole_site_audit_reports_real_stages_in_order(client, seeded_site, monkeypatch):
    """One click checks the whole site: larger limits, and every stage the UI shows is reported as it starts."""
    from app.agents import base
    c = Crawler(full=True)
    try:
        assert c.max_pages == 1000 and c.time_budget == 900
    finally:
        c.close()
    steps = []
    real = base.AgentContext.progress
    def spy(self, stage, done=0, total=0, **extra):
        if extra.get("step") and (not steps or steps[-1][0] != extra["step"]):
            steps.append((extra["step"], [p["key"] for p in extra["plan"]]))
        return real(self, stage, done, total, **extra)
    monkeypatch.setattr(base.AgentContext, "progress", spy)
    h = register(client, "audit-full@example.com")
    pid = client.post("/api/projects/default", headers=h).json()["id"]
    t = client.post(f"/api/projects/{pid}/workflows", headers=h, json={"workflow": "site_audit", "inputs": {
        "website_url": seeded_site, "full_site": True}}).json()
    orchestrator.run_workflow(t["id"])
    # the API also starts the run in the background, so two runs of it may interleave: compare first appearances
    keys = list(dict.fromkeys(k for k, _ in steps))
    plan = steps[0][1]
    assert plan == ["start", "crawl", "checks", "analyse", "save"]  # no PageSpeed asked: not promised
    assert keys == plan  # every stage, in the order it really ran
    s = client.get(f"/api/projects/{pid}/results?result_type=audit_summary", headers=h).json()[0]["output"]
    assert s["crawl_complete"] and s["pages_crawled"] >= 3
