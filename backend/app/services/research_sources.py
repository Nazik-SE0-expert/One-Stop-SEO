"""Content research sources (Stage 1 of the content pipeline).

Every call returns a SOURCE RECORD:
    {"source", "provider", "model", "retrieved_at", "status", "data", "raw", "error", "note", "label"}
status is one of: ok | error | not_configured.
`raw` is the provider's response as received (truncated only if huge), because LLM answers and SERPs change
between runs and the stored response is the evidence. Nothing here invents a value: a source without a key
is recorded as "not configured" and its data stays empty.
"""
import json
import re
from datetime import datetime, timezone
from urllib.parse import parse_qs, unquote, urlparse
import html as _html
from urllib.robotparser import RobotFileParser

import httpx
from bs4 import BeautifulSoup

from ..config import settings
from . import seo_provider
from .crawler import Crawler, parse_html, _is_private_host

RAW_LIMIT = 400_000  # characters of raw JSON kept per response

LANGUAGE_CODES = {"english": "en", "urdu": "ur", "arabic": "ar", "german": "de", "french": "fr", "spanish": "es",
                  "hindi": "hi", "italian": "it", "portuguese": "pt", "dutch": "nl", "turkish": "tr"}


def language_code(language: str) -> str:
    lang = (language or "en").strip().lower()
    return LANGUAGE_CODES.get(lang, lang[:2] if len(lang) >= 2 else "en")


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _raw(obj) -> object:
    text = json.dumps(obj, ensure_ascii=False, default=str)
    if len(text) <= RAW_LIMIT:
        return obj
    return {"truncated": True, "original_chars": len(text), "text": text[:RAW_LIMIT]}


def record(source: str, provider: str, model: str = "", status: str = "ok", data=None, raw=None,
           error: str = "", note: str = "", label: str = "provider") -> dict:
    return {"source": source, "provider": provider, "model": model, "retrieved_at": _now(), "status": status,
            "data": data if data is not None else {}, "raw": _raw(raw) if raw is not None else None,
            "error": error[:500], "note": note, "label": label}


def not_configured(source: str, provider: str, what: str) -> dict:
    return record(source, provider, status="not_configured", note=f"Not configured: set {what} in backend/.env.")


# ---------------------------------------------------------------- SERPs (DataForSEO)
def _organic(items: list) -> list[dict]:
    out = []
    for it in items or []:
        if it.get("type") == "organic":
            out.append({"rank": it.get("rank_group") or it.get("rank_absolute"), "url": it.get("url"),
                        "domain": it.get("domain"), "title": it.get("title"), "description": it.get("description")})
    return out


def _ai_overview(item: dict) -> dict:
    texts, refs = [], []
    for el in item.get("items") or []:
        if el.get("text"):
            texts.append(el["text"])
        refs += el.get("references") or []
    refs += item.get("references") or []
    seen, cited = set(), []
    for r in refs:
        url = r.get("url") or ""
        if url and url not in seen:
            seen.add(url)
            cited.append({"url": url, "domain": r.get("domain") or urlparse(url).netloc, "title": r.get("title"),
                          "source": r.get("source")})
    return {"status": "present", "text": "\n\n".join(texts) or (item.get("text") or ""), "cited": cited,
            "cited_domains": sorted({c["domain"] for c in cited if c["domain"]})}


def google_serp(keyword: str, country: str, language: str) -> dict:
    """Google top 10 + People Also Ask + related searches + AI Overview (or 'not triggered')."""
    if not settings.seo_provider_enabled:
        if settings.serper_api_key:
            return serper_serp(keyword, country, language)
        return not_configured("google_serp", "DataForSEO or Serper",
                              "SERPER_API_KEY (free: serper.dev) or DATAFORSEO_LOGIN and DATAFORSEO_PASSWORD")
    try:
        raw = seo_provider._post("/serp/google/organic/live/advanced", [{
            "keyword": keyword, "location_code": seo_provider._location(country),
            "language_code": language_code(language), "depth": 10, "load_async_ai_overview": True,
            "people_also_ask_click_depth": 1}])
    except (httpx.HTTPError, RuntimeError) as e:
        return record("google_serp", "DataForSEO", status="error", error=str(e))
    items = []
    for task in raw.get("tasks", []):
        for res in task.get("result") or []:
            items += res.get("items") or []
    paa, related, overview, features = [], [], None, []
    for it in items:
        t = it.get("type")
        if t and t != "organic":
            features.append(t)
        if t == "people_also_ask":
            for q in it.get("items") or []:
                answer = next((e.get("description") for e in q.get("expanded_element") or [] if e.get("description")), None)
                url = next((e.get("url") for e in q.get("expanded_element") or [] if e.get("url")), None)
                paa.append({"question": q.get("title"), "answer": answer, "url": url})
        elif t == "related_searches":
            related += [s for s in it.get("items") or [] if isinstance(s, str)]
        elif t == "ai_overview":
            overview = _ai_overview(it)
    data = {"organic": _organic(items)[:10], "people_also_ask": paa, "related_searches": related,
            "serp_features": sorted(set(features)),
            "ai_overview": overview or {"status": "not triggered", "text": "", "cited": [], "cited_domains": []}}
    return record("google_serp", "DataForSEO", model="google organic advanced", data=data, raw=raw)


