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
from . import connectors, keyword_free, keyword_studio, relevance, seo_provider
from .connectors import bing as _bing, google_ads as _gads, search_console as _gsc  # noqa: F401 - loads connectors.* submodules
from .research_sources import language_code

STOP = {"the", "a", "an", "and", "or", "for", "of", "in", "on", "to", "with", "best", "top", "near", "me", "how",
        "what", "is", "are", "my", "your", "vs", "do", "does", "can", "i", "you", "at", "by", "from"}
INTENT_RX = {
    "transactional": r"\b(buy|price|prices|pricing|cost|costs|rate|rates|cheap|deal|deals|discount|offer|offers|order|hire|"
                     r"rent|rental|book|booking|reserve|reservation|quote|for sale|coupon|ticket|tickets|package|packages|"
                     r"near me|per person|aed|usd|\$)",
    "commercial": r"\b(best|top|vs|versus|review|reviews|compare|comparison|alternative|alternatives|rated|luxury|private|"
                  r"premium|vip|recommended|worth it)\b",
    "navigational": r"\b(login|sign in|website|official|contact|phone number|address|hours|reddit|tripadvisor|groupon|"
                    r"viator|get your guide|getyourguide)\b",
    "informational": r"\b(how|what|why|when|who|where|guide|tutorial|tips|ideas|examples|meaning|definition|is it|wear|"
                     r"outfit|outfits|clothes|dress|look|looks|hairstyle|safe|allowed|age limit|timings?|weather|history|"
                     r"facts|map|location|inclusions?|itinerary|duration)\b",
}
INTENT_WEIGHT = {"transactional": 15, "commercial": 12, "informational": 7, "navigational": 2}


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def heuristic_intent(kw: str) -> str:
    for intent in ("transactional", "commercial", "navigational", "informational"):
        if re.search(INTENT_RX[intent], kw, re.I):
            return intent
    # No modifier: a service or product phrase ("desert safari in dubai") is usually someone comparing options.
    return "commercial"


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
        primary = c["primary_keyword"]
        secondary = [k for k in sorted(c["keywords"], key=lambda k: -(rows_by_kw[k]["volume"] or 0)) if k != primary][:6]
        pages.append({"cluster_id": c["id"], "role": "pillar" if c is pillar else "supporting",
                      "primary_keyword": primary, "secondary_keywords": secondary,
                      "page_type": PAGE_TYPE.get(c["main_intent"] or "", "guide / blog post"),
                      "total_volume": c["total_volume"], "avg_difficulty": c["avg_difficulty"],
                      "already_ranking": [k for k in c["keywords"] if rows_by_kw[k].get("position")][:5]})
    return {"pillar": pillar["primary_keyword"], "pages": pages}


def _free_metrics(rows: list[dict], seed: str, country: str, info: dict, n_kd: int = 8, n_trend: int = 5) -> None:
    """Without a paid provider: estimated difficulty from the live free SERP for the seed and the shortest
    suggestions, and Google Trends interest for the top few. Every value keeps its own label."""
    picked = sorted(rows, key=lambda r: (r["keyword"] != seed, -(r.get("volume") or 0), len(r["keyword"].split()), r["keyword"]))
    kd = {}
    with ThreadPoolExecutor(4) as pool:
        for r, est in zip(picked[:n_kd], pool.map(lambda r: keyword_free.serp_difficulty(r["keyword"], country),
                                                    picked[:n_kd])):
            r["difficulty_est"] = est
            kd[r["keyword"]] = est.get("value")
            if est.get("value") is not None:
                r.setdefault("meta", {})["difficulty"] = connectors.meta(
                    f"Estimate from live search results ({(est.get('evidence') or {}).get('source', 'DuckDuckGo')})",
                    "difficulty", False, country, "", (est.get("evidence") or {}).get("fetched_at"), est.get("method", ""))
    info["difficulty_estimates"] = {"keywords": kd, "label": "estimated", "source": "live free SERP (DuckDuckGo)"}
    from .local_keywords import COUNTRY_CC  # local import: local_keywords imports this module
    cc = COUNTRY_CC.get((country or "").strip().lower(), "")
    tr = keyword_free.trends([r["keyword"] for r in picked[:n_trend]], cc)
    info["trends"] = {k: v for k, v in tr.items() if k != "series"}
    for r in picked[:n_trend]:
        series = tr.get("series", {}).get(r["keyword"])
        if series and not r.get("trend"):
            r["trend"], r["trend_label"] = series, "Google Trends (relative 0-100)"
            r.setdefault("meta", {})["trend"] = connectors.meta(
                "Google Trends (public website data)", "relative_interest", True, country, "",
                tr.get("fetched_at"), "Relative interest 0-100 among the compared keywords. Not search volume.")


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


