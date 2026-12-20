"""Local Keyword Intelligence: business analysis -> discovery -> local expansion -> intent -> NLP -> scoring -> report.

Zero mandatory cost. Every keyword and figure says where it came from:
  measured   Google Autocomplete suggestions (public suggest endpoint, collected live), crawled website/competitor pages
  provider   search volume, difficulty, CPC (DataForSEO, only if configured)
  ai         ideas, entities and GBP post ideas from the configured model (Ollama local, Anthropic or OpenAI), optional
  heuristic  local/near-me patterns, conversational templates, intent guesses, clusters, the Local Keyword Score
Search volume is never estimated: without a provider it is None and the score uses the other components.
"""
import math
import re
import time
from collections import Counter
from datetime import datetime, timezone

import httpx

from ..config import settings
from . import llm, seo_provider
from .keyword_explorer import STOP, _labs, _stages, _row_from_labs, clean_domain, cluster, heuristic_intent
from .research_sources import crawl_top_pages, entities as nl_entities, language_code

MODES = ("full", "local", "competitor", "nlp")

# Our own transparent weights (not Local Falcon's WYN formula, which is not public).
WEIGHTS = {"demand": 20, "commercial_intent": 25, "business_relevance": 20, "competition": 15, "local_relevance": 10,
           "lead_potential": 10}
INTENT_SCORE = {"transactional": 100, "commercial": 75, "informational": 35, "navigational": 15}
LEAD_PLUS = r"\b(near me|emergency|24/7|24 hour|same day|urgent|price|prices|cost|quote|book|booking|hire|best|company|" \
            r"services?|repair|install|installation|contractor|cheap|affordable|top rated|certified|professional|deals?)\b"
LEAD_MINUS = r"\b(diy|free|jobs?|salary|course|training|how to become|career|vacancy|vacancies|wiki|meaning|definition)\b"
# Words that say where/how, not what: ignored when judging business relevance.
NEUTRAL = {"near", "best", "price", "prices", "cost", "costs", "cheap", "affordable", "company", "companies", "service",
           "services", "local", "top", "rated", "reliable", "professional", "much", "find", "offers", "provides",
           "area", "nearby", "open", "now", "today", "online", "number", "contact"}
QUESTION_RX = r"^(how|what|why|when|who|where|which|can|is|are|do|does|should)\b"
COUNTRY_CC = {"united states": "us", "usa": "us", "united kingdom": "gb", "uk": "gb", "canada": "ca", "australia": "au",
              "united arab emirates": "ae", "uae": "ae", "pakistan": "pk", "india": "in", "saudi arabia": "sa",
              "germany": "de", "france": "fr", "qatar": "qa", "kuwait": "kw", "oman": "om", "bahrain": "bh",
              "new zealand": "nz", "ireland": "ie", "singapore": "sg", "south africa": "za"}


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _words(s: str) -> list[str]:
    return re.findall(r"[a-z0-9]+", (s or "").lower())


def _stem(w: str) -> str:
    return w[:5] if len(w) > 5 else w


def _meaningful(s: str) -> set[str]:
    return {_stem(w) for w in _words(s) if w not in STOP and len(w) > 2}


# ---------------------------------------------------------------- 1. business analysis
def analyse_business(category: str, seed: str, services: list[str], website: str) -> dict:
    out = {"category": category, "services": services, "website": website, "pages": [], "terms": [], "errors": []}
    if website:
        url = website if website.startswith("http") else f"https://{website}"
        pages = crawl_top_pages([url], max_text=20000, user_urls={url})
        for p in pages:
            if p.get("error"):
                out["errors"].append(f"{p['url']}: {p['error']}")
                continue
            out["pages"].append({"url": p["url"], "title": p.get("title"), "h1": p.get("h1"), "h2": (p.get("h2") or [])[:20],
                                 "word_count": p.get("word_count"), "text": p.get("text", "")})
        heads = " ".join(f"{p['title']} {' '.join(p['h1'] or [])} {' '.join(p['h2'])}" for p in out["pages"])
        out["terms"] = [w for w, _ in Counter(w for w in _words(heads) if w not in STOP and len(w) > 3).most_common(25)]
    out["vocabulary"] = sorted(_meaningful(" ".join([category, seed, *services, *out["terms"]])))
    return out


