"""Printable HTML project report. Every figure carries its data label and source."""
import html
from collections import Counter
from datetime import datetime, timezone

from sqlalchemy import select

from ..models import AgentResult, Approval, AuditIssue, BacklinkProspect, Competitor, Keyword, Project

LABELS = {"measured": "Measured", "provider": "Provider-reported", "ai": "AI-generated", "heuristic": "Rule-based",
          "user": "User input"}


def _latest(db, pid, rtype):
    return db.scalars(select(AgentResult).where(AgentResult.project_id == pid, AgentResult.result_type == rtype)
                      .order_by(AgentResult.id.desc())).first()


def _badge(label: str) -> str:
    return f'<span class="b b-{label}">{LABELS.get(label, label)}</span>'


def build_report(db, project: Project) -> str:
    e = html.escape
    pid = project.id
    parts = [f"<h1>SEO report: {e(project.project_name)}</h1>",
             f"<p class='m'>Generated {datetime.now(timezone.utc):%Y-%m-%d %H:%M} UTC &middot; "
             f"{e(project.website_url or 'no website URL')} &middot; {e(project.target_country or '')}</p>",
             "<p class='m'>Labels: Measured = collected by the platform; Provider-reported = returned by an external "
             "data service; AI-generated = written by an AI model from the supplied data; Rule-based = deterministic "
             "project heuristic. This report does not guarantee rankings, traffic or sales.</p>"]

    audit = _latest(db, pid, "audit_summary")
    if audit:
        o = audit.output
        parts.append(f"<h2>Website audit {_badge('measured')}</h2>")
        parts.append(f"<p>{o['pages_crawled']} pages crawled on {e(o['crawled_at'][:10])}. Health score: "
                     f"<b>{o['health_score']}</b> ({e(o['health_score_note'])}). Issues: {o['issues_total']} "
                     f"(high {o['issues_by_severity'].get('high', 0)}, medium {o['issues_by_severity'].get('medium', 0)}, "
                     f"low {o['issues_by_severity'].get('low', 0)}). robots.txt: {'found' if o['robots_txt_found'] else 'missing'}; "
                     f"sitemap.xml: {'found' if o['sitemap_found'] else 'missing'}.</p>")
        issues = db.scalars(select(AuditIssue).where(AuditIssue.project_id == pid)).all()
        counts = Counter((i.issue_type, i.severity) for i in issues)
        parts.append("<table><tr><th>Issue</th><th>Severity</th><th>Occurrences</th></tr>" + "".join(
            f"<tr><td>{e(t)}</td><td>{s}</td><td>{n}</td></tr>"
            for (t, s), n in sorted(counts.items(), key=lambda x: ({'high': 0, 'medium': 1, 'low': 2}[x[0][1]], -x[1])))
            + "</table>")

    kws = db.scalars(select(Keyword).where(Keyword.project_id == pid)).all()
    if kws:
        parts.append("<h2>Keyword research</h2><table><tr><th>Keyword</th><th>Cluster</th><th>Intent</th>"
                     "<th>Volume</th><th>CPC</th><th>Difficulty</th><th>Source</th></tr>")
        for k in kws[:60]:
            na = "<i>unavailable</i>"
            parts.append(f"<tr><td>{e(k.phrase)}</td><td>{e(k.cluster)}</td><td>{e(k.intent)} {_badge(k.intent_label)}</td>"
                         f"<td>{k.volume if k.volume is not None else na}</td><td>{k.cpc if k.cpc is not None else na}</td>"
                         f"<td>{k.difficulty if k.difficulty is not None else na}</td>"
                         f"<td>{_badge(k.idea_label)} {e(k.provider)}, {k.retrieved_at:%Y-%m-%d}</td></tr>")
        parts.append("</table>")

    comps = db.scalars(select(Competitor).where(Competitor.project_id == pid)).all()
    if comps:
        parts.append(f"<h2>Competitors {_badge('measured')}</h2><table><tr><th>Domain</th><th>Pages sampled</th>"
                     "<th>Avg words</th><th>Topic gaps vs your site</th></tr>")
        for c in comps:
            d = c.data
            parts.append(f"<tr><td>{e(c.domain)}</td><td>{d.get('pages_ok')}</td><td>{d.get('avg_word_count')}</td>"
                         f"<td>{e(', '.join(d.get('topic_gaps_vs_your_site', [])))}</td></tr>")
        parts.append("</table>")

    roadmap = _latest(db, pid, "roadmap")
    if roadmap:
        o = roadmap.output
        parts.append(f"<h2>SEO roadmap {_badge(roadmap.data_label)}</h2><p>{e(str(o.get('summary', '')))}</p>")
        for key, label in (("days_30", "First 30 days"), ("days_60", "Days 31-60"), ("days_90", "Days 61-90")):
            parts.append(f"<h3>{label}</h3><ul>" + "".join(
                f"<li><b>{e(str(t.get('task', '')))}</b> ({e(str(t.get('priority', '')))}) - {e(str(t.get('why', '')))} "
                f"<span class='m'>[{e(str(t.get('evidence', '')))}]</span></li>"
                for t in o.get(key, []) if isinstance(t, dict)) + "</ul>")

    bl = db.scalars(select(BacklinkProspect).where(BacklinkProspect.project_id == pid)).all()
    if bl:
        parts.append(f"<h2>Backlink prospects {_badge('measured')}</h2><table><tr><th>Domain</th><th>Score</th><th>Notes</th></tr>")
        for b in sorted(bl, key=lambda x: -(x.score or -1)):
            parts.append(f"<tr><td>{e(b.domain)}</td><td>{b.score if b.score is not None else 'n/a'}</td>"
                         f"<td>{e(b.evidence.get('explanation', ''))}</td></tr>")
        parts.append("</table>")

    check = _latest(db, pid, "backlink_check")
    if check:
        t = check.output.get("totals", {})
        parts.append(f"<h2>Existing backlinks {_badge('measured')}</h2><p>{t.get('checked', 0)} checked: "
                     f"{t.get('live', 0)} live, {t.get('missing', 0)} missing, {t.get('follow', 0)} follow, "
                     f"{t.get('nofollow_or_sponsored', 0)} nofollow/sponsored. Source: {e(check.output.get('source', ''))}.</p>")

    geo = _latest(db, pid, "geo_readiness")
    if geo:
        o = geo.output
        parts.append(f"<h2>GEO: AI-search readiness {_badge('measured')}</h2><p>Readiness score "
                     f"{o.get('readiness_score', 'n/a')} {_badge('heuristic')} <span class='m'>{e(o.get('score_note', ''))}</span></p>"
                     "<table><tr><th>Check</th><th>Result</th><th>Evidence</th></tr>" + "".join(
                         f"<tr><td>{e(c['label'])}</td><td>{'pass' if c['passed'] else 'n/a' if c['passed'] is None else 'FAIL'}"
                         f"</td><td>{e(str(c['evidence']))}</td></tr>" for c in o.get("checks", [])) + "</table>")
    vis = _latest(db, pid, "geo_visibility")
    if vis:
        parts.append(f"<h3>AI answer test {_badge('ai')}</h3><p>Mentioned in {vis.output.get('mentions', 0)} of "
                     f"{vis.output.get('answered', 0)} answers ({e(str(vis.output.get('model', '')))}). "
                     f"<span class='m'>{e(vis.output.get('note', ''))}</span></p>")

    mon = _latest(db, pid, "monitoring_report")
    if mon:
        o = mon.output
        parts.append(f"<h2>Monitoring {_badge('measured')}</h2><p>Checked {e(o.get('checked_at', ''))}: "
                     f"{o.get('new_issues_total', 0)} new issue(s), {o.get('resolved_issues_total', 0)} resolved, "
                     f"health score {o.get('score_before', 'n/a')} &rarr; {o.get('score_after', 'n/a')}.</p>"
                     + ("<ul>" + "".join(f"<li>{e(a)}</li>" for a in o.get("alerts", [])) + "</ul>" if o.get("alerts") else ""))

    val = _latest(db, pid, "validation_report")
    if val:
        t = val.output.get("totals", {})
        parts.append(f"<h2>Validation {_badge('heuristic')}</h2><p>Latest check: {t.get('pass', 0)} passed, "
                     f"{t.get('warn', 0)} with warnings, {t.get('fail', 0)} failed.</p>")

    approvals = db.scalars(select(Approval).where(Approval.project_id == pid)).all()
    if approvals:
        parts.append("<h2>Human approvals</h2><table><tr><th>Action</th><th>Target</th><th>Decision</th><th>Result</th></tr>")
        for a in approvals:
            parts.append(f"<tr><td>{e(a.action_type)} {e(a.field)}</td><td>{e(a.target)}</td><td>{a.decision}</td>"
                         f"<td>{e(a.execution_status)} {e(a.execution_detail)}</td></tr>")
        parts.append("</table>")

    css = """body{font-family:system-ui,Segoe UI,sans-serif;max-width:1000px;margin:2rem auto;padding:0 1rem;color:#1f2937}
table{border-collapse:collapse;width:100%;font-size:.88rem;margin:.5rem 0 1.5rem}th,td{border:1px solid #d1d5db;
padding:.35rem .5rem;text-align:left;vertical-align:top}th{background:#f1f5f9}.m{color:#64748b;font-size:.85rem}
.b{font-size:.7rem;padding:.1rem .4rem;border-radius:4px;font-weight:600;white-space:nowrap}.b-measured{background:#dcfce7;color:#166534}
.b-provider{background:#dbeafe;color:#1e40af}.b-ai{background:#f3e8ff;color:#6b21a8}.b-heuristic{background:#fef3c7;color:#92400e}
.b-user{background:#e5e7eb;color:#374151}@media print{body{margin:0}}"""
    return (f"<!DOCTYPE html><html lang='en'><head><meta charset='utf-8'><title>Report - {e(project.project_name)}</title>"
            f"<style>{css}</style></head><body>{''.join(parts)}</body></html>")
