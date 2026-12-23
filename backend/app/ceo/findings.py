"""Record findings with de-duplication. A finding seen again is counted, not stored or sent again."""
from __future__ import annotations

import hashlib
from dataclasses import dataclass, field
from datetime import datetime

from sqlalchemy.orm import Session

from .models import CATEGORIES, PRIORITIES, Finding, now

PRIORITY_RANK = {p: i for i, p in enumerate(PRIORITIES)}  # P0 = 0 (most urgent)


@dataclass
class New:
    key: str  # stable identity: same key = same finding
    category: str
    title: str
    finding: str
    recommendation: str
    priority: str = "P3"
    confidence: int = 60
    confidence_note: str = ""
    module: str = ""
    evidence: dict = field(default_factory=dict)
    problem: str = ""
    impact: str = ""
    guidance: str = ""
    expected_benefit: str = ""
    verification: str = ""
    difficulty: str = ""
    basis: str = "rule"
    sources: list = field(default_factory=list)
    published_at: datetime | None = None


CLOSED = ("dismissed", "resolved")  # dismissed by the owner, or verified gone by the CEO


def resolve(db: Session, category: str, module: str, title_contains: str, note: str) -> list[Finding]:
    """Mark open findings of this category/module whose title contains the text as resolved (CEO records only)."""
    out = []
    for row in db.query(Finding).filter(Finding.category == category, Finding.module == module,
                                        Finding.status.notin_(CLOSED)):
        if title_contains in row.title:
            row.status = "resolved"
            row.decision_note = (row.decision_note + "\n" if row.decision_note else "") + note
            out.append(row)
    return out


def fingerprint(key: str) -> str:
    return hashlib.sha256(key.encode("utf-8")).hexdigest()[:64]


def record(db: Session, f: New) -> tuple[Finding, bool]:
    """Insert or refresh a finding. Returns (row, is_new). Never re-opens a finding the owner dismissed;
    a finding the CEO marked resolved is re-opened if the problem is seen again."""
    assert f.category in CATEGORIES, f.category
    assert f.priority in PRIORITIES, f.priority
    fp = fingerprint(f"{f.category}|{f.key}")
    row = db.query(Finding).filter(Finding.fingerprint == fp).first()
    if row:
        row.occurrences += 1
        row.last_seen = now()
        row.evidence = f.evidence or row.evidence  # latest evidence
        if row.status == "resolved":  # it came back
            row.status, row.notified = "new", {}
            row.decision_note = (row.decision_note + "\n" if row.decision_note else "") + \
                f"Re-opened {now():%Y-%m-%d %H:%M} UTC: the problem was seen again."
        if PRIORITY_RANK[f.priority] < PRIORITY_RANK[row.priority] and row.status != "dismissed":
            row.priority = f.priority  # it got worse: escalate (and allow one more alert)
            row.notified = {}
        return row, False
    row = Finding(fingerprint=fp, category=f.category, module=f.module[:200], title=f.title[:300], finding=f.finding,
                  evidence=f.evidence, problem=f.problem, impact=f.impact, recommendation=f.recommendation,
                  guidance=f.guidance, expected_benefit=f.expected_benefit, verification=f.verification,
                  difficulty=f.difficulty, priority=f.priority, confidence=max(0, min(100, int(f.confidence))),
                  confidence_note=f.confidence_note, basis=f.basis, sources=f.sources, published_at=f.published_at)
    db.add(row)
    db.flush()
    return row, True


def as_dict(r: Finding) -> dict:
    return {
        "id": r.id, "category": r.category, "module": r.module, "title": r.title, "finding": r.finding,
        "evidence": r.evidence, "problem": r.problem, "impact": r.impact, "recommendation": r.recommendation,
        "guidance": r.guidance, "expected_benefit": r.expected_benefit, "verification": r.verification,
        "difficulty": r.difficulty, "priority": r.priority, "confidence": r.confidence,
        "confidence_note": r.confidence_note, "basis": r.basis, "sources": r.sources, "status": r.status,
        "decision": r.decision, "decision_note": r.decision_note,
        "decided_at": r.decided_at.isoformat() if r.decided_at else None, "occurrences": r.occurrences,
        "first_seen": r.first_seen.isoformat() if r.first_seen else None,
        "last_seen": r.last_seen.isoformat() if r.last_seen else None,
        "published_at": r.published_at.isoformat() if r.published_at else None,
    }