def serper_serp(keyword: str, country: str, language: str) -> dict:
    """Google results through Serper.dev (free starting credit). Gives top 10, People Also Ask and related
    searches; Serper does not return Google's AI Overview, so that is recorded as 'not available'."""
    gl = DDG_REGION.get(country.strip().lower(), "us-en").split("-")[0].replace("uk", "gb").replace("xa", "sa")
    try:
        r = httpx.post("https://google.serper.dev/search", timeout=30,
                       headers={"X-API-KEY": settings.serper_api_key, "Content-Type": "application/json"},
                       json={"q": keyword, "gl": gl, "hl": language_code(language), "num": 10})
        r.raise_for_status()
        raw = r.json()
    except (httpx.HTTPError, ValueError) as e:
        return record("google_serp", "Serper (Google)", status="error", error=str(e))
    organic = [{"rank": o.get("position") or i + 1, "url": o.get("link"), "domain": urlparse(o.get("link") or "").netloc,
                "title": o.get("title"), "description": o.get("snippet")} for i, o in enumerate(raw.get("organic") or [])]
    paa = [{"question": q.get("question"), "answer": q.get("snippet"), "url": q.get("link")} for q in raw.get("peopleAlsoAsk") or []]
    related = [x.get("query") for x in raw.get("relatedSearches") or [] if x.get("query")]
    features = [k for k in ("answerBox", "knowledgeGraph", "peopleAlsoAsk", "places", "topStories", "videos") if raw.get(k)]
    data = {"organic": organic[:10], "people_also_ask": paa, "related_searches": related, "serp_features": features,
            "ai_overview": {"status": "not available from Serper", "text": "", "cited": [], "cited_domains": []}}
    return record("google_serp", "Serper (Google)", model="google.serper.dev/search", data=data, raw=raw)


def engine_serp(engine: str, keyword: str, country: str, language: str) -> dict:
    """Bing or Yahoo organic top 10."""
    source = f"{engine}_serp"
    if not settings.seo_provider_enabled:
        return not_configured(source, "DataForSEO", "DATAFORSEO_LOGIN and DATAFORSEO_PASSWORD")
    try:
        raw = seo_provider._post(f"/serp/{engine}/organic/live/regular", [{
            "keyword": keyword, "location_code": seo_provider._location(country),
            "language_code": language_code(language), "depth": 10}])
    except (httpx.HTTPError, RuntimeError) as e:
        return record(source, "DataForSEO", status="error", error=str(e))
    items = []
    for task in raw.get("tasks", []):
        for res in task.get("result") or []:
            items += res.get("items") or []
    return record(source, "DataForSEO", model=f"{engine} organic regular", data={"organic": _organic(items)[:10]},
                  raw=raw)