# ---------------------------------------------------------------- 2. discovery: Google Autocomplete (free)
def autocomplete(query: str, country: str, language: str) -> list[str]:
    """Google's public suggest endpoint (no key). Unofficial: may rate-limit; failures are recorded, not hidden."""
    params = {"client": "firefox", "q": query, "hl": language_code(language)}
    cc = COUNTRY_CC.get(country.strip().lower())
    if cc:
        params["gl"] = cc
    r = httpx.get("https://suggestqueries.google.com/complete/search", params=params, timeout=15,
                  headers={"User-Agent": settings.crawler_user_agent})
    r.raise_for_status()
    data = r.json()
    return [s.strip().lower() for s in (data[1] if isinstance(data, list) and len(data) > 1 else []) if isinstance(s, str)]


def discover(cores: list[str], city: str, country: str, language: str, questions: bool, max_queries: int = 30) -> tuple[dict, list, int]:
    """Returns {keyword: best suggestion rank}, errors, queries made."""
    queries = []
    for c in cores:
        queries += [c, f"{c} {city}".strip() if city else c, f"{c} near"]
        if questions:
            queries += [f"{q} {c}" for q in ("how much", "who", "where", "which", "what", "best")]
    queries = list(dict.fromkeys(q for q in queries if q.strip()))[:max_queries]
    found: dict[str, int] = {}
    errors, made = [], 0
    for q in queries:
        try:
            for i, s in enumerate(autocomplete(q, country, language)):
                found[s] = min(found.get(s, 99), i)
            made += 1
        except (httpx.HTTPError, ValueError) as e:
            errors.append(f"autocomplete '{q}': {e}")
            if len(errors) >= 3 and not made:
                break  # blocked or offline: stop instead of hammering the endpoint
        time.sleep(0.25)
    return found, errors, made


# ---------------------------------------------------------------- 3. local expansion + conversational templates
def local_patterns(cores: list[str], city: str, areas: list[str]) -> list[str]:
    out = []
    for c in cores:
        out.append(f"{c} near me")
        if city and city.lower() not in c:
            out += [f"{c} {city}", f"{c} in {city}", f"best {c} {city}", f"{c} {city} price"]
        for a in areas:
            out += [f"{c} {a}", f"{c} near {a}"]
    return [k.lower() for k in dict.fromkeys(out)]


def conversational_patterns(cores: list[str], city: str, areas: list[str]) -> list[str]:
    where = city or "my area"
    out = []
    for c in cores[:4]:
        out += [f"who offers {c} in {where}", f"where can i find reliable {c} in {where}",
                f"how much does {c} cost in {where}", f"what is the best {c} company in {where}"]
        for a in areas[:2]:
            out.append(f"which company provides {c} near {a}")
    return [k.lower() for k in dict.fromkeys(out)]


# ---------------------------------------------------------------- 4. competitors
def _phrases(text: str) -> Counter:
    w = [x for x in _words(text) if len(x) > 2]
    grams = Counter()
    for n in (2, 3):
        for i in range(len(w) - n + 1):
            g = w[i:i + n]
            if g[0] in STOP or g[-1] in STOP or any(x.isdigit() for x in g):
                continue
            grams[" ".join(g)] += 1
    return grams


def competitor_gaps(competitors: list[str], my_text: str, keywords: list[str]) -> dict:
    urls = [c if c.startswith("http") else f"https://{c}" for c in competitors][:5]
    pages = crawl_top_pages(urls, max_text=20000, user_urls=set(urls))
    my = my_text.lower()
    comp_out, phrase_sites = [], {}
    for p in pages:
        if p.get("error"):
            comp_out.append({"url": p["url"], "error": p["error"]})
            continue
        heads = [p.get("title") or "", *(p.get("h1") or []), *(p.get("h2") or []), *(p.get("h3") or [])]
        comp_out.append({"url": p["url"], "domain": clean_domain(p["url"]), "title": p.get("title"),
                         "word_count": p.get("word_count"), "headings": [h for h in heads[1:] if h][:25],
                         "schema": p.get("jsonld_types") or [], "faq_questions": len(p.get("faq_questions") or [])})
        grams = _phrases(" ".join(heads) + " " + (p.get("text") or "")[:8000])
        for g, n in grams.items():
            if n >= 2 or any(g in h.lower() for h in heads):
                phrase_sites.setdefault(g, set()).add(clean_domain(p["url"]))
    gaps = sorted(({"phrase": g, "competitors": sorted(s), "count": len(s)} for g, s in phrase_sites.items()
                   if g not in my), key=lambda x: (-x["count"], x["phrase"]))[:60]
    covered = []
    for k in keywords:
        core = " ".join(w for w in _words(k) if w not in STOP)
        if not core:
            continue
        sites = sorted({c["domain"] for c, p in zip(comp_out, pages) if not c.get("error") and core in (p.get("text") or "").lower()})
        if sites and core not in my:
            covered.append({"keyword": k, "competitors": sites})
    return {"competitors": comp_out, "topic_gaps": gaps, "keywords_they_cover": covered[:60], "pages": pages}


