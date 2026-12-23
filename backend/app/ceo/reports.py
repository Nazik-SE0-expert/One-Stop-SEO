"""Daily, weekly and monthly CEO reports built only from records of the period (nothing invented).

If nothing significant happened, the report says so.
"""
from __future__ import annotations

from collections import Counter
from datetime import datetime, timedelta

from sqlalchemy.orm import Session

from .findings import CLOSED, PRIORITY_RANK
from .models import Evaluation, Finding, Job, JobRun, Report, SourceItem, now

SECTIONS = [
    ("Executive summary", None), ("Google updates", ["google"]), ("Competitor intelligence", ["competitor"]),
    ("Keyword research", ["keyword"]), ("Content quality", ["content"]), ("Technical SEO", ["technical"]),
    ("Local SEO", ["local"]), ("Product health", None), ("Bugs and errors", ["bug", "api"]),
    ("Recommended changes", ["product", "design", "industry", "github"]), ("Priority actions", None),
    ("Research sources", None), ("Confidence and limitations", None),
]


def _f(f: Finding) -> dict:
    return {"id": f.id, "priority": f.priority, "title": f.title, "recommendation": f.recommendation,
            "confidence": f.confidence, "basis": f.basis, "category": f.category, "module": f.module, "status": f.status}


def build(db: Session, kind: str = "daily", end: datetime | None = None) -> Report:
    end = end or now()
    span = {"daily": timedelta(days=1), "weekly": timedelta(days=7), "monthly": timedelta(days=30)}[kind]
    start = end - span
    found = db.query(Finding).filter(Finding.first_seen >= start, Finding.first_seen < end).all()
    found.sort(key=lambda f: (PRIORITY_RANK[f.priority], -f.confidence))
    prev = db.query(Finding).filter(Finding.first_seen >= start - span, Finding.first_seen < start).all()
    sources = db.query(SourceItem).filter(SourceItem.discovered_at >= start, SourceItem.discovered_at < end).all()
    evals = db.query(Evaluation).filter(Evaluation.created_at >= start, Evaluation.created_at < end).all()
    runs = db.query(JobRun).filter(JobRun.started_at >= start, JobRun.started_at < end).all()
    jobs_failed = [r for r in runs if r.status == "failed"]
    by_cat = Counter(f.category for f in found)
    sections = []
    for heading, cats in SECTIONS:
        sec = {"heading": heading, "items": [], "text": ""}
        if cats:
            sec["items"] = [_f(f) for f in found if f.category in cats][:15]
            sec["text"] = "" if sec["items"] else "Nothing new in this period."
        sections.append(sec)
    s = {x["heading"]: x for x in sections}

    open_found = [f for f in found if f.status not in CLOSED]  # resolved / dismissed ones need no action
    p01 = [f for f in open_found if f.priority in ("P0", "P1")]
    lo, hi = start.isoformat(), end.isoformat()
    resolved = [f for f in db.query(Finding).filter(Finding.status == "resolved")
                if any(h.get("event") == "resolved" and lo <= h.get("at", "") < hi for h in (f.history or []))]
    summary = [f"{len(found)} new findings ({len(p01)} critical or high still open), {len(sources)} research items read, "
               f"{len(evals)} platform runs checked, {len(runs)} CEO jobs run ({len(jobs_failed)} failed)."]
    if resolved:
        summary.append(f"{len(resolved)} findings were resolved: a re-check showed the problem gone.")
    if kind != "daily":
        summary.append(f"Previous {kind[:-2] if kind != 'daily' else 'day'}: {len(prev)} findings "
                       f"({'+' if len(found) >= len(prev) else ''}{len(found) - len(prev)}).")
    if p01:
        summary.append("Most important: " + "; ".join(f"[{f.priority}] {f.title}" for f in p01[:3]) + ".")
    if not found:
        summary.append("No significant update was found in this period.")
    s["Executive summary"]["text"] = " ".join(summary)

    ev_by = Counter(e.kind for e in evals)
    scores = {k: round(sum(e.score or 0 for e in evals if e.kind == k) / ev_by[k]) for k in ev_by}
    s["Product health"]["text"] = ("Average quality score of runs checked: " +
                                   ", ".join(f"{k} {v}/100 ({ev_by[k]} runs)" for k, v in scores.items())
                                   if scores else "No platform runs were checked in this period.")
    if kind != "daily":
        prev_ev = db.query(Evaluation).filter(Evaluation.created_at >= start - span, Evaluation.created_at < start).all()
        pv = Counter(e.kind for e in prev_ev)
        prev_scores = {k: round(sum(e.score or 0 for e in prev_ev if e.kind == k) / pv[k]) for k in pv}
        if prev_scores:
            s["Product health"]["text"] += ". Before: " + ", ".join(f"{k} {v}/100" for k, v in prev_scores.items())
    s["Priority actions"]["items"] = [_f(f) for f in open_found if f.priority in ("P0", "P1", "P2")][:7]
    s["Priority actions"]["text"] = "" if s["Priority actions"]["items"] else "No action needed from this period."
    s["Research sources"]["items"] = [{"title": x.title, "url": x.url, "source": x.source, "official": x.official,
                                       "published": x.published_at.isoformat() if x.published_at else None}
                                      for x in sorted(sources, key=lambda x: x.published_at or x.discovered_at, reverse=True)[:30]]
    s["Research sources"]["text"] = "" if sources else "No new research items were read."
    bases = Counter(f.basis for f in found)
    dead = [j.name for j in db.query(Job).filter(Job.last_status == "dead")]
    s["Confidence and limitations"]["text"] = (
        f"Basis of findings: {dict(bases) or 'none'}. ‘official’ = an official source; ‘measured’ = counted from platform "
        "records or public pages; ‘rule’ = a pattern rule; ‘third_party’ = unconfirmed industry report; ‘ai’ = model opinion. "
        "Search volume, rankings and competitor traffic are not measured unless a data source is connected."
        + (f" Jobs stopped after repeated failures: {', '.join(dead)}." if dead else "")
        + (f" Failed job runs: {', '.join(sorted({r.job for r in jobs_failed}))}." if jobs_failed else ""))

    title = f"AI SEO CEO – {kind.capitalize()} Intelligence Report – {end.date().isoformat()}"
    md = [f"# {title}", f"Period: {start.strftime('%Y-%m-%d %H:%M')} – {end.strftime('%Y-%m-%d %H:%M')} UTC", ""]
    for i, sec in enumerate(sections, 1):
        md.append(f"## {i}. {sec['heading']}")
        if sec["text"]:
            md.append(sec["text"])
        for it in sec["items"]:
            if "url" in it:
                md.append(f"- {it['title']} — {it['source']}{' (official)' if it['official'] else ''} "
                          f"{(it['published'] or '')[:10]} {it['url']}")
            else:
                md.append(f"- **[{it['priority']}] {it['title']}**"
                          + (f" _({it['status']})_" if it.get("status") in CLOSED else "")
                          + f" — {it['recommendation'][:220]} (confidence {it['confidence']}%, {it['basis']})")
        md.append("")
    rep = Report(kind=kind, period_start=start, period_end=end, title=title, sections=sections, markdown="\n".join(md))
    db.add(rep)
    db.commit()
    return rep


def as_dict(r: Report, full: bool = True) -> dict:
    d = {"id": r.id, "kind": r.kind, "title": r.title, "period_start": r.period_start.isoformat(),
         "period_end": r.period_end.isoformat(), "created_at": r.created_at.isoformat()}
    if full:
        d.update({"sections": r.sections, "markdown": r.markdown})
    return d