def keyword_terms(keyword: str, country: str, language: str) -> dict:
    """Related keywords (DataForSEO Labs) + Google autocomplete (DataForSEO SERP). Provider-reported."""
    if not settings.seo_provider_enabled:
        return not_configured("keywords_autocomplete", "DataForSEO", "DATAFORSEO_LOGIN and DATAFORSEO_PASSWORD")
    terms, raws, errors = [], {}, []
    try:
        ideas = seo_provider.keyword_ideas(keyword, country, limit=40) or {"items": []}
        raws["keyword_ideas"] = ideas
        terms += [{"term": i["phrase"], "volume": i.get("volume"), "source": "DataForSEO keyword ideas",
                   "label": "provider"} for i in ideas["items"] if i.get("phrase")]
    except (httpx.HTTPError, RuntimeError) as e:
        errors.append(f"keyword ideas: {e}")
    try:
        raw = seo_provider._post("/serp/google/autocomplete/live/advanced", [{
            "keyword": keyword, "location_code": seo_provider._location(country),
            "language_code": language_code(language)}])
        raws["autocomplete"] = raw
        for task in raw.get("tasks", []):
            for res in task.get("result") or []:
                for it in res.get("items") or []:
                    if it.get("suggestion"):
                        terms.append({"term": it["suggestion"], "volume": None, "source": "Google autocomplete",
                                      "label": "provider"})
    except (httpx.HTTPError, RuntimeError) as e:
        errors.append(f"autocomplete: {e}")
    seen, unique = set(), []
    for t in terms:
        k = t["term"].lower().strip()
        if k and k not in seen and k != keyword.lower().strip():
            seen.add(k)
            unique.append(t)
    status = "ok" if unique or not errors else "error"
    return record("keywords_autocomplete", "DataForSEO", model="labs keyword_ideas + google autocomplete",
                  status=status, data={"terms": unique}, raw=raws, error="; ".join(errors))


# ---------------------------------------------------------------- LLM answers with sources
def research_question(keyword: str, country: str, language: str) -> str:
    return (f"A person in {country or 'any country'} searches for: \"{keyword}\". Answer it as you would for "
            f"them, in {language or 'English'}, using current web sources, and cite the sources you used.")


def _sources_dedup(sources: list[dict]) -> list[dict]:
    seen, out = set(), []
    for s in sources:
        url = (s.get("url") or "").strip()
        if url and url not in seen:
            seen.add(url)
            out.append({"url": url, "title": s.get("title") or "", "domain": urlparse(url).netloc})
    return out


def parse_claude(resp: dict) -> tuple[str, list[dict]]:
    text, sources = [], []
    for b in resp.get("content") or []:
        if b.get("type") == "text":
            text.append(b.get("text", ""))
            for c in b.get("citations") or []:
                if c.get("url"):
                    sources.append({"url": c["url"], "title": c.get("title")})
        elif b.get("type") == "web_search_tool_result" and isinstance(b.get("content"), list):
            sources += [{"url": r.get("url"), "title": r.get("title")} for r in b["content"]
                        if r.get("type") == "web_search_result"]
    return "".join(text).strip(), _sources_dedup(sources)


def ask_claude(question: str) -> dict:
    """Claude with the web search server tool (Messages API)."""
    if not settings.anthropic_api_key:
        return not_configured("claude", "Anthropic", "ANTHROPIC_API_KEY")
    model = settings.research_claude_model
    messages = [{"role": "user", "content": question}]
    raws = []
    try:
        for _ in range(3):  # pause_turn: the server paused a long search turn; send it back to continue
            r = httpx.post(
                "https://api.anthropic.com/v1/messages",
                headers={"x-api-key": settings.anthropic_api_key, "anthropic-version": "2023-06-01",
                         "anthropic-beta": "server-side-fallback-2026-07-01", "content-type": "application/json"},
                json={"model": model, "max_tokens": 8000, "messages": messages, "fallbacks": "default",
                      "tools": [{"type": "web_search_20260318", "name": "web_search", "max_uses": 5}]},
                timeout=300)
            if r.status_code >= 400:
                return record("claude", "Anthropic", model=model, status="error",
                              error=f"HTTP {r.status_code}: {r.text[:300]}", raw=raws or None, label="ai")
            data = r.json()
            raws.append(data)
            if data.get("stop_reason") != "pause_turn":
                break
            messages = [messages[0], {"role": "assistant", "content": data.get("content", [])}]
    except httpx.HTTPError as e:
        return record("claude", "Anthropic", model=model, status="error", error=str(e), label="ai")
    final = raws[-1]
    if final.get("stop_reason") == "refusal":
        return record("claude", "Anthropic", model=final.get("model", model), status="error",
                      error="The model declined to answer.", raw=raws, label="ai")
    text, sources = "", []
    for d in raws:
        t, s = parse_claude(d)
        text, sources = (text + "\n" + t).strip(), sources + s
    return record("claude", "Anthropic", model=final.get("model", model),
                  data={"question": question, "answer": text, "sources": _sources_dedup(sources)}, raw=raws, label="ai")