# ---------------------------------------------------------------- 5. NLP
def rule_entities(texts: list[str], extra: list[str]) -> list[dict]:
    """Capitalised multi-word names seen at least twice (rule-based; Google NL is used instead when configured)."""
    c = Counter()
    for t in texts:
        for m in re.findall(r"\b([A-Z][a-zA-Z&'-]+(?:\s+[A-Z][a-zA-Z&'-]+){0,3})\b", t or ""):
            if m.lower() not in STOP and len(m) > 3:
                c[m] += 1
    out = [{"name": n, "mentions": k, "source": "rule-based (capitalised names in crawled pages)"} for n, k in c.most_common(40) if k >= 2]
    out += [{"name": e, "mentions": None, "source": "input"} for e in extra if e]
    return out[:50]


def related_terms(keywords: list[str], texts: list[str], seed_words: set[str]) -> list[dict]:
    c = Counter()
    for k in keywords:
        c.update(w for w in _words(k) if w not in STOP and len(w) > 2 and _stem(w) not in seed_words)
    page = Counter()
    for t in texts:
        page.update(set(w for w in _words(t) if w not in STOP and len(w) > 3))
    terms = [{"term": w, "in_keywords": n, "pages": page.get(w, 0)} for w, n in c.most_common(60)]
    return sorted(terms, key=lambda x: -(x["in_keywords"] * 2 + x["pages"]))[:40]


# ---------------------------------------------------------------- 6. score
def score(row: dict, vocab: set[str], places: list[str]) -> tuple[float | None, dict, int]:
    """Local Keyword Score 0-100. Components without data are left out and the weights rebalanced."""
    k = row["keyword"]
    comp: dict[str, float | None] = {}
    if row.get("volume") is not None:
        comp["demand"] = min(100.0, math.log10(row["volume"] + 1) / 4 * 100)  # 10,000/month = 100
    elif row.get("autocomplete_rank") is not None:
        comp["demand"] = max(20.0, 100 - row["autocomplete_rank"] * 8)  # Google suggests it: relative signal only
    else:
        comp["demand"] = 0.0  # no evidence anyone searches it (generated phrase): scored 0, never guessed
    comp["commercial_intent"] = INTENT_SCORE.get(row["intent"], 40)
    place_stems = {_stem(w) for p in places for w in _words(p)}
    kw = _meaningful(k) - place_stems - {_stem(w) for w in NEUTRAL}
    comp["business_relevance"] = round(100 * len(kw & vocab) / len(kw)) if kw and vocab else None
    comp["competition"] = (100 - float(row["difficulty"])) if row.get("difficulty") is not None else None
    low = k.lower()
    comp["local_relevance"] = 100 if any(p and p in low for p in places) else (90 if "near me" in low or " near " in f" {low} " else 0)
    if re.search(LEAD_MINUS, low):
        comp["lead_potential"] = 5
    else:
        base = {"transactional": 70, "commercial": 55, "informational": 25, "navigational": 10}.get(row["intent"], 30)
        comp["lead_potential"] = min(100, base + 15 * len(re.findall(LEAD_PLUS, low)))
    used = {c: w for c, w in WEIGHTS.items() if comp.get(c) is not None}
    total = sum(used.values())
    val = round(sum(comp[c] * w for c, w in used.items()) / total, 1) if total else None
    return val, {c: (round(v, 1) if v is not None else None) for c, v in comp.items()}, total


