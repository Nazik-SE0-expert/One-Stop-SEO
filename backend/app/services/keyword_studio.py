"""Keyword Research v2 analysis helpers, used by keyword_explorer.explore() and the keyword studio API.

Everything here is either computed from data that was actually collected (counts, sums, shared ranking pages,
your own Search Console rows) or a clearly labelled estimate / AI suggestion. No search volume, CPC, difficulty or
ranking is ever produced here.
"""
import math
import re
from collections import Counter, defaultdict

from ..config import settings
from . import connectors

QUESTION_RX = re.compile(r"^(how|what|why|when|who|where|which|can|is|are|do|does|should|will|could|would)\b")
COMPARISON_RX = re.compile(r"\b(vs|versus|or|compare|comparison|alternative|alternatives|better than|difference between)\b")
STOP = {"the", "a", "an", "and", "or", "for", "of", "in", "on", "to", "with", "near", "me", "my", "your", "at", "by",
        "from", "is", "are", "do", "does", "can", "i", "you", "it", "be", "this", "that"}
PAGE_TYPE = {"transactional": "Service / product page", "commercial": "Comparison or 'best of' page",
             "informational": "Guide / blog article", "navigational": "Brand, about or contact page"}
INTENT_SCORE = {"transactional": 1.0, "commercial": 0.85, "informational": 0.5, "navigational": 0.2}
DEFAULT_WEIGHTS = {"volume": 30, "difficulty": 25, "intent": 15, "relevance": 20, "competition": 10}


def words(s: str) -> list[str]:
    return re.findall(r"[a-z0-9]+", (s or "").lower())


def keyword_type(row: dict, city_words: list[str], brand_words: set[str]) -> str:
    k, n = row["keyword"], len(row["keyword"].split())
    if brand_words and brand_words & set(words(k)):
        return "Branded"
    if QUESTION_RX.match(k):
        return "Question"
    if "near me" in k or any(c and c in k for c in city_words):
        return "Local"
    if COMPARISON_RX.search(k):
        return "Comparison"
    return "Head term" if n <= 2 else ("Long-tail" if n >= 4 else "Mid-tail")


# ------------------------------------------------------------------------------------------- opportunity (factors)
def relevance(keyword: str, core: set[str]) -> float:
    """Share of the business's core words (seed + your terms) that the keyword contains, 0-1."""
    if not core:
        return 0.5
    kw = set(words(keyword))
    return round(len(kw & core) / len(core), 2)


LOCATION_FIT = {"in_area": 1.0, "none": 0.6, "unknown_area": 0.6, "nearby": 0.4, "other_location": 0.0}


def _relevance_with_area(row: dict, core: set[str]) -> float:
    """Word match with the business (60%) and fit with the service area (40%) when a location check ran."""
    words_fit = relevance(row["keyword"], core)
    loc = (row.get("location") or {}).get("status")
    if loc is None:
        return words_fit
    return round(0.6 * words_fit + 0.4 * LOCATION_FIT.get(loc, 0.6), 2)


def factors(row: dict, core: set[str]) -> dict:
    """Each factor 0-1 (higher = better opportunity) or None when its data is missing."""
    vol = row.get("volume")
    kd = row.get("difficulty")
    kd_est = (row.get("difficulty_est") or {}).get("value") if kd is None else None
    comp = row.get("ad_competition_index")
    if comp is None and isinstance(row.get("competition"), (int, float)):
        comp = float(row["competition"]) * (100 if float(row["competition"]) <= 1 else 1)
    return {
        "volume": round(min(1.0, math.log10(vol + 1) / 5), 3) if vol is not None else None,  # 100k/month = 1
        "difficulty": round(1 - float(kd if kd is not None else kd_est) / 100, 3) if (kd is not None or kd_est is not None) else None,
        "difficulty_kind": "vendor" if kd is not None else ("estimate" if kd_est is not None else None),
        "intent": INTENT_SCORE.get(row.get("intent") or "", 0.5),
        "relevance": _relevance_with_area(row, core),
        "competition": round(1 - comp / 100, 3) if comp is not None else None,
    }