def parse_responses_api(resp: dict) -> tuple[str, list[dict]]:
    """OpenAI-style Responses API output (OpenAI and xAI)."""
    text, sources = [], []
    for item in resp.get("output") or []:
        if item.get("type") == "message":
            for c in item.get("content") or []:
                if c.get("type") == "output_text":
                    text.append(c.get("text", ""))
                    for a in c.get("annotations") or []:
                        if a.get("url"):
                            sources.append({"url": a["url"], "title": a.get("title")})
        elif item.get("type") == "web_search_call":
            for s in (item.get("action") or {}).get("sources") or []:
                if isinstance(s, dict) and s.get("url"):
                    sources.append({"url": s["url"], "title": s.get("title")})
    for c in resp.get("citations") or []:  # xAI also lists citation URLs at the top level
        if isinstance(c, str):
            sources.append({"url": c})
        elif isinstance(c, dict) and c.get("url"):
            sources.append({"url": c["url"], "title": c.get("title")})
    if not text and resp.get("output_text"):
        text.append(resp["output_text"])
    return "\n".join(text).strip(), _sources_dedup(sources)


def _responses_call(source: str, provider: str, url: str, key: str, model: str, question: str,
                    extra: dict | None = None) -> dict:
    try:
        r = httpx.post(url, headers={"Authorization": f"Bearer {key}", "content-type": "application/json"},
                       json={"model": model, "input": question, "tools": [{"type": "web_search"}], **(extra or {})},
                       timeout=300)
    except httpx.HTTPError as e:
        return record(source, provider, model=model, status="error", error=str(e), label="ai")
    if r.status_code >= 400:
        return record(source, provider, model=model, status="error", error=f"HTTP {r.status_code}: {r.text[:300]}",
                      label="ai")
    data = r.json()
    text, sources = parse_responses_api(data)
    return record(source, provider, model=data.get("model", model),
                  data={"question": question, "answer": text, "sources": sources}, raw=data, label="ai")


def ask_chatgpt(question: str) -> dict:
    if not settings.openai_api_key:
        return not_configured("chatgpt", "OpenAI", "OPENAI_API_KEY")
    return _responses_call("chatgpt", "OpenAI", "https://api.openai.com/v1/responses", settings.openai_api_key,
                           settings.research_openai_model, question,
                           {"include": ["web_search_call.action.sources"]})


def ask_grok(question: str) -> dict:
    if not settings.xai_api_key:
        return not_configured("grok", "xAI", "XAI_API_KEY")
    return _responses_call("grok", "xAI", "https://api.x.ai/v1/responses", settings.xai_api_key,
                           settings.xai_model, question)


def parse_gemini(resp: dict) -> tuple[str, list[dict], list[str]]:
    cand = (resp.get("candidates") or [{}])[0]
    text = "".join(p.get("text", "") for p in (cand.get("content") or {}).get("parts") or [])
    meta = cand.get("groundingMetadata") or {}
    sources = [{"url": (c.get("web") or {}).get("uri"), "title": (c.get("web") or {}).get("title")}
               for c in meta.get("groundingChunks") or []]
    return text.strip(), _sources_dedup(sources), meta.get("webSearchQueries") or []


def ask_gemini(question: str) -> dict:
    """Gemini with Grounding with Google Search. Note: grounding source URLs are Google redirect links;
    the page title holds the source domain."""
    if not settings.gemini_api_key:
        return not_configured("gemini", "Google", "GEMINI_API_KEY")
    model = settings.gemini_model
    try:
        r = httpx.post(f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent",
                       headers={"x-goog-api-key": settings.gemini_api_key, "content-type": "application/json"},
                       json={"contents": [{"parts": [{"text": question}]}], "tools": [{"google_search": {}}]},
                       timeout=300)
    except httpx.HTTPError as e:
        return record("gemini", "Google", model=model, status="error", error=str(e), label="ai")
    if r.status_code >= 400:
        return record("gemini", "Google", model=model, status="error", error=f"HTTP {r.status_code}: {r.text[:300]}",
                      label="ai")
    data = r.json()
    text, sources, queries = parse_gemini(data)
    for s in sources:  # grounding links are redirects; the title is the cited site's domain
        if "vertexaisearch" in s["domain"] and s["title"]:
            s["domain"] = s["title"]
    return record("gemini", "Google", model=data.get("modelVersion", model),
                  data={"question": question, "answer": text, "sources": sources, "search_queries": queries},
                  raw=data, label="ai")


