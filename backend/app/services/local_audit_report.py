"""PDF report of a finished Local SEO audit: business details, scores, findings, competitors, target areas, the
action plan and where every number came from."""
from __future__ import annotations

from .local_audit import SECTION_NAMES, SIGNAL_LABELS, WEIGHTS
from .report import render_pdf


def _score(v) -> str:
    return "not scored (no data)" if v is None else f"{v}/100"


def _yn(v) -> str:
    return "yes" if v else "no"


def build_pdf(a) -> bytes:
    i, r = a.inputs or {}, a.result or {}
    when = (a.finished_at or a.created_at).strftime("%d %b %Y, %H:%M UTC")
    secs: list[dict] = []

    secs.append({"title": "Business", "label": "user", "blocks": [("table", ["Field", "Value"], [
        ["Business Profile name", i.get("gbp_name", "")], ["Website", i.get("website", "")],
        ["Primary category", i.get("primary_category", "")],
        ["Secondary categories", ", ".join(i.get("secondary_categories") or []) or "-"],
        ["Location", i.get("location", "")], ["Address", i.get("address") or "-"],
        ["Business Profile link", i.get("gbp_url") or "-"], ["Competitor radius", f"{i.get('radius_km', 5):g} km"],
        ["Target areas", ", ".join(i.get("areas") or []) or "-"]])]})

    st = r.get("audit") or {}
    if st:
        secs.append({"title": "Audit status", "label": "", "blocks": [("table", ["Item", "Value"], [
            ["Status", st.get("label", "")], ["Data coverage", f"{st.get('coverage', 0)}% of sections returned data"],
            ["Items checked / not checked", f"{st['items']['checked']} / {st['items']['unchecked']}"],
            ["Sections without data", ", ".join(st["items"]["unavailable_sections"]) or "none"],
            ["Critical / warnings / opportunities", f"{st['counts']['failed_checks']} / {st['counts']['warnings']} / {st['counts']['opportunities']}"],
            ["Last updated", st.get("updated_at", "")[:19].replace("T", " ") + " UTC"]])]})

    ov = r.get("overall") or {}
    rows = [["Overall Local SEO score", _score(ov.get("score")), "weighted average of scored sections"]]
    for k in WEIGHTS:
        name, s = SECTION_NAMES[k], r.get(k) or {}
        rows.append([name, _score(s.get("score")), s.get("why") or s.get("score_note") or ""])
    secs.append({"title": "Scores", "label": "heuristic", "blocks": [("table", ["Score", "Value", "How / why"], rows),
                                                                     ("p", ov.get("note", ""))]})

    f = r.get("findings") or {}
    blocks = []
    for lvl, title in (("critical", "Critical issues"), ("warning", "Warnings"), ("opportunity", "Opportunities")):
        items = f.get(lvl) or []
        blocks.append(("h3", f"{title} ({len(items)})"))
        if items:
            blocks.append(("ul", [f"{x['title']}" + (f" - {x['detail']}" if x.get("detail") else "") for x in items[:30]]))
    secs.append({"title": "Findings", "label": "", "blocks": blocks})

    plan = r.get("action_plan") or []
    secs.append({"title": "Priority action plan", "label": "heuristic", "blocks": [("table", ["#", "When", "Area", "Action"], [
        [p["priority"], p["when"], SECTION_NAMES.get(p["section"], p["section"]), f"{p['title']}: {p['fix']}"] for p in plan])]
        if plan else [("p", "No actions: nothing failed in the sections that could be checked.")]})

    w = r.get("website") or {}
    if w.get("status") == "ok":
        c = w["checks"]
        blocks = [("table", ["Check", "Result"], [
            ["Pages crawled", c["pages_crawled"]], ["https", _yn(c["https"])], ["robots.txt", _yn(c["robots_txt"])],
            ["XML sitemap", _yn(c["sitemap"])], ["Missing titles", c["titles_missing"]],
            ["Duplicate titles", c["titles_duplicate"]], ["Missing meta descriptions", c["meta_missing"]],
            ["Pages without H1", c["h1_missing"]], ["Pages with several H1", c["h1_multiple"]],
            ["Pages without mobile viewport", c["mobile_viewport_missing"]], ["noindex pages", c["noindex_pages"]],
            ["Broken links (unique addresses)", c["broken_links"]], ["Pages with weak internal links", c["weak_internal_links"]],
            ["Pages mentioning the city", c["pages_mentioning_city"]],
            ["LocalBusiness schema pages", w["schema"]["pages_with_local_business"]]])]
        blocks.append(("h3", "Home page local signals"))
        blocks.append(("ul", [f"{SIGNAL_LABELS[k]}: {_yn(v)}" for k, v in w["home_signals"].items()]))
        if w.get("top_issues"):
            blocks.append(("h3", "Most common issues"))
            blocks.append(("ul", [f"[{t['severity']}] {t['label']} ({t['pages']} pages, e.g. {t['example']})"
                                  + (f" Why: {t['why']} Fix: {t['fix']}" if t.get("why") else "") for t in w["top_issues"]]))
        secs.append({"title": "Website SEO", "label": "measured", "blocks": blocks})
    else:
        secs.append({"title": "Website SEO", "label": "", "blocks": [("p", "Unavailable: " + w.get("why", ""))]
                     + ([("p", "How to allow the audit: " + w["how_to_allow"])] if w.get("how_to_allow") else [])})

    ps = r.get("pagespeed") or {}
    if ps.get("status") == "ok":
        sc = ps.get("scores") or {}
        blocks = [("table", ["Metric", "Value"], [[k.replace("-", " ").title(), f"{v}/100" if v is not None else "-"] for k, v in sc.items()]
                   + [[k, v] for k, v in (ps.get("lab") or {}).items()])]
        blocks.append(("p", "Real-user Core Web Vitals: " + (", ".join(f"{k} {v['p75']} ({v['category']})" for k, v in ps["field"].items())
                              if ps.get("field") else ps.get("field_note") or "not available")))
        blocks.append(("p", f"Source: {ps.get('provider', '')}. {ps.get('fallback_note') or ''} {ps.get('caution') or ''}".strip()))
        secs.append({"title": "Speed and Core Web Vitals (mobile)", "label": ps.get("label", "provider"), "blocks": blocks})
    else:
        secs.append({"title": "Speed and Core Web Vitals", "label": "", "blocks": [("p", "Unavailable: " + ps.get("why", ""))]})

    g = r.get("gbp") or {}
    secs.append({"title": "Google Business Profile", "label": "heuristic", "blocks": [
        ("p", g.get("live_note", "")),
        ("table", ["Check", "Result", "Evidence"], [[x["label"], {True: "pass", False: "FAIL", None: "not checked"}[x["passed"]], x["evidence"]]
                                                   for x in g.get("checks") or []])]})

    comp = r.get("competitors") or {}
    if comp.get("status") in ("ok", "no_data"):
        blocks = [("p", f"{comp['count']} '{comp['keyword']}' businesses within {comp['radius_km']:g} km "
                        f"(sources: {comp.get('source', '')}). Your business on these map sources: {_yn(comp.get('you_on_map'))}. "
                        f"{comp.get('reviews_note', '')} {comp.get('rankings_note', '')}")]
        ins = comp.get("insights") or {}
        if ins.get("strongest"):
            blocks.append(("p", f"Strongest competitor: {ins['strongest']['name']} ({ins['strongest']['why']}). {ins.get('rule', '')}"))
        if comp.get("competitors"):
            blocks.append(("table", ["Competitor", "Distance", "Website", "Strengths", "Weaknesses"], [
                [c["name"], f"{c['distance_km']} km" if c.get("distance_km") is not None else "-",
                 (c.get("domain") or "-") + (f" ({c['reviews']} reviews, {c.get('rating')})" if c.get("reviews") is not None else ""),
                 ", ".join(c.get("strengths") or []) or "-", ", ".join(c.get("weaknesses") or []) or "-"] for c in comp["competitors"]]))
        if comp.get("signal_table"):
            blocks.append(("table", ["Signal", "You", "Competitors with it"], [
                [SIGNAL_LABELS[k], _yn(v["you"]), f"{v['competitors_with_it']} of {v['compared']}"] for k, v in comp["signal_table"].items()]))
        secs.append({"title": "Competitor analysis", "label": "provider", "blocks": blocks})
    else:
        secs.append({"title": "Competitor analysis", "label": "", "blocks": [("p", "Unavailable: " + comp.get("why", ""))]})

    ar = r.get("areas") or {}
    if ar.get("status") == "ok":
        blocks = [("table", ["Area", "Status", "Page", "Words"], [
            [x["area"], x["status"], x.get("url") or "-", x.get("words") or "-"] for x in ar["areas"]])]
        for x in ar["areas"]:
            rec = x.get("recommendation") or {}
            if rec.get("h1"):
                blocks.append(("h3", f"Suggested page for {x['area']}"))
                blocks.append(("ul", [f"URL: {rec['url']}", f"Title: {rec['title']}", f"H1: {rec['h1']}"]
                               + [f"Section: {s}" for s in rec["sections"]] + [rec["note"]]))
        ideas = (ar.get("keyword_ideas") or {}).get("by_area") or {}
        if ideas:
            blocks.append(("h3", "Local keyword ideas (Google suggestions, no volumes)"))
            blocks.append(("ul", [f"{k}: {', '.join(v) or '-'}" for k, v in ideas.items()]))
        secs.append({"title": "Target area coverage", "label": "measured", "blocks": blocks})
    else:
        secs.append({"title": "Target area coverage", "label": "", "blocks": [("p", "Not scored: " + ar.get("why", ""))]})
    sug = (ar.get("suggested") or {}).get("areas") or []
    if sug:
        secs.append({"title": "Suggested areas near the business", "label": "provider", "blocks": [
            ("p", f"From {ar['suggested'].get('source', 'OpenStreetMap')}. Add the areas you really serve and run the audit again."),
            ("ul", [f"{x['name']} ({x['kind']}" + (f", {x['distance_km']} km" if x.get("distance_km") is not None else "") + ")" for x in sug])]})

    kw = r.get("keywords") or {}
    if kw.get("status") == "ok":
        blocks = [("p", kw.get("volume_note", "") + " " + kw.get("intent_note", "")),
                  ("table", ["Keyword", "Intent", "Priority", "Landing page"], [
                      [x["keyword"], x["intent"].replace("_", " "), x["priority"], x["landing_page"] or f"create {x['recommended_page']}"]
                      for x in kw["keywords"][:40]])]
        gap = kw.get("gap") or {}
        if gap.get("terms"):
            blocks += [("h3", "Keyword gap vs competitors (rule-based)"), ("ul", [f"{t['term']} - used by {', '.join(t['competitors'])}" for t in gap["terms"]])]
        secs.append({"title": "Local keyword research", "label": "provider", "blocks": blocks})
    else:
        secs.append({"title": "Local keyword research", "label": "", "blocks": [("p", "Unavailable: " + kw.get("why", "not run"))]})

    ai = r.get("ai") or {}
    if ai.get("status") == "ok":
        blocks = [("p", ai.get("summary", "")), ("p", ai.get("note", ""))]
        for x in ai["recommendations"]:
            blocks += [("h3", f"[{x['priority']}] {x['problem']}"), ("ul", [f"Category: {x['category']}", f"Evidence: {x['evidence']}",
                       f"Why it matters: {x['why']}", f"Action: {x['action']}", f"Expected benefit: {x['benefit']}", f"Difficulty: {x['difficulty']}"])]
        secs.append({"title": "AI recommendations", "label": "ai", "blocks": blocks})
    else:
        secs.append({"title": "AI recommendations", "label": "", "blocks": [("p", "Unavailable: " + ai.get("why", "not run"))]})

    p90 = r.get("plan_90") or {}
    if p90:
        blocks = []
        for k in ("days_1_30", "days_31_60", "days_61_90"):
            blocks.append(("h3", p90[k]["title"]))
            blocks.append(("table", ["Task", "Where", "Priority", "Effort", "Status", "Expected outcome"], [
                [f"{t['title']}: {t['action']}", t["target"], t["priority"], t["effort"], t["status"], t["outcome"]] for t in p90[k]["tasks"]]
                or [["Nothing from this audit's evidence for this period", "-", "-", "-", "-", "-"]]))
        secs.append({"title": "30/60/90-day plan", "label": "heuristic", "blocks": blocks})

    sources = [f"{x['name']}: {x['status']}" + (f" - {x['detail']}" if x.get("detail") else "") for x in r.get("sources_used") or []]
    if not sources:
        for k in ("website", "pagespeed", "location", "competitors", "gbp", "areas"):
            s = r.get(k) or {}
            sources.append(f"{k}: {s.get('source') or '-'} ({'unavailable: ' + s['why'] if s.get('status') == 'unavailable' else s.get('label', '')})")
    secs.append({"title": "Data sources and notes", "label": "", "blocks": [("ul", sources), ("p",
        "Measured = read or tested by One-Stop SEO. Provider-reported = from Google PageSpeed, OpenStreetMap, Google "
        "suggestions or another API. Owner-provided = details typed in by the business. Rule-based = our documented "
        "checklist scoring. AI = written by a model from this audit's evidence only. Unavailable data is shown as such "
        "and is never estimated. Costs: free sources only unless a paid key is configured.")]})

    return render_pdf(f"Local SEO audit: {a.business_name}", f"{a.website} - audit finished {when} - One-Stop SEO",
                      "Labels: Measured, Provider-reported, Owner-provided, Rule-based, AI. Scores are project-defined, not Google metrics.", secs)