def score(f: dict, weights: dict | None = None) -> tuple[float | None, list[str]]:
    """Weighted mean of the available factors, 0-100, and the names of the missing ones. A score needs at least
    volume or difficulty; otherwise it would only reflect wording and is not given."""
    w = {**DEFAULT_WEIGHTS, **(weights or {})}
    missing = [k for k in w if f.get(k) is None]
    if f.get("volume") is None and f.get("difficulty") is None:
        return None, missing
    total = sum(w[k] for k in w if f.get(k) is not None)
    if not total:
        return None, missing
    return round(sum(w[k] * f[k] for k in w if f.get(k) is not None) / total * 100, 1), missing


def band(s: float | None) -> str | None:
    return None if s is None else ("high" if s >= 60 else ("medium" if s >= 40 else "low"))


# ----------------------------------------------------------------------------------------------------- clustering
def _ngrams(s: str) -> Counter:
    s = f" {' '.join(w for w in words(s) if w not in STOP)} "
    return Counter(s[i:i + 3] for i in range(len(s) - 2))


def _cos(a: Counter, b: Counter) -> float:
    if not a or not b:
        return 0.0
    dot = sum(v * b.get(k, 0) for k, v in a.items())
    return dot / (math.sqrt(sum(v * v for v in a.values())) * math.sqrt(sum(v * v for v in b.values())))


_model = None


def _embedder():
    """(encode(texts) -> unit vectors, method name), or None. Sentence Transformers when it loads; otherwise the same
    all-MiniLM-L6-v2 model run in numpy (app.services.minilm); None means the lexical method is used."""
    global _model
    if _model is False or not settings.keyword_embeddings:
        return None
    if _model is None:
        try:
            from sentence_transformers import SentenceTransformer  # type: ignore
            st = SentenceTransformer("all-MiniLM-L6-v2")
            _model = (lambda t: st.encode(t, normalize_embeddings=True, show_progress_bar=False),
                      "semantic (Sentence Transformers all-MiniLM-L6-v2)")
        except Exception:  # noqa: BLE001 - not installed or blocked: try the numpy implementation
            from . import minilm
            m = minilm.load()
            _model = (m.encode, "semantic (all-MiniLM-L6-v2 sentence embeddings, numpy)") if m else False
    return _model or None


def similarity_fn(keywords: list[str]):
    """Returns (sim(i, j) -> 0-1, method name)."""
    emb = _embedder() if len(keywords) <= 3000 else None
    if emb is not None:
        vecs = emb[0](keywords)
        return (lambda i, j: float(vecs[i] @ vecs[j])), emb[1]
    grams = [_ngrams(k) for k in keywords]
    return (lambda i, j: _cos(grams[i], grams[j])), "lexical similarity (character trigrams)"


INTENT_GROUP = {"transactional": "buy", "commercial": "buy", "informational": "learn", "navigational": "nav"}


