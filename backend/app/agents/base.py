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
