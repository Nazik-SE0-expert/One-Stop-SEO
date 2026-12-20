from datetime import datetime

from pydantic import BaseModel, ConfigDict, EmailStr, Field


class ORM(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class RegisterIn(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)


class UserOut(ORM):
    id: int
    name: str
    email: str
    created_at: datetime


class TokenOut(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: UserOut


class ProjectIn(BaseModel):
    project_name: str = Field(min_length=1, max_length=200)
    business_name: str = ""
    niche: str = ""
    target_country: str = ""
    main_keyword: str = ""
    services: list[str] = []
    audience: str = ""
    description: str = ""
    website_url: str = ""


class ProjectOut(ProjectIn, ORM):
    id: int
    created_at: datetime


class WorkflowIn(BaseModel):
    workflow: str
    inputs: dict = {}


class OrchestrateIn(BaseModel):
    request: str = Field(min_length=3, max_length=2000)


class ScheduleIn(BaseModel):
    enabled: bool = False
    interval_hours: int = Field(default=24, ge=1, le=720)
    email_alerts: bool = False


class TaskOut(ORM):
    id: int
    project_id: int
    parent_id: int | None
    task_type: str
    agent_name: str
    status: str
    input: dict
    error: str
    created_at: datetime
    started_at: datetime | None
    finished_at: datetime | None
    title: str = ""
    kept: bool = False
    progress: dict | None = None
    live: dict | None = None


class ApprovalOut(ORM):
    id: int
    project_id: int
    task_id: int
    action_type: str
    target: str
    field: str
    current_value: str
    proposed_value: str
    reason: str
    payload: dict
    decision: str
    decision_date: datetime | None
    execution_status: str
    execution_detail: str


class DecisionIn(BaseModel):
    decision: str = Field(pattern="^(approved|rejected)$")
    proposed_value: str | None = None  # user may edit the proposal before approving


class ContentDraftIn(BaseModel):
    """User edits to an AI-written draft (any field left out stays as it is)."""
    title_tag: str | None = Field(default=None, max_length=300)
    meta_description: str | None = Field(default=None, max_length=600)
    h1: str | None = Field(default=None, max_length=300)
    direct_answer: str | None = Field(default=None, max_length=3000)
    body_markdown: str | None = Field(default=None, max_length=200000)
    faq: list[dict] | None = None


class ContactIn(BaseModel):
    name: str = ""
    email: str = ""
    phone: str = ""
    tags: list[str] = []
    email_consent: bool = False
    whatsapp_consent: bool = False
    consent_source: str = ""


class ContactOut(ContactIn, ORM):
    id: int
    unsubscribed: bool
    created_at: datetime


class PageUpdateIn(BaseModel):
    title: str | None = None
    meta_description: str | None = None
    h1: str | None = None
    nav_label: str | None = None
    sections: list[dict] | None = None
    faqs: list[dict] | None = None
