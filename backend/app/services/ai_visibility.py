"""AI visibility: how often AI answers name or cite a brand, measured over repeated runs.

AI answers change from run to run, so one answer proves little. Each question is asked N times per engine and
we report a *rate* (answers that mention the brand / answers received), never a single yes/no.

Engines:
  * model_knowledge  - the configured free model answers from its own knowledge (no web). Simulation, label "ai".
  * search_grounded  - free answer-engine simulation: DuckDuckGo top results are given to the model, which answers
                       and cites them by number. Shows whether the site is in what an AI would read. Label "ai".
  * gemini / perplexity / chatgpt / claude / grok - the real web-search APIs, only when their key is set.
  * google_ai_overview - Google AI Overview via the DataForSEO SERP API (paid, user's own login); else "not checked".
Nothing is guessed: engines that are not configured are reported as "not checked", not as 0%.
"""
from __future__ import annotations

import re
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from urllib.parse import urlparse

from ..config import settings
from . import llm, research_sources

MAX_RUNS = 5
MAX_PROMPTS = 10

ENGINES = {
    "model_knowledge": {"name": "AI model, own knowledge", "kind": "simulation",
                        "note": "The configured free model answers from what it learned in training, without web search."},
    "search_grounded": {"name": "AI + free web search", "kind": "simulation",
                        "note": "DuckDuckGo top 8 results are given to the model, which answers and cites them. "
                                "It shows whether your site is among what an answer engine would read."},
    "gemini": {"name": "Gemini with Google Search", "kind": "live", "key": "gemini_api_key"},
    "perplexity": {"name": "Perplexity", "kind": "live", "key": "perplexity_api_key"},
    "chatgpt": {"name": "ChatGPT web search", "kind": "live", "key": "openai_api_key"},
    "claude": {"name": "Claude web search", "kind": "live", "key": "anthropic_api_key"},
    "grok": {"name": "Grok web search", "kind": "live", "key": "xai_api_key"},
    "google_ai_overview": {"name": "Google AI Overviews", "kind": "live", "key": "seo_provider_enabled"},
}


def engine_status() -> dict[str, dict]:
    """Which engines can run now; the others are shown as 'not checked' with the reason."""
    out = {}
    for eid, e in ENGINES.items():
        if e["kind"] == "simulation":
            ok, why = llm.enabled(), "No AI model is configured in backend/.env."
        elif eid == "google_ai_overview":
            ok, why = bool(settings.seo_provider_enabled), ("Needs a SERP API that returns AI Overviews (DataForSEO, "
                                                            "paid, your own login). No free API exists.")
        else:
            ok, why = bool(getattr(settings, e["key"], "")), f"Set {e['key'].upper()} in backend/.env to check it."
        out[eid] = {**{k: v for k, v in e.items() if k != "key"}, "available": ok, "reason": "" if ok else why}
    return out


# ------------------------------------------------------------------ detection (pure)
def domain_of(url: str) -> str:
    url = (url or "").strip().lower()
    if not url:
        return ""
    if "//" not in url:
        url = "//" + url
    return urlparse(url).netloc.removeprefix("www.").split(":")[0]


def _name_variants(brand: str, domain: str) -> list[str]:
    out = []
    if brand and len(brand.strip()) >= 3:
        out.append(brand.strip().lower())
    if domain:
        out.append(domain)
        stem = domain.split(".")[0]
        if len(stem) >= 5:
            out.append(stem)  # "desertelitesafaris" in text or URLs
    return list(dict.fromkeys(out))


def mentions(text: str, brand: str, domain: str) -> bool:
    low = (text or "").lower()
    squashed = re.sub(r"[^a-z0-9]", "", low)
    for v in _name_variants(brand, domain):
        if re.search(r"(?<![a-z0-9])" + re.escape(v) + r"(?![a-z0-9])", low):
            return True
        flat = re.sub(r"[^a-z0-9]", "", v.split(".")[0] if v == domain else v)
        if (" " in v or "-" in v or v == domain_stem(domain)) and len(flat) >= 6 and flat in squashed:
            return True  # "Platinum Heritage" / "platinum-heritage" for platinumheritage.com
    return False


