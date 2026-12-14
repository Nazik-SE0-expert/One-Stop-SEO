"""SEO Strategy (30/60/90-day roadmap) and Local SEO agents."""
from collections import Counter

from sqlalchemy import select

from ..models import AgentResult, AuditIssue, BacklinkProspect, Competitor, Keyword
from ..services import llm
from ..services.audit_rules import ISSUE_TYPES
from .base import Agent, AgentContext, AgentSkipped


def _evidence(ctx: AgentContext) -> dict:
    db, pid = ctx.db, ctx.project.id
    issues = db.scalars(select(AuditIssue).where(AuditIssue.project_id == pid)).all()
    issue_counts = Counter((i.issue_type, i.severity) for i in issues)
    keywords = db.scalars(select(Keyword).where(Keyword.project_id == pid).limit(40)).all()
    competitors = db.scalars(select(Competitor).where(Competitor.project_id == pid)).all()
    def latest(result_type: str) -> dict:
        r = db.scalars(select(AgentResult).where(AgentResult.project_id == pid, AgentResult.result_type == result_type)
                       .order_by(AgentResult.id.desc())).first()
        return r.output if r else {}

    opp, geo, geo_ai = latest("competitor_opportunities"), latest("geo_readiness"), latest("geo_visibility")
    links, local, monitor = latest("backlink_check"), latest("local_seo"), latest("monitoring_report")
    prospects = db.scalars(select(BacklinkProspect).where(BacklinkProspect.project_id == pid)).all()
    return {
        "audit_issues": [{"issue_type": t, "severity": s, "pages_affected": n} for (t, s), n in issue_counts.items()],
        "keywords": [{"phrase": k.phrase, "intent": k.intent, "cluster": k.cluster, "volume": k.volume}
                     for k in keywords],
        "competitor_gaps": {c.domain: c.data.get("topic_gaps_vs_your_site", []) for c in competitors},
        "competitor_opportunities": opp.get("opportunities", []),
        "geo_failed_checks": [{"check": c["label"], "fix": c["fix"], "weight": c["weight"]}
                              for c in geo.get("checks", []) if c.get("passed") is False],
        "geo_ai_mention_rate": geo_ai.get("mention_rate"),
        "backlinks": links.get("totals", {}),
        "top_link_prospects": [{"domain": b.domain, "score": b.score} for b in
                               sorted([b for b in prospects if b.score is not None], key=lambda b: -b.score)[:5]],
        "local_seo_checklist": local.get("business_profile_checklist", [])[:8],
        "monitoring_alerts": monitor.get("alerts", []),
    }


def heuristic_roadmap(evidence: dict) -> dict:
    """Rule-based roadmap used when no AI model is configured: fix high-severity issues first."""
    plan = {"days_30": [], "days_60": [], "days_90": []}
    bucket = {"high": "days_30", "medium": "days_60", "low": "days_90"}
    for it in sorted(evidence["audit_issues"], key=lambda x: -x["pages_affected"]):
        plan[bucket[it["severity"]]].append({
            "task": f"Fix: {ISSUE_TYPES[it['issue_type']][2]}", "priority": it["severity"],
            "why": f"Detected on {it['pages_affected']} page(s) in the latest crawl.",
            "evidence": f"audit:{it['issue_type']}"})
    clusters = Counter(k["cluster"] for k in evidence["keywords"] if k["cluster"])
    for cluster, n in clusters.most_common(5):
        plan["days_60"].append({"task": f"Create or improve a page targeting the '{cluster}' keyword group",
                                "priority": "medium", "why": f"{n} researched keywords belong to this group.",
                                "evidence": "keywords"})
    for dom, gaps in evidence["competitor_gaps"].items():
        if gaps:
            plan["days_90"].append({"task": f"Consider content on topics covered by {dom}: {', '.join(gaps[:5])}",
                                    "priority": "low", "why": "Topics appear in competitor headings but not yours.",
                                    "evidence": f"competitor:{dom}"})
    for alert in evidence.get("monitoring_alerts", []):
        plan["days_30"].insert(0, {"task": f"Resolve monitoring alert: {alert}", "priority": "high",
                                   "why": "Raised by the latest monitoring run.", "evidence": "monitoring"})
    for c in sorted(evidence.get("geo_failed_checks", []), key=lambda c: -c["weight"]):
        plan["days_30" if c["weight"] >= 3 else "days_60"].append({
            "task": c["fix"], "priority": "high" if c["weight"] >= 3 else "medium",
            "why": f"AI-search readiness check failed: {c['check']}.", "evidence": "geo"})
    links = evidence.get("backlinks") or {}
    if links.get("missing"):
        plan["days_30"].append({"task": f"Contact sites where {links['missing']} expected backlink(s) are missing",
                                "priority": "medium", "why": "The checker found the page but not the link.",
                                "evidence": "backlinks:check"})
    for b in evidence.get("top_link_prospects", [])[:3]:
        plan["days_90"].append({"task": f"Reach out to {b['domain']} for a relevant mention or article",
                                "priority": "low", "why": f"Highest-scoring link prospect ({b['score']}/100).",
                                "evidence": f"backlinks:{b['domain']}"})
    plan["summary"] = ("Rule-based roadmap: monitoring alerts and high-severity issues first, then AI-search readiness, "
                       "keyword groups, backlinks and competitor gaps.")
    return plan


