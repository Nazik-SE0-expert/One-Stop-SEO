"""Resumable jobs: a workflow cut off by a restart continues after its last completed step, once."""
from app.agents import orchestrator
from app.agents.base import Agent
from app.db import SessionLocal
from app.models import Task

from .conftest import register

RUNS = []


class _Step(Agent):
    def __init__(self, name):
        self.name = name

    def run(self, ctx):
        RUNS.append(self.name)
        return {"done": self.name, "saw": sorted(ctx.shared)}


def _setup(client, monkeypatch, email):
    h = register(client, email)
    pid = client.post("/api/projects", headers=h, json={"project_name": "R", "business_name": "B", "niche": "n",
                                                         "target_country": "UAE", "main_keyword": "k"}).json()["id"]
    monkeypatch.setitem(orchestrator.WORKFLOWS, "_resume_test", {
        "label": "t", "steps": lambda _i: [_Step("A"), _Step("B"), _Step("C")]})
    return pid


def _interrupted(pid, resumes=0):
    """A workflow whose step A completed, step B was running when the server stopped, C never started."""
    db = SessionLocal()
    wf = Task(project_id=pid, task_type="_resume_test", status="running", input={"_resumes": resumes} if resumes else {})
    db.add(wf)
    db.commit()
    db.add_all([Task(project_id=pid, parent_id=wf.id, task_type="_resume_test", agent_name="A", status="completed",
                     input={"summary": {"done": "A"}}),
                Task(project_id=pid, parent_id=wf.id, task_type="_resume_test", agent_name="B", status="running")])
    db.commit()
    wid = wf.id
    db.close()
    return wid


def test_resume_skips_completed_steps(client, monkeypatch):
    pid = _setup(client, monkeypatch, "resume1@example.com")
    wid = _interrupted(pid)
    RUNS.clear()
    assert orchestrator.recover_interrupted(resume=True, synchronous=True) >= 1
    assert RUNS == ["B", "C"]  # A is not run twice
    db = SessionLocal()
    wf = db.get(Task, wid)
    assert wf.status == "completed" and wf.input["_resumes"] == 1
    steps = db.query(Task).filter(Task.parent_id == wid).order_by(Task.id).all()
    assert [(s.agent_name, s.status) for s in steps] == [("A", "completed"), ("B", "failed"),
                                                        ("B", "completed"), ("C", "completed")]
    assert "restart" in steps[1].error
    # B saw A's restored summary in the shared context
    assert steps[2].input["summary"]["saw"] == ["A"]
    db.close()


def test_resume_only_once(client, monkeypatch):
    pid = _setup(client, monkeypatch, "resume2@example.com")
    wid = _interrupted(pid, resumes=1)
    RUNS.clear()
    orchestrator.recover_interrupted(resume=True, synchronous=True)
    assert RUNS == []
    db = SessionLocal()
    wf = db.get(Task, wid)
    assert wf.status == "failed" and "already resumed once" in wf.error
    db.close()