def domain_stem(domain: str) -> str:
    return re.sub(r"[^a-z0-9]", "", (domain or "").split(".")[0])


def same_site(a: str, b: str) -> bool:
    """Same domain, a subdomain of it, or the same name written with/without hyphens (my-site.com = mysite.com)."""
    if not a or not b:
        return False
    return a == b or a.endswith("." + b) or b.endswith("." + a) or (len(domain_stem(a)) >= 6 and domain_stem(a) == domain_stem(b))


def first_position(text: str, names: list[str]) -> int | None:
    """Order of first appearance of `names[0]` among all names found in the text (1 = named first)."""
    low = (text or "").lower()
    found = sorted((low.find(n.lower()), i) for i, n in enumerate(names) if n and low.find(n.lower()) >= 0)
    for pos, (_, i) in enumerate(found, 1):
        if i == 0:
            return pos
    return None


def analyse_answer(answer: str, sources: list[dict], brand: str, domain: str, competitors: list[str]) -> dict:
    """What one answer says about us: mentioned (in text), cited (our domain among the sources), competitors."""
    cited_domains = [domain_of(s.get("domain") or s.get("url") or "") for s in sources or []]
    cited_domains = [d for d in cited_domains if d]
    cited = bool(domain) and any(same_site(d, domain) for d in cited_domains)
    mentioned = mentions(answer, brand, domain)
    comp = [c for c in competitors if c and c != domain and
            (mentions(answer, "", c) or any(same_site(d, c) for d in cited_domains))]
    own_name = brand or domain
    position = first_position(answer, [own_name, *[c.split(".")[0].replace("-", " ") for c in comp]]) if mentioned else None
    return {"mentioned": mentioned, "cited": cited, "visible": mentioned or cited, "position": position,
            "competitors": comp, "cited_domains": list(dict.fromkeys(cited_domains))[:15]}


def _rate(hits: int, n: int) -> int | None:
    return round(100 * hits / n) if n else None


def aggregate(runs: list[dict], competitors: list[str]) -> dict:
    """Rates from individual runs: overall, per engine and per question, plus share of voice and top citations."""
    ok = [r for r in runs if r.get("status") == "ok"]
    vis = sum(1 for r in ok if r["visible"])
    by_engine, by_question = {}, {}
    for key, group in (("engine", by_engine), ("question", by_question)):
        for r in ok:
            g = group.setdefault(r[key], {"answers": 0, "visible": 0, "mentioned": 0, "cited": 0})
            g["answers"] += 1
            g["visible"] += r["visible"]
            g["mentioned"] += r["mentioned"]
            g["cited"] += r["cited"]
        for g in group.values():
            g["rate"] = _rate(g["visible"], g["answers"])
    for q, g in by_question.items():  # how stable is the result across runs?
        g["consistency"] = ("always" if g["visible"] == g["answers"] else "never" if g["visible"] == 0 else "sometimes")
    comp_counts = Counter(c for r in ok for c in set(r["competitors"]))
    sov_total = vis + sum(comp_counts.values())
    share = [{"name": "You", "answers": vis, "share": _rate(vis, sov_total)}] + [
        {"name": c, "answers": n, "share": _rate(n, sov_total)} for c, n in comp_counts.most_common(10)]
    cited = Counter(d for r in ok for d in set(r.get("cited_domains") or []))
    positions = [r["position"] for r in ok if r.get("position")]
    return {
        "answers": len(ok), "failed": len(runs) - len(ok), "visible_answers": vis, "visibility_rate": _rate(vis, len(ok)),
        "mention_rate": _rate(sum(r["mentioned"] for r in ok), len(ok)),
        "citation_rate": _rate(sum(r["cited"] for r in ok), len(ok)),
        "avg_position": round(sum(positions) / len(positions), 1) if positions else None,
        "by_engine": by_engine, "by_question": by_question,
        "share_of_voice": share if sov_total else [],
        "competitors_tracked": competitors,
        "top_cited_domains": [{"domain": d, "answers": n} for d, n in cited.most_common(12)],
    }


