"""Local SEO: NAP from the crawl, schema checks/generator, location pages, OSM parsing, GBP checklist (no network)."""
from app.services import local_seo as ls
from app.services.crawler import parse_html

HOME = """<html><head><title>Sweet Crumbs Bakery</title>
<script type="application/ld+json">{"@context":"https://schema.org","@type":"Bakery","name":"Sweet Crumbs",
"telephone":"+92 42 1234 5678","address":{"@type":"PostalAddress","streetAddress":"12 Mall Road","addressLocality":"Lahore"},
"url":"https://sweetcrumbs.pk","openingHours":"Mo-Sa 09:00-21:00"}</script></head>
<body><header><a href="tel:+924212345678">Call us</a></header><main><h1>Cakes in Lahore</h1><p>Fresh cakes daily.</p></main>
<footer>Phone: +92 42 1234 5678</footer></body></html>"""


def test_crawler_extracts_phones_and_local_business():
    d = parse_html("https://sweetcrumbs.pk/", HOME, "sweetcrumbs.pk")
    assert {ls.phone_key(p) for p in d["phones"]} == {"212345678"}
    lb = d["local_business"]
    assert lb["name"] == "Sweet Crumbs" and lb["address"]["addressLocality"] == "Lahore" and lb["has_hours"]
    assert not lb["has_geo"] and lb["type"] == "Bakery"


def test_nap_consistency_finds_conflicts_and_profile_mismatch():
    pages = [{"phones": ["+92 42 1234 5678"], "local_business": {"name": "Sweet Crumbs", "address": {"text": "12 Mall Road, Lahore"}}},
             {"phones": ["042-12345678", "+92 300 9999999"], "local_business": {"name": "Sweet Crumbs",
                                                                               "address": {"text": "5 Gulberg, Lahore"}}}]
    out = ls.nap_consistency(pages, "Sweet Crumbs", {"phone": "+92 300 1111111", "address": "12 Mall Road, Lahore"})
    assert out["phones"][0] == {"phone": "+92 42 1234 5678", "pages": 2}  # same number, two formats
    text = " ".join(i["issue"] for i in out["issues"])
    assert "2 different phone numbers" in text and "2 different addresses" in text
    assert "Phone on your Business Profile" in text and "Address on your Business Profile" not in text
    assert ls.nap_consistency([], "")["issues"][0]["severity"] == "high"
    glued = ls.nap_consistency([{"phones": ["+971545894902"]}, {"phones": ["+971 54 589 4902 499"]}])
    assert glued["phones"] == [{"phone": "+971545894902", "pages": 2}]


def test_schema_check_and_generator_never_invent_values():
    pages = [{"url": "https://a.com/", "local_business": {"name": "A", "address": {"text": "x"}, "telephone": "1"}}]
    chk = ls.schema_check(pages, "https://a.com/")
    assert chk["home_has_local_business"] and chk["missing_required"] == []
    assert "Opening hours" in chk["missing_recommended"]
    g = ls.build_schema({"name": "A", "telephone": "+1 555", "addressLocality": "Lahore"})
    assert g["jsonld"]["name"] == "A" and "geo" not in g["jsonld"] and "openingHours" not in g["jsonld"]
    assert "url" in g["missing"] and any(m.startswith("address") for m in g["missing"])
    assert '"@type": "LocalBusiness"' in g["script"]


def test_location_pages_missing_and_thin():
    pages = [{"url": "https://a.com/cakes-dha", "title": "Cakes in DHA", "h1": [], "word_count": 900},
             {"url": "https://a.com/x", "title": "Gulberg bakery", "h1": [], "word_count": 120}]
    out = ls.location_pages(pages, ["DHA", "Gulberg", "Johar Town"])
    assert [r["status"] for r in out["areas"]] == ["ok", "thin", "missing"] and out["missing"] == ["Johar Town"]