def cluster(rows: list[dict], seed: str, serp_top: dict[str, list[str]], threshold: float = 0.5) -> tuple[list[dict], str]:
    """Groups keywords by intent group + similarity; two keywords whose top-10 results share 3+ pages always group
    (SERP overlap, only where results were collected). Returns clusters and the method description."""
    order = sorted(range(len(rows)), key=lambda i: (rows[i]["keyword"] != seed, -(rows[i].get("volume") or 0),
                                                     len(rows[i]["keyword"])))
    kws = [r["keyword"] for r in rows]
    # Compare what differs: "desert safari jaisalmer price" vs "desert safari dubai price" without the shared seed words.
    seed_w = set(words(seed))
    from . import relevance as _rel  # place names: one page per place, compared on what else the keyword asks
    place_of, texts = [], []
    for k in kws:
        found = _rel.find_places(k) if _rel.available() else []
        place = found[0][0] if found else ""
        place_of.append(place)
        drop = seed_w | {w for n, _ in found for w in n.split()} | {"in", "near", "from", "to", "at", "of", "the"}
        texts.append(" ".join(w for w in k.split() if w not in drop) or (place or "overview"))
    sim, method = similarity_fn(texts)
    if texts != kws:
        method += ", grouped by place, on the words beyond the main keyword and place"
    clusters: list[dict] = []
    for i in order:
        r = rows[i]
        group = (INTENT_GROUP.get(r.get("intent") or "", "learn"), place_of[i])
        mine = set(serp_top.get(r["keyword"]) or [])
        best, best_s = None, 0.0
        for c in clusters:
            if c["group"] != group:
                continue
            head = c["head"]
            overlap = len(mine & set(serp_top.get(kws[head]) or [])) if mine else 0
            s = 1.0 if overlap >= 3 else sim(i, head)
            if s > best_s:
                best, best_s = c, s
        if best is not None and best_s >= threshold:
            best["members"].append(i)
        else:
            clusters.append({"head": i, "group": group, "members": [i]})
    used_serp = sum(1 for k in kws if serp_top.get(k))
    if used_serp:
        method += f" + SERP overlap for {used_serp} keywords with collected results"
    return [_describe(n, c, rows, seed) for n, c in enumerate(clusters)], method


def slug(s: str) -> str:
    return "/" + "-".join(w for w in words(s) if w not in {"near", "me"})[:80].strip("-") + "/"


def _describe(n: int, c: dict, rows: list[dict], seed: str) -> dict:
    members = [rows[i] for i in c["members"]]
    seed_w = set(words(seed))
    share = Counter(w for r in members for w in set(words(r["keyword"])) - seed_w)

    def central(r):  # average share of the cluster's words this keyword carries (representative)
        own = set(words(r["keyword"])) - seed_w
        return sum(share[w] for w in own) / len(own) if own else len(members)
    primary = next((r for r in members if r["keyword"] == seed), None) or \
        max(members, key=lambda r: ((r.get("volume") or -1), (r.get("opportunity") or -1), central(r), -len(r["keyword"])))
    vols = [r["volume"] for r in members if r.get("volume") is not None]
    kds = [r["difficulty"] if r.get("difficulty") is not None else (r.get("difficulty_est") or {}).get("value") for r in members]
    kds = [k for k in kds if k is not None]
    intents = Counter(r.get("intent") for r in members if r.get("intent"))
    main_intent = intents.most_common(1)[0][0] if intents else None
    ranking = [r for r in members if r.get("position")]
    opps = [r["opportunity"] for r in members if r.get("opportunity") is not None]
    if ranking:
        best = min(ranking, key=lambda r: r["position"])
        content = f"You already rank #{best['position']} for '{best['keyword']}': improve {best.get('ranking_url') or 'that page'} rather than writing a new one."
    elif opps and max(opps) >= 60:
        content = "High opportunity and no ranking page of yours found: a new page for this topic is worth planning."
    elif len(members) >= 5:
        content = "Many related searches: one in-depth page can cover them all."
    else:
        content = "Small topic: cover it as a section of a related page or a short article."
    for r in members:
        r["cluster_id"], r["cluster"] = n, primary["keyword"]
    return {"id": n, "name": primary["keyword"], "primary_keyword": primary["keyword"],
            "secondary_keywords": [r["keyword"] for r in sorted(members, key=lambda r: -(r.get("volume") or 0)) if r is not primary][:12],
            "keywords": [r["keyword"] for r in members], "size": len(members),
            "total_volume": sum(vols) if vols else None, "avg_difficulty": round(sum(kds) / len(kds), 1) if kds else None,
            "difficulty_kind": "vendor" if any(r.get("difficulty") is not None for r in members) else ("estimate" if kds else None),
            "main_intent": main_intent, "page_type": PAGE_TYPE.get(main_intent or "", "Guide / blog article"),
            "suggested_url": slug(primary["keyword"]), "content_opportunity": content,
            "avg_opportunity": round(sum(opps) / len(opps), 1) if opps else None}


