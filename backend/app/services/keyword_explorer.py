"""Keyword Explorer: ideas, metrics, intent, local variants, clusters, topical map, opportunities.

Data labels:
  provider   search volume, CPC, competition, difficulty, intent, 12-month trend, current positions (DataForSEO)
  heuristic  opportunity score, trend %, long-tail / low-competition / local flags, clusters, topical map
  ai         keyword ideas suggested by the AI model (only when no provider is configured; no metrics)
Nothing is estimated: a metric without a provider value stays None and the UI shows "unavailable".
"""
import math
import re
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone

import httpx

from ..config import settings
from . import keyword_free, seo_provider
from .research_sources import language_code

STOP = {"the", "a", "an", "and", "or", "for", "of", "in", "on", "to", "with", "best", "top", "near", "me", "how",
        "what", "is", "are", "my", "your", "vs", "do", "does", "can", "i", "you", "at", "by", "from"}
INTENT_RX = {
    "transactional": r"\b(buy|price|prices|pricing|cost|cheap|deal|discount|order|hire|book|booking|quote|for sale|coupon)\b",
    "commercial": r"\b(best|top|vs|versus|review|reviews|compare|comparison|alternative|alternatives|rated)\b",
    "navigational": r"\b(login|sign in|website|official|contact|phone number|address|hours)\b",
    "informational": r"\b(how|what|why|when|who|where|guide|tutorial|tips|ideas|examples|meaning|definition|is it)\b",
}
INTENT_WEIGHT = {"transactional": 15, "commercial": 12, "informational": 7, "navigational": 2}


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def heuristic_intent(kw: str) -> str:
    for intent in ("transactional", "commercial", "navigational", "informational"):
        if re.search(INTENT_RX[intent], kw, re.I):
            return intent
    return "informational" if len(kw.split()) >= 4 else "commercial"


def _row_from_labs(it: dict, source: str) -> dict:
    """keyword_ideas / keyword_suggestions / keyword_overview item -> row."""
    kd = it.get("keyword_data") or it  # ranked_keywords nests one level deeper
    info = kd.get("keyword_info") or {}
    props = kd.get("keyword_properties") or {}
    intent = (kd.get("search_intent_info") or {}).get("main_intent")
    trend = [m.get("search_volume") for m in reversed(info.get("monthly_searches") or [])
             if isinstance(m, dict)][-12:]
    return {"keyword": (kd.get("keyword") or "").strip().lower(), "volume": info.get("search_volume"),
            "cpc": info.get("cpc"), "competition": info.get("competition_level") or info.get("competition"),
            "difficulty": props.get("keyword_difficulty"), "intent": intent,
            "intent_label": "provider" if intent else None, "trend": trend, "source": source}


def _labs(path: str, payload: dict) -> list[dict]:
    data = seo_provider._post(path, [payload])
    items = []
    for task in data.get("tasks", []):
        for res in task.get("result") or []:
            items += res.get("items") or []
    return items


def provider_keywords(seed: str, country: str, language: str, locations: list[str], limit: int) -> tuple[list[dict], list[str], dict]:
    """All provider calls. Returns rows, errors, raw counts."""
    loc, lang = seo_provider._location(country), language_code(language)
    rows, errors, counts = [], [], {}
    calls = [
        ("keyword_ideas", "/dataforseo_labs/google/keyword_ideas/live",
         {"keywords": [seed], "location_code": loc, "language_code": lang, "limit": limit,
          "include_serp_info": False}),
        ("keyword_suggestions", "/dataforseo_labs/google/keyword_suggestions/live",
         {"keyword": seed, "location_code": loc, "language_code": lang, "limit": limit}),
    ]
    local_terms = local_variants(seed, locations)
    if local_terms:
        calls.append(("local_variants", "/dataforseo_labs/google/keyword_overview/live",
                      {"keywords": local_terms[:100], "location_code": loc, "language_code": lang}))
    for name, path, payload in calls:
        try:
            items = _labs(path, payload)
            counts[name] = len(items)
            rows += [_row_from_labs(it, name) for it in items]
        except (httpx.HTTPError, RuntimeError) as e:
            errors.append(f"{name}: {e}")
    try:
        data = seo_provider._post("/serp/google/autocomplete/live/advanced", [{
            "keyword": seed, "location_code": loc, "language_code": lang}])
        sugg = [it.get("suggestion") for t in data.get("tasks", []) for r in t.get("result") or []
                for it in r.get("items") or [] if it.get("suggestion")]
        counts["autocomplete"] = len(sugg)
        rows += [{"keyword": s.lower(), "volume": None, "cpc": None, "competition": None, "difficulty": None,
                  "intent": None, "intent_label": None, "trend": [], "source": "autocomplete"} for s in sugg]
    except (httpx.HTTPError, RuntimeError) as e:
        errors.append(f"autocomplete: {e}")
    return rows, errors, counts