def why_not_visible(agg: dict, readiness: dict | None, serp_presence: dict[str, int | None]) -> list[dict]:
    """Plain reasons built only from measured data (readiness checks, search results, the runs themselves)."""
    out = []
    blocked = [c["bot"] for c in (readiness or {}).get("crawler_access", []) if c.get("allowed") is False]
    if blocked:
        out.append({"severity": "high", "reason": f"robots.txt blocks AI crawlers: {', '.join(blocked)}.",
                    "fix": "Allow the search/answer bots (OAI-SearchBot, PerplexityBot, ChatGPT-User, Googlebot) in robots.txt."})
    missing = [q for q, rank in serp_presence.items() if rank is None]
    if serp_presence and missing:
        out.append({"severity": "high",
                    "reason": f"Your site is not in the top results for {len(missing)} of {len(serp_presence)} questions, "
                              "so answer engines that search the web are unlikely to read or cite it.",
                    "fix": "Publish a page that answers each of these questions directly (clear heading, short answer first, "
                           "then detail) and link to it from your main pages.", "questions": missing[:10]})
    mk = agg.get("by_engine", {}).get("model_knowledge")
    if mk and mk["answers"] and mk["mentioned"] == 0:
        out.append({"severity": "medium", "reason": "The AI model does not name your brand from its own knowledge.",
                    "fix": "Get mentioned on sites AI models learn from: industry directories, review sites, local press, "
                           "Wikipedia/Wikidata where eligible, and forums. Keep your business name identical everywhere."})
    sov = agg.get("share_of_voice") or []
    if len(sov) > 1 and sov[1]["answers"] > sov[0]["answers"]:
        out.append({"severity": "medium",
                    "reason": f"Competitors are named more often than you: {sov[1]['name']} in {sov[1]['answers']} answers "
                              f"vs you in {sov[0]['answers']}.",
                    "fix": "Compare their cited pages with yours: answer the same questions, add facts, prices, reviews "
                           "and comparison tables they have and you do not."})
    for c in (readiness or {}).get("checks", []):
        if c.get("passed") is False and c.get("weight", 0) >= 2:
            out.append({"severity": "low", "reason": f"Readiness check failed: {c['label']}.", "fix": c.get("fix", "")})
    return out


# ------------------------------------------------------------------ engines (network)
ANSWER_TASK = ("Answer the question inside the data the way a general-purpose AI assistant answers a consumer. "
               "{extra} If you would recommend specific businesses or websites, name them. If you do not know specific "
               "ones, say so plainly. Never make up businesses.")


def _model_knowledge(question: str) -> dict:
    out = llm.complete_json(
        role="AI answer simulation",
        task=ANSWER_TASK.format(extra="Use your own general knowledge (for this task only you may go beyond the input)."),
        inputs=llm.wrap_untrusted({"question": question}),
        schema_hint='{"answer": "...", "brands_mentioned": ["..."], "websites_mentioned": ["..."]}',
        required={"answer": str}, max_tokens=900)
    extra = " ".join([*(map(str, out.get("brands_mentioned") or [])), *(map(str, out.get("websites_mentioned") or []))])
    sources = [{"url": s} for s in out.get("websites_mentioned") or [] if isinstance(s, str)]
    return {"answer": f"{out['answer']}\n\n{extra}".strip(), "sources": sources, "model": llm.model_name()}


def _search_grounded(question: str, serp: list[dict]) -> dict:
    results = [{"n": i + 1, "title": r.get("title", ""), "url": r["url"]} for i, r in enumerate(serp[:8])]
    out = llm.complete_json(
        role="Answer engine simulation",
        task=ANSWER_TASK.format(extra="Use ONLY the numbered search results in the data. Cite the numbers of the results "
                                      "you relied on in 'cited'."),
        inputs=llm.wrap_untrusted({"question": question, "search_results": results}),
        schema_hint='{"answer": "...", "cited": [1, 3]}', required={"answer": str}, max_tokens=900)
    nums = {int(n) for n in out.get("cited") or [] if str(n).isdigit()}
    sources = [{"url": r["url"], "title": r["title"]} for r in results if r["n"] in nums]
    return {"answer": out["answer"], "sources": sources, "model": llm.model_name() + " + DuckDuckGo"}