def ask_perplexity(question: str) -> dict:
    if not settings.perplexity_api_key:
        return not_configured("perplexity", "Perplexity", "PERPLEXITY_API_KEY")
    model = settings.perplexity_model
    try:
        r = httpx.post("https://api.perplexity.ai/chat/completions",
                       headers={"Authorization": f"Bearer {settings.perplexity_api_key}"},
                       json={"model": model, "messages": [{"role": "user", "content": question}]}, timeout=300)
    except httpx.HTTPError as e:
        return record("perplexity", "Perplexity", model=model, status="error", error=str(e), label="ai")
    if r.status_code >= 400:
        return record("perplexity", "Perplexity", model=model, status="error",
                      error=f"HTTP {r.status_code}: {r.text[:300]}", label="ai")
    data = r.json()
    text = ((data.get("choices") or [{}])[0].get("message") or {}).get("content", "")
    sources = [{"url": s.get("url"), "title": s.get("title")} for s in data.get("search_results") or []]
    sources += [{"url": u} for u in data.get("citations") or [] if isinstance(u, str)]
    return record("perplexity", "Perplexity", model=data.get("model", model),
                  data={"question": question, "answer": text.strip(), "sources": _sources_dedup(sources)},
                  raw=data, label="ai")


LLM_SOURCES = {"chatgpt": ask_chatgpt, "gemini": ask_gemini, "claude": ask_claude, "grok": ask_grok,
               "perplexity": ask_perplexity}


def sources_status() -> dict:
    """Which research sources are configured (for /api/status)."""
    return {
        "google_serp": settings.seo_provider_enabled, "bing_serp": settings.seo_provider_enabled,
        "yahoo_serp": settings.seo_provider_enabled, "keywords_autocomplete": settings.seo_provider_enabled,
        "chatgpt": bool(settings.openai_api_key), "gemini": bool(settings.gemini_api_key),
        "claude": bool(settings.anthropic_api_key), "grok": bool(settings.xai_api_key),
        "perplexity": bool(settings.perplexity_api_key), "google_nl_entities": bool(settings.google_nl_api_key),
        "top_pages_crawler": True,
    }


# ---------------------------------------------------------------- top pages (our crawler)
def content_type(url: str, page: dict) -> str:
    """Observable page type, from structured data, URL and layout. Heuristic."""
    types = set(page.get("jsonld_types") or [])
    path = urlparse(url).path.lower()
    host = urlparse(url).netloc.lower()
    if types & {"Product", "Offer", "AggregateOffer"} or re.search(r"/(product|shop|item|p)/", path):
        return "product"
    if any(h in host for h in ("youtube.", "vimeo.", "tiktok.")) or "VideoObject" in types:
        return "video"
    if any(h in host for h in ("reddit.", "quora.", "stackexchange.", "stackoverflow.")) or \
            types & {"QAPage", "DiscussionForumPosting"} or "/forum" in path:
        return "forum"
    if re.search(r"(calculator|tool|generator|checker|converter)", path):
        return "tool"
    if types & {"Article", "BlogPosting", "NewsArticle", "HowTo"} or re.search(r"/(blog|news|article|guide|post)s?/", path):
        return "blog/article"
    if types & {"LocalBusiness", "Service"} or re.search(r"/(services?|solutions?)/", path):
        return "service page"
    if path in ("", "/"):
        return "homepage"
    return "other"


def _main_text(html: str) -> tuple[str, list[str]]:
    soup = BeautifulSoup(html, "lxml")
    faq = []
    for s in soup.find_all("script", attrs={"type": "application/ld+json"}):
        try:
            blob = json.loads(s.string or s.get_text() or "")
        except (json.JSONDecodeError, TypeError):
            continue
        for node in blob if isinstance(blob, list) else [blob]:
            for q in (node.get("mainEntity") or []) if isinstance(node, dict) and node.get("@type") == "FAQPage" else []:
                if isinstance(q, dict) and q.get("name"):
                    faq.append(q["name"])
    for tag in soup(["script", "style", "noscript", "svg", "template", "nav", "footer", "header", "aside", "form"]):
        tag.decompose()
    root = soup.find("main") or soup.find("article") or soup.body or soup
    return " ".join(root.get_text(" ", strip=True).split()), faq


