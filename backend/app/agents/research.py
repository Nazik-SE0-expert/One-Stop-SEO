"""Technical SEO, Keyword Research and Competitor Analysis agents."""
from collections import Counter
from datetime import datetime, timezone
from urllib.parse import urljoin, urlparse

import httpx
from sqlalchemy import delete, select

from ..models import AuditIssue, Competitor, CrawledPage, Keyword
from ..services import llm, pagespeed, seo_provider, site_analysis
from ..services.audit_rules import CATEGORIES, ISSUE_TYPES, audit_score, category_of, not_checked, run_audit
from ..services.crawler import Crawler, normalize_url
from ..services.heuristics import classify_intent, cluster_keywords, tokens
from .base import Agent, AgentContext, AgentSkipped


def live_graph(pages, max_nodes: int = 400, max_edges: int = 1500) -> dict:
    """Compact graph of the pages crawled so far: nodes [path, status, depth] and edges [from, to] by index."""
    idx = {p.url: n for n, p in enumerate(pages[:max_nodes])}
    nodes = [[urlparse(p.url).path or "/", p.status_code, p.depth] for p in pages[:max_nodes]]
    edges = []
    for p in pages[:max_nodes]:
        for link in p.internal_links:
            j = idx.get(link)
            if j is not None and j != idx[p.url]:
                edges.append([idx[p.url], j])
                if len(edges) >= max_edges:
                    return {"nodes": nodes, "edges": edges, "truncated": True}
    return {"nodes": nodes, "edges": edges, "truncated": len(pages) > max_nodes}


def blocked_message(result) -> str:
    """Plain explanation, with the next step, when the crawler could not measure the site at all."""
    reason = result.block_reason
    if reason.startswith("robots.txt"):
        tip = ("The site's robots.txt asks crawlers like ours to stay out, and One-Stop SEO respects that. If this is "
               "your site, add 'User-agent: OneStopSEO-Bot' followed by 'Allow: /' to robots.txt and run the audit again.")
    elif "could not be reached" in reason:
        tip = "Check the address is spelled correctly and that the site is online, then run the audit again."
    elif "rate-limiting" in reason:
        tip = "Wait a few minutes and run the audit again, ideally with a smaller page limit."
    else:
        tip = ("If this is your site, allow the user agent 'OneStopSEO-Bot' in your firewall or bot-protection "
               "settings (in Cloudflare: Security > WAF > Custom rules, action Skip, when User Agent contains "
               "OneStopSEO-Bot) and run the audit again. One-Stop SEO does not disguise itself to get past bot "
               "protection.")
    return f"Audit stopped: {reason}, so no page could be measured. {tip}"