# ---------------------------------------------------------------- AI (optional)
def ai_layer(business: dict, seed: str, city: str, areas: list[str], country: str) -> dict:
    return llm.complete_json(
        role="Local Keyword Research Agent",
        task=("For this local business, suggest (1) up to 40 traditional local search keywords (services + city, area "
              "and near-me variants), (2) up to 20 conversational AI-search questions people ask ChatGPT or Google AI "
              "Overviews, (3) up to 20 entities (places, service types, brands, materials) relevant to the topic, "
              "(4) up to 20 NLP/semantic terms, and (5) 4 Google Business Profile post ideas. Do NOT give search "
              "volumes, difficulty or rankings: you do not have that data."),
        inputs=llm.wrap_untrusted({"category": business["category"], "services": business["services"], "seed": seed,
                                   "city": city, "areas": areas, "country": country,
                                   "website_headings": [h for p in business["pages"] for h in (p["h1"] or []) + p["h2"]][:40]}),
        schema_hint='{"traditional": ["..."], "conversational": ["..."], "entities": ["..."], "nlp_terms": ["..."], '
                    '"gbp_posts": [{"type": "Offer|Update|Event|FAQ", "title": "...", "keyword": "...", "outline": "...", "cta": "..."}]}',
        required={"traditional": list, "conversational": list})


def gbp_post_templates(top: list[dict], city: str, business_name: str) -> list[dict]:
    where = f" in {city}" if city else ""
    kinds = [("Update", "Learn more", "What your {k} service includes{w}, the areas you cover and how to book."),
             ("Offer", "Call now", "A time-limited offer on {k}{w}: what is included, the price or discount you set, and the end date."),
             ("FAQ", "Learn more", "Answer one real customer question about {k}{w} in 2-3 sentences."),
             ("Event", "Book", "A seasonal or same-week availability post for {k}{w} with the dates you choose.")]
    out = []
    for (t, cta, outline), r in zip(kinds, top):
        out.append({"type": t, "keyword": r["keyword"], "title": f"{r['keyword'].title()}{' | ' + business_name if business_name else ''}",
                    "outline": outline.format(k=r["keyword"], w=where), "cta": cta, "source": "rule-based template"})
    return out