def ranked_positions(domain: str, country: str, language: str, limit: int = 1000) -> dict[str, dict]:
    """Keywords the domain currently ranks for (provider snapshot, updated weekly by DataForSEO)."""
    items = _labs("/dataforseo_labs/google/ranked_keywords/live", {
        "target": clean_domain(domain), "location_code": seo_provider._location(country),
        "language_code": language_code(language), "limit": limit,
        "order_by": ["keyword_data.keyword_info.search_volume,desc"]})
    out = {}
    for it in items:
        row = _row_from_labs(it, "ranked_keywords")
        serp = (it.get("ranked_serp_element") or {}).get("serp_item") or {}
        row.update({"position": serp.get("rank_group") or serp.get("rank_absolute"),
                    "url": serp.get("url") or serp.get("relative_url"), "etv": serp.get("etv")})
        if row["keyword"]:
            out[row["keyword"]] = row
    return out


def clean_domain(d: str) -> str:
    d = re.sub(r"^https?://", "", (d or "").strip().lower())
    return d.split("/")[0].removeprefix("www.")


def local_variants(seed: str, locations: list[str]) -> list[str]:
    seed = seed.strip().lower()
    out = [f"{seed} near me"]
    for city in locations:
        c = city.strip().lower()
        if c and c not in seed:
            out += [f"{seed} {c}", f"{seed} in {c}", f"best {seed} {c}"]
    return list(dict.fromkeys(out))


def ai_ideas(seed: str, country: str, locations: list[str]) -> list[dict]:
    from . import llm
    out = llm.complete_json(
        role="Keyword Research Agent",
        task=("Suggest up to 60 realistic search queries people use for the seed keyword in the given country: "
              "close variants, questions, long-tail phrases, comparisons and local phrases for the given cities. "
              "Do NOT give search volumes or difficulty: you do not have that data."),
        inputs=llm.wrap_untrusted({"seed": seed, "country": country, "cities": locations}),
        schema_hint='{"keywords": ["..."]}', required={"keywords": list})
    return [{"keyword": str(k).strip().lower(), "volume": None, "cpc": None, "competition": None, "difficulty": None,
             "intent": None, "intent_label": None, "trend": [], "source": "ai"} for k in out["keywords"] if str(k).strip()]


# ---------------------------------------------------------------- enrichment (heuristic, formulas shown in UI)
def _stem(w: str) -> str:
    return w[:5] if len(w) > 5 else w


def _tokens(kw: str, drop: set[str]) -> frozenset:
    return frozenset(_stem(w) for w in re.findall(r"[a-z0-9]+", kw.lower()) if w not in STOP and w not in drop)


def trend_change(trend: list) -> float | None:
    vals = [v for v in trend if isinstance(v, (int, float))]
    if len(vals) < 6:
        return None
    recent, earlier = sum(vals[-3:]) / 3, sum(vals[-6:-3]) / 3
    if earlier == 0:
        return None
    return round((recent - earlier) / earlier * 100, 1)


def opportunity(row: dict) -> float | None:
    """0-100. Volume (log, 40) + ease (100-KD, 35) + intent (15) + position bonus (10). Needs volume and KD."""
    if row["volume"] is None or row["difficulty"] is None:
        return None
    vol = min(40.0, math.log10(row["volume"] + 1) / 5 * 40)  # 100k searches/month -> full 40
    ease = (100 - float(row["difficulty"])) * 0.35
    intent = INTENT_WEIGHT.get(row["intent"] or "", 5) * 15 / 15
    pos = row.get("position")
    bonus = 10 if pos and 4 <= pos <= 20 else (4 if pos and pos <= 3 else (6 if not pos else 0))
    return round(min(100.0, vol + ease + intent + bonus), 1)


