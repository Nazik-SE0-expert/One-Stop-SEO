"""Tables of the CEO's own intelligence database. Nothing here belongs to the platform."""
from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import JSON, Boolean, DateTime, Float, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy.types import TypeDecorator

from .db import CeoBase


def now() -> datetime:
    return datetime.now(timezone.utc)


class UTC(TypeDecorator):
    """Timezone-aware UTC datetimes on every database (SQLite returns naive values otherwise)."""
    impl = DateTime(timezone=True)
    cache_ok = True

    def process_bind_param(self, value, dialect):
        if value is not None and value.tzinfo is None:
            value = value.replace(tzinfo=timezone.utc)
        return value.astimezone(timezone.utc) if value is not None else None

    def process_result_value(self, value, dialect):
        if value is None:
            return None
        return value.replace(tzinfo=timezone.utc) if value.tzinfo is None else value.astimezone(timezone.utc)


CATEGORIES = ("google", "industry", "competitor", "keyword", "content", "technical", "local", "github", "product",
              "bug", "api", "design")
PRIORITIES = ("P0", "P1", "P2", "P3")


class Finding(CeoBase):
    """One alert, update or recommendation. Same fingerprint = same finding (seen again, not sent again)."""
    __tablename__ = "ceo_findings"
    id: Mapped[int] = mapped_column(primary_key=True)
    fingerprint: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    category: Mapped[str] = mapped_column(String(20), index=True)
    module: Mapped[str] = mapped_column(String(200), default="")  # affected platform module(s)
    title: Mapped[str] = mapped_column(String(300))
    finding: Mapped[str] = mapped_column(Text, default="")  # what was discovered
    evidence: Mapped[dict] = mapped_column(JSON, default=dict)  # facts, counts, examples, run ids
    problem: Mapped[str] = mapped_column(Text, default="")  # why it matters
    impact: Mapped[str] = mapped_column(Text, default="")
    recommendation: Mapped[str] = mapped_column(Text, default="")
    guidance: Mapped[str] = mapped_column(Text, default="")  # how the owner could implement it
    expected_benefit: Mapped[str] = mapped_column(Text, default="")
    verification: Mapped[str] = mapped_column(Text, default="")
    difficulty: Mapped[str] = mapped_column(String(10), default="")  # low | medium | high
    priority: Mapped[str] = mapped_column(String(2), default="P3", index=True)
    confidence: Mapped[int] = mapped_column(Integer, default=50)  # 0-100
    confidence_note: Mapped[str] = mapped_column(Text, default="")
    # measured (counted from records) | official (official source) | third_party | rule | ai
    basis: Mapped[str] = mapped_column(String(20), default="rule")
    sources: Mapped[list] = mapped_column(JSON, default=list)  # [{"url", "title", "published"}]
    # new | reviewed | saved | dismissed (only changes CEO records)
    status: Mapped[str] = mapped_column(String(12), default="new", index=True)
    # owner decision on a recommendation: "" | accepted | rejected | deferred (the CEO never acts on it)
    decision: Mapped[str] = mapped_column(String(12), default="")
    decision_note: Mapped[str] = mapped_column(Text, default="")
    decided_at: Mapped[datetime | None] = mapped_column(UTC(), nullable=True)
    # what happened to it, oldest first: [{"at", "by": "ceo"|"owner", "event", "note"}] (decision_note is the owner's)
    history: Mapped[list] = mapped_column(JSON, default=list)
    occurrences: Mapped[int] = mapped_column(Integer, default=1)
    first_seen: Mapped[datetime] = mapped_column(UTC(), default=now, index=True)
    last_seen: Mapped[datetime] = mapped_column(UTC(), default=now)
    published_at: Mapped[datetime | None] = mapped_column(UTC(), nullable=True)  # of the source
    notified: Mapped[dict] = mapped_column(JSON, default=dict)  # {"email": iso, "telegram": iso}


