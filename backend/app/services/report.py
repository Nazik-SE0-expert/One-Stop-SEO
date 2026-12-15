"""Project report as HTML (printable) and PDF. Every figure carries its data label and source.

The report is built once as structured sections (title, label, blocks) and rendered by two renderers, so the
HTML and the PDF always contain the same data.
"""
import html
import os
import unicodedata
from collections import Counter
from datetime import datetime, timezone

from sqlalchemy import select

from ..models import AgentResult, Approval, AuditIssue, BacklinkProspect, Competitor, Keyword, Lead, Project

LABELS = {"measured": "Measured", "provider": "Provider-reported", "ai": "AI-generated", "heuristic": "Rule-based",
          "user": "User input"}
NA = "unavailable"


def _latest(db, pid, rtype):
    return db.scalars(select(AgentResult).where(AgentResult.project_id == pid, AgentResult.result_type == rtype)
                      .order_by(AgentResult.id.desc())).first()


def _v(x):
    return NA if x is None else x


def sections(db, project: Project) -> list[dict]:
    """[{title, label, blocks: [("p", text) | ("h3", text) | ("ul", [..]) | ("table", headers, rows)]}]"""
    pid, out = project.id, []

    def sec(title, label=None):
        s = {"title": title, "label": label, "blocks": []}
        out.append(s)
        return s["blocks"]

    audit = _latest(db, pid, "audit_summary")
    if audit:
        o = audit.output
        b = sec("Website audit", "measured")
        b.append(("p", f"{o['pages_crawled']} pages crawled on {o['crawled_at'][:10]}. Health score: {o['health_score']} "
                       f"({o['health_score_note']}). Issues: {o['issues_total']} (high {o['issues_by_severity'].get('high', 0)}, "
                       f"medium {o['issues_by_severity'].get('medium', 0)}, low {o['issues_by_severity'].get('low', 0)}). "
                       f"robots.txt: {'found' if o['robots_txt_found'] else 'missing'}; sitemap.xml: "
                       f"{'found' if o['sitemap_found'] else 'missing'}."))
        counts = Counter((i.issue_type, i.severity) for i in db.scalars(select(AuditIssue).where(AuditIssue.project_id == pid)))
        b.append(("table", ["Issue", "Severity", "Occurrences"],
                  [[t, s, n] for (t, s), n in sorted(counts.items(), key=lambda x: ({"high": 0, "medium": 1, "low": 2}[x[0][1]], -x[1]))]))
    an = _latest(db, pid, "site_analysis")
    if an:
        o = an.output
        b = sec("Content analysis: cannibalisation and internal links", "measured")
        groups = o.get("cannibalization") or o.get("cannibalisation") or []
        b.append(("p", f"{len(groups)} keyword-cannibalisation group(s), {len(o.get('link_suggestions') or [])} internal link "
                       f"suggestion(s), {len(o.get('weak_pages') or [])} weakly linked page(s)."))

    kws = db.scalars(select(Keyword).where(Keyword.project_id == pid)).all()
    if kws:
        b = sec("Keyword research")
        b.append(("table", ["Keyword", "Cluster", "Intent", "Volume", "CPC", "Difficulty", "Source"],
                  [[k.phrase, k.cluster, f"{k.intent} ({LABELS.get(k.intent_label, k.intent_label)})", _v(k.volume), _v(k.cpc),
                    _v(k.difficulty), f"{LABELS.get(k.idea_label, k.idea_label)}: {k.provider}, {k.retrieved_at:%Y-%m-%d}"]
                   for k in kws[:60]]))

    comps = db.scalars(select(Competitor).where(Competitor.project_id == pid)).all()
    if comps:
        b = sec("Competitors", "measured")
        b.append(("table", ["Domain", "Pages sampled", "Avg words", "Topic gaps vs your site"],
                  [[c.domain, _v(c.data.get("pages_ok")), _v(c.data.get("avg_word_count")),
                    ", ".join(c.data.get("topic_gaps_vs_your_site", []))] for c in comps]))

    roadmap = _latest(db, pid, "roadmap")
    if roadmap:
        o = roadmap.output
        b = sec("SEO roadmap", roadmap.data_label)
        b.append(("p", str(o.get("summary", ""))))
        for key, label in (("days_30", "First 30 days"), ("days_60", "Days 31-60"), ("days_90", "Days 61-90")):
            b.append(("h3", label))
            b.append(("ul", [f"{t.get('task', '')} ({t.get('priority', '')}) - {t.get('why', '')} [{t.get('evidence', '')}]"
                             for t in o.get(key, []) if isinstance(t, dict)]))

    bl = db.scalars(select(BacklinkProspect).where(BacklinkProspect.project_id == pid)).all()
    if bl:
        b = sec("Backlink prospects", "measured")
        b.append(("table", ["Domain", "Score", "Notes"], [[x.domain, "n/a" if x.score is None else x.score,
                                                           x.evidence.get("explanation", "")]
                                                          for x in sorted(bl, key=lambda x: -(x.score or -1))]))
    check = _latest(db, pid, "backlink_check")
    if check:
        t = check.output.get("totals", {})
        sec("Existing backlinks", "measured").append(("p", f"{t.get('checked', 0)} checked: {t.get('live', 0)} live, "
                                                           f"{t.get('missing', 0)} missing, {t.get('follow', 0)} follow, "
                                                           f"{t.get('nofollow_or_sponsored', 0)} nofollow/sponsored. "
                                                           f"Source: {check.output.get('source', '')}."))

    geo = _latest(db, pid, "geo_readiness")
    if geo:
        o = geo.output
        b = sec("GEO: AI-search readiness", "measured")
        b.append(("p", f"Readiness score {_v(o.get('readiness_score'))} (rule-based). {o.get('score_note', '')}"))
        b.append(("table", ["Check", "Result", "Evidence"],
                  [[c["label"], "pass" if c["passed"] else "n/a" if c["passed"] is None else "FAIL", str(c["evidence"])]
                   for c in o.get("checks", [])]))
    vis = _latest(db, pid, "geo_visibility")
    if vis:
        o = vis.output
        b = sec("AI visibility", "ai")
        if o.get("by_engine"):
            b.append(("p", f"Visibility rate {_v(o.get('visibility_rate'))}% over {o.get('answers', 0)} answers "
                           f"({len(o.get('questions', []))} questions x {o.get('runs_per_question', 1)} runs). "
                           f"Mention rate {_v(o.get('mention_rate'))}%, citation rate {_v(o.get('citation_rate'))}%. {o.get('method', '')}"))
            b.append(("table", ["Engine", "Rate", "Answers"],
                      [[(o.get("engines", {}).get(e) or {}).get("name", e), f"{g.get('rate')}%", g.get("answers")]
                       for e, g in o["by_engine"].items()]
                      + [[x["name"], "not checked", x["reason"]] for e, x in (o.get("engines") or {}).items()
                         if e not in o["by_engine"] and not x.get("available")]))
            if o.get("why_not_visible"):
                b.append(("ul", [f"{w['reason']} Fix: {w['fix']}" for w in o["why_not_visible"]]))
        else:
            b.append(("p", f"Mentioned in {o.get('mentions', 0)} of {o.get('answered', 0)} answers ({o.get('model', '')})."))
        b.append(("p", o.get("note", "")))

    local = _latest(db, pid, "local_seo_audit")
    if local:
        o = local.output
        b = sec("Local SEO", "measured")
        nap = o.get("nap", {})
        b.append(("p", f"Phones on the site: {', '.join(p['phone'] for p in nap.get('phones', [])) or 'none found'}. "
                       f"Schema address: {', '.join(a['address'] for a in nap.get('addresses', [])) or 'none'}."))
        if nap.get("issues"):
            b.append(("ul", [f"[{i['severity']}] {i['issue']} Fix: {i['fix']}" for i in nap["issues"]]))
        lp = o.get("location_pages") or {}
        if lp.get("areas"):
            b.append(("table", ["Area", "Status", "Page", "Words"],
                      [[r["area"], r["status"], r["url"] or "-", _v(r["words"])] for r in lp["areas"]]))
    gbp = _latest(db, pid, "gbp_audit")
    if gbp:
        o = gbp.output
        b = sec("Business Profile checklist", "heuristic")
        b.append(("p", f"Score {_v(o.get('score'))}/100 from {o.get('checked')} items entered by the owner. {o.get('score_note', '')}"))
        if o.get("fixes"):
            b.append(("ul", o["fixes"]))

    leads = db.scalars(select(Lead).where(Lead.project_id == pid)).all()
    if leads:
        b = sec("Leads pipeline", "heuristic")
        st = Counter(l.stage for l in leads)
        b.append(("p", ", ".join(f"{k}: {v}" for k, v in st.items()) + ". Opportunity scores are rule-based from each public home page."))
        b.append(("table", ["Business", "Stage", "Opportunity", "Top issues"],
                  [[l.name, l.stage, "not checked" if l.score is None else l.score, ", ".join((l.audit or {}).get("top_issues", [])[:3])]
                   for l in sorted(leads, key=lambda l: -(l.score or -1))[:40]]))

    mon = _latest(db, pid, "monitoring_report")
    if mon:
        o = mon.output
        b = sec("Monitoring", "measured")
        b.append(("p", f"Checked {o.get('checked_at', '')}: {o.get('new_issues_total', 0)} new issue(s), "
                       f"{o.get('resolved_issues_total', 0)} resolved, health score {_v(o.get('score_before'))} -> {_v(o.get('score_after'))}."))
        if o.get("alerts"):
            b.append(("ul", o["alerts"]))
    val = _latest(db, pid, "validation_report")
    if val:
        t = val.output.get("totals", {})
        sec("Validation", "heuristic").append(("p", f"Latest check: {t.get('pass', 0)} passed, {t.get('warn', 0)} with "
                                                    f"warnings, {t.get('fail', 0)} failed."))
    approvals = db.scalars(select(Approval).where(Approval.project_id == pid)).all()
    if approvals:
        sec("Human approvals").append(("table", ["Action", "Target", "Decision", "Result"],
                                       [[f"{a.action_type} {a.field}", a.target, a.decision, f"{a.execution_status} {a.execution_detail}"]
                                        for a in approvals]))
    return out