class WebsiteAuditAgent(Agent):
    name = "Website Audit Agent"
    description = (f"Crawls the website and runs {len(ISSUE_TYPES)} technical, content, link, image, speed, security, "
                   "mobile, structured-data and international checks (measured). Optional Google PageSpeed run.")

    def run(self, ctx: AgentContext) -> dict:
        url = ctx.inputs.get("url") or ctx.project.website_url
        if not url:
            raise AgentSkipped("No website URL on this project, so there is nothing to crawl.")
        i = ctx.inputs or {}
        max_pages = int(i.get("max_pages") or 0) or None
        full = bool(i.get("full_site"))
        # the run's real stages, in order (shown live; only stages this run will do)
        plan = [{"key": "start", "label": "Reading robots.txt and the sitemap"},
                {"key": "crawl", "label": "Crawling every page it can reach" if full else "Crawling pages"},
                {"key": "checks", "label": "Checking links, images, security and site settings"},
                {"key": "analyse", "label": f"Running {len(ISSUE_TYPES)} checks and the content analysis"}]
        plan.append({"key": "save", "label": "Saving the results for the report"})
        if i.get("pagespeed"):  # runs after the crawl results are saved
            plan.append({"key": "pagespeed", "label": "Testing speed with Google PageSpeed (mobile and desktop)"})
        STAGE_KEY = {"Reading robots.txt and the sitemap": "start", "Crawling pages": "crawl",
                     "Checking links, images and site settings": "checks"}
        stage = {"text": "Starting", "key": "start"}

        def report(key, text, done=0, total=0, **extra):
            stage.update(key=key, text=text)
            ctx.progress(text, done, total, step=key, plan=plan, **extra)

        def on_stage(text):
            report(STAGE_KEY.get(text, stage["key"]), text)

        def on_page(pages, queued):  # live crawl: real pages and links so far (drawn as a site graph)
            ctx.progress(stage["text"], len(pages), crawler.max_pages, queued=queued, graph=live_graph(pages),
                         step=stage["key"], plan=plan)

        crawler = Crawler(max_pages=max_pages, include=i.get("include") or [], exclude=i.get("exclude") or [],
                          sitemap_url=i.get("sitemap_url") or "", on_page=on_page, on_stage=on_stage, full=full)
        llms_txt = None
        try:
            result = crawler.crawl(url)
            try:
                r = crawler.client.get(urljoin(result.start_url, "/llms.txt"))
                llms_txt = r.status_code == 200 and "html" not in r.headers.get("content-type", "")
            except httpx.HTTPError:
                llms_txt = None  # unknown, so no issue is raised
        finally:
            crawler.close()
        if result.block_reason:  # nothing was measured: keep the previous audit and explain what happened
            raise RuntimeError(blocked_message(result))

        db, pid = ctx.db, ctx.project.id
        report("analyse", f"Running the checks on {len(result.pages)} pages", len(result.pages), len(result.pages))
        issues = run_audit(result)
        html_ok = [p for p in result.pages if p.status_code == 200 and not p.error and "html" in p.content_type
                   and not p.redirected]
        extra, insights = site_analysis.analyse(html_ok[:800], result.robots_txt, result.start_url, llms_txt)
        issues += extra
        # Keep only the latest crawl per project. Everything is computed first, so the write is one short transaction.
        report("save", "Saving the results for the report")
        db.commit()
        db.execute(delete(CrawledPage).where(CrawledPage.project_id == pid))
        db.execute(delete(AuditIssue).where(AuditIssue.project_id == pid))
        for p in result.pages:
            db.add(CrawledPage(project_id=pid, task_id=ctx.step_task.id, url=p.url,
                               status_code=p.status_code, data=p.to_dict()))
        for i in issues:
            db.add(AuditIssue(project_id=pid, task_id=ctx.step_task.id, **i))
        db.commit()

        by_sev = Counter(i["severity"] for i in issues)
        by_type = Counter(i["issue_type"] for i in issues)
        by_cat = Counter(category_of(i["issue_type"]) for i in issues)
        ok_pages = [p for p in result.pages if p.status_code == 200 and not p.error]
        site = result.site or {}
        summary = {
            "start_url": result.start_url, "pages_crawled": len(result.pages),
            "pages_ok": len(ok_pages), "crawl_complete": result.crawl_complete,
            "stop_reason": result.stop_reason, "crawl_seconds": result.seconds,
            "checks_not_finished": (result.site or {}).get("checks_not_finished", 0),
            "not_checked_rate_limited": not_checked(result),
            "blocked_by_robots": len(result.blocked_by_robots), "robots_txt_found": result.robots_txt_found,
            "skipped_by_pattern": len(result.skipped_by_pattern),
            "patterns": {"include": i.get("include") or [], "exclude": i.get("exclude") or [],
                         "sitemap_url": i.get("sitemap_url") or ""},
            "sitemap_found": result.sitemap_found, "sitemap_urls": len(result.sitemap_urls),
            "checks_run": len(ISSUE_TYPES), "issues_total": len(issues),
            "issues_by_severity": dict(by_sev), "issues_by_type": dict(by_type),
            "issues_by_category": {CATEGORIES[c]: n for c, n in by_cat.items()},
            "avg_response_ms": round(sum(p.response_ms or 0 for p in ok_pages) / len(ok_pages)) if ok_pages else None,
            "avg_word_count": round(sum(p.word_count for p in ok_pages) / len(ok_pages)) if ok_pages else None,
            "external_links_checked": len(result.external_status), "images_checked": len(result.image_status),
            "ssl_days_left": site.get("ssl_days_left"), "security_headers": site.get("headers"),
            "health_score": audit_score(issues, len(result.pages)),
            "health_score_note": "Project-defined heuristic: 100 minus weighted issues per page.",
            "crawled_at": datetime.now(timezone.utc).isoformat(),
        }
        ctx.save_result("audit_summary", "measured", summary, source="One-Stop SEO crawler")
        ctx.save_result("site_analysis", "measured", insights, source="One-Stop SEO crawler (site analysis)")
        summary["cannibalization_groups"] = len(insights["cannibalization"])
        summary["link_suggestions"] = len(insights["link_suggestions"])

        # Optional: Google PageSpeed Insights (Core Web Vitals) for the start page, only when asked.
        if ctx.inputs.get("pagespeed"):
            report("pagespeed", "Testing speed with Google PageSpeed (mobile and desktop)")
            psi = {}
            for strategy in ("mobile", "desktop"):
                try:
                    psi[strategy] = pagespeed.run(result.start_url, strategy)
                except (RuntimeError, httpx.HTTPError) as e:
                    psi[strategy] = {"error": str(e)[:300]}
            ctx.save_result("pagespeed", "provider", psi, source="Google PageSpeed Insights")
            summary["pagespeed"] = {k: v.get("scores", {}).get("performance") for k, v in psi.items()}
        return summary