def cluster(rows: list[dict], seed: str) -> list[dict]:
    """Lexical clustering: keywords sharing most of their meaningful words (seed words ignored) group together."""
    seed_words = {w for w in re.findall(r"[a-z0-9]+", seed.lower()) if w not in STOP}
    ordered = sorted(rows, key=lambda r: -(r["volume"] or 0))
    clusters: list[dict] = []
    for r in ordered:
        key = _tokens(r["keyword"], seed_words)
        best = None
        for c in clusters:
            if not key and not c["key"]:
                best = c
                break
            inter = len(key & c["key"])
            if inter and inter / max(1, min(len(key), len(c["key"]))) >= 0.67:
                best = c
                break
        if best is None:
            best = {"key": key, "rows": []}
            clusters.append(best)
        best["rows"].append(r)
    out = []
    for i, c in enumerate(clusters):
        head = c["rows"][0]
        name = head["keyword"] if c["key"] else seed
        vols = [r["volume"] for r in c["rows"] if r["volume"] is not None]
        kds = [r["difficulty"] for r in c["rows"] if r["difficulty"] is not None]
        intents = Counter(r["intent"] for r in c["rows"] if r["intent"])
        out.append({"id": i, "name": name, "keywords": [r["keyword"] for r in c["rows"]], "size": len(c["rows"]),
                    "total_volume": sum(vols) if vols else None,
                    "avg_difficulty": round(sum(kds) / len(kds), 1) if kds else None,
                    "main_intent": intents.most_common(1)[0][0] if intents else None})
        for r in c["rows"]:
            r["cluster_id"], r["cluster"] = i, name
    return sorted(out, key=lambda c: -(c["total_volume"] or 0) - c["size"] * 0.001)


PAGE_TYPE = {"transactional": "service / product page", "commercial": "comparison or 'best of' page",
             "informational": "guide / blog post", "navigational": "brand or contact page"}


def topical_map(clusters: list[dict], rows_by_kw: dict[str, dict], seed: str) -> dict:
    """Pillar = the cluster containing the seed (or the largest); each other cluster is a supporting page."""
    if not clusters:
        return {"pillar": None, "pages": []}
    pillar = next((c for c in clusters if seed.lower() in c["keywords"]), clusters[0])
    pages = []
    for c in clusters[:40]:
        primary = max(c["keywords"], key=lambda k: (rows_by_kw[k]["opportunity"] or -1, rows_by_kw[k]["volume"] or -1))
        secondary = [k for k in sorted(c["keywords"], key=lambda k: -(rows_by_kw[k]["volume"] or 0)) if k != primary][:6]
        pages.append({"cluster_id": c["id"], "role": "pillar" if c is pillar else "supporting",
                      "primary_keyword": primary, "secondary_keywords": secondary,
                      "page_type": PAGE_TYPE.get(c["main_intent"] or "", "guide / blog post"),
                      "total_volume": c["total_volume"], "avg_difficulty": c["avg_difficulty"],
                      "already_ranking": [k for k in c["keywords"] if rows_by_kw[k].get("position")][:5]})
    return {"pillar": pillar["name"], "pages": pages}


def _free_metrics(rows: list[dict], seed: str, country: str, info: dict, n_kd: int = 8, n_trend: int = 5) -> None:
    """Without a paid provider: estimated difficulty from the live free SERP for the seed and the shortest
    suggestions, and Google Trends interest for the top few. Every value keeps its own label."""
    picked = sorted(rows, key=lambda r: (r["keyword"] != seed, len(r["keyword"].split()), r["keyword"]))
    kd = {}
    with ThreadPoolExecutor(4) as pool:
        for r, est in zip(picked[:n_kd], pool.map(lambda r: keyword_free.serp_difficulty(r["keyword"], country),
                                                    picked[:n_kd])):
            r["difficulty_est"] = est
            kd[r["keyword"]] = est.get("value")
    info["difficulty_estimates"] = {"keywords": kd, "label": "estimated", "source": "live free SERP (DuckDuckGo)"}
    from .local_keywords import COUNTRY_CC  # local import: local_keywords imports this module
    cc = COUNTRY_CC.get((country or "").strip().lower(), "")
    tr = keyword_free.trends([r["keyword"] for r in picked[:n_trend]], cc)
    info["trends"] = {k: v for k, v in tr.items() if k != "series"}
    for r in picked[:n_trend]:
        series = tr.get("series", {}).get(r["keyword"])
        if series:
            r["trend"], r["trend_label"] = series, "Google Trends (relative 0-100)"


