"""GEO Agent (Generative Engine Optimisation, report FR-13).

Two parts, labelled separately:
  1. AI-search readiness of the website: MEASURED from robots.txt, llms.txt and crawled pages.
     The readiness score is a project-defined HEURISTIC (share of weighted checks passed).
  2. AI answer test (only when an AI model is configured): the configured model answers buyer-style
     questions and the platform measures whether the business is mentioned. This is a simulation using
     one model's own knowledge. It is NOT a live measurement of Google AI Overviews, ChatGPT search or
     Perplexity, and is labelled as AI data.
"""
from datetime import datetime, timezone
from urllib.parse import urljoin, urlparse
from urllib.robotparser import RobotFileParser

import httpx
from sqlalchemy import select

from ..models import Competitor, CrawledPage, Keyword
from ..services import ai_visibility, llm
from ..services.crawler import Crawler, normalize_url
from .base import Agent, AgentContext, AgentSkipped

# User agents that matter for AI search and AI assistants (published by each company).
AI_CRAWLERS = {
    "Googlebot": "Google Search and AI Overviews",
    "Bingbot": "Bing and Microsoft Copilot",
    "OAI-SearchBot": "ChatGPT search results",
    "ChatGPT-User": "ChatGPT visiting a page for a user",
    "GPTBot": "OpenAI model training",
    "Claude-SearchBot": "Claude search results",
    "Claude-User": "Claude visiting a page for a user",
    "ClaudeBot": "Anthropic model training",
    "PerplexityBot": "Perplexity search results",
    "Google-Extended": "Gemini training and grounding",
    "Applebot-Extended": "Apple Intelligence training",
    "CCBot": "Common Crawl (used by many AI datasets)",
}
SEARCH_BOTS = ("Googlebot", "Bingbot")
AI_SEARCH_BOTS = ("OAI-SearchBot", "Claude-SearchBot", "PerplexityBot")


def _check(cid: str, label: str, passed: bool | None, evidence: str, fix: str, weight: int) -> dict:
    return {"id": cid, "label": label, "passed": passed, "evidence": evidence, "fix": fix, "weight": weight}