def recompute(clusters: list[dict], rows_by_kw: dict[str, dict]) -> list[dict]:
    """Totals of user-edited clusters, recomputed from the run's rows (the keywords' own data, nothing new)."""
    out = []
    for n, c in enumerate(clusters):
        kws = [k for k in dict.fromkeys(c.get("keywords") or []) if k in rows_by_kw]
        if not kws:
            continue
        members = [rows_by_kw[k] for k in kws]
        primary = c.get("primary_keyword") if c.get("primary_keyword") in kws else \
            max(kws, key=lambda k: rows_by_kw[k].get("volume") or -1)
        vols = [r["volume"] for r in members if r.get("volume") is not None]
        kds = [r["difficulty"] if r.get("difficulty") is not None else (r.get("difficulty_est") or {}).get("value") for r in members]
        kds = [k for k in kds if k is not None]
        intents = Counter(r.get("intent") for r in members if r.get("intent"))
        mi = intents.most_common(1)[0][0] if intents else None
        out.append({**c, "id": n, "name": (c.get("name") or primary)[:120], "primary_keyword": primary,
                    "secondary_keywords": [k for k in kws if k != primary][:12], "keywords": kws, "size": len(kws),
                    "total_volume": sum(vols) if vols else None, "avg_difficulty": round(sum(kds) / len(kds), 1) if kds else None,
                    "main_intent": mi, "page_type": c.get("page_type") or PAGE_TYPE.get(mi or "", "Guide / blog article"),
                    "suggested_url": c.get("suggested_url") or slug(primary), "edited": True})
    return out


# ----------------------------------------------------------------------------------------------------- AI search
AI_GROUPS = [("chatgpt", "ChatGPT"), ("ai_overviews", "Google AI Overviews"), ("gemini", "Gemini"),
             ("perplexity", "Perplexity"), ("conversational", "Conversational search queries"),
             ("comparison", "Comparison queries"), ("informational_questions", "Informational questions"),
             ("transactional_questions", "Transactional questions")]


def ai_groups_rules(rows: list[dict]) -> dict:
    """Without an AI model: sorts the collected keywords (real Autocomplete/Ads phrases) into the query-style groups.
    Platform groups stay empty: there is no measured data on what people ask each AI assistant."""
    g: dict[str, list[str]] = {k: [] for k, _ in AI_GROUPS}
    for r in rows:
        k = r["keyword"]
        q = bool(QUESTION_RX.match(k))
        if COMPARISON_RX.search(k):
            g["comparison"].append(k)
        if q and r.get("intent") in ("transactional", "commercial"):
            g["transactional_questions"].append(k)
        elif q:
            g["informational_questions"].append(k)
        if len(k.split()) >= 6 or (q and len(k.split()) >= 4):
            g["conversational"].append(k)
    return {k: v[:60] for k, v in g.items()}


def ai_groups_prompt(seed: str, country: str, city: str, sample: list[str], business: str = "") -> str:
    return (
        "You help with research for AI search (answer engines). For the topic below, write realistic prompts a person "
        "might type into each assistant, in the style each one is typically used. These are suggestions only: do not "
        "claim anyone searches them and do not give any numbers.\n"
        f"Topic: {seed}\nCountry of the searchers: {country}\nCity: {city or '-'}\n"
        + (f"Business context: {business}\n" if business else "") +
        f"Real search phrases collected for this topic (for context): {', '.join(sample[:40])}\n"
        "Return JSON with exactly these keys, each a list of 6-10 strings: "
        + ", ".join(k for k, _ in AI_GROUPS) + ". Also add key \"entities\": a list of up to 15 important named entities, "
        "products, places or concepts for the topic, and \"related_topics\": up to 10 related topics.")