DEPTH = {"quick": (100, 5), "standard": (300, 8), "deep": (800, 15)}
EMPTY = {"volume": None, "cpc": None, "competition": None, "difficulty": None, "intent": None, "intent_label": None, "trend": []}
COPY_FIELDS = ("volume", "cpc", "competition", "difficulty", "intent", "intent_label", "trend_months", "cpc_low", "cpc_high",
               "ad_competition_index")


def _ads_row(r: dict) -> dict:
    """Google Ads metrics -> explorer row. Ad competition goes to `competition` (never to difficulty)."""
    return {"keyword": r["keyword"], "volume": r["volume"], "cpc": None, "cpc_low": r["bid_low"], "cpc_high": r["bid_high"],
            "competition": r["ad_competition"], "ad_competition_index": r["ad_competition_index"], "difficulty": None,
            "intent": None, "intent_label": None, "trend": r["trend"], "trend_months": r["trend_months"],
            "meta": dict(r["meta"]), "source": "Google Ads"}


def _provider_meta(row: dict, country: str, language: str) -> None:
    m = row.setdefault("meta", {})
    when = connectors.now_iso()
    if row.get("volume") is not None:
        m.setdefault("volume", connectors.meta("DataForSEO (Google Ads data)", "search_volume", True, country, language, when))
    if row.get("cpc") is not None:
        m.setdefault("cpc", connectors.meta("DataForSEO (Google Ads data)", "cpc", True, country, language, when))
    if row.get("difficulty") is not None:
        m.setdefault("difficulty", connectors.meta("DataForSEO keyword difficulty", "difficulty", False, country, language, when,
                                                   "The provider's own difficulty model: an estimate."))
    if row.get("trend"):
        m.setdefault("trend", connectors.meta("DataForSEO (Google Ads data)", "monthly_searches", True, country, language, when))


