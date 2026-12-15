"""Turn the stored results of one research run into report sections (HTML / PDF downloads in the Research Library).

Generic on purpose: every module's saved output becomes readable tables and lists, so each library record always has a
real document built from its real saved data (no separate, possibly drifting, template per module)."""
import json

MAX_ROWS = 150
MAX_COLS = 7

MODULES = {
    "content": ("Content Writer", ("content_research_write", "content_brief", "content_calendar")),
    "keywords": ("Keyword Research", ("keyword_explorer", "keyword_research", "local_keyword_research")),
    "audit": ("Website Audit", ("site_audit", "existing_site_seo", "onpage_optimization", "wordpress_fixes")),
    "ai_visibility": ("AI Visibility Checker", ("geo_analysis",)),
    "local_seo": ("Local SEO Research", ("local_seo", "rank_grid")),
    "gbp": ("Google Business Profile", ("gbp_audit",)),
    "design": ("Website Design Suggester", ("design_suggestions", "new_website")),
    "competitors": ("Competitor Analysis", ("competitor_gap", "competitor_analysis")),
    "leads": ("Lead Research", ("lead_discovery", "lead_outreach")),
    "backlinks": ("Backlinks", ("backlink_research",)),
}
MODULE_OF = {t: m for m, (_, types) in MODULES.items() for t in types}


def module_of(task_type: str) -> str:
    return MODULE_OF.get(task_type, "other")


def auto_title(task_type: str, inputs: dict) -> str:
    """What the run was about, from its own inputs (keyword, URL, category + city ...)."""
    i = inputs or {}
    main = (i.get("keyword") or i.get("seed") or i.get("seed_keyword") or i.get("reference_url") or i.get("url")
            or i.get("website_url") or i.get("domain") or i.get("topic") or "")
    if not main and (i.get("category") or i.get("location") or i.get("city")):
        main = " ".join(x for x in (i.get("category"), i.get("location") or i.get("city")) if x)
    if not main and i.get("prompts"):
        main = i["prompts"][0]
    return str(main)[:200]


def location_of(inputs: dict) -> str:
    i = inputs or {}
    return ", ".join(str(x) for x in (i.get("city"), i.get("location"), i.get("country") or i.get("target_country"))
                     if x)[:200]


def _human(key: str) -> str:
    return str(key).replace("_", " ").strip().capitalize()


def _cell(v) -> str:
    if isinstance(v, (dict, list)):
        v = json.dumps(v, ensure_ascii=False)
    s = "" if v is None else str(v)
    return s if len(s) <= 200 else s[:197] + "..."


def _blocks(data, depth: int = 0) -> list:
    blocks, fields = [], []
    if not isinstance(data, dict):
        return [("p", _cell(data))]
    for k, v in data.items():
        if isinstance(v, (str, int, float, bool)) or v is None:
            text = "" if v is None else str(v)
            if len(text) > 600:
                blocks += [("h3", _human(k)), ("p", text[:6000])]
            else:
                fields.append([_human(k), text if v is not None else "unavailable"])
        elif isinstance(v, list) and v and all(isinstance(x, dict) for x in v):
            cols = []
            for row in v[:20]:
                for c, cv in row.items():
                    if c not in cols and not isinstance(cv, (dict, list)):
                        cols.append(c)
            cols = cols[:MAX_COLS]
            if cols:
                blocks += [("h3", f"{_human(k)} ({len(v)})"),
                           ("table", [_human(c) for c in cols], [[_cell(r.get(c)) for c in cols] for r in v[:MAX_ROWS]])]
        elif isinstance(v, list) and v:
            blocks += [("h3", f"{_human(k)} ({len(v)})"), ("ul", [_cell(x) for x in v[:60]])]
        elif isinstance(v, dict) and v and depth < 2:
            sub = _blocks(v, depth + 1)
            if sub:
                blocks += [("h3", _human(k))] + sub
    if fields:
        blocks.insert(0, ("table", ["Field", "Value"], fields))
    return blocks


def sections(results: list) -> list[dict]:
    """results: AgentResult rows of one run, oldest first."""
    return [{"title": f"{_human(r.result_type)} ({r.agent_name})", "label": r.data_label,
             "blocks": ([("p", f"Source: {r.source}")] if r.source else []) + _blocks(r.output or {})}
            for r in results]