def _live(engine: str, question: str) -> dict:
    rec = research_sources.LLM_SOURCES[engine](question)
    if rec["status"] != "ok":
        raise RuntimeError(rec.get("error") or rec.get("note") or rec["status"])
    return {"answer": rec["data"].get("answer", ""), "sources": rec["data"].get("sources") or [], "model": rec.get("model", "")}


def _ai_overview(question: str, country: str, language: str) -> dict:
    rec = research_sources.google_serp(question, country, language)
    if rec["status"] != "ok":
        raise RuntimeError(rec.get("error") or rec.get("note") or rec["status"])
    ov = rec["data"].get("ai_overview") or {}
    if ov.get("status") != "present":
        return {"answer": "", "sources": [], "model": rec.get("model", ""), "no_overview": True}
    return {"answer": ov.get("text", ""), "sources": ov.get("cited") or [], "model": rec.get("model", "")}


def run_check(questions: list[str], brand: str, domain: str, competitors: list[str], engines: list[str], runs: int,
              country: str = "", language: str = "English", readiness: dict | None = None, workers: int = 3) -> dict:
    """Ask every question `runs` times on every available engine and aggregate. Network: tests patch the engines."""
    runs = max(1, min(MAX_RUNS, int(runs or 3)))
    questions = [q.strip() for q in questions if q and q.strip()][:MAX_PROMPTS]
    status = engine_status()
    chosen = [e for e in engines if e in ENGINES] or ["model_knowledge", "search_grounded"]
    active = [e for e in chosen if status[e]["available"]]
    serp_cache, serp_presence = {}, {}
    if "search_grounded" in active:
        with ThreadPoolExecutor(3) as pool:
            for q, rec in zip(questions, pool.map(lambda q: research_sources.free_serp(q, country, limit=10), questions)):
                organic = rec["data"].get("organic") or [] if rec["status"] == "ok" else []
                serp_cache[q] = organic
                if rec["status"] == "ok":
                    serp_presence[q] = next((r["rank"] for r in organic if same_site(domain_of(r["url"]), domain)), None)

    jobs = [(e, q, i) for e in active for q in questions
            for i in range(1 if e == "google_ai_overview" else runs)]

    def one(job):
        e, q, i = job
        row = {"engine": e, "question": q, "run": i + 1}
        try:
            if e == "model_knowledge":
                res = _model_knowledge(q)
            elif e == "search_grounded":
                if not serp_cache.get(q):
                    raise RuntimeError("No DuckDuckGo results for this question.")
                res = _search_grounded(q, serp_cache[q])
            elif e == "google_ai_overview":
                res = _ai_overview(q, country, language)
                if res.get("no_overview"):
                    return {**row, "status": "no_overview", "model": res["model"]}
            else:
                res = _live(e, q)
        except (llm.LLMUnavailable, llm.LLMOutputInvalid, RuntimeError, ValueError) as ex:
            return {**row, "status": "error", "error": str(ex)[:200]}
        return {**row, "status": "ok", "model": res.get("model", ""), "answer": (res["answer"] or "")[:2500],
                **analyse_answer(res["answer"], res["sources"], brand, domain, competitors)}

    with ThreadPoolExecutor(max(1, workers)) as pool:
        rows = list(pool.map(one, jobs))
    agg = aggregate(rows, competitors)
    return {
        **agg, "brand": brand, "domain": domain, "questions": questions, "runs_per_question": runs,
        "engines": {e: {**status[e], "selected": e in chosen} for e in ENGINES},
        "serp_presence": serp_presence, "runs": rows,
        "why_not_visible": why_not_visible(agg, readiness, serp_presence),
        "method": (f"Each question was asked {runs} time(s) per engine. Visibility rate = answers that name your brand "
                   "or cite your domain / answers received. Simulated engines use a free model and are not live "
                   "ChatGPT, Perplexity or Google results; live engines run only with their own API key."),
        "note": ("Simulated engines are not a measurement of Google AI Overviews, ChatGPT search or Perplexity "
                 "results. Engines without a key are 'not checked', never counted as 0%."),
        "tested_at": datetime.now(timezone.utc).isoformat(),
    }
