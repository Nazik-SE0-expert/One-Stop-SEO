"""Competitor Analysis: who competes, what they rank for, gaps, top pages, content structure, recommendations.

provider   competitor discovery, ranked keywords, positions, volumes, top pages (DataForSEO Labs snapshot)
measured   content structure of competitor top pages (our crawler, robots.txt respected)
heuristic  gap classification, recommendations (rules shown with each recommendation)
"""
import re
from collections import Counter, defaultdict
from datetime import datetime, timezone

import httpx

from ..config import settings
from . import seo_provider
from .keyword_explorer import _labs, clean_domain, heuristic_intent, opportunity, ranked_positions
from .research_sources import crawl_top_pages, language_code


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def discover_competitors(domain: str, country: str, language: str, limit: int = 10) -> list[dict]:
    items = _labs("/dataforseo_labs/google/competitors_domain/live", {
        "target": domain, "location_code": seo_provider._location(country),
        "language_code": language_code(language), "limit": limit + 5,
        "exclude_top_domains": True})
    out = []
    for it in items:
        d = clean_domain(it.get("domain") or "")
        if not d or d == domain:
            continue
        org = ((it.get("metrics") or it.get("full_domain_metrics") or {}).get("organic") or {})
        out.append({"domain": d, "avg_position": it.get("avg_position"), "shared_keywords": it.get("intersections"),
                    "organic_keywords": org.get("count"), "organic_traffic_estimate": org.get("etv")})
    return out[:limit]


def top_pages(domain: str, country: str, language: str, limit: int = 10) -> list[dict]:
    items = _labs("/dataforseo_labs/google/relevant_pages/live", {
        "target": domain, "location_code": seo_provider._location(country),
        "language_code": language_code(language), "limit": limit,
        "order_by": ["metrics.organic.etv,desc"]})
    out = []
    for it in items:
        org = (it.get("metrics") or {}).get("organic") or {}
        out.append({"url": it.get("page_address"), "traffic_estimate": org.get("etv"), "keywords": org.get("count"),
                    "top3": (org.get("pos_1") or 0) + (org.get("pos_2_3") or 0), "top10": org.get("pos_4_10")})
    return out


def structure(pages: list[dict]) -> list[dict]:
    """Measured content structure of a competitor's top pages."""
    urls = [p["url"] for p in pages if p.get("url")][:3]
    out = []
    for p in crawl_top_pages(urls, max_text=2000):
        if p.get("error"):
            out.append({"url": p["url"], "error": p["error"]})
            continue
        out.append({"url": p["url"], "title": p.get("title"), "word_count": p.get("word_count"),
                    "h2_count": len(p.get("h2") or []), "h3_count": len(p.get("h3") or []), "h2": (p.get("h2") or [])[:12],
                    "schema": p.get("jsonld_types") or [], "faq_questions": len(p.get("faq_questions") or []),
                    "lists_tables": p.get("lists_tables"), "has_author": p.get("has_author"), "has_date": p.get("has_date"),
                    "content_type": p.get("content_type")})
    return out


def classify(mine: dict[str, dict], theirs: dict[str, dict[str, dict]]) -> list[dict]:
    """One row per keyword across all domains, with a gap type.

    missing   a competitor ranks top 20, you do not rank
    weak      you rank, but a competitor ranks at least 5 places higher
    shared    both rank within 5 places
    strength  you rank better than every competitor that ranks
    unique    only you rank
    """
    keywords = set(mine) | {k for d in theirs.values() for k in d}
    rows = []
    for k in keywords:
        base = mine.get(k) or next(d[k] for d in theirs.values() if k in d)
        positions = {dom: d[k]["position"] for dom, d in theirs.items() if k in d and d[k].get("position")}
        urls = {dom: d[k].get("url") for dom, d in theirs.items() if k in d}
        my_pos = (mine.get(k) or {}).get("position")
        best_comp = min(positions.values()) if positions else None
        if not my_pos and best_comp and best_comp <= 20:
            gap = "missing"
        elif not my_pos:
            continue
        elif not positions:
            gap = "unique"
        elif best_comp + 5 <= my_pos:
            gap = "weak"
        elif my_pos < best_comp:
            gap = "strength"
        else:
            gap = "shared"
        row = {"keyword": k, "volume": base.get("volume"), "difficulty": base.get("difficulty"),
               "cpc": base.get("cpc"), "intent": base.get("intent") or heuristic_intent(k),
               "intent_label": base.get("intent_label") or "heuristic", "my_position": my_pos,
               "my_url": (mine.get(k) or {}).get("url"), "competitor_positions": positions, "competitor_urls": urls,
               "best_competitor_position": best_comp, "competitors_ranking": len(positions), "gap": gap}
        row["opportunity"] = opportunity({**row, "position": my_pos})
        rows.append(row)
    return sorted(rows, key=lambda r: (-(r["opportunity"] or -1), -(r["volume"] or 0)))