def test_parse_overpass_completeness_distance_and_self():
    data = {"elements": [
        {"type": "node", "id": 1, "lat": 31.5, "lon": 74.3, "tags": {"name": "Cake Corner", "shop": "bakery",
                                                                    "website": "https://cakecorner.pk", "opening_hours": "Mo-Su"}},
        {"type": "way", "id": 2, "center": {"lat": 31.52, "lon": 74.3}, "tags": {"name": "Sweet Crumbs", "shop": "bakery",
                                                                                "website": "https://www.sweetcrumbs.pk"}},
        {"type": "node", "id": 3, "lat": 31.5, "lon": 74.3, "tags": {"shop": "bakery"}}]}  # no name: skipped
    rows = ls.parse_overpass(data, 31.5, 74.3, "sweetcrumbs.pk")
    assert [r["name"] for r in rows] == ["Cake Corner", "Sweet Crumbs"]
    assert rows[0]["listing_completeness"] == 50 and rows[0]["distance_km"] == 0
    assert rows[1]["is_you"] and 2.0 < rows[1]["distance_km"] < 2.5
    q = ls.overpass_query('bakery"; drop', 31.5, 74.3, 99)
    assert "around:25000" in q and '"; drop' not in q and q.count("around") == 1


def test_gbp_audit_flags_stuffed_name_and_skips_unknowns():
    g = ls.gbp_audit({"name": "Sweet Crumbs Best Cakes Lahore", "primary_category": "Bakery", "description": "x" * 100,
                      "website": "https://other.com", "reviews": "25", "rating": "4.6"},
                     "Sweet Crumbs", "sweetcrumbs.pk", "Lahore")
    by = {c["id"]: c for c in g["checks"]}
    assert by["name"]["passed"] is False and by["website"]["passed"] is False and by["description"]["passed"] is False
    assert by["reviews"]["passed"] and by["rating"]["passed"] and by["photos"]["passed"] is None
    assert g["not_checked"] >= 3 and 0 <= g["score"] <= 100 and "nothing is changed on Google" in g["mode"]
    assert ls.gbp_audit({})["score"] is None


def test_local_seo_agent_measured_outputs(monkeypatch):
    from app.agents.base import AgentContext
    from app.agents.strategy import LocalSEOAgent
    from app.db import SessionLocal
    from app.models import AgentResult, CrawledPage, Project, Task
    from app.services import llm
    from .test_agents_ai import _project
    monkeypatch.setattr(llm, "enabled", lambda: False)
    calls = []
    monkeypatch.setattr(ls, "osm_competitors", lambda kw, lat, lng, r, dom: calls.append((kw, lat, lng)) or
                        {"status": "ok", "places": [{"name": "Cake Corner"}], "source": "OpenStreetMap"})
    pid = _project()
    db = SessionLocal()
    project = db.get(Project, pid)
    project.website_url = "https://sweetcrumbs.pk/"
    wf = Task(project_id=pid, task_type="local_seo", status="running")
    db.add(wf)
    db.flush()
    db.add(CrawledPage(project_id=pid, task_id=wf.id, url="https://sweetcrumbs.pk/",
                       data=parse_html("https://sweetcrumbs.pk/", HOME, "sweetcrumbs.pk") | {"url": "https://sweetcrumbs.pk/"}))
    db.commit()
    ctx = AgentContext(db=db, project=project, workflow_task=wf, step_task=wf,
                       inputs={"location": "Lahore", "lat": 31.5, "lng": 74.3, "gbp": {"name": "Sweet Crumbs", "phone": "042 1234 5678"}})
    out = LocalSEOAgent().run(ctx)
    assert out["nap_issues"] == 0 and out["osm_competitors"] == 1 and calls == [("bakery", 31.5, 74.3)]
    types = {r.result_type: r.data_label for r in db.query(AgentResult).filter_by(project_id=pid).all()}
    assert types == {"local_seo_audit": "measured", "gbp_audit": "heuristic", "local_competitors": "provider"}
    audit = db.query(AgentResult).filter_by(project_id=pid, result_type="local_seo_audit").one().output
    assert audit["schema_generator"]["jsonld"]["address"]["streetAddress"] == "12 Mall Road"
    db.close()
