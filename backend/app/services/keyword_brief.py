"""SERP analysis and content briefs for Keyword Research.

SERP analysis uses the best configured results source: DataForSEO or Serper (Google results with SERP features,
People Also Ask, AI Overview where available) and otherwise free DuckDuckGo results (rankings only, labelled as not
Google). Ranking pages are read politely (robots.txt respected) for their headings and questions.

A brief is assembled from that research and the run's own keyword data. When an AI model is connected it proposes the
H1 and heading order from the research (labelled AI-written); otherwise the structure is rule-based from the
competitors' common headings, the cluster's keywords and the questions found.
"""
import re
from collections import Counter

from ..config import settings
from . import connectors, keyword_studio, research_sources

SERP_TTL = 3 * 86400


def serp(org_id: int | None, keyword: str, country: str, language: str, read_pages: int = 5) -> dict:
    """Top results + features for one keyword (cached 3 days per workspace)."""
    key = connectors.cache_key("serp", keyword.lower(), country.lower(), language.lower(), read_pages)
    hit = connectors.cache_get(org_id, "serp", key)
    if hit is not None:
        return {**hit, "cached": True}
    if settings.seo_provider_enabled or settings.serper_api_key:
        rec = research_sources.google_serp(keyword, country, language)
    else:
        rec = research_sources.free_serp(keyword, country)
    data = rec.get("data") or {}
    organic = data.get("organic") or []
    pages = []
    if read_pages and organic:
        for p in research_sources.crawl_top_pages([o["url"] for o in organic[:read_pages]], max_text=0):
            pages.append({k: p.get(k) for k in ("url", "title", "h1", "h2", "h3", "word_count", "content_type",
                                                 "jsonld_types", "faq_questions", "error")})
    out = {"keyword": keyword, "country": country, "language": language, "source": rec.get("provider"),
           "status": rec.get("status"), "error": rec.get("error", ""), "fetched_at": rec.get("retrieved_at"),
           "is_google": rec.get("provider") in ("DataForSEO", "Serper (Google)"),
           "organic": organic[:10], "serp_features": data.get("serp_features"),
           "people_also_ask": data.get("people_also_ask") or [], "related_searches": data.get("related_searches") or [],
           "ai_overview": data.get("ai_overview"), "pages": pages,
           "summary": _summary(pages)}
    if rec.get("status") == "ok":
        connectors.cache_put(org_id, "serp", key, out, SERP_TTL)
    return {**out, "cached": False}