def readiness(pages: list[dict], home_url: str, robots_txt: str | None, llms_txt: bool) -> tuple[list[dict], dict]:
    """Measured AI-search readiness checks. `pages` are crawled page dicts (PageData.to_dict())."""
    rp = RobotFileParser()
    rp.parse((robots_txt or "").splitlines())
    access = {bot: rp.can_fetch(bot, home_url) for bot in AI_CRAWLERS}
    ok = [p for p in pages if p.get("status_code") == 200 and not p.get("error")]
    home = ok[0] if ok else {}
    n = len(ok) or 1
    content = [p for p in ok if (p.get("word_count") or 0) >= 300] or ok
    urls_titles = " ".join(f"{p.get('url', '')} {p.get('title') or ''}".lower() for p in ok)
    types = {t for p in ok for t in p.get("jsonld_types", [])}
    entity_types = types & {"Organization", "LocalBusiness", "Corporation", "Store", "Restaurant",
                            "ProfessionalService", "MedicalBusiness", "LegalService", "HomeAndConstructionBusiness"}
    avg_words = round(sum(p.get("word_count") or 0 for p in ok) / n) if ok else 0

    checks = [
        _check("search_bots", "Google and Bing can crawl the site", all(access[b] for b in SEARCH_BOTS),
               ", ".join(f"{b}: {'allowed' if access[b] else 'blocked'}" for b in SEARCH_BOTS),
               "Allow Googlebot and Bingbot in robots.txt. AI Overviews and Copilot rely on their indexes.", 3),
        _check("ai_search_bots", "AI search crawlers can read the site", all(access[b] for b in AI_SEARCH_BOTS),
               ", ".join(f"{b}: {'allowed' if access[b] else 'blocked'}" for b in AI_SEARCH_BOTS),
               "Allow OAI-SearchBot, Claude-SearchBot and PerplexityBot if you want to be cited in AI answers.", 3),
        _check("indexable_home", "Home page is indexable", bool(home) and "noindex" not in (home.get("meta_robots") or ""),
               home.get("meta_robots") or "no robots meta tag", "Remove noindex from the home page.", 3),
        _check("server_text", "Home page text is in the HTML (no JavaScript needed)",
               (home.get("word_count") or 0) >= 100 if home else None, f"{home.get('word_count', 0)} words in raw HTML",
               "Many AI crawlers do not run JavaScript. Render key text on the server.", 2),
        _check("entity_schema", "Business described with Organization or LocalBusiness schema", bool(entity_types),
               ", ".join(sorted(entity_types)) or "not found",
               "Add Organization or LocalBusiness JSON-LD with name, URL, logo, address and contact details.", 2),
        _check("same_as", "Schema links to official profiles (sameAs)", any((p.get("jsonld_same_as") or 0) > 0 for p in ok),
               f"{sum(p.get('jsonld_same_as') or 0 for p in ok)} sameAs link(s)",
               "Add sameAs links to your official social and directory profiles so AI systems can identify you.", 1),
        _check("faq_content", "Pages answer questions directly (question headings or FAQPage)",
               any((p.get("question_headings") or 0) > 0 for p in ok) or "FAQPage" in types,
               f"{sum(p.get('question_headings') or 0 for p in ok)} question heading(s); FAQPage schema "
               f"{'found' if 'FAQPage' in types else 'not found'}",
               "Add short, direct answers to real customer questions under question-style headings.", 2),
        _check("structure", "Content uses lists or tables", sum(1 for p in ok if (p.get("lists_tables") or 0) > 0) >= n / 2,
               f"{sum(1 for p in ok if (p.get('lists_tables') or 0) > 0)} of {len(ok)} pages",
               "Use lists, steps and tables for facts, prices and comparisons. They are easy to quote.", 1),
        _check("about_page", "About page exists", "about" in urls_titles, "found" if "about" in urls_titles else "not found",
               "Publish an About page explaining who you are, your experience and where you operate.", 1),
        _check("contact_page", "Contact page exists", "contact" in urls_titles,
               "found" if "contact" in urls_titles else "not found",
               "Publish a Contact page with consistent name, address and phone details.", 1),
        _check("authorship", "Content shows who wrote it", any(p.get("has_author") for p in content),
               f"{sum(1 for p in content if p.get('has_author'))} of {len(content)} content pages",
               "Show author names and credentials on articles and guides.", 1),
        _check("freshness", "Content shows publish or update dates", any(p.get("has_date") for p in content),
               f"{sum(1 for p in content if p.get('has_date'))} of {len(content)} content pages",
               "Show 'last updated' dates and keep key pages current.", 1),
        _check("depth", "Pages have substantial content", avg_words >= 300, f"average {avg_words} words per page",
               "Expand thin pages with specific, useful detail about your services.", 1),
        _check("descriptions", "Pages have meta descriptions",
               sum(1 for p in ok if p.get("meta_description")) >= 0.8 * len(ok) if ok else None,
               f"{sum(1 for p in ok if p.get('meta_description'))} of {len(ok)} pages",
               "Write a clear meta description for every page.", 1),
        _check("llms_txt", "llms.txt file present (optional, emerging proposal)", llms_txt,
               "found" if llms_txt else "not found",
               "Optional: add /llms.txt summarising your key pages. It is a proposal, not an official standard.", 0),
    ]
    return checks, access


def readiness_score(checks: list[dict]) -> int | None:
    scored = [c for c in checks if c["passed"] is not None and c["weight"] > 0]
    total = sum(c["weight"] for c in scored)
    return round(100 * sum(c["weight"] for c in scored if c["passed"]) / total) if total else None


def default_prompts(project, keywords: list[str]) -> list[str]:
    where = f" in {project.target_country}" if project.target_country else ""
    prompts = []
    if project.niche:
        prompts.append(f"What are the best {project.niche} businesses{where}?")
    for s in (project.services or [])[:3]:
        prompts.append(f"Who should I contact for {s}{where}?")
    if project.main_keyword:
        prompts.append(f"Can you recommend a provider for {project.main_keyword}?")
    for k in keywords[:3]:
        prompts.append(f"I'm looking for {k}. Which companies or websites would you suggest?")
    return list(dict.fromkeys(prompts))[:8]


def _mentioned(needle: str, haystack: str) -> bool:
    return bool(needle) and needle.lower() in haystack.lower()


