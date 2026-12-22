"""Keyword Explorer, Competitor Gap and Local Rank Grid agents (thin wrappers over the services)."""
from ..services import competitor_gap, keyword_explorer, local_keywords, rank_grid
from .base import Agent, AgentContext, AgentSkipped


def _live(ctx: AgentContext):
    """Stage callback for the services: the live progress the UI shows while the run works."""
    def report(key: str, plan: list[dict]) -> None:
        idx = next((n for n, p in enumerate(plan) if p["key"] == key), 0)
        ctx.progress(plan[idx]["label"], idx, len(plan), step=key, plan=plan)
    return report


def _list(v) -> list[str]:
    if isinstance(v, str):
        v = v.replace("\n", ",").split(",")
    return [str(x).strip() for x in v or [] if str(x).strip()]


class KeywordExplorerAgent(Agent):
    name = "Keyword Research Agent"
    description = ("Keyword explorer: ideas, volume, difficulty, CPC, intent, 12-month trends, long-tail, local and "
                   "question keywords, clusters, a topical map, content gaps and striking-distance keywords.")

    def run(self, ctx: AgentContext) -> dict:
        i, p = ctx.inputs or {}, ctx.project
        seed = (i.get("seed") or i.get("seed_keyword") or p.main_keyword or "").strip()
        if not seed:
            raise AgentSkipped("No seed keyword given and the project has no main keyword.")
        from ..routers.keyword_studio import site_pages
        out = keyword_explorer.explore(seed, i.get("country") or p.target_country or "United States",
                                       i.get("language") or "English", _list(i.get("locations")),
                                       i.get("domain") if "domain" in i else p.website_url,
                                       limit=int(i.get("limit") or 0), progress=_live(ctx), org_id=p.org_id,
                                       search_engine=i.get("search_engine") or "google", device=i.get("device") or "all",
                                       depth=i.get("depth") or "standard", business_terms=_list(i.get("business_terms")),
                                       site_pages=site_pages(ctx.db, p.id))
        label = "provider" if out["mode"] == "provider" else ("ai" if out["mode"] == "ai_ideas" else "heuristic")
        r = ctx.save_result("keyword_explorer", label, out, source=out.get("provider") or "no provider")
        return {"result_id": r.id, "mode": out["mode"], **{k: out["summary"].get(k) for k in ("keywords", "clusters", "with_metrics")}}


class CompetitorGapAgent(Agent):
    name = "Competitor Analysis Agent"
    description = ("Finds top-ranking competitors, compares keyword rankings, finds keywords they rank for and you "
                   "don't, their top pages and content structure, and turns it into recommendations.")

    def run(self, ctx: AgentContext) -> dict:
        i, p = ctx.inputs or {}, ctx.project
        domain = i.get("domain") if "domain" in i else p.website_url
        comps = _list(i.get("competitors"))
        if not domain and not comps:
            raise AgentSkipped("Add your website URL to the project or name at least one competitor.")
        out = competitor_gap.analyse(domain or "", comps, i.get("country") or p.target_country or "United States",
                                     i.get("language") or "English", max_competitors=int(i.get("max_competitors") or 3))
        if out["mode"] == "no_provider":
            raise AgentSkipped(out["errors"][0])
        r = ctx.save_result("competitor_gap", "provider", out, source=out["provider"])
        return {"result_id": r.id, **out["summary"], "competitors": [c["domain"] for c in out["competitors"]]}


class RankGridAgent(Agent):
    name = "Local SEO Agent"
    description = ("Local rank grid: checks Google Maps rankings from a grid of points around your business and "
                   "compares you with every competitor found.")

    def run(self, ctx: AgentContext) -> dict:
        i, p = ctx.inputs or {}, ctx.project
        try:
            lat, lng = float(i["lat"]), float(i["lng"])
        except (KeyError, TypeError, ValueError):
            raise AgentSkipped("Set the centre point (latitude and longitude) of the grid.")
        keyword = (i.get("keyword") or p.main_keyword or "").strip()
        if not keyword:
            raise AgentSkipped("No keyword given.")
        target = {"name": (i.get("business_name") or p.business_name or "").strip(),
                  "place_id": (i.get("place_id") or "").strip(), "cid": (i.get("cid") or "").strip(),
                  "domain": keyword_explorer.clean_domain(i.get("domain") or p.website_url or "")}
        if not any(target.values()):
            raise AgentSkipped("Give the business name (or Place ID / website) to find in the results.")
        out = rank_grid.scan(keyword, lat, lng, int(i.get("size") or 5), float(i.get("radius_km") or 3), target,
                             i.get("language") or "English")
        r = ctx.save_result("rank_grid", "provider", out, source=out["provider"])
        return {"result_id": r.id, **{k: out["metrics"][k] for k in ("avg_rank_all", "top3_share", "target_found")}}


class LocalKeywordAgent(Agent):
    name = "Local Keyword Research Agent"
    description = ("Local keyword intelligence: business analysis, Google Autocomplete discovery, city / area / near-me "
                   "keywords, AI-search questions, competitor gaps, intent, NLP terms and entities, a transparent Local "
                   "Keyword Score and a final report with GBP post ideas.")

    def run(self, ctx: AgentContext) -> dict:
        i, p = ctx.inputs or {}, ctx.project
        seed = (i.get("seed") or p.main_keyword or "").strip()
        if not seed:
            raise AgentSkipped("No seed keyword given and the project has no main keyword.")
        out = local_keywords.research(
            seed, (i.get("category") or p.niche or "").strip(), (i.get("city") or "").strip(), _list(i.get("areas")),
            i.get("country") or p.target_country or "United States", i.get("language") or "English",
            website=i.get("website") if "website" in i else (p.website_url or ""), competitors=_list(i.get("competitors")),
            services=_list(i.get("services")) or list(p.services or []), mode=i.get("mode") or "full",
            business_name=p.business_name or "", progress=_live(ctx))
        label = "provider" if out["summary"]["with_volume"] else "heuristic"
        r = ctx.save_result("local_keyword_research", label, out, source="Google Autocomplete + rules"
                            + (" + DataForSEO" if out["summary"]["with_volume"] else ""))
        return {"result_id": r.id, **{k: out["summary"][k] for k in ("keywords", "traditional", "ai_search", "local")}}
