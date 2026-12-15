"""Agent base class and the context each agent receives.

Each agent gets only what it needs: the project facts, the workflow inputs, and results that earlier
agents placed in `shared` (report Section 4.4, step 4).
"""
from dataclasses import dataclass, field
from typing import Any

from sqlalchemy.orm import Session

from ..models import AgentResult, Project, Task


class AgentSkipped(Exception):
    """Raised when an agent has nothing to do (e.g. no competitors supplied). Not a failure."""


# Fields a single run may set for itself (module input cards), overriding the workspace project's values.
RUN_OVERRIDES = ("website_url", "target_country", "main_keyword", "business_name", "niche", "audience", "description")


# Fine-grained live progress of running workflows (in memory; the per-step checkpoint is in tasks.progress).
# {workflow_task_id: {"stage": str, "done": int, "total": int, "at": iso, ...extra}}
LIVE_PROGRESS: dict[int, dict] = {}


class ProjectView:
    """Read-only view of a Project where the run's own inputs win: a module run with its own website, country or
    keyword never has to edit the project first. Everything else (id, services, ...) comes from the project."""

    def __init__(self, project, inputs: dict | None):
        o = {k: str(v).strip() for k, v in (inputs or {}).items()
             if k in RUN_OVERRIDES and isinstance(v, str) and v.strip()}
        object.__setattr__(self, "_project", project)
        object.__setattr__(self, "_overrides", o)

    def __getattr__(self, name):
        o = object.__getattribute__(self, "_overrides")
        return o[name] if name in o else getattr(object.__getattribute__(self, "_project"), name)

    def __setattr__(self, name, value):
        raise AttributeError("ProjectView is read-only")


@dataclass
class AgentContext:
    db: Session
    project: Project
    workflow_task: Task
    step_task: Task
    inputs: dict[str, Any]
    shared: dict[str, Any] = field(default_factory=dict)

    def project_facts(self) -> dict:
        p = self.project
        return {"business_name": p.business_name, "niche": p.niche, "target_country": p.target_country,
                "main_keyword": p.main_keyword, "services": p.services, "audience": p.audience,
                "description": p.description, "website_url": p.website_url}

    def progress(self, stage: str, done: int = 0, total: int = 0, **extra) -> None:
        """Report what this run is doing right now (shown live in the UI; never estimated)."""
        from datetime import datetime, timezone
        LIVE_PROGRESS[self.workflow_task.id] = {"stage": stage, "done": done, "total": total,
                                                "at": datetime.now(timezone.utc).isoformat(), **extra}

    def save_result(self, result_type: str, data_label: str, output: dict, source: str = "") -> AgentResult:
        r = AgentResult(task_id=self.step_task.id, project_id=self.project.id, agent_name=self.step_task.agent_name,
                        result_type=result_type, data_label=data_label, source=source, output=output)
        self.db.add(r)
        self.db.commit()
        return r


class Agent:
    name = "Agent"
    description = ""

    def run(self, ctx: AgentContext) -> dict:
        """Do the work, save results, and return a short summary dict (stored in ctx.shared[name])."""
        raise NotImplementedError