class SEOStrategyAgent(Agent):
    name = "Full SEO Strategy Agent"
    description = ("Combines audit, keyword, competitor, local, GEO, backlink and monitoring findings into one "
                   "prioritised 30/60/90-day roadmap with evidence for every task.")

    def run(self, ctx: AgentContext) -> dict:
        ev = _evidence(ctx)
        if not (ev["audit_issues"] or ev["keywords"] or ev["competitor_gaps"] or ev["geo_failed_checks"]):
            raise AgentSkipped("No audit, keyword, competitor or GEO data yet. Run research first.")
        if llm.settings.llm_enabled:
            out = llm.complete_json(
                role="Full SEO Strategy Agent",
                task=("Create a practical, prioritised 30/60/90-day SEO roadmap for this business using ONLY the "
                      "evidence provided: technical audit, keywords, competitors, local SEO, AI-search (GEO) "
                      "readiness, backlinks and monitoring alerts. Each task must cite its evidence (e.g. "
                      "'audit:missing_meta_description', 'keywords:<cluster>', 'competitor:<domain>', 'geo', "
                      "'backlinks', 'monitoring'). Do not promise rankings or traffic. "
                      f"Business goals: {ctx.inputs.get('goals', 'not specified')}."),
                inputs=llm.wrap_untrusted({"business": ctx.project_facts(), "evidence": ev}),
                schema_hint=('{"summary": "...", "days_30": [{"task": "...", "why": "...", "priority": "high|medium|low", '
                             '"evidence": "..."}], "days_60": [...], "days_90": [...]}'),
                required={"days_30": list, "days_60": list, "days_90": list},
                max_tokens=5000,
            )
            ctx.save_result("roadmap", "ai", out, source=llm.model_name())
        else:
            out = heuristic_roadmap(ev)
            ctx.save_result("roadmap", "heuristic", out, source="One-Stop SEO rules")
        return {"tasks": sum(len(out[k]) for k in ("days_30", "days_60", "days_90"))}


class LocalSEOAgent(Agent):
    name = "Local SEO Agent"
    description = "Local keyword, location page and business profile recommendations."

    def run(self, ctx: AgentContext) -> dict:
        if not ctx.project.target_country and not ctx.inputs.get("location"):
            raise AgentSkipped("Add a target country or location for local SEO analysis.")
        from ..models import CrawledPage
        crawled = ctx.db.scalars(select(CrawledPage).where(CrawledPage.project_id == ctx.project.id)).all()
        measured = {
            "pages_crawled": len(crawled),
            "pages_with_structured_data": sum(1 for c in crawled if c.data.get("structured_data")),
            "pages_mentioning_location": sum(
                1 for c in crawled if (ctx.inputs.get("location") or ctx.project.target_country or "").lower()
                in (c.data.get("text_sample") or "").lower()),
        }
        out = llm.complete_json(
            role="Local SEO Agent",
            task=("Give local SEO recommendations: local keyword ideas (label them as ideas, no volumes), location "
                  "page suggestions, Google Business Profile checklist items, citation/directory types to consider, "
                  "and on-site NAP (name, address, phone) consistency checks. Use only supplied facts."),
            inputs=llm.wrap_untrusted({"business": ctx.project_facts(), "location": ctx.inputs.get("location", ""),
                                       "measured_site_signals": measured}),
            schema_hint=('{"local_keyword_ideas": ["..."], "location_pages": [{"page": "...", "why": "..."}], '
                         '"business_profile_checklist": ["..."], "citation_types": ["..."], "onsite_checks": ["..."]}'),
            required={"local_keyword_ideas": list, "business_profile_checklist": list},
        )
        ctx.save_result("local_seo_measured", "measured", measured, source="One-Stop SEO crawler")
        ctx.save_result("local_seo", "ai", out, source=llm.model_name())
        return {"recommendations": len(out.get("business_profile_checklist", []))}