# ---------------------------------------------------------------------------------------------- overview / trends
def trend_overview(rows: list[dict]) -> dict | None:
    """Sum of the verified monthly searches of every keyword with a 12-month history (same months only)."""
    series = [(r.get("trend_months") or [], r.get("trend") or []) for r in rows
              if r.get("trend_months") and (r.get("meta") or {}).get("trend", {}).get("verified")]
    if not series:
        return None
    by_month: dict[str, int] = defaultdict(int)
    for months, vals in series:
        for m, v in zip(months, vals):
            if isinstance(v, (int, float)):
                by_month[m] += int(v)
    months = sorted(by_month)[-12:]
    vals = [by_month[m] for m in months]
    change = round((vals[-1] - vals[0]) / vals[0] * 100, 1) if len(vals) >= 2 and vals[0] else None
    peak = months[vals.index(max(vals))] if vals else None
    return {"months": months, "values": vals, "keywords": len(series), "change_pct": change, "peak_month": peak,
            "source": "Google Ads Keyword Planner (sum of the keywords' monthly searches)"}


def overview(rows: list[dict], clusters: list[dict]) -> dict:
    vols = [r["volume"] for r in rows if r.get("volume") is not None]
    vendor_kd = [r["difficulty"] for r in rows if r.get("difficulty") is not None]
    est_kd = [(r.get("difficulty_est") or {}).get("value") for r in rows if r.get("difficulty") is None]
    est_kd = [v for v in est_kd if v is not None]
    cpcs = [r["cpc"] for r in rows if r.get("cpc") is not None]
    bids = [(r["cpc_low"] + r["cpc_high"]) / 2 for r in rows if r.get("cpc_low") is not None and r.get("cpc_high") is not None]
    opp = Counter(band(r.get("opportunity")) for r in rows)
    sources = Counter()
    for r in rows:
        for s in r.get("sources") or []:
            sources[s] += 1
    return {
        "keywords": len(rows),
        "total_volume": sum(vols) if vols else None, "with_volume": len(vols),
        "volume_source": (rows and next((r["meta"]["volume"]["source"] for r in rows if (r.get("meta") or {}).get("volume")), None)),
        "avg_difficulty": round(sum(vendor_kd) / len(vendor_kd), 1) if vendor_kd else (round(sum(est_kd) / len(est_kd), 1) if est_kd else None),
        "difficulty_kind": "vendor" if vendor_kd else ("estimate" if est_kd else None),
        "difficulty_count": len(vendor_kd) or len(est_kd),
        "avg_cpc": round(sum(cpcs) / len(cpcs), 2) if cpcs else (round(sum(bids) / len(bids), 2) if bids else None),
        "cpc_kind": "cpc" if cpcs else ("bid_range_mid" if bids else None),
        "opportunities": {"high": opp.get("high", 0), "medium": opp.get("medium", 0), "low": opp.get("low", 0),
                          "unscored": opp.get(None, 0)},
        "intents": dict(Counter(r.get("intent") for r in rows if r.get("intent"))),
        "types": dict(Counter(r.get("type") for r in rows if r.get("type"))),
        "questions": sum(1 for r in rows if r.get("question")), "long_tail": sum(1 for r in rows if r.get("long_tail")),
        "local": sum(1 for r in rows if r.get("local")), "clusters": len(clusters),
        "trend": trend_overview(rows), "sources": dict(sources.most_common()),
    }


def related_topics(rows: list[dict], seed: str, serp_titles: list[str]) -> list[dict]:
    """Frequent words and word pairs in the collected keywords and ranking page titles, excluding the seed's words.
    Counts are real occurrences in the collected data."""
    seed_w = set(words(seed))
    c: Counter = Counter()
    for text in [r["keyword"] for r in rows] + serp_titles:
        ws = [w for w in words(text) if w not in STOP and w not in seed_w and len(w) > 2 and not w.isdigit()]
        c.update(ws)
        c.update(f"{a} {b}" for a, b in zip(ws, ws[1:]))
    out = [{"topic": t, "mentions": n} for t, n in c.most_common(80) if n >= 2]
    return out[:40]