def crawl_top_pages(urls: list[str], max_text: int = 30000, user_urls: set[str] | None = None) -> list[dict]:
    """Fetch each ranking page once (in parallel, one connection per site), honouring each site's robots.txt.
    Measured data. Private/local addresses are only fetched when the user typed the URL."""
    if len(urls) <= 1:
        return _crawl_pages(urls, max_text, user_urls)
    from concurrent.futures import ThreadPoolExecutor
    with ThreadPoolExecutor(max_workers=min(8, len(urls))) as pool:
        parts = list(pool.map(lambda u: _crawl_pages([u], max_text, user_urls), urls))
    return [entry for part in parts for entry in part]


def _crawl_pages(urls: list[str], max_text: int = 30000, user_urls: set[str] | None = None) -> list[dict]:
    crawler = Crawler(max_pages=1, delay=0, check_links=False)
    robots: dict[str, RobotFileParser] = {}
    out = []
    try:
        for url in urls:
            entry = {"url": url, "status": None, "robots_allowed": None, "error": ""}
            parsed = urlparse(url)
            host = parsed.hostname or ""
            if parsed.scheme not in ("http", "https") or not host or (_is_private_host(host) and url not in (user_urls or set())):
                entry["error"] = "Skipped: not a public http(s) URL"
                out.append(entry)
                continue
            base = f"{parsed.scheme}://{parsed.netloc}"
            if base not in robots:
                robots[base] = crawler._load_robots(base)[0]
            if not robots[base].can_fetch(settings.crawler_user_agent, url):
                entry["robots_allowed"] = False
                entry["error"] = "Not crawled: disallowed by the site's robots.txt"
                out.append(entry)
                continue
            entry["robots_allowed"] = True
            try:
                r = crawler.client.get(url)
            except httpx.HTTPError as e:
                entry["error"] = f"{type(e).__name__}: {e}"
                out.append(entry)
                continue
            entry["status"] = r.status_code
            if r.status_code != 200 or "html" not in r.headers.get("content-type", ""):
                entry["error"] = f"HTTP {r.status_code} {r.headers.get('content-type', '')}".strip()
                out.append(entry)
                continue
            page = parse_html(str(r.url), r.text, host.removeprefix("www."))
            text, faq = _main_text(r.text)
            questions = [h for h in page["h2"] + page["h3"] if h.strip().endswith("?")]
            entry.update({
                "final_url": str(r.url), "title": page["title"], "meta_description": page["meta_description"],
                "h1": page["h1"][:3], "h2": page["h2"], "h3": page["h3"], "word_count": len(text.split()),
                "content_type": content_type(str(r.url), page), "jsonld_types": page["jsonld_types"],
                "lists_tables": page["lists_tables"], "has_author": page["has_author"], "has_date": page["has_date"],
                "faq_questions": list(dict.fromkeys(faq + questions))[:30], "text": text[:max_text],
            })
            out.append(entry)
    finally:
        crawler.close()
    return out


# ---------------------------------------------------------------- entities (Google Cloud NL)
DDG_REGION = {"united states": "us-en", "usa": "us-en", "united kingdom": "uk-en", "uk": "uk-en", "pakistan": "pk-en",
              "united arab emirates": "ae-en", "uae": "ae-en", "india": "in-en", "canada": "ca-en", "australia": "au-en",
              "saudi arabia": "xa-en", "germany": "de-de", "france": "fr-fr"}


RESEARCH_UA = "OneStopSEO-Research/1.0 (+research reader; respects robots.txt)"