def _summary(pages: list[dict]) -> dict:
    ok = [p for p in pages if p.get("word_count")]
    wc = sorted(p["word_count"] for p in ok)
    types = Counter(p.get("content_type") for p in ok if p.get("content_type"))
    schema = Counter(t for p in ok for t in p.get("jsonld_types") or [])
    return {"pages_read": len(ok), "median_words": wc[len(wc) // 2] if wc else None,
            "content_types": dict(types), "schema_types": dict(schema.most_common(8))}


def _norm(h: str) -> str:
    return " ".join(w for w in keyword_studio.words(h) if w not in keyword_studio.STOP)


def common_headings(pages: list[dict], limit: int = 12) -> list[dict]:
    """H2 themes used by 2+ ranking pages (by their meaningful words)."""
    seen: dict[str, dict] = {}
    for p in pages:
        for h in dict.fromkeys(p.get("h2") or []):
            n = _norm(h)
            if not n or len(n) > 80:
                continue
            e = seen.setdefault(n, {"heading": h.strip(), "pages": 0})
            e["pages"] += 1
    return sorted([e for e in seen.values() if e["pages"] >= 2], key=lambda e: -e["pages"])[:limit]


def brief(org_id: int | None, output: dict, keyword: str = "", cluster: dict | None = None,
          site_pages: list[dict] | None = None, clusters: list[dict] | None = None) -> dict:
    rows = {r["keyword"]: r for r in output.get("rows") or []}
    if cluster:
        primary = cluster.get("primary_keyword") or cluster["name"]
        members = [k for k in cluster.get("keywords") or [] if k in rows]
    else:
        primary = keyword.strip().lower()
        cid = (rows.get(primary) or {}).get("cluster_id")
        members = [k for k, r in rows.items() if cid is not None and r.get("cluster_id") == cid] or [primary]
    prow = rows.get(primary) or {"keyword": primary, "intent": None}
    intent = prow.get("intent") or "informational"
    secondary = [k for k in sorted(members, key=lambda k: -(rows.get(k, {}).get("volume") or 0)) if k != primary][:15]
    s = serp(org_id, primary, output.get("country") or "United States", output.get("language") or "English")
    questions = list(dict.fromkeys(
        [q["question"] for q in s["people_also_ask"] if q.get("question")]
        + [q for p in s["pages"] for q in (p.get("faq_questions") or [])]
        + [k for k in members if rows.get(k, {}).get("question")]
        + (output.get("ai_search") or {}).get("rules", {}).get("informational_questions", [])[:5]))[:15]
    entities = list(dict.fromkeys((output.get("ai_search") or {}).get("entities") or []))
    topics = [t["topic"] for t in (output.get("ai_search") or {}).get("related_topics_found") or []][:15]
    heads = common_headings(s["pages"])
    links = _internal_links(primary, secondary, site_pages or [], clusters or output.get("clusters") or [])
    page_type = keyword_studio.PAGE_TYPE.get(intent, "Guide / blog article")
    structure, h1, how = _structure(org_id, primary, intent, secondary, questions, heads, entities or topics)
    return {
        "keyword": primary, "page_type": page_type, "intent": intent,
        "intent_source": "provider" if prow.get("intent_label") == "provider" else "rule (keyword modifiers)",
        "suggested_url": keyword_studio.slug(primary), "h1": h1, "outline": structure, "outline_source": how,
        "secondary_keywords": [{"keyword": k, "volume": rows.get(k, {}).get("volume")} for k in secondary],
        "questions": questions, "entities": entities[:15], "related_topics": topics,
        "entities_source": "AI-written (from the research run)" if entities else "frequent terms in collected keywords and ranking titles",
        "internal_links": links,
        "serp": {"source": s["source"], "is_google": s["is_google"], "fetched_at": s["fetched_at"],
                 "features": s["serp_features"], "top": [{"rank": o.get("rank"), "url": o["url"], "title": o.get("title")} for o in s["organic"][:10]],
                 "common_headings": heads, "summary": s["summary"],
                 "ai_overview": (s.get("ai_overview") or {}).get("status") if s.get("ai_overview") else None},
        "target_length": s["summary"]["median_words"],
        "target_length_note": "Median word count of the ranking pages that could be read." if s["summary"]["median_words"] else
                              "No ranking page could be read, so no length is suggested.",
        "metrics": {k: prow.get(k) for k in ("volume", "difficulty", "cpc_low", "cpc_high", "opportunity")},
        "generated_at": connectors.now_iso(),
    }


def _structure(org_id: int | None, primary: str, intent: str, secondary: list[str], questions: list[str],
               heads: list[dict], entities: list[str]) -> tuple[list[dict], str, str]:
    from .connectors import gemini as gemini_api
    if gemini_api.available(org_id) or settings.llm_enabled:
        prompt = (
            "Write the outline of a web page for the keyword below, using ONLY the research given. Return JSON "
            '{"h1": "...", "outline": [{"h2": "...", "h3": ["..."], "covers": ["keyword or question it covers"]}]}. '
            "6-10 H2 sections; the last can be an FAQ built from the questions. Do not invent facts or numbers.\n"
            f"Keyword: {primary}\nSearch intent: {intent}\nSecondary keywords: {', '.join(secondary)}\n"
            f"Questions searchers ask: {' | '.join(questions)}\n"
            f"Headings used by 2+ ranking pages: {' | '.join(h['heading'] for h in heads)}\n"
            f"Entities / topics: {', '.join(entities[:15])}")
        try:
            if gemini_api.available(org_id):
                out = gemini_api.generate_json(org_id, prompt)
                src = f"AI-written outline (Gemini {out.pop('_model', '')}) from the research"
            else:
                from . import llm
                out = llm.complete_json_system("You plan web page outlines from research. JSON only.", prompt,
                                               {"h1": str, "outline": list})
                src = f"AI-written outline ({llm.model_name()}) from the research"
            outline = [{"h2": str(o.get("h2", "")).strip(), "h3": [str(x) for x in o.get("h3") or []][:6],
                        "covers": [str(x) for x in o.get("covers") or []][:6]} for o in out.get("outline") or [] if o.get("h2")]
            if outline:
                return outline[:12], str(out.get("h1") or primary.capitalize()), src
        except Exception:  # noqa: BLE001 - rule-based outline below
            pass
    outline = []
    lead = {"transactional": f"{primary.capitalize()}: what you get", "commercial": f"How to choose: {primary}",
            "informational": f"What is {primary}?", "navigational": f"About {primary}"}.get(intent, primary.capitalize())
    outline.append({"h2": lead, "h3": [], "covers": [primary]})
    for h in heads[:5]:
        outline.append({"h2": h["heading"], "h3": [], "covers": [f"used by {h['pages']} ranking pages"]})
    for k in secondary[:5]:
        outline.append({"h2": k.capitalize(), "h3": [], "covers": [k]})
    if questions:
        outline.append({"h2": "Frequently asked questions", "h3": questions[:8], "covers": ["questions"]})
    h1 = primary.capitalize() + (" – prices, options and booking" if intent == "transactional" else "")
    return outline, h1, "rule-based: ranking pages' common headings, the cluster's keywords and the questions found"


def _internal_links(primary: str, secondary: list[str], pages: list[dict], clusters: list[dict]) -> list[dict]:
    out, seen = [], set()
    for c in clusters[:30]:
        kw = c.get("primary_keyword") or c.get("name")
        if not kw or kw == primary:
            continue
        hit = keyword_studio.suggest_url(kw, pages)
        if hit and hit["url"] not in seen:
            seen.add(hit["url"])
            out.append({"anchor": kw, "url": hit["url"], "direction": "link from this page", "why": f"Related topic '{kw}' ({hit['match']}% word match)"})
    for k in secondary[:10]:
        hit = keyword_studio.suggest_url(k, pages)
        if hit and hit["url"] not in seen:
            seen.add(hit["url"])
            out.append({"anchor": k, "url": hit["url"], "direction": "link to this page",
                        "why": f"That page already covers '{k}'; link it to the new page with this anchor"})
    if not pages:
        out.append({"anchor": "", "url": "", "direction": "", "why": "Run a Website Audit so your pages can be matched for internal links."})
    return out[:15]


def slug_ok(s: str) -> bool:
    return bool(re.fullmatch(r"/[a-z0-9\-/]*", s or ""))