def cannibalization_gsc(rows: list[dict], min_impr: int = 10) -> list[dict]:
    """Queries where Search Console shows 2+ of your pages getting impressions (rows have query + page)."""
    by_q: dict[str, list[dict]] = defaultdict(list)
    for r in rows:
        if r.get("impressions", 0) >= min_impr:
            by_q[r["query"]].append(r)
    out = []
    for q, pages in by_q.items():
        if len(pages) >= 2:
            pages.sort(key=lambda p: -p["impressions"])
            out.append({"keyword": q, "pages": [{"url": p["page"], "clicks": p["clicks"], "impressions": p["impressions"],
                                                 "position": p["position"]} for p in pages[:5]],
                        "impressions": sum(p["impressions"] for p in pages), "source": "Google Search Console"})
    return sorted(out, key=lambda x: -x["impressions"])[:100]


def cannibalization_pages(keywords: list[str], pages: list[dict]) -> list[dict]:
    """Without Search Console: keywords whose every meaningful word appears in the title or H1 of 2+ of your crawled
    pages (your own pages competing for the same phrase). A rule on your own crawl, labelled as such."""
    out = []
    for k in keywords:
        ws = [w for w in words(k) if w not in STOP and len(w) > 2]
        if len(ws) < 2:
            continue
        hits = [p for p in pages if all(w in _title_h1(p) for w in ws)]
        if len(hits) >= 2:
            out.append({"keyword": k, "pages": [{"url": p["url"], "title": p.get("title", "")} for p in hits[:5]],
                        "source": "your site crawl (titles and H1)"})
    return out[:100]


def _title_h1(p: dict) -> str:
    h1 = p.get("h1") or ""
    return ((p.get("title") or "") + " " + (" ".join(h1) if isinstance(h1, list) else h1)).lower()


def suggest_url(keyword: str, pages: list[dict]) -> dict | None:
    """Best page of your site for a keyword: share of the keyword's words in its URL, title and H1."""
    ws = [w for w in words(keyword) if w not in STOP]
    if not ws or not pages:
        return None
    best, best_s = None, 0.0
    for p in pages:
        text = p["url"].lower() + " " + _title_h1(p)
        s = sum(1 for w in ws if w in text) / len(ws)
        if s > best_s:
            best, best_s = p, s
    return {"url": best["url"], "title": best.get("title", ""), "match": round(best_s * 100)} if best and best_s >= 0.5 else None


def compare(a: dict, b: dict) -> dict:
    """Two research runs side by side: keywords added / removed and changes of the collected metrics."""
    ra = {r["keyword"]: r for r in a.get("rows") or []}
    rb = {r["keyword"]: r for r in b.get("rows") or []}
    both = sorted(set(ra) & set(rb))
    changed = []
    for k in both:
        x, y = ra[k], rb[k]
        diff = {f: (x.get(f), y.get(f)) for f in ("volume", "difficulty", "position", "opportunity")
                if x.get(f) != y.get(f) and not (x.get(f) is None and y.get(f) is None)}
        if diff:
            changed.append({"keyword": k, **{f"{f}_a": v[0] for f, v in diff.items()}, **{f"{f}_b": v[1] for f, v in diff.items()}})
    sa, sb = a.get("summary") or {}, b.get("summary") or {}
    return {"added": sorted(set(rb) - set(ra))[:500], "removed": sorted(set(ra) - set(rb))[:500], "common": len(both),
            "changed": changed[:500],
            "totals": {k: [sa.get(k), sb.get(k)] for k in ("keywords", "total_volume", "avg_difficulty", "clusters", "with_metrics")}}


def provider_order(org_id: int | None) -> list[str]:
    """Which keyword data sources are usable for this workspace, best first."""
    from ..config import settings
    out = []
    if connectors.configured(org_id, "google_ads"):
        out.append("google_ads")
    if settings.seo_provider_enabled:
        out.append("dataforseo")
    out.append("free")
    return out