def _intro(project: Project) -> tuple[str, str, str]:
    return (f"SEO report: {project.project_name}",
            f"Generated {datetime.now(timezone.utc):%Y-%m-%d %H:%M} UTC - {project.website_url or 'no website URL'} - "
            f"{project.target_country or ''}",
            "Labels: Measured = collected by the platform; Provider-reported = returned by an external data service; "
            "AI-generated = written by an AI model from the supplied data; Rule-based = deterministic project heuristic. "
            "This report does not guarantee rankings, traffic or sales.")


def build_report(db, project: Project) -> str:
    title, meta, legend = _intro(project)
    return render_html(title, meta, legend, sections(db, project))


def render_html(title: str, meta: str, legend: str, secs: list[dict]) -> str:
    e = html.escape
    parts = [f"<h1>{e(title)}</h1>", f"<p class='m'>{e(meta)}</p>", f"<p class='m'>{e(legend)}</p>"]
    for s in secs:
        badge = f' <span class="b b-{s["label"]}">{LABELS.get(s["label"], s["label"])}</span>' if s["label"] else ""
        parts.append(f"<h2>{e(s['title'])}{badge}</h2>")
        for blk in s["blocks"]:
            if blk[0] == "p":
                parts.append(f"<p>{e(str(blk[1]))}</p>")
            elif blk[0] == "h3":
                parts.append(f"<h3>{e(blk[1])}</h3>")
            elif blk[0] == "ul":
                parts.append("<ul>" + "".join(f"<li>{e(str(x))}</li>" for x in blk[1]) + "</ul>")
            elif blk[0] == "table":
                parts.append("<table><tr>" + "".join(f"<th>{e(h)}</th>" for h in blk[1]) + "</tr>" + "".join(
                    "<tr>" + "".join(f"<td>{e(str(c))}</td>" for c in row) + "</tr>" for row in blk[2]) + "</table>")
    css = """body{font-family:system-ui,Segoe UI,sans-serif;max-width:1000px;margin:2rem auto;padding:0 1rem;color:#1f2937}
table{border-collapse:collapse;width:100%;font-size:.88rem;margin:.5rem 0 1.5rem}th,td{border:1px solid #d1d5db;
padding:.35rem .5rem;text-align:left;vertical-align:top}th{background:#f1f5f9}.m{color:#64748b;font-size:.85rem}
.b{font-size:.7rem;padding:.1rem .4rem;border-radius:4px;font-weight:600;white-space:nowrap}.b-measured{background:#dcfce7;color:#166534}
.b-provider{background:#dbeafe;color:#1e40af}.b-ai{background:#f3e8ff;color:#6b21a8}.b-heuristic{background:#fef3c7;color:#92400e}
.b-user{background:#e5e7eb;color:#374151}@media print{body{margin:0}}"""
    return (f"<!DOCTYPE html><html lang='en'><head><meta charset='utf-8'><title>{e(title)}</title>"
            f"<style>{css}</style></head><body>{''.join(parts)}</body></html>")


