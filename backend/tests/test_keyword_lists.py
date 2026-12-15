"""Keyword Research: saved keyword list and keyword-to-page mapping."""
from app.db import SessionLocal
from app.models import CrawledPage, Task

from .conftest import register


def test_saved_keywords_map_and_remove(client):
    h = register(client, "kwlist@example.com")
    pid = client.post("/api/projects/default", headers=h).json()["id"]
    url = f"/api/projects/{pid}/saved-keywords"
    out = client.post(url, headers=h, json=[{"keyword": "desert safari dubai", "volume": None, "difficulty": 41, "intent": "transactional"},
                                            {"keyword": "Desert Safari Dubai"}, {"keyword": "evening desert safari"}]).json()
    assert [k["keyword"] for k in out] == ["desert safari dubai", "evening desert safari"]  # duplicates skipped
    assert out[0]["volume"] is None and out[0]["difficulty"] == 41  # missing data stays missing

    k = client.patch(f"{url}/{out[1]['id']}", headers=h, json={"target_url": "https://example.com/evening/"}).json()
    assert k["target_url"] == "https://example.com/evening/"
    assert client.delete(f"{url}/{out[0]['id']}", headers=h).json() == {"ok": True}
    assert [k["keyword"] for k in client.get(url, headers=h).json()] == ["evening desert safari"]

    # another account can't see or change this list
    other = register(client, "kwlist2@example.com")
    assert client.get(url, headers=other).status_code in (403, 404)
    assert client.patch(f"{url}/{out[1]['id']}", headers=other, json={"note": "x"}).status_code in (403, 404)
    assert client.delete(url, headers=h).json() == {"ok": True} and client.get(url, headers=h).json() == []


def test_site_urls_come_from_the_crawl(client):
    h = register(client, "kwlist3@example.com")
    pid = client.post("/api/projects/default", headers=h).json()["id"]
    assert client.get(f"/api/projects/{pid}/site-urls", headers=h).json() == []
    db = SessionLocal()
    t = Task(project_id=pid, task_type="site_audit", agent_name="x", status="completed", input={})
    db.add(t)
    db.commit()
    db.add_all([CrawledPage(project_id=pid, task_id=t.id, url="https://ex.com/", status_code=200,
                            data={"title": "Home", "h1": ["Welcome"], "content_type": "text/html"}),
                CrawledPage(project_id=pid, task_id=t.id, url="https://ex.com/gone", status_code=404, data={}),
                CrawledPage(project_id=pid, task_id=t.id, url="https://ex.com/a.pdf", status_code=200,
                            data={"content_type": "application/pdf"})])
    db.commit()
    db.close()
    assert client.get(f"/api/projects/{pid}/site-urls", headers=h).json() == [{"url": "https://ex.com/", "title": "Home", "h1": "Welcome"}]