TechnicalSEOAgent = WebsiteAuditAgent  # old name, kept for compatibility


class KeywordResearchAgent(Agent):
    name = "Keyword Research Agent"
    description = "Finds keyword ideas, metrics (provider), search intent and clusters."

    def run(self, ctx: AgentContext) -> dict:
        p = ctx.project
        seed = (ctx.inputs.get("seed_keyword") or p.main_keyword or p.niche).strip()
        country = ctx.inputs.get("country") or p.target_country or "United States"
        if not seed:
            raise AgentSkipped("No seed keyword, main keyword or niche on this project.")

        rows: list[dict] = []
        provider_data = seo_provider.keyword_ideas(seed, country)
        if provider_data:
            for it in provider_data["items"]:
                rows.append({**it, "idea_label": "provider", "provider": provider_data["provider"]})
            if not any(r["phrase"].lower() == seed.lower() for r in rows):
                rows.insert(0, {"phrase": seed, "volume": None, "cpc": None, "difficulty": None,
                                "idea_label": "provider", "provider": provider_data["provider"]})
        elif llm.settings.llm_enabled:
            out = llm.complete_json(
                role="Keyword Research Agent",
                task=("Suggest 30 realistic search phrases potential customers might type for this business. "
                      "Do NOT estimate search volume, CPC or difficulty: no metric data is available."),
                inputs=llm.wrap_untrusted({**ctx.project_facts(), "seed_keyword": seed, "country": country}),
                schema_hint='{"keywords": ["phrase", "..."]}',
                required={"keywords": list},
            )
            rows = [{"phrase": str(k).strip(), "volume": None, "cpc": None, "difficulty": None,
                     "idea_label": "ai", "provider": llm.model_name()} for k in out["keywords"] if str(k).strip()]
            rows.insert(0, {"phrase": seed, "volume": None, "cpc": None, "difficulty": None,
                            "idea_label": "user", "provider": "user input"})
        else:
            raise RuntimeError("Keyword ideas need either an SEO data provider (DataForSEO credentials) or an "
                               "AI model. Neither is configured in backend/.env.")

        # De-duplicate.
        seen, unique = set(), []
        for r in rows:
            k = r["phrase"].lower()
            if k and k not in seen:
                seen.add(k)
                unique.append(r)
        rows = unique[:100]

        # Intent: AI if available, otherwise documented heuristic.
        phrases = [r["phrase"] for r in rows]
        intents, intent_label = {}, "heuristic"
        if llm.settings.llm_enabled:
            try:
                out = llm.complete_json(
                    role="Search intent classifier",
                    task=("Classify each phrase as informational, navigational, commercial or transactional, and "
                          "give each a short topic cluster name (2-3 words) grouping related phrases."),
                    inputs=llm.wrap_untrusted(phrases),
                    schema_hint='{"items": [{"phrase": "...", "intent": "informational", "cluster": "..."}]}',
                    required={"items": list},
                )
                valid = {"informational", "navigational", "commercial", "transactional"}
                for it in out["items"]:
                    if isinstance(it, dict) and it.get("intent") in valid:
                        intents[str(it.get("phrase", "")).lower()] = (it["intent"], str(it.get("cluster", ""))[:200])
                intent_label = "ai"
            except (llm.LLMOutputInvalid, RuntimeError):
                intents = {}
        clusters = cluster_keywords(phrases, seed)
        brand = [p.business_name] if p.business_name else []

        db = ctx.db
        db.commit()  # end any read transaction first, so the replace below is one short write
        db.execute(delete(Keyword).where(Keyword.project_id == p.id))
        now = datetime.now(timezone.utc)
        for r in rows:
            ai = intents.get(r["phrase"].lower())
            db.add(Keyword(
                project_id=p.id, task_id=ctx.step_task.id, phrase=r["phrase"],
                intent=ai[0] if ai else classify_intent(r["phrase"], brand),
                intent_label="ai" if ai else "heuristic",
                cluster=(ai[1] if ai and ai[1] else clusters.get(r["phrase"], seed)),
                idea_label=r["idea_label"], volume=r["volume"], cpc=r["cpc"], difficulty=r["difficulty"],
                provider=r["provider"], retrieved_at=now))
        db.commit()
        summary = {"seed": seed, "country": country, "count": len(rows),
                   "source": provider_data["provider"] if provider_data else llm.model_name(),
                   "metrics_available": bool(provider_data), "intent_method": intent_label,
                   "top_keywords": [r["phrase"] for r in rows[:15]]}
        ctx.save_result("keyword_summary", "provider" if provider_data else "ai", summary,
                        source=summary["source"])
        return summary