# ---------------------------------------------------------------- pipeline
def research(seed: str, category: str, city: str, areas: list[str], country: str, language: str, website: str = "",
             competitors: list[str] | None = None, services: list[str] | None = None, mode: str = "full",
             business_name: str = "", progress=None) -> dict:
    """progress(key, plan) is called as each real stage starts; plan lists only the stages this run will do."""
    mode = mode if mode in MODES else "full"
    seed = " ".join(seed.lower().split())
    city = city.strip()
    areas = [a.strip() for a in areas if a.strip()][:10]
    services = [s.strip().lower() for s in (services or []) if s.strip()][:8]
    competitors = [c.strip() for c in competitors or [] if c.strip()]
    errors: list[str] = []
    steps: dict[str, str] = {}
    sources: dict[str, dict] = {}
    plan = [("business", "Reading the business" + (" website" if website.strip() else " details")),
            ("discovery", "Finding what people search on Google")]
    if mode in ("full", "local"):
        plan.append(("local", f"Building local keywords for {city.strip() or 'your area'}"))
    if settings.llm_enabled:
        plan.append(("ai", "Asking AI for search and conversational keywords"))
    if competitors and mode in ("full", "competitor", "nlp"):
        plan.append(("competitors", f"Comparing {min(len(competitors), 5)} competitor site(s)"))
    if settings.seo_provider_enabled:
        plan.append(("metrics", "Getting search volume and difficulty"))
    plan += [("score", "Scoring every keyword"), ("nlp", "Extracting topics, entities and questions"),
             ("report", "Writing the report and Business Profile post ideas")]
    stage = _stages(plan, progress)

    # 1 business
    stage("business")
    business = analyse_business(category, seed, services, website)
    errors += business.pop("errors")
    steps["business_analysis"] = f"{len(business['pages'])} page(s) crawled" if website else "no website given"
    vocab = set(business["vocabulary"])
    cores = list(dict.fromkeys([seed, *[s for s in services if s != seed][:3], *([category.lower()] if category else [])]))

    rows: dict[str, dict] = {}

    def add(k: str, source: str, rank: int | None = None):
        k = " ".join(k.lower().split()).strip(" ?.!")
        if len(k) < 3 or len(k) > 120:
            return
        r = rows.setdefault(k, {"keyword": k, "sources": [], "autocomplete_rank": None, "volume": None, "difficulty": None,
                                "cpc": None, "intent": None, "intent_label": None})
        if source not in r["sources"]:
            r["sources"].append(source)
        if rank is not None:
            r["autocomplete_rank"] = rank if r["autocomplete_rank"] is None else min(r["autocomplete_rank"], rank)

    add(seed, "seed")
    # 2 discovery (free)
    stage("discovery")
    found, ac_err, made = discover(cores, city, country, language, questions=mode in ("full", "nlp", "local"),
                                   max_queries=30 if mode == "full" else 18)
    for k, rank in found.items():
        add(k, "google autocomplete", rank)
    errors += ac_err
    steps["google_autocomplete"] = f"{made} queries, {len(found)} suggestions"
    # 3 local expansion
    if mode in ("full", "local"):
        stage("local")
        for k in local_patterns(cores, city, areas):
            add(k, "local pattern")
        steps["local_expansion"] = f"city {city or '-'}, {len(areas)} area(s)"
    for k in conversational_patterns(cores, city, areas):
        add(k, "ai-search template")
    # AI layer (optional)
    ai = None
    if settings.llm_enabled:
        stage("ai")
        try:
            ai = ai_layer(business, seed, city, areas, country)
            for k in ai.get("traditional", []):
                add(str(k), "ai")
            for k in ai.get("conversational", []):
                add(str(k), "ai (conversational)")
            steps["ai"] = f"{llm.model_name()}"
        except Exception as e:  # noqa: BLE001 - recorded; everything else still works
            errors.append(f"AI layer: {e}")
            steps["ai"] = "failed"
    else:
        steps["ai"] = "not configured (optional: LLM_PROVIDER=ollama for free local AI)"

    # 4 competitors
    comp = {"competitors": [], "topic_gaps": [], "keywords_they_cover": []}
    comp_pages = []
    if competitors and mode in ("full", "competitor", "nlp"):
        stage("competitors")
        my_text = " ".join(p["text"] for p in business["pages"])
        comp = competitor_gaps(competitors, my_text, list(rows))
        comp_pages = comp.pop("pages")
        for g in comp["topic_gaps"][:20]:
            add(f"{g['phrase']} {city}".strip() if city else g["phrase"], "competitor gap")
        steps["competitors"] = f"{sum(1 for c in comp['competitors'] if not c.get('error'))}/{len(competitors[:5])} crawled"

    # provider metrics (optional)
    if settings.seo_provider_enabled:
        stage("metrics")
        try:
            items = _labs("/dataforseo_labs/google/keyword_overview/live", {
                "keywords": list(rows)[:700], "location_code": seo_provider._location(country),
                "language_code": language_code(language)})
            for it in items:
                m = _row_from_labs(it, "provider")
                r = rows.get(m["keyword"])
                if r:
                    r.update({"volume": m["volume"], "difficulty": m["difficulty"], "cpc": m["cpc"]})
                    if m["intent"]:
                        r["intent"], r["intent_label"] = m["intent"], "provider"
            steps["metrics"] = f"{seo_provider.PROVIDER_NAME}: {len(items)} keywords with data"
        except (httpx.HTTPError, RuntimeError) as e:
            errors.append(f"keyword metrics: {e}")
    else:
        steps["metrics"] = "no provider: volume/difficulty unavailable (score uses the other components)"

    # intent, flags, score
    stage("score")
    places = [p.lower() for p in [city, *areas] if p]
    for r in rows.values():
        k = r["keyword"]
        if not r["intent"]:
            r["intent"], r["intent_label"] = heuristic_intent(k), "heuristic"
        r["words"] = len(k.split())
        r["question"] = bool(re.match(QUESTION_RX, k))
        r["local"] = "near me" in k or any(p in k for p in places)
        r["conversational"] = r["question"] or r["words"] >= 6 or "ai (conversational)" in r["sources"] or "ai-search template" in r["sources"]
        r["list"] = "ai_search" if r["conversational"] else "traditional"
        r["score"], r["breakdown"], r["weight_used"] = score(r, vocab, places)
        r["trend"] = []
    row_list = sorted(rows.values(), key=lambda r: (-(r["score"] or -1), r["keyword"]))
    clusters = cluster(row_list, seed) if mode in ("full", "nlp", "local") else []

    # 5 NLP
    stage("nlp")
    texts = [p["text"] for p in business["pages"]] + [p.get("text") or "" for p in comp_pages if not p.get("error")]
    ent = {"items": [], "source": "none"}
    nl_pages = [{"url": "site", "text": t} for t in texts if t]
    if settings.google_nl_api_key and nl_pages:
        res = nl_entities(nl_pages, language)
        ent = {"items": res.get("data", {}).get("entities", []) if res.get("status") == "ok" else [], "source": "Google Cloud Natural Language"}
        if res.get("error"):
            errors.append(f"entities: {res['error']}")
    if not ent["items"]:
        ent = {"items": rule_entities(texts, [category, city, *areas]), "source": "rule-based"}
    if ai and ai.get("entities"):
        ent["items"] += [{"name": str(e), "mentions": None, "source": "ai"} for e in ai["entities"][:20]]
    terms = related_terms(list(rows), texts, _meaningful(seed))
    if ai and ai.get("nlp_terms"):
        known = {t["term"] for t in terms}
        terms += [{"term": str(t).lower(), "in_keywords": None, "pages": None, "source": "ai"} for t in ai["nlp_terms"] if str(t).lower() not in known][:20]
    questions = [r["keyword"] for r in row_list if r["question"]][:40]

    # 6 report
    stage("report")
    money = [r for r in row_list if r["intent"] in ("transactional", "commercial") and r["score"] is not None]
    primary = (next((r for r in money if r["local"]), None) or (money[0] if money else (row_list[0] if row_list else None)))
    secondary = [r["keyword"] for r in money if primary and r["keyword"] != primary["keyword"]][:8]
    posts = []
    if ai and ai.get("gbp_posts"):
        posts = [{**p, "source": "ai"} for p in ai["gbp_posts"] if isinstance(p, dict)][:6]
    if not posts:
        posts = gbp_post_templates([r for r in money if r["local"]][:4] or money[:4], city, business_name)
    with_dem = [r for r in row_list if r["volume"] is not None or r["autocomplete_rank"] is not None]
    summary = {
        "keywords": len(row_list), "traditional": sum(1 for r in row_list if r["list"] == "traditional"),
        "ai_search": sum(1 for r in row_list if r["list"] == "ai_search"), "local": sum(r["local"] for r in row_list),
        "questions": len(questions), "with_volume": sum(1 for r in row_list if r["volume"] is not None),
        "with_demand_signal": len(with_dem), "autocomplete": len(found), "competitor_gaps": len(comp["topic_gaps"]),
        "avg_score": round(sum(r["score"] for r in row_list if r["score"] is not None) / max(1, sum(1 for r in row_list if r["score"] is not None)), 1),
        "intents": dict(Counter(r["intent"] for r in row_list)),
    }
    return {
        "seed": seed, "category": category, "city": city, "areas": areas, "country": country, "language": language,
        "website": clean_domain(website), "competitor_inputs": competitors, "mode": mode, "generated_at": _now(),
        "steps": steps, "errors": errors[:20], "summary": summary,
        "business": {k: v for k, v in business.items() if k != "pages"} | {
            "pages": [{k: v for k, v in p.items() if k != "text"} for p in business["pages"]]},
        "rows": row_list, "clusters": clusters,
        "competitor_analysis": comp,
        "nlp": {"entities": ent["items"][:60], "entities_source": ent["source"], "related_terms": terms[:50], "questions": questions},
        "report": {"primary_keyword": primary["keyword"] if primary else None, "secondary_keywords": secondary,
                   "nlp_terms": [t["term"] for t in terms[:15]], "entities": [e["name"] for e in ent["items"][:15]],
                   "locations": [p for p in [city, *areas] if p], "gbp_posts": posts},
        "scoring": {"name": "Local Keyword Score", "weights": WEIGHTS,
                    "components": {
                        "demand": "search volume (provider, log scale: 10,000/mo = 100); without a provider, Google Autocomplete position as a relative signal (1st suggestion = 100); 0 when there is no evidence anyone searches it (generated phrases)",
                        "commercial_intent": "transactional 100, commercial 75, informational 35, navigational 15",
                        "business_relevance": "% of the keyword's meaningful words found in your category, services, seed and website headings",
                        "competition": "100 - keyword difficulty (provider only; left out without one)",
                        "local_relevance": "contains your city/area = 100, 'near me' = 90, otherwise 0",
                        "lead_potential": "intent base + 15 per buying modifier (near me, price, quote, emergency, book, hire...); 5 for DIY/jobs/free"}},
        "labels": {"google autocomplete": "measured (live Google suggestions; unofficial public endpoint)",
                   "volume/difficulty/cpc": "provider (DataForSEO) or unavailable",
                   "local pattern / ai-search template / competitor gap": "rule-based (generated phrases, not proven searches)",
                   "ai": "AI-suggested (no metrics)", "score/intent/clusters": "rule-based (formula shown)"},
    }