class SourceItem(CeoBase):
    """A research item read from a feed or API (Google post, docs update, incident, repo, release)."""
    __tablename__ = "ceo_source_items"
    __table_args__ = (UniqueConstraint("source", "item_key", name="uq_ceo_source_item"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    source: Mapped[str] = mapped_column(String(60), index=True)
    item_key: Mapped[str] = mapped_column(String(400))
    kind: Mapped[str] = mapped_column(String(20))  # google | industry | github
    official: Mapped[bool] = mapped_column(Boolean, default=False)
    title: Mapped[str] = mapped_column(String(500))
    url: Mapped[str] = mapped_column(String(1000), default="")
    summary: Mapped[str] = mapped_column(Text, default="")
    published_at: Mapped[datetime | None] = mapped_column(UTC(), nullable=True)
    discovered_at: Mapped[datetime] = mapped_column(UTC(), default=now, index=True)
    modules: Mapped[list] = mapped_column(JSON, default=list)
    data: Mapped[dict] = mapped_column(JSON, default=dict)


class Evaluation(CeoBase):
    """The CEO's independent check of one platform run (keyword research, content draft, audit ...)."""
    __tablename__ = "ceo_evaluations"
    __table_args__ = (UniqueConstraint("result_id", "kind", name="uq_ceo_eval"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    kind: Mapped[str] = mapped_column(String(30), index=True)  # keyword | content | audit
    task_id: Mapped[int] = mapped_column(Integer, index=True)
    result_id: Mapped[int] = mapped_column(Integer)
    project_id: Mapped[int] = mapped_column(Integer, default=0)
    subject: Mapped[str] = mapped_column(String(300), default="")  # seed keyword, article title, start URL
    score: Mapped[int | None] = mapped_column(Integer, nullable=True)
    issues: Mapped[list] = mapped_column(JSON, default=list)  # [{"code","severity","title","detail","evidence"}]
    metrics: Mapped[dict] = mapped_column(JSON, default=dict)
    method: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(UTC(), default=now, index=True)
    run_at: Mapped[datetime | None] = mapped_column(UTC(), nullable=True)  # when the platform ran it


class Competitor(CeoBase):
    __tablename__ = "ceo_competitors"
    id: Mapped[int] = mapped_column(primary_key=True)
    domain: Mapped[str] = mapped_column(String(255), unique=True, index=True)
    label: Mapped[str] = mapped_column(String(200), default="")
    tier: Mapped[str] = mapped_column(String(12), default="primary")  # primary | secondary | own
    our_domain: Mapped[str] = mapped_column(String(255), default="")  # compare against this site
    source: Mapped[str] = mapped_column(String(20), default="owner")  # owner (added here) | platform (read)
    enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    last_checked: Mapped[datetime | None] = mapped_column(UTC(), nullable=True)
    last_status: Mapped[str] = mapped_column(String(300), default="")
    created_at: Mapped[datetime] = mapped_column(UTC(), default=now)


class Snapshot(CeoBase):
    """What a competitor's public site looked like at one check (home page facts + sitemap URLs)."""
    __tablename__ = "ceo_snapshots"
    id: Mapped[int] = mapped_column(primary_key=True)
    domain: Mapped[str] = mapped_column(String(255), index=True)
    taken_at: Mapped[datetime] = mapped_column(UTC(), default=now, index=True)
    home: Mapped[dict] = mapped_column(JSON, default=dict)
    urls: Mapped[list] = mapped_column(JSON, default=list)
    pages: Mapped[dict] = mapped_column(JSON, default=dict)  # url -> {title, h1, description} for a few new pages
    notes: Mapped[list] = mapped_column(JSON, default=list)


class Report(CeoBase):
    __tablename__ = "ceo_reports"
    id: Mapped[int] = mapped_column(primary_key=True)
    kind: Mapped[str] = mapped_column(String(20), index=True)  # daily | weekly | monthly | maintenance
    period_start: Mapped[datetime] = mapped_column(UTC())
    period_end: Mapped[datetime] = mapped_column(UTC())
    title: Mapped[str] = mapped_column(String(200))
    sections: Mapped[list] = mapped_column(JSON, default=list)  # [{"heading", "items": [...], "text"}]
    markdown: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(UTC(), default=now, index=True)


class Job(CeoBase):
    """A scheduled CEO job. Persistent state: survives restarts; a lease stops two workers running it together."""
    __tablename__ = "ceo_jobs"
    name: Mapped[str] = mapped_column(String(40), primary_key=True)
    interval_minutes: Mapped[int] = mapped_column(Integer)
    enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    next_run_at: Mapped[datetime | None] = mapped_column(UTC(), nullable=True)
    last_run_at: Mapped[datetime | None] = mapped_column(UTC(), nullable=True)
    last_ok_at: Mapped[datetime | None] = mapped_column(UTC(), nullable=True)
    last_status: Mapped[str] = mapped_column(String(12), default="never")  # ok | failed | dead | never | running
    last_error: Mapped[str] = mapped_column(Text, default="")
    last_summary: Mapped[str] = mapped_column(Text, default="")
    failures: Mapped[int] = mapped_column(Integer, default=0)
    runs: Mapped[int] = mapped_column(Integer, default=0)
    lease_until: Mapped[datetime | None] = mapped_column(UTC(), nullable=True)
    lease_owner: Mapped[str] = mapped_column(String(80), default="")
    last_seconds: Mapped[float] = mapped_column(Float, default=0.0)
    cursor: Mapped[dict] = mapped_column(JSON, default=dict)  # e.g. last platform task id evaluated


class JobRun(CeoBase):
    __tablename__ = "ceo_job_runs"
    id: Mapped[int] = mapped_column(primary_key=True)
    job: Mapped[str] = mapped_column(String(40), index=True)
    started_at: Mapped[datetime] = mapped_column(UTC(), default=now, index=True)
    seconds: Mapped[float] = mapped_column(Float, default=0.0)
    status: Mapped[str] = mapped_column(String(10))
    summary: Mapped[str] = mapped_column(Text, default="")
    error: Mapped[str] = mapped_column(Text, default="")
    worker: Mapped[str] = mapped_column(String(80), default="")


class ApiStatus(CeoBase):
    """API registry: every outside source the CEO uses, with its last result."""
    __tablename__ = "ceo_api_status"
    name: Mapped[str] = mapped_column(String(60), primary_key=True)
    calls: Mapped[int] = mapped_column(Integer, default=0)
    errors: Mapped[int] = mapped_column(Integer, default=0)
    last_ok_at: Mapped[datetime | None] = mapped_column(UTC(), nullable=True)
    last_error_at: Mapped[datetime | None] = mapped_column(UTC(), nullable=True)
    last_error: Mapped[str] = mapped_column(Text, default="")
    last_status: Mapped[str] = mapped_column(String(40), default="")
    consecutive_errors: Mapped[int] = mapped_column(Integer, default=0)


class Setting(CeoBase):
    __tablename__ = "ceo_settings"
    key: Mapped[str] = mapped_column(String(60), primary_key=True)
    value: Mapped[dict] = mapped_column(JSON, default=dict)


class ChatTurn(CeoBase):
    __tablename__ = "ceo_chat"
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(Integer, index=True)
    question: Mapped[str] = mapped_column(Text)
    answer: Mapped[str] = mapped_column(Text)
    basis: Mapped[str] = mapped_column(String(20), default="records")  # records | ai
    cited: Mapped[list] = mapped_column(JSON, default=list)  # finding / report / source ids used
    created_at: Mapped[datetime] = mapped_column(UTC(), default=now)


class Heartbeat(CeoBase):
    __tablename__ = "ceo_heartbeats"
    worker: Mapped[str] = mapped_column(String(80), primary_key=True)
    beat_at: Mapped[datetime] = mapped_column(UTC(), default=now)
    started_at: Mapped[datetime] = mapped_column(UTC(), default=now)
    mode: Mapped[str] = mapped_column(String(20), default="embedded")