def recommendations(rows: list[dict], comp_pages: dict[str, list[dict]], comp_structure: dict[str, list[dict]],
                    my_structure: list[dict]) -> list[dict]:
    recs = []
    missing = [r for r in rows if r["gap"] == "missing"]
    if missing:
        by_url: dict[str, list[dict]] = defaultdict(list)
        for r in missing:
            for dom, url in r["competitor_urls"].items():
                if url and r["competitor_positions"].get(dom, 99) <= 10:
                    by_url[url].append(r)
        for url, rs in sorted(by_url.items(), key=lambda kv: -sum(r["volume"] or 0 for r in kv[1]))[:6]:
            vol = sum(r["volume"] or 0 for r in rs)
            recs.append({"priority": "high" if vol >= 1000 else "medium", "type": "create_content",
                         "title": f"Create a page to compete with {url}",
                         "detail": f"It ranks top 10 for {len(rs)} keyword(s) you don't rank for "
                                   f"({vol:,} searches/month), e.g. {', '.join(r['keyword'] for r in rs[:4])}.",
                         "keywords": [r["keyword"] for r in rs[:15]], "rule": "missing keywords grouped by competitor URL"})
    weak = sorted([r for r in rows if r["gap"] == "weak"], key=lambda r: -(r["volume"] or 0))[:10]
    if weak:
        recs.append({"priority": "high", "type": "improve_content", "title": f"Improve {len(weak)} page(s) where competitors outrank you",
                     "detail": "; ".join(f"'{r['keyword']}' you #{r['my_position']} vs #{r['best_competitor_position']}"
                                         for r in weak[:5]),
                     "keywords": [r["keyword"] for r in weak], "rule": "you rank, a competitor ranks 5+ places higher"})
    striking = sorted([r for r in rows if r["my_position"] and 4 <= r["my_position"] <= 20],
                      key=lambda r: -(r["volume"] or 0))[:10]
    if striking:
        recs.append({"priority": "medium", "type": "quick_win", "title": f"{len(striking)} striking-distance keywords (positions 4-20)",
                     "detail": "Small on-page improvements and internal links can move these into the top 3: "
                               + ", ".join(r["keyword"] for r in striking[:6]),
                     "keywords": [r["keyword"] for r in striking], "rule": "your position 4-20"})
    comp_schema = Counter(t for pages in comp_structure.values() for p in pages for t in p.get("schema") or [])
    mine = {t for p in my_structure for t in p.get("schema") or []}
    n_comp_pages = sum(len(pages) for pages in comp_structure.values())
    missing_schema = [t for t, n in comp_schema.most_common() if t not in mine and n >= min(2, n_comp_pages)][:5]
    if missing_schema:
        recs.append({"priority": "medium", "type": "schema", "title": "Add structured data competitors use",
                     "detail": f"Used on competitor top pages but not on yours: {', '.join(missing_schema)}.",
                     "keywords": [], "rule": "schema types on 2+ competitor top pages (or the only one analysed), absent from yours"})
    comp_words = [p["word_count"] for pages in comp_structure.values() for p in pages if p.get("word_count")]
    my_words = [p["word_count"] for p in my_structure if p.get("word_count")]
    if comp_words and my_words:
        cm, mm = sorted(comp_words)[len(comp_words) // 2], sorted(my_words)[len(my_words) // 2]
        if mm < cm * 0.6:
            recs.append({"priority": "medium", "type": "depth", "title": "Your top pages are much shorter than competitors'",
                         "detail": f"Median {mm} words vs {cm} on competitor top pages. Cover the subtopics they cover.",
                         "keywords": [], "rule": "your median < 60% of competitor median (measured)"})
    comp_faq = sum(1 for pages in comp_structure.values() for p in pages if p.get("faq_questions"))
    if comp_faq >= 2 and not any(p.get("faq_questions") for p in my_structure):
        recs.append({"priority": "low", "type": "faq", "title": "Add FAQ sections",
                     "detail": f"{comp_faq} competitor top pages answer questions in FAQ form; yours don't.",
                     "keywords": [], "rule": "FAQ blocks on 2+ competitor pages (measured)"})
    return recs


def analyse(domain: str, competitors: list[str], country: str, language: str, max_competitors: int = 3,
            keywords_per_domain: int = 500) -> dict:
    domain = clean_domain(domain)
    errors: list[str] = []
    if not settings.seo_provider_enabled:
        return {"domain": domain, "generated_at": _now(), "mode": "no_provider", "errors": [
            "Competitor keyword data needs DataForSEO (DATAFORSEO_LOGIN / DATAFORSEO_PASSWORD). Without it, use the "
            "Competitors tab to measure competitor pages you name."], "competitors": [], "rows": [],
            "summary": {}, "top_pages": {}, "structure": {}, "recommendations": []}
    discovered = []
    if domain:
        try:
            discovered = discover_competitors(domain, country, language)
        except (httpx.HTTPError, RuntimeError) as e:
            errors.append(f"competitor discovery: {e}")
    chosen = [clean_domain(c) for c in competitors if clean_domain(c)] or [c["domain"] for c in discovered]
    chosen = [c for c in dict.fromkeys(chosen) if c != domain][:max_competitors]

    mine, theirs = {}, {}
    if domain:
        try:
            mine = ranked_positions(domain, country, language, keywords_per_domain)
        except (httpx.HTTPError, RuntimeError) as e:
            errors.append(f"{domain}: {e}")
    for c in chosen:
        try:
            theirs[c] = ranked_positions(c, country, language, keywords_per_domain)
        except (httpx.HTTPError, RuntimeError) as e:
            errors.append(f"{c}: {e}")
    rows = classify(mine, theirs)

    pages, struct = {}, {}
    for d in ([domain] if domain else []) + chosen:
        try:
            pages[d] = top_pages(d, country, language)
        except (httpx.HTTPError, RuntimeError) as e:
            errors.append(f"top pages {d}: {e}")
            pages[d] = []
        struct[d] = structure(pages[d])
    recs = recommendations(rows, {d: pages.get(d, []) for d in chosen}, {d: struct.get(d, []) for d in chosen},
                           struct.get(domain, []))
    gap_counts = Counter(r["gap"] for r in rows)
    comp_table = []
    for c in chosen:
        d = theirs.get(c, {})
        info = next((x for x in discovered if x["domain"] == c), {})
        comp_table.append({
            "domain": c, "keywords_ranked": len(d), "top3": sum(1 for r in d.values() if (r.get("position") or 99) <= 3),
            "top10": sum(1 for r in d.values() if (r.get("position") or 99) <= 10),
            "traffic_estimate": round(sum(r.get("etv") or 0 for r in d.values())) if d else None,
            "missing_for_you": sum(1 for r in rows if r["gap"] == "missing" and c in r["competitor_positions"]),
            "outranks_you": sum(1 for r in rows if r["my_position"] and r["competitor_positions"].get(c, 99) < r["my_position"]),
            "avg_position": info.get("avg_position"), "shared_keywords": info.get("shared_keywords")})
    me = {"domain": domain, "keywords_ranked": len(mine),
          "top3": sum(1 for r in mine.values() if (r.get("position") or 99) <= 3),
          "top10": sum(1 for r in mine.values() if (r.get("position") or 99) <= 10),
          "traffic_estimate": round(sum(r.get("etv") or 0 for r in mine.values())) if mine else None}
    return {
        "domain": domain, "country": country, "language": language, "generated_at": _now(), "mode": "provider",
        "provider": seo_provider.PROVIDER_NAME, "errors": errors, "me": me, "competitors": comp_table,
        "discovered": discovered, "rows": rows[:3000],
        "summary": {"keywords": len(rows), **{k: gap_counts.get(k, 0) for k in ("missing", "weak", "shared", "strength", "unique")},
                    "missing_volume": sum(r["volume"] or 0 for r in rows if r["gap"] == "missing")},
        "top_pages": pages, "structure": struct, "recommendations": recs,
        "labels": {"rankings/volumes/top pages/competitors": "provider (DataForSEO Labs, weekly snapshot)",
                   "traffic_estimate": "provider estimate (ETV), not real visits",
                   "structure": "measured (our crawler)", "gaps/recommendations/opportunity": "heuristic (rules shown)"},
    }
