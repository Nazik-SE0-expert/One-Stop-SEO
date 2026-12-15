"""Lead Discovery Agent: nearby businesses from OpenStreetMap -> quick audit of their public home page -> CRM."""
from __future__ import annotations

from sqlalchemy import select

from ..models import Lead
from ..services import leads as leadsvc
from ..services import local_seo, rank_grid
from .base import Agent, AgentContext, AgentSkipped


class LeadDiscoveryAgent(Agent):
    name = "Lead Discovery Agent"
    description = ("Finds businesses of a category in a city on OpenStreetMap, audits each public home page with "
                   "transparent rule-based checks, and adds them to the leads pipeline.")

    def run(self, ctx: AgentContext) -> dict:
        p, i, db = ctx.project, ctx.inputs, ctx.db
        category, city = (i.get("category") or "").strip(), (i.get("city") or "").strip()
        if not category or not (city or (i.get("lat") is not None and i.get("lng") is not None)):
            raise AgentSkipped("Enter a business category and a city.")
        lat, lng = i.get("lat"), i.get("lng")
        if lat is None or lng is None:
            hits = rank_grid.geocode(f"{city}, {p.target_country}" if p.target_country else city)
            if not hits:
                raise AgentSkipped(f"Could not find '{city}' on OpenStreetMap.")
            lat, lng = hits[0]["lat"], hits[0]["lng"]
        found = local_seo.osm_competitors(category, lat, lng, i.get("radius_km") or 5,
                                          leadsvc.domain_of(p.website_url or ""))
        if found["status"] == "error":
            raise RuntimeError(f"OpenStreetMap is not reachable right now: {found['error']}")
        existing = db.scalars(select(Lead).where(Lead.project_id == p.id)).all()
        seen = {l.domain for l in existing if l.domain} | {l.name.lower() for l in existing}
        new = []
        for pl in found["places"]:
            dom = leadsvc.domain_of(pl.get("website", ""))
            if pl.get("is_you") or (dom and dom in seen) or pl["name"].lower() in seen:
                continue
            seen |= {dom, pl["name"].lower()} - {""}
            new.append((pl, dom))
        limit = max(1, min(int(i.get("max_leads") or 20), 50))
        new = sorted(new, key=lambda x: not x[1])[:limit]  # businesses with a website first
        audits = leadsvc.audit_many([pl["website"] for pl, dom in new if dom]) if i.get("audit", True) else []
        it = iter(audits)
        for pl, dom in new:
            a = next(it) if dom and audits else {}
            db.add(Lead(project_id=p.id, name=pl["name"][:300], website=pl.get("website", "")[:500], domain=dom,
                        email=pl.get("email", "")[:255], phone=pl.get("phone", "")[:60], address=pl.get("address", "")[:500],
                        category=pl.get("category", "")[:120], source="openstreetmap", source_url=pl.get("osm_url", ""),
                        score=a.get("opportunity_score"), audit=a))
        db.commit()
        summary = {"found_on_map": len(found["places"]), "added": len(new), "with_website": sum(1 for _, d in new if d),
                   "audited": len(audits), "category": category, "city": city, "source": found["source"]}
        ctx.save_result("lead_discovery", "provider", summary, source=found["source"])
        return summary
