"""Research Library: runs are kept until removed, removing one touches nothing else, downloads are real documents."""
from app.agents import orchestrator
from app.agents.base import Agent, ProjectView
from app.db import SessionLocal
from app.models import AgentResult, Approval, Project, Task

from .conftest import register


class _Echo(Agent):
    name = "Echo"

    def run(self, ctx):
        out = {"keyword": ctx.inputs.get("keyword"), "site": ctx.project.website_url,
               "rows": [{"term": "a", "count": 2}, {"term": "b", "count": None}]}
        ctx.save_result("echo_result", "measured", out, "test")
        return {"ok": True}


def _run(client, monkeypatch, h, keyword):
    monkeypatch.setitem(orchestrator.WORKFLOWS, "keyword_explorer", {"label": "kw", "steps": lambda _i: [_Echo()]})
    monkeypatch.setattr(orchestrator, "submit", lambda tid, **_k: orchestrator.run_workflow(tid))
    pid = client.post("/api/projects/default", headers=h).json()["id"]
    r = client.post(f"/api/projects/{pid}/workflows", headers=h,
                    json={"workflow": "keyword_explorer", "inputs": {"keyword": keyword, "website_url": "https://run-site.example",
                                                                     "country": "UAE"}})
    return pid, r.json()["id"]


def test_default_project_and_run_overrides(client, monkeypatch):
    h = register(client, "lib1@example.com")
    first = client.post("/api/projects/default", headers=h).json()
    assert first["project_name"] == "My research"
    assert client.post("/api/projects/default", headers=h).json()["id"] == first["id"]  # created once
    pid, tid = _run(client, monkeypatch, h, "car rental casablanca airport")
    db = SessionLocal()
    out = db.query(AgentResult).filter(AgentResult.project_id == pid, AgentResult.result_type == "echo_result").one().output
    assert out["site"] == "https://run-site.example"  # the run's own website, without editing the project
    assert db.get(Project, pid).website_url == ""  # project untouched
    assert db.get(Task, tid).progress["stage"] == "finished"
    db.close()
    view = ProjectView(type("P", (), {"website_url": "x", "id": 3})(), {"website_url": " "})
    assert view.website_url == "x" and view.id == 3  # blank input does not override


def test_library_list_rename_download_remove(client, monkeypatch):
    h = register(client, "lib2@example.com")
    pid, t1 = _run(client, monkeypatch, h, "first keyword")
    _, t2 = _run(client, monkeypatch, h, "second keyword")
    lib = client.get("/api/library?module=keywords", headers=h).json()
    assert [i["id"] for i in lib["items"]] == [t2, t1]
    assert lib["items"][1]["title"] == "first keyword" and lib["items"][1]["location"] == "UAE"
    assert next(m for m in lib["modules"] if m["key"] == "keywords")["count"] == 2
    assert client.patch(f"/api/library/{t1}", headers=h, json={"title": "My first run", "kept": True}).status_code == 200
    one = client.get(f"/api/library/{t1}", headers=h).json()
    assert one["title"] == "My first run" and one["kept"] and one["outputs"][0]["output"]["keyword"] == "first keyword"
    assert client.get(f"/api/library/{t1}/download?fmt=json", headers=h).json()["results"][0]["type"] == "echo_result"
    assert "first keyword" in client.get(f"/api/library/{t1}/download?fmt=html", headers=h).text
    assert client.get(f"/api/library/{t1}/download?fmt=pdf", headers=h).content[:5] == b"%PDF-"
    # remove only t1
    assert client.delete(f"/api/library/{t1}", headers=h).status_code == 204
    assert [i["id"] for i in client.get("/api/library", headers=h).json()["items"]] == [t2]
    assert client.get(f"/api/library/{t2}", headers=h).json()["results"] == 1
    # re-run creates a NEW record
    new = client.post(f"/api/library/{t2}/rerun", headers=h).json()["id"]
    assert new != t2 and {i["id"] for i in client.get("/api/library", headers=h).json()["items"]} == {t2, new}
    # another user sees nothing
    other = register(client, "lib3@example.com")
    assert client.get(f"/api/library/{t2}", headers=other).status_code == 404
    assert client.delete(f"/api/library/{t2}", headers=other).status_code == 404


def test_run_with_applied_change_is_kept(client, monkeypatch):
    h = register(client, "lib4@example.com")
    pid, tid = _run(client, monkeypatch, h, "kw")
    db = SessionLocal()
    db.add(Approval(project_id=pid, task_id=tid, action_type="wordpress_update", target="https://x", decision="approved",
                    execution_status="applied"))
    db.commit()
    db.close()
    r = client.delete(f"/api/library/{tid}", headers=h)
    assert r.status_code == 409 and "rolled back" in r.json()["detail"]