# ------------------------------------------------------------------ PDF
FONT_CANDIDATES = ["/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", "C:/Windows/Fonts/arial.ttf",
                   "/System/Library/Fonts/Supplemental/Arial.ttf"]
LABEL_RGB = {"measured": (22, 101, 52), "provider": (30, 64, 175), "ai": (107, 33, 168), "heuristic": (146, 64, 14)}


def _latin(text: str) -> str:
    text = str(text).replace("\u2192", "->").replace("\u2014", "-").replace("\u2013", "-").replace("\u2019", "'") \
        .replace("\u2018", "'").replace("\u201c", '"').replace("\u201d", '"').replace("\u2026", "...").replace("\u00d7", "x")
    return unicodedata.normalize("NFKD", text).encode("latin-1", "replace").decode("latin-1")


def build_pdf(db, project: Project) -> bytes:
    title, meta, legend = _intro(project)
    return render_pdf(title, meta, legend, sections(db, project))


def render_pdf(title: str, meta: str, legend: str, secs: list[dict]) -> bytes:
    from fpdf import FPDF
    from fpdf.fonts import FontFace
    pdf = FPDF(format="A4")
    pdf.set_auto_page_break(True, margin=15)
    font, clean = "helvetica", _latin
    path = next((p for p in FONT_CANDIDATES if os.path.exists(p)), None)
    if path:
        pdf.add_font("Body", "", path)
        font, clean = "Body", (lambda t: str(t))
    pdf.add_page()
    pdf.set_font(font, size=18)
    pdf.multi_cell(0, 9, clean(title), new_x="LMARGIN", new_y="NEXT")
    pdf.set_font(font, size=9)
    pdf.set_text_color(100, 116, 139)
    pdf.multi_cell(0, 5, clean(meta), new_x="LMARGIN", new_y="NEXT")
    pdf.multi_cell(0, 5, clean(legend), new_x="LMARGIN", new_y="NEXT")
    pdf.set_text_color(31, 41, 55)
    for s in secs:
        pdf.ln(4)
        pdf.set_font(font, size=14)
        pdf.multi_cell(0, 7, clean(s["title"]), new_x="LMARGIN", new_y="NEXT")
        if s["label"]:
            pdf.set_font(font, size=8)
            pdf.set_text_color(*LABEL_RGB.get(s["label"], (55, 65, 81)))
            pdf.multi_cell(0, 4, clean(LABELS.get(s["label"], s["label"])), new_x="LMARGIN", new_y="NEXT")
            pdf.set_text_color(31, 41, 55)
        for blk in s["blocks"]:
            if blk[0] == "p":
                pdf.set_font(font, size=10)
                pdf.multi_cell(0, 5, clean(blk[1]), new_x="LMARGIN", new_y="NEXT")
            elif blk[0] == "h3":
                pdf.set_font(font, size=11)
                pdf.multi_cell(0, 6, clean(blk[1]), new_x="LMARGIN", new_y="NEXT")
            elif blk[0] == "ul":
                pdf.set_font(font, size=9)
                for x in blk[1]:
                    pdf.multi_cell(0, 5, clean(f"- {x}"), new_x="LMARGIN", new_y="NEXT")
            elif blk[0] == "table" and blk[2]:
                pdf.set_font(font, size=8)
                with pdf.table(headings_style=FontFace(fill_color=(241, 245, 249)), line_height=4.5,
                               text_align="LEFT") as t:
                    r = t.row()
                    for h in blk[1]:
                        r.cell(clean(h))
                    for row in blk[2]:
                        r = t.row()
                        for c in row:
                            r.cell(clean(str(c))[:400])
            pdf.ln(1)
    return bytes(pdf.output())