def _stages(plan: list[tuple[str, str]], progress):
    """Reports a stage of the plan to the live progress callback (no callback: does nothing)."""
    steps = [{"key": k, "label": l} for k, l in plan]

    def stage(key: str) -> None:
        if progress:
            try:
                progress(key, steps)
            except Exception:  # noqa: BLE001 - progress display must never break the research
                pass
    return stage


def explore(seed: str, country: str, language: str, locations: list[str], domain: str = "",
            limit: int = 300, progress=None) -> dict:
    """progress(key, plan) is called as each real stage starts; plan lists only the stages this run will do."""
    seed = " ".join(seed.lower().split())
    plan = [("ideas", "Collecting keyword ideas" + (" from the SEO data provider" if settings.seo_provider_enabled
                                                   else " from Google suggestions" + (" and AI" if settings.llm_enabled else ""))),
            ("merge", "Merging duplicates and reading search intent")]
    if domain and settings.seo_provider_enabled:
        plan.append(("rankings", f"Checking where {clean_domain(domain) or domain} ranks"))
    if not settings.seo_provider_enabled:
        plan.append(("estimates", "Estimating difficulty and trends from free sources"))
    plan.append(("clusters", "Grouping keywords into clusters and a topical map"))
    stage = _stages(plan, progress)
    stage("ideas")
    errors, counts, mode = [], {}, "provider"
    free_info: dict = {}
    rows: list[dict] = []
    if settings.seo_provider_enabled:
        rows, errors, counts = provider_keywords(seed, country, language, locations, limit)
    else:
        mode = "no_provider"
        if settings.llm_enabled:
            try:
                rows = ai_ideas(seed, country, locations)
                mode = "ai_ideas"
            except Exception as e:  # noqa: BLE001 - recorded, page still shows local variants
                errors.append(f"AI ideas: {e}")
        rows += [{"keyword": k, "volume": None, "cpc": None, "competition": None, "difficulty": None, "intent": None,
                  "intent_label": None, "trend": [], "source": "local pattern"} for k in local_variants(seed, locations)]
        rows.append({"keyword": seed, "volume": None, "cpc": None, "competition": None, "difficulty": None,
                     "intent": None, "intent_label": None, "trend": [], "source": "seed"})
        free = keyword_free.expand(seed, country, language)
        free_info["autocomplete"] = {k: free[k] for k in ("queries", "failed", "errors", "fetched_at")}
        if free["rows"]:
            mode = "free_sources"
        rows += [{**r, "volume": None, "cpc": None, "competition": None, "difficulty": None, "intent": None,
                  "intent_label": None, "trend": []} for r in free["rows"][:limit]]

    # merge duplicates, keeping provider metrics over empty ones
    stage("merge")
    merged: dict[str, dict] = {}
    for r in rows:
        k = r["keyword"]
        if not k:
            continue
        if k not in merged:
            merged[k] = {**r, "sources": [r["source"]]}
            continue
        m = merged[k]
        m["sources"] = sorted(set(m["sources"] + [r["source"]]))
        for f in ("volume", "cpc", "competition", "difficulty", "intent", "intent_label"):
            if m.get(f) is None and r.get(f) is not None:
                m[f] = r[f]
        if not m["trend"] and r["trend"]:
            m["trend"] = r["trend"]

    positions = {}
    if domain and settings.seo_provider_enabled:
        stage("rankings")
        try:
            positions = ranked_positions(domain, country, language)
        except (httpx.HTTPError, RuntimeError) as e:
            errors.append(f"ranked keywords for {domain}: {e}")

    city_words = [c.strip().lower() for c in locations if c.strip()]
    for k, r in merged.items():
        if not r["intent"]:
            r["intent"], r["intent_label"] = heuristic_intent(k), "heuristic"
        p = positions.get(k) or {}
        r["position"], r["ranking_url"] = p.get("position"), p.get("url")
        r["words"] = len(k.split())
        r["long_tail"] = r["words"] >= 4
        r["low_competition"] = (r["difficulty"] is not None and r["difficulty"] < 30) or \
            (str(r["competition"]).upper() == "LOW")
        r["local"] = "near me" in k or any(c in k for c in city_words)
        r["question"] = bool(re.match(r"^(how|what|why|when|who|where|which|can|is|are|do|does|should)\b", k))
        r["trend_change"] = trend_change(r["trend"])
        r["opportunity"] = opportunity(r)
        r.pop("source", None)

    rows_list = list(merged.values())
    if not settings.seo_provider_enabled:
        stage("estimates")
    if mode != "provider" and rows_list:
        _free_metrics(rows_list, seed, country, free_info)
    stage("clusters")
    clusters = cluster(rows_list, seed)
    by_kw = {r["keyword"]: r for r in rows_list}
    tmap = topical_map(clusters, by_kw, seed)

    # primary = best opportunity in the pillar cluster; secondary = the rest of its top keywords
    pillar = next((p for p in tmap["pages"] if p["role"] == "pillar"), None)
    for r in rows_list:
        r["role"] = "other"
    if pillar:
        by_kw[pillar["primary_keyword"]]["role"] = "primary"
        for k in pillar["secondary_keywords"]:
            by_kw[k]["role"] = "secondary"

    gaps = sorted([r for r in rows_list if not r["position"] and (r["volume"] or 0) > 0],
                  key=lambda r: -(r["opportunity"] or 0))[:50] if positions else []
    striking = sorted([r for r in rows_list if r["position"] and 4 <= r["position"] <= 20],
                      key=lambda r: -(r["volume"] or 0))[:50]
    with_vol = [r for r in rows_list if r["volume"] is not None]
    summary = {
        "keywords": len(rows_list), "with_metrics": len(with_vol),
        "total_volume": sum(r["volume"] for r in with_vol) if with_vol else None,
        "avg_difficulty": round(sum(r["difficulty"] for r in rows_list if r["difficulty"] is not None) /
                                max(1, sum(1 for r in rows_list if r["difficulty"] is not None)), 1)
        if any(r["difficulty"] is not None for r in rows_list) else None,
        "intents": dict(Counter(r["intent"] for r in rows_list)),
        "long_tail": sum(r["long_tail"] for r in rows_list), "low_competition": sum(r["low_competition"] for r in rows_list),
        "local": sum(r["local"] for r in rows_list), "questions": sum(r["question"] for r in rows_list),
        "ranking": sum(1 for r in rows_list if r["position"]), "clusters": len(clusters),
    }
    return {
        "seed": seed, "country": country, "language": language, "locations": locations, "domain": clean_domain(domain),
        "generated_at": _now(), "mode": mode, "provider": seo_provider.PROVIDER_NAME if mode == "provider" else None,
        "provider_calls": counts, "errors": errors, "summary": summary, "free_sources": free_info,
        "rows": sorted(rows_list, key=lambda r: (-(r["opportunity"] or -1), -(r["volume"] or -1))),
        "clusters": clusters, "topical_map": tmap,
        "content_gaps": [{"keyword": r["keyword"], "volume": r["volume"], "difficulty": r["difficulty"],
                          "intent": r["intent"], "opportunity": r["opportunity"]} for r in gaps],
        "striking_distance": [{"keyword": r["keyword"], "position": r["position"], "url": r["ranking_url"],
                               "volume": r["volume"], "difficulty": r["difficulty"]} for r in striking],
        "labels": {"volume/cpc/competition/difficulty/trend/position": "provider (DataForSEO)",
                   "intent": "provider when marked, otherwise heuristic (keyword modifiers)",
                   "opportunity": "heuristic: log volume (40) + ease 100-KD (35) + intent (15) + position bonus (10)",
                   "clusters/topical map": "heuristic (shared meaningful words)",
                   "ideas without provider": "AI-suggested or local patterns, no metrics"},
    }