class GEOAgent(Agent):
    name = "GEO Agent"
    description = ("Generative Engine Optimisation: measures how ready the site is to be read and cited by AI search "
                   "(crawler access, structured data, answer-style content) and tests AI answers for brand mentions.")

    def run(self, ctx: AgentContext) -> dict:
        p = ctx.project
        if not p.website_url:
            raise AgentSkipped("Add a website URL to analyse AI-search readiness.")
        home_url = normalize_url(p.website_url)
        parsed = urlparse(home_url)
        base = f"{parsed.scheme}://{parsed.netloc}"

        pages = [c.data for c in ctx.db.scalars(select(CrawledPage).where(CrawledPage.project_id == p.id)).all()]
        crawler = Crawler(max_pages=10, check_links=False)
        try:
            if not pages:  # no audit yet: sample a few pages without storing them
                sample = crawler.crawl(home_url)
                if sample.block_reason:  # scoring a refusal page would be misleading
                    raise RuntimeError(f"Could not read the site: {sample.block_reason}. Allow OneStopSEO-Bot in the "
                                       "site's firewall or bot settings, then run this check again.")
                pages = [pg.to_dict() for pg in sample.pages]
            _, robots_txt, _ = crawler._load_robots_text(base)
            try:
                r = crawler.client.get(urljoin(base, "/llms.txt"))
                llms_txt = r.status_code == 200 and "html" not in r.headers.get("content-type", "")
            except httpx.HTTPError:
                llms_txt = False
        finally:
            crawler.close()

        checks, access = readiness(pages, home_url, robots_txt, llms_txt)
        score = readiness_score(checks)
        report = {"site": base, "readiness_score": score,
                  "score_note": "Project-defined: share of weighted readiness checks passed. Not a ranking metric.",
                  "checks": checks,
                  "crawler_access": [{"bot": b, "purpose": AI_CRAWLERS[b], "allowed": a} for b, a in access.items()],
                  "robots_txt_found": bool(robots_txt), "llms_txt_found": llms_txt,
                  "recommendations": [c["fix"] for c in sorted(checks, key=lambda c: -c["weight"]) if c["passed"] is False],
                  "measured_at": datetime.now(timezone.utc).isoformat()}
        ctx.save_result("geo_readiness", "measured", report, source="One-Stop SEO crawler")
        summary = {"readiness_score": score, "checks_failed": sum(1 for c in checks if c["passed"] is False)}

        if ctx.inputs.get("probe", True) and llm.settings.llm_enabled:
            summary.update(self._probe(ctx, report))
        elif ctx.inputs.get("probe", True):
            summary["ai_answer_test"] = "skipped: no AI model configured"
        return summary

    def _probe(self, ctx: AgentContext, readiness_report: dict | None = None) -> dict:
        p = ctx.project
        given = [q.strip() for q in (ctx.inputs.get("prompts") or []) if q.strip()]
        kws = ctx.db.scalars(select(Keyword.phrase).where(Keyword.project_id == p.id).limit(10)).all()
        prompts = given[:ai_visibility.MAX_PROMPTS] or default_prompts(p, list(kws))
        if not prompts:
            return {"ai_answer_test": "skipped: add a niche, services or test questions"}
        domain = ai_visibility.domain_of(p.website_url)
        competitors = list(dict.fromkeys(
            ai_visibility.domain_of(c.domain) for c in
            ctx.db.scalars(select(Competitor).where(Competitor.project_id == p.id)).all() if c.domain))[:15]
        competitors += [ai_visibility.domain_of(d) for d in ctx.inputs.get("competitors") or [] if d]
        result = ai_visibility.run_check(
            prompts, p.business_name or "", domain, list(dict.fromkeys(c for c in competitors if c)),
            engines=ctx.inputs.get("engines") or [], runs=ctx.inputs.get("runs") or 3,
            country=p.target_country or "", language="English", readiness=readiness_report)
        result["model"] = llm.model_name()
        result["mentions"], result["answered"] = result["visible_answers"], result["answers"]
        result["mention_rate"] = result["visibility_rate"]  # older readers (strategy, report) use this key
        ctx.save_result("geo_visibility", "ai", result, source=llm.model_name())
        return {"ai_visibility_rate": result["visibility_rate"], "answers": result["answers"],
                "questions_tested": len(result["questions"])}