class CompetitorAnalysisAgent(Agent):
    name = "Competitor Analysis Agent"
    description = "Studies public competitor pages and finds topic gaps."

    def _competitor_list(self, ctx: AgentContext) -> tuple[list[str], str]:
        given = [d for d in (ctx.inputs.get("competitors") or []) if d.strip()]
        if given:
            return given[:5], "user input"
        p = ctx.project
        kw = ctx.inputs.get("seed_keyword") or p.main_keyword
        if kw:
            serp = seo_provider.serp_domains(kw, p.target_country or "United States")
            if serp:
                own = urlparse(normalize_url(p.website_url)).netloc.removeprefix("www.") if p.website_url else ""
                domains = []
                for it in serp["items"]:
                    d = (it["domain"] or "").removeprefix("www.")
                    if d and d != own and d not in domains:
                        domains.append(d)
                return domains[:5], f"{serp['provider']} SERP for '{kw}'"
        raise AgentSkipped("No competitors supplied and no SERP provider configured. Add competitor domains "
                           "to run competitor analysis.")

    def run(self, ctx: AgentContext) -> dict:
        domains, how = self._competitor_list(ctx)
        max_pages = int(ctx.inputs.get("competitor_pages") or 8)

        own_pages = ctx.db.scalars(select(CrawledPage).where(CrawledPage.project_id == ctx.project.id)).all()
        own_topics = Counter()
        for cp in own_pages:
            d = cp.data
            for t in tokens(" ".join([d.get("title") or ""] + d.get("h1", []) + d.get("h2", []))):
                own_topics[t] += 1

        report, rows = [], []
        for dom in domains:
            crawler = Crawler(max_pages=max_pages, check_links=False)
            try:
                res = crawler.crawl(dom)
            finally:
                crawler.close()
            ok = [pg for pg in res.pages if pg.status_code == 200 and not pg.error]
            topics = Counter()
            for pg in ok:
                for t in tokens(" ".join([pg.title or ""] + pg.h1 + pg.h2)):
                    topics[t] += 1
            gaps = [t for t, c in topics.most_common(40) if t not in own_topics][:15]
            data = {
                "pages_sampled": len(res.pages), "pages_ok": len(ok),
                "avg_word_count": round(sum(pg.word_count for pg in ok) / len(ok)) if ok else None,
                "uses_structured_data": any(pg.structured_data for pg in ok),
                "page_titles": [pg.title for pg in ok if pg.title][:10],
                "top_topics": [t for t, _ in topics.most_common(20)],
                "topic_gaps_vs_your_site": gaps if own_pages else [],
                "gap_note": "" if own_pages else "Crawl your own website first to compute topic gaps.",
                "label": "measured", "sampled_at": datetime.now(timezone.utc).isoformat(),
            }
            rows.append(Competitor(project_id=ctx.project.id, task_id=ctx.step_task.id, domain=dom, data=data))
            report.append({"domain": dom, **data})
        ctx.db.commit()  # the crawls are done: replace the rows in one short write transaction
        ctx.db.execute(delete(Competitor).where(Competitor.project_id == ctx.project.id))
        ctx.db.add_all(rows)
        ctx.db.commit()

        summary = {"competitors": domains, "selection_method": how, "measured": report}
        ctx.save_result("competitor_measurements", "measured", summary, source="One-Stop SEO crawler")

        if llm.settings.llm_enabled:
            ai = llm.complete_json(
                role="Competitor Analysis Agent",
                task=("Using only the measured competitor data, list concrete content and SEO opportunities for "
                      "the business. Reference which competitor evidence each opportunity is based on."),
                inputs=llm.wrap_untrusted({"business": ctx.project_facts(), "competitors": report}),
                schema_hint=('{"opportunities": [{"title": "...", "why": "...", "evidence": "...", '
                             '"priority": "high|medium|low"}], "summary": "..."}'),
                required={"opportunities": list, "summary": str},
            )
            ctx.save_result("competitor_opportunities", "ai", ai, source=llm.model_name())
            summary["opportunities"] = ai["opportunities"]
        return {"competitors": domains, "selection_method": how}
