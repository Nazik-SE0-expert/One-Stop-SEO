"""SEO Strategy (30/60/90-day roadmap) and Local SEO agents."""
from collections import Counter
from datetime import datetime, timezone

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
    description = ("Local SEO audit: NAP consistency, LocalBusiness schema, location pages, nearby competitors from "
                   "OpenStreetMap and a Business Profile checklist, plus AI-drafted profile suggestions to copy.")

    def run(self, ctx: AgentContext) -> dict:
        from urllib.parse import urlparse
        from ..models import CrawledPage
        from ..services import local_seo, rank_grid
        p, i = ctx.project, ctx.inputs
        if not p.target_country and not i.get("location") and not p.website_url:
            raise AgentSkipped("Add a website, target country or location for local SEO analysis.")
        pages = [c.data for c in ctx.db.scalars(select(CrawledPage).where(CrawledPage.project_id == p.id)).all()]
        gbp = i.get("gbp") or {}
        domain = urlparse(p.website_url or "").netloc.lower().removeprefix("www.")
        city = i.get("location") or ""
        areas = i.get("areas") or ([city] if city else [])
        nap = local_seo.nap_consistency(pages, p.business_name or "", gbp)
        audit = {
            "pages_crawled": len(pages),
            "needs_audit": not pages or not any("phones" in pg for pg in pages),
            "nap": nap,
            "schema": local_seo.schema_check(pages, p.website_url or "") if pages else None,
            "location_pages": local_seo.location_pages(pages, areas) if areas else None,
            "measured_at": datetime.now(timezone.utc).isoformat(),
        }
        # Generator pre-filled only with facts we found or the owner typed in.
        first = next((pg.get("local_business") for pg in pages if pg.get("local_business")), {}) or {}
        addr = first.get("address") or {}
        facts = {"name": p.business_name or first.get("name"), "url": p.website_url,
                 "telephone": gbp.get("phone") or first.get("telephone") or (nap["phones"][0]["phone"] if nap["phones"] else ""),
                 **{k: addr.get(k) for k in ("streetAddress", "addressLocality", "addressRegion", "postalCode", "addressCountry")},
                 "lat": i.get("lat"), "lng": i.get("lng"), "hours": gbp.get("hours") if isinstance(gbp.get("hours"), str) else ""}
        audit["schema_generator"] = local_seo.build_schema({k: v for k, v in facts.items() if v})
        ctx.save_result("local_seo_audit", "measured", audit, source="One-Stop SEO crawler")
        summary = {"nap_issues": len(nap["issues"]), "pages_crawled": len(pages)}

        if gbp:
            g = local_seo.gbp_audit(gbp, p.business_name or "", domain, city)
            ctx.save_result("gbp_audit", "heuristic", g, source="Business Profile data entered by the owner")
            summary["gbp_score"] = g["score"]

        lat, lng = i.get("lat"), i.get("lng")
        if (lat is None or lng is None) and city and i.get("find_competitors", True):
            try:
                hits = rank_grid.geocode(f"{city}, {p.target_country}" if p.target_country else city)
                if hits:
                    lat, lng = hits[0]["lat"], hits[0]["lng"]
            except Exception:  # geocoding is optional
                lat = lng = None
        keyword = i.get("category") or p.niche or p.main_keyword or ""
        if lat is not None and lng is not None and keyword and i.get("find_competitors", True):
            comp = local_seo.osm_competitors(keyword, lat, lng, i.get("radius_km") or 5, domain)
            comp.update({"keyword": keyword, "center": {"lat": lat, "lng": lng}, "radius_km": i.get("radius_km") or 5})
            ctx.save_result("local_competitors", "provider", comp, source=comp["source"])
            summary["osm_competitors"] = len(comp["places"])

        if llm.enabled():
            out = llm.complete_json(
                role="Local SEO Agent",
                task=("Write Google Business Profile suggestions for the owner to copy in by hand: a profile description "
                      "of 250-750 characters, 4 post ideas (title + 2 sentences), 3 review-reply templates (5-star, "
                      "mixed, negative), outlines for the missing location pages, and local keyword ideas (ideas only, "
                      "no volumes). Use only the supplied facts; never invent awards, prices, years or addresses."),
                inputs=llm.wrap_untrusted({"business": ctx.project_facts(), "location": city, "profile": gbp,
                                           "missing_location_pages": (audit["location_pages"] or {}).get("missing", []),
                                           "nap_issues": [x["issue"] for x in nap["issues"]]}),
                schema_hint=('{"gbp_description": "...", "post_ideas": [{"title": "...", "text": "..."}], '
                             '"review_replies": [{"type": "5-star", "text": "..."}], '
                             '"location_page_outlines": [{"area": "...", "h1": "...", "sections": ["..."]}], '
                             '"local_keyword_ideas": ["..."], "business_profile_checklist": ["..."]}'),
                required={"gbp_description": str, "local_keyword_ideas": list},
            )
            out["gbp_description"] = out["gbp_description"][:750]
            out["note"] = "AI-drafted suggestions. Nothing is changed on Google: review, edit and paste them yourself."
            ctx.save_result("local_seo", "ai", out, source=llm.model_name())
            summary["suggestions"] = True
        return summary
