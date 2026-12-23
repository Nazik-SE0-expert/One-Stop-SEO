"""Maintenance log: a record of work a person did on the platform (for example a data correction), shown in
the Command Center under Reports. The CEO only stores and displays it; it never performs the work."""
from __future__ import annotations

from datetime import datetime

from sqlalchemy.orm import Session

from .models import Report, now


def to_markdown(title: str, sections: list[dict]) -> str:
    out = [f"# {title}", ""]
    for i, s in enumerate(sections, 1):
        out += [f"## {i}. {s['heading']}", ""]
        if s.get("text"):
            out += [s["text"], ""]
        for it in s.get("items", []):
            out.append(f"- {it['text']}")
        if s.get("table"):
            head, *rows = s["table"]
            out += ["| " + " | ".join(head) + " |", "|" + "---|" * len(head)]
            out += ["| " + " | ".join(str(c) for c in r) + " |" for r in rows]
        out.append("")
    return "\n".join(out)


def record(db: Session, title: str, started: datetime, finished: datetime, sections: list[dict]) -> Report:
    """sections: [{"heading", "text"?, "items"?: [{"text"}], "table"?: [[header...], [row...], ...]}]"""
    for s in sections:
        s.setdefault("items", [])
    r = Report(kind="maintenance", period_start=started, period_end=finished or now(), title=title[:200],
               sections=sections, markdown=to_markdown(title, sections))
    db.add(r)
    db.commit()
    return r