def explore(seed: str, country: str, language: str, locations: list[str], domain: str = "",
            limit: int = 300, progress=None, *, org_id: int | None = None, search_engine: str = "google",
            device: str = "all", depth: str = "standard", business_terms: list[str] | None = None,
            site_pages: list[dict] | None = None) -> dict:
    """progress(key, plan) is called as each real stage starts; plan lists only the stages this run will do.

    Data sources, best first: Google Ads Keyword Planner (workspace connected) -> DataForSEO (configured) -> free
    sources (Google or Bing Autocomplete). Search Console / Bing Webmaster add the site's own real queries and
    positions. Every metric carries row["meta"][metric] = {source, type, verified, collected_at, country, language}."""
    seed = " ".join(seed.lower().split())
    search_engine = search_engine if search_engine in ("google", "bing") else "google"
    depth = depth if depth in DEPTH else "standard"
    limit = min(limit, DEPTH[depth][0]) if limit else DEPTH[depth][0]
    n_kd = DEPTH[depth][1]
    use_ads = connectors.configured(org_id, "google_ads")
    use_dfs = settings.seo_provider_enabled
    use_gsc = bool(domain) and connectors.configured(org_id, "search_console")
    use_bing = bool(domain) and search_engine == "bing" and connectors.configured(org_id, "bing")
    from .connectors import gemini as gemini_api
    use_ai = gemini_api.available(org_id) or settings.llm_enabled
    city = locations[0] if locations else ""

    idea_src = ("Google Ads Keyword Planner" if use_ads else "the SEO data provider" if use_dfs
                else ("Bing" if search_engine == "bing" else "Google") + " suggestions")
    plan = [("area", "Reading your website and working out your service area")] if (domain or locations) else []
    plan.append(("ideas", f"Collecting keyword ideas from {idea_src}"))
    if use_ads:
        plan.append(("metrics", "Getting search volumes and 12-month history from Google Ads"))
    plan.append(("merge", "Merging duplicates and reading search intent"))
    if domain and (use_dfs or use_gsc or use_bing):
        plan.append(("rankings", f"Checking where {clean_domain(domain) or domain} ranks"
                     + (" (Search Console)" if use_gsc else "") + (" (Bing Webmaster)" if use_bing else "")))
    if not use_dfs:
        plan.append(("estimates", "Estimating difficulty and trends from live search results"))
    if use_ai:
        plan.append(("ai", "Writing AI search suggestions"))
    plan.append(("clusters", "Grouping keywords into clusters and a topical map"))
    stage = _stages(plan, progress)
    errors_early: list[str] = []
    area_pages = list(site_pages or [])
    site_read = {"pages": len(area_pages), "source": "your saved Website Audit" if area_pages else ""}
    if domain or locations:
        stage("area")
        if domain and not area_pages and relevance.available():
            area_pages, err = relevance.read_site(domain)
            site_read = {"pages": len(area_pages), "source": "a short read of your website" if area_pages else ""}
            if err:
                errors_early.append(f"Reading {clean_domain(domain)} for your service area: {err}")
    area = relevance.service_area(locations, area_pages, country) if relevance.available() else \
        {"source": "", "places": [], "countries": [], "admins": [], "audience_country": country, "notes": []}
    stage("ideas")

    errors, counts, notes = list(errors_early), {}, []
    free_info: dict = {}
    sources_used: list[dict] = []
    rows: list[dict] = []
    mode = "no_provider"

    if use_dfs:
        mode = "provider"
        rows, errs, counts = provider_keywords(seed, country, language, locations, limit)
        errors += errs
        sources_used.append({"name": "DataForSEO", "status": "error" if errs and not rows else "ok", "rows": len(rows)})
        for r in rows:
            _provider_meta(r, country, language)
    if use_ads:
        try:
            res = connectors.google_ads.keyword_ideas(org_id, [seed] + local_variants(seed, locations)[:3], country,
                                                      language, url=domain if domain else "", city=city, limit=limit)
            rows += [_ads_row(r) for r in res["rows"]]
            notes += res["notes"]
            mode = "provider"
            sources_used.append({"name": "Google Ads Keyword Planner", "status": "ok", "rows": len(res["rows"]),
                                 "targeting": res["targeting"]})
        except (connectors.NotConnected, connectors.ApiError) as e:
            errors.append(f"Google Ads: {e}")
            sources_used.append({"name": "Google Ads Keyword Planner", "status": "error", "error": str(e)[:300]})
    if not use_dfs:
        if search_engine == "bing":
            free = keyword_free.expand(seed, country, language, suggest=keyword_free.bing_autocomplete,
                                       extra=relevance.expansion_queries(seed, area))
            label = "Bing Autocomplete"
        else:
            free = keyword_free.expand(seed, country, language, extra=relevance.expansion_queries(seed, area))
            label = "Google Autocomplete"
        free_info["autocomplete"] = {k: free[k] for k in ("queries", "failed", "errors", "fetched_at")}
        free_info["autocomplete"]["engine"] = label
        sources_used.append({"name": label, "status": "ok" if free["rows"] else "error", "rows": len(free["rows"]),
                             "error": "; ".join(free["errors"][:2])})
        if free["rows"] and mode != "provider":
            mode = "free_sources"
        rows += [{**r, **EMPTY, "trend": [], "source": r["source"].replace("Google Autocomplete", label)}
                 for r in free["rows"]]  # the limit is applied after relevance sorting
        rows += [{"keyword": k, **EMPTY, "trend": [], "source": "local pattern"} for k in local_variants(seed, locations)]
        rows.append({"keyword": seed, **EMPTY, "trend": [], "source": "seed"})
        if not use_ads and not rows and settings.llm_enabled:
            try:
                rows = ai_ideas(seed, country, locations)
                mode = "ai_ideas"
            except Exception as e:  # noqa: BLE001 - recorded
                errors.append(f"AI ideas: {e}")

    # merge duplicates, keeping real metrics over empty ones
    merged: dict[str, dict] = {}
    for r in rows:
        k = r["keyword"]
        if not k:
            continue
        if k not in merged:
            merged[k] = {**r, "sources": [r["source"]], "meta": dict(r.get("meta") or {})}
            continue
        m = merged[k]
        m["sources"] = sorted(set(m["sources"] + [r["source"]]))
        for f in COPY_FIELDS:
            if m.get(f) is None and r.get(f) is not None:
                m[f] = r[f]
        if not m["trend"] and r["trend"]:
            m["trend"] = r["trend"]
        for mk, mv in (r.get("meta") or {}).items():
            m["meta"].setdefault(mk, mv)

    # Keep the research on the user's service area and business (see services/relevance.py)
    kept, excluded, rel_counts = relevance.sort_keywords(list(merged.values()), seed, area, business_terms or [],
                                                         area_pages)
    rank = {"in_area": 0, "none": 1, "unknown_area": 1, "nearby": 2}
    kept.sort(key=lambda r: (r["keyword"] != seed, r.get("volume") is None, rank.get(r["location"]["status"], 3)))
    if len(kept) > limit:
        for r in kept[limit:]:
            excluded.append({"keyword": r["keyword"], "reason": f"Over the {depth} depth limit ({limit} keywords)",
                             "kind": "limit", "places": r["location"]["places"]})
        kept = kept[:limit]
    merged = {r["keyword"]: r for r in kept}

    if use_ads:  # volumes for the phrases that came from Autocomplete / patterns
        stage("metrics")
        missing = [k for k, r in merged.items() if r.get("volume") is None][:1000]
        if missing:
            try:
                hist = connectors.google_ads.historical_metrics(org_id, missing, country, language)
                for k, mrow in hist["rows"].items():
                    if k in merged and merged[k].get("volume") is None:
                        a = _ads_row({"keyword": k, **mrow})
                        for f in COPY_FIELDS + ("trend",):
                            if a.get(f) is not None and a.get(f) != []:
                                merged[k][f] = a[f]
                        merged[k]["meta"].update(a["meta"])
                        merged[k]["sources"] = sorted(set(merged[k]["sources"] + ["Google Ads"]))
                counts["google_ads_metrics"] = len(hist["rows"])
            except (connectors.NotConnected, connectors.ApiError) as e:
                errors.append(f"Google Ads metrics: {e}")
    stage("merge")

    positions: dict[str, dict] = {}
    gsc_info: dict | None = None
    cannibal: list[dict] = []
    bing_info: dict | None = None
    if domain and (use_dfs or use_gsc or use_bing):
        stage("rankings")
    if domain and use_dfs:
        try:
            positions = ranked_positions(domain, country, language)
        except (httpx.HTTPError, RuntimeError) as e:
            errors.append(f"ranked keywords for {domain}: {e}")
    if use_gsc:
        try:
            site = connectors.search_console.property_for(org_id, domain)
            if not site:
                errors.append(f"Search Console: {clean_domain(domain)} is not a verified property of the connected Google account.")
            else:
                q = connectors.search_console.query(org_id, site, dimensions=["query"], country_name=country,
                                                    device=device if device != "all" else "", row_limit=5000)
                qp = connectors.search_console.query(org_id, site, dimensions=["query", "page"], country_name=country,
                                                     device=device if device != "all" else "", row_limit=10000)
                seed_words = {w for w in re.findall(r"[a-z0-9]+", seed) if w not in STOP}
                gsc_rows = {g["query"].lower(): g for g in q["rows"]}
                pages_by_q: dict[str, str] = {}
                for g in sorted(qp["rows"], key=lambda g: -g["clicks"]):
                    pages_by_q.setdefault(g["query"].lower(), g["page"])
                added = 0
                for kq, g in gsc_rows.items():
                    if kq not in merged and seed_words & set(re.findall(r"[a-z0-9]+", kq)) and added < 300:
                        merged[kq] = {"keyword": kq, **EMPTY, "trend": [], "sources": ["Search Console"], "meta": {}}
                        added += 1
                for kq, r in merged.items():
                    g = gsc_rows.get(kq)
                    if g:
                        r["gsc"] = {k: g[k] for k in ("clicks", "impressions", "ctr", "position")}
                        r["meta"]["gsc"] = q["meta"]
                        if kq not in positions:
                            positions[kq] = {"position": round(g["position"]), "url": pages_by_q.get(kq), "source": "Search Console"}
                cannibal = keyword_studio.cannibalization_gsc(qp["rows"])
                gsc_info = {"site": site, "start": q["start"], "end": q["end"], "queries": len(q["rows"]), "added": added,
                            "device": device, "source": "Google Search Console"}
                sources_used.append({"name": "Google Search Console", "status": "ok", "rows": len(q["rows"])})
        except (connectors.NotConnected, connectors.ApiError) as e:
            errors.append(f"Search Console: {e}")
            sources_used.append({"name": "Google Search Console", "status": "error", "error": str(e)[:300]})
    if use_bing:
        try:
            site = next((s["site"] for s in connectors.bing.sites(org_id)
                         if clean_domain(s["site"] or "") == clean_domain(domain)), None)
            if site:
                qs = connectors.bing.query_stats(org_id, site)
                agg: dict[str, dict] = {}
                for b in qs["rows"]:
                    a = agg.setdefault(b["query"], {"clicks": 0, "impressions": 0, "positions": []})
                    a["clicks"] += b["clicks"] or 0
                    a["impressions"] += b["impressions"] or 0
                    if b["avg_impression_position"]:
                        a["positions"].append(b["avg_impression_position"])
                for kq, r in merged.items():
                    a = agg.get(kq)
                    if a:
                        r["bing"] = {"clicks": a["clicks"], "impressions": a["impressions"],
                                     "position": round(sum(a["positions"]) / len(a["positions"]), 1) if a["positions"] else None}
                        r["meta"]["bing"] = qs["meta"]
                bing_info = {"site": site, "queries": len(agg), "source": "Bing Webmaster Tools"}
                sources_used.append({"name": "Bing Webmaster Tools", "status": "ok", "rows": len(agg)})
            else:
                errors.append(f"Bing Webmaster: {clean_domain(domain)} is not a verified site of that account.")
        except (connectors.NotConnected, connectors.ApiError) as e:
            errors.append(f"Bing Webmaster: {e}")

    city_words = [c.strip().lower() for c in locations if c.strip()]
    brand = {w for w in re.findall(r"[a-z0-9]+", clean_domain(domain).split(".")[0]) if len(w) > 3} if domain else set()
    core = {w for w in re.findall(r"[a-z0-9]+", seed) if w not in STOP}
    for t in business_terms or []:
        core |= {w for w in re.findall(r"[a-z0-9]+", t.lower()) if w not in STOP}
    now = _now()
    for k, r in merged.items():
        r.setdefault("meta", {})
        if not r["intent"]:
            r["intent"], r["intent_label"] = heuristic_intent(k), "heuristic"
            r["meta"]["intent"] = connectors.meta("Rule: keyword modifiers", "intent", False, country, language, now)
        else:
            r["meta"].setdefault("intent", connectors.meta("DataForSEO search intent", "intent", False, country, language, now))
        p = positions.get(k) or {}
        r["position"], r["ranking_url"] = p.get("position"), p.get("url")
        if p:
            r["meta"]["position"] = connectors.meta(p.get("source") or "DataForSEO ranked keywords", "position",
                                                    True, country, language, now,
                                                    "Average position over the period" if p.get("source") == "Search Console" else "")
        r["words"] = len(k.split())
        r["long_tail"] = r["words"] >= 4
        r["low_competition"] = (r["difficulty"] is not None and r["difficulty"] < 30) or \
            (str(r["competition"]).upper() == "LOW")
        r["local"] = "near me" in k or any(c in k for c in city_words) or \
            (r.get("location") or {}).get("status") in ("in_area", "nearby")
        r["question"] = bool(re.match(r"^(how|what|why|when|who|where|which|can|is|are|do|does|should)\b", k))
        r["trend_change"] = trend_change(r["trend"])
        r["type"] = keyword_studio.keyword_type(r, city_words, brand)
        r.setdefault("cpc_low", None)
        r.setdefault("cpc_high", None)
        r.setdefault("serp_features", None)
        r.pop("source", None)

    rows_list = list(merged.values())
    if not use_dfs:
        stage("estimates")
        if rows_list:
            _free_metrics(rows_list, seed, country, free_info, n_kd=n_kd)
    for r in rows_list:
        r["factors"] = keyword_studio.factors(r, core)
        r["opportunity"], r["opportunity_missing"] = keyword_studio.score(r["factors"])
        r["opportunity_band"] = keyword_studio.band(r["opportunity"])

    ai_search = {"rules": keyword_studio.ai_groups_rules(rows_list), "ai": None, "ai_source": None, "entities": [],
                 "related_topics": [], "groups": [{"key": k, "label": l} for k, l in keyword_studio.AI_GROUPS]}
    if use_ai:
        stage("ai")
        biz = ""
        if area["places"]:
            biz = (f"The business serves: {', '.join(p['label'] for p in area['places'][:6])} ({area['source']}). "
                   f"Searchers are in {country}. Write prompts about this business's area only, not other places.")
        if area_pages:
            biz += " Website: " + "; ".join(filter(None, [area_pages[0].get("title"), " ".join(area_pages[0].get("h1") or [])]))[:300]
        prompt = keyword_studio.ai_groups_prompt(seed, country, city, [r["keyword"] for r in rows_list], biz)
        try:
            if gemini_api.available(org_id):
                out = gemini_api.generate_json(org_id, prompt)
                ai_search["ai_source"] = f"Gemini ({out.pop('_model', '')})"
            else:
                from . import llm
                out = llm.complete_json_system("You write search research suggestions. Answer with JSON only.", prompt,
                                               {k: list for k, _ in keyword_studio.AI_GROUPS})
                ai_search["ai_source"] = f"AI model ({llm.model_name()})"
            ai_search["ai"] = {k: [str(x).strip() for x in out.get(k) or [] if str(x).strip()][:12]
                               for k, _ in keyword_studio.AI_GROUPS}
            ai_search["entities"] = [str(x) for x in out.get("entities") or []][:15]
            ai_search["related_topics"] = [str(x) for x in out.get("related_topics") or []][:10]
        except Exception as e:  # noqa: BLE001 - the rule-based groups still show
            errors.append(f"AI search suggestions: {str(e)[:200]}")

    stage("clusters")
    serp_top = {r["keyword"]: [t["url"] for t in (r.get("difficulty_est") or {}).get("top") or []] for r in rows_list}
    clusters, cluster_method = keyword_studio.cluster(rows_list, seed, serp_top)
    clusters.sort(key=lambda c: (-(c["total_volume"] or 0), -c["size"]))
    by_kw = {r["keyword"]: r for r in rows_list}
    tmap = topical_map(clusters, by_kw, seed)

    pillar = next((p for p in tmap["pages"] if p["role"] == "pillar"), None)
    for r in rows_list:
        r["role"] = "other"
    if pillar:
        by_kw[pillar["primary_keyword"]]["role"] = "primary"
        for k in pillar["secondary_keywords"]:
            by_kw[k]["role"] = "secondary"
    for r in rows_list:
        if site_pages:
            r["suggested_url"] = keyword_studio.suggest_url(r["keyword"], site_pages)

    gaps = sorted([r for r in rows_list if not r["position"] and (r["volume"] or 0) > 0],
                  key=lambda r: -(r["opportunity"] or 0))[:50] if positions else []
    striking = sorted([r for r in rows_list if r["position"] and 4 <= r["position"] <= 20],
                      key=lambda r: -(r["volume"] or 0))[:50]
    with_vol = [r for r in rows_list if r["volume"] is not None]
    kd_vals = [r["difficulty"] for r in rows_list if r["difficulty"] is not None]
    summary = {
        "keywords": len(rows_list), "with_metrics": len(with_vol),
        "total_volume": sum(r["volume"] for r in with_vol) if with_vol else None,
        "avg_difficulty": round(sum(kd_vals) / len(kd_vals), 1) if kd_vals else None,
        "intents": dict(Counter(r["intent"] for r in rows_list)),
        "long_tail": sum(r["long_tail"] for r in rows_list), "low_competition": sum(r["low_competition"] for r in rows_list),
        "local": sum(r["local"] for r in rows_list), "questions": sum(r["question"] for r in rows_list),
        "ranking": sum(1 for r in rows_list if r["position"]), "clusters": len(clusters),
        "hidden": len(excluded),
    }
    serp_titles = [t["title"] for r in rows_list for t in (r.get("difficulty_est") or {}).get("top") or []]
    ai_search["related_topics_found"] = keyword_studio.related_topics(rows_list, seed, serp_titles)
    if not cannibal and site_pages:
        cannibal = keyword_studio.cannibalization_pages([r["keyword"] for r in rows_list], site_pages)
    provider_name = ("Google Ads" if use_ads and any("Google Ads" in r["sources"] for r in rows_list)
                     else (seo_provider.PROVIDER_NAME if use_dfs else None))
    return {
        "seed": seed, "country": country, "language": language, "locations": locations, "domain": clean_domain(domain),
        "search_engine": search_engine, "device": device, "depth": depth, "business_terms": business_terms or [],
        "generated_at": _now(), "mode": mode, "provider": provider_name,
        "provider_calls": counts, "errors": errors, "notes": notes, "summary": summary, "free_sources": free_info,
        "sources_used": sources_used, "gsc": gsc_info, "bing": bing_info,
        "overview": keyword_studio.overview(rows_list, clusters),
        "rows": sorted(rows_list, key=lambda r: (-(r["opportunity"] or -1), -(r["volume"] or -1))),
        "clusters": clusters, "cluster_method": cluster_method, "topical_map": tmap, "ai_search": ai_search,
        "cannibalization": cannibal,
        "relevance": {"area": area, "site_read": site_read, "counts": rel_counts,
                      "excluded": excluded[:600], "excluded_total": len(excluded),
                      "method": "Places recognised with GeoNames names (cities over 15,000 people, regions, countries); "
                                "off-topic rules for downloads, games, jobs, captions, news and other languages"},
        "content_gaps": [{"keyword": r["keyword"], "volume": r["volume"], "difficulty": r["difficulty"],
                          "intent": r["intent"], "opportunity": r["opportunity"]} for r in gaps],
        "striking_distance": [{"keyword": r["keyword"], "position": r["position"], "url": r["ranking_url"],
                               "volume": r["volume"], "difficulty": r["difficulty"]} for r in striking],
        "opportunity_weights": keyword_studio.DEFAULT_WEIGHTS,
        "labels": {"volume/trend": "Google Ads Keyword Planner or DataForSEO when connected (verified); otherwise unavailable",
                   "competition": "Advertising competition from Google Ads (not organic difficulty)",
                   "difficulty": "DataForSEO's difficulty model, or our estimate from live search results (always marked as an estimate)",
                   "position": "Search Console average position or DataForSEO rankings",
                   "intent": "provider when marked, otherwise a rule on keyword modifiers",
                   "opportunity": "weighted factors (volume, difficulty, intent, relevance, competition); an estimate, not a ranking probability",
                   "clusters": cluster_method,
                   "AI search": "AI-written suggestions are separate from measured data and never have volumes"},
    }