def free_serp(query: str, country: str, exclude_domain: str = "", limit: int = 10) -> dict:
    """Top results from DuckDuckGo's HTML endpoint (free, no key). Not Google: labelled as DuckDuckGo results."""
    try:
        # Honest identification (never a browser disguise). html.duckduckgo.com/robots.txt allows all paths.
        r = httpx.post("https://html.duckduckgo.com/html/", data={"q": query, "kl": DDG_REGION.get(country.strip().lower(), "wt-wt")},
                       headers={"User-Agent": RESEARCH_UA}, timeout=20, follow_redirects=True)
        r.raise_for_status()
    except httpx.HTTPError as e:
        return record("free_serp", "DuckDuckGo", model="html.duckduckgo.com", status="error", error=str(e))
    if r.status_code == 202 or "anomaly-modal" in r.text or "challenge-form" in r.text:
        # DuckDuckGo asks automated readers to pass a bot check. The tool does not get around such checks.
        return record("free_serp", "DuckDuckGo", model="html.duckduckgo.com", status="unavailable",
                      error="DuckDuckGo showed a bot check to this automated reader, so no free results this time.",
                      note="Set SERPER_API_KEY in backend/.env (free: 2,500 searches) for search results.")
    out, seen = [], set()
    for href, title in re.findall(r'<a[^>]+class="result__a"[^>]+href="([^"]+)"[^>]*>(.*?)</a>', r.text):
        url = _html.unescape(href)
        if "uddg=" in url:
            url = unquote(parse_qs(urlparse(url).query).get("uddg", [""])[0])
        dom = urlparse(url).netloc.lower().removeprefix("www.")
        if not url.startswith("http") or "duckduckgo.com" in dom or dom in seen or (exclude_domain and exclude_domain in dom):
            continue
        seen.add(dom)
        out.append({"rank": len(out) + 1, "url": url, "domain": dom, "title": re.sub("<.*?>", "", _html.unescape(title))})
        if len(out) >= limit:
            break
    return record("free_serp", "DuckDuckGo", model="html.duckduckgo.com", status="ok" if out else "no_data",
                  data={"organic": out}, note="Free search results from DuckDuckGo (not Google rankings); one site per domain.")


def entities(pages: list[dict], language: str) -> dict:
    if not settings.google_nl_api_key:
        from . import nlp
        found = nlp.entities([p.get("text") or "" for p in pages], language)
        if found is not None:
            items = [{"name": e["name"], "type": e["type"], "pages": e["pages"], "avg_salience": None,
                      "mentions": e["mentions"]} for e in found]
            return record("google_nl_entities", "spaCy (open source)", model="en_core_web_sm named entities",
                          status="ok" if items else "no_data", data={"entities": items}, label="heuristic",
                          note="Free: names, organisations, places and products recognised by spaCy in the top pages "
                               "(seen on 2+ pages). Google NL (GOOGLE_NL_API_KEY) adds salience.")
        from .local_keywords import rule_entities
        items = [{"name": e["name"], "type": "rule-based", "pages": e["mentions"] or 0, "avg_salience": None}
                 for e in rule_entities([p.get("text") or "" for p in pages], [])]
        return record("google_nl_entities", "Rule-based (free)", model="capitalised names in the crawled pages",
                      status="ok" if items else "no_data", data={"entities": items}, label="heuristic",
                      note="Free fallback: names seen 2+ times in the top pages. Google NL (GOOGLE_NL_API_KEY) gives salience.")
    agg: dict[str, dict] = {}
    raws, errors = [], []
    for p in pages:
        text = p.get("text") or ""
        if len(text.split()) < 50:
            continue
        try:
            r = httpx.post("https://language.googleapis.com/v1/documents:analyzeEntities",
                           params={"key": settings.google_nl_api_key},
                           json={"document": {"type": "PLAIN_TEXT", "content": text[:20000],
                                              "language": language_code(language)}, "encodingType": "UTF8"},
                           timeout=60)
        except httpx.HTTPError as e:
            errors.append(f"{p['url']}: {e}")
            continue
        if r.status_code >= 400:
            errors.append(f"{p['url']}: HTTP {r.status_code} {r.text[:200]}")
            continue
        data = r.json()
        raws.append({"url": p["url"], "response": data})
        for e in data.get("entities") or []:
            key = e.get("name", "").strip().lower()
            if not key:
                continue
            a = agg.setdefault(key, {"name": e["name"], "type": e.get("type"), "pages": set(), "salience": []})
            a["pages"].add(p["url"])
            a["salience"].append(float(e.get("salience") or 0))
    items = sorted(({"name": a["name"], "type": a["type"], "pages": len(a["pages"]),
                     "avg_salience": round(sum(a["salience"]) / len(a["salience"]), 4)} for a in agg.values()),
                   key=lambda x: (-x["pages"], -x["avg_salience"]))[:80]
    status = "ok" if raws else ("error" if errors else "ok")
    return record("google_nl_entities", "Google Cloud Natural Language", model="analyzeEntities v1",
                  status=status, data={"entities": items, "pages_analysed": len(raws)}, raw=raws,
                  error="; ".join(errors[:5]))
