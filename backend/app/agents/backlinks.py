"""Backlink Checker & Suggestion Agent.

Checker: verifies existing backlinks by fetching the linking pages (MEASURED).
Suggestions: measures prospect websites and scores them (report Section 4.6).
"""
from urllib.parse import urljoin, urlparse

import httpx
from bs4 import BeautifulSoup
from sqlalchemy import delete, select

from ..models import BacklinkProspect, Keyword
from ..services import llm, seo_provider
from ..services.crawler import Crawler, normalize_url
from ..services.heuristics import COUNTRY_TLDS, backlink_score, topic_overlap
from .base import Agent, AgentContext, AgentSkipped


def measure_factors(page, robots_allowed: bool, topic_terms: list[str], country: str) -> tuple[dict, dict]:
    """Return (factors 0-100 or None, evidence). All values are measured from the prospect's homepage."""
    ev: dict = {"status_code": page.status_code, "final_url": page.final_url, "title": page.title,
                "error": page.error}
    if page.error or page.status_code != 200:
        return {k: None for k in "RCTQOI"} | {"I": 0.0}, ev
    text = " ".join([page.title or "", page.meta_description or ""] + page.h1 + page.h2 + [page.text_sample])

    R = topic_overlap(text, topic_terms)
    ev["topic_overlap_pct"] = R

    host = urlparse(page.final_url).netloc.lower()
    tld = COUNTRY_TLDS.get(country.lower())
    if tld and host.endswith(tld):
        C, ev["country_signal"] = 100.0, f"domain ends with {tld}"
    elif country and country.lower() in page.text_sample.lower():
        C, ev["country_signal"] = 70.0, "homepage text mentions the target country"
    elif country:
        C, ev["country_signal"] = 30.0, "no country signal found on homepage"
    else:
        C, ev["country_signal"] = None, "no target country set"

    T = None  # Traffic data needs a provider endpoint; not measured here.
    ev["traffic"] = "unavailable (no traffic data source configured)"

    q_checks = {"https": page.final_url.startswith("https://"), "has_title": bool(page.title),
                "has_meta_description": bool(page.meta_description), "substantial_content": page.word_count >= 300,
                "mobile_viewport": page.has_viewport}
    Q = round(100 * sum(q_checks.values()) / len(q_checks), 1)
    ev["quality_checks"] = q_checks

    n_out = len(page.external_links)
    O = 100.0 if n_out <= 20 else 70.0 if n_out <= 50 else 40.0 if n_out <= 100 else 10.0
    ev["outbound_links_on_homepage"] = n_out

    noindex = "noindex" in page.meta_robots
    I = 100.0 if robots_allowed and not noindex else 0.0
    ev["indexable"] = {"robots_txt_allows": robots_allowed, "meta_noindex": noindex}
    return {"R": R, "C": C, "T": T, "Q": Q, "O": O, "I": I}, ev


def verify_backlink(crawler: Crawler, url: str, own_host: str) -> dict:
    """Fetch a page that should link to us and check the link really exists (MEASURED)."""
    out = {"url": url, "status": None, "found": False, "links": [], "follow": None, "page_indexable": None,
           "error": ""}
    parsed = urlparse(normalize_url(url))
    try:
        robots, _ = crawler._load_robots(f"{parsed.scheme}://{parsed.netloc}")
        if not robots.can_fetch(crawler.client.headers["User-Agent"], url):
            out["error"] = "robots.txt does not allow us to check this page"
            return out
        r = crawler.client.get(normalize_url(url))
    except httpx.HTTPError as e:
        out["error"] = type(e).__name__
        return out
    out["status"] = r.status_code
    if r.status_code != 200 or "html" not in r.headers.get("content-type", ""):
        out["error"] = f"Status {r.status_code}" if r.status_code != 200 else "Not an HTML page"
        return out
    soup = BeautifulSoup(r.text, "lxml")
    own = (urlparse("//" + own_host).hostname or own_host).lower().removeprefix("www.")  # drop any :port
    for a in soup.find_all("a", href=True):
        target = urljoin(str(r.url), a["href"])
        host = (urlparse(target).hostname or "").lower().removeprefix("www.")
        if host == own:
            rel = [x.lower() for x in (a.get("rel") or [])]
            out["links"].append({"href": target, "anchor": a.get_text(" ", strip=True)[:150] or
                                 (a.find("img").get("alt", "") if a.find("img") else ""),
                                 "rel": rel, "follow": not ({"nofollow", "sponsored", "ugc"} & set(rel))})
    out["links"] = out["links"][:10]
    out["found"] = bool(out["links"])
    out["follow"] = any(link["follow"] for link in out["links"]) if out["links"] else None
    meta = soup.find("meta", attrs={"name": lambda v: v and v.lower() == "robots"})
    noindex = "noindex" in (meta.get("content", "").lower() if meta else "") or \
        "noindex" in r.headers.get("x-robots-tag", "").lower()
    out["page_indexable"] = not noindex
    return out


class BacklinkResearchAgent(Agent):
    name = "Backlink Checker & Suggestion Agent"
    description = ("Checks that your existing backlinks are live (follow/nofollow, anchor text, indexable page), and "
                   "finds and scores new link prospects with outreach drafts for your review (never sends).")

    def run(self, ctx: AgentContext) -> dict:
        summary: dict = {}
        task = (ctx.inputs or {}).get("task") or "both"  # "check" | "suggest" | "both"
        checked = self._check_existing(ctx) if task in ("check", "both") else None
        if checked is not None:
            summary["backlinks_checked"] = checked
        if task == "check":
            if checked is None:
                raise AgentSkipped("Add the pages that should link to your site, or configure DataForSEO to load your backlink list.")
            return summary
        try:
            summary.update(self._prospects(ctx))
        except AgentSkipped as e:
            if checked is None:
                raise AgentSkipped("Add pages that link to your site (to check them) or prospect domains "
                                   "(to score them).") from e
            summary["prospects"] = f"skipped: {e}"
        return summary

    def _check_existing(self, ctx: AgentContext) -> int | None:
        p = ctx.project
        urls = [u.strip() for u in (ctx.inputs.get("backlink_urls") or []) if u.strip()][:30]
        if not p.website_url:
            return None
        own_host = urlparse(normalize_url(p.website_url)).netloc.lower()
        source = "user list"
        if not urls:
            try:
                known = seo_provider.backlinks(own_host.removeprefix("www."))
            except (RuntimeError, httpx.HTTPError) as e:
                known = None
                ctx.save_result("backlink_provider", "provider", {"error": str(e)[:300]}, source="DataForSEO")
            if not known:
                return None
            ctx.save_result("backlink_provider", "provider", known, source=known["provider"])
            urls = [it["url_from"] for it in known["items"] if it.get("url_from") and not it.get("is_lost")][:30]
            source = "DataForSEO backlink list, verified live"
        if not urls:
            return None
        crawler = Crawler(max_pages=1, check_links=False)
        try:
            results = [verify_backlink(crawler, u, own_host) for u in urls]
        finally:
            crawler.close()
        live = [r for r in results if r["found"]]
        anchors: dict[str, int] = {}
        for r in live:
            for link in r["links"]:
                a = link["anchor"] or "(no text)"
                anchors[a] = anchors.get(a, 0) + 1
        report = {"own_site": own_host, "source": source, "checked": results,
                  "totals": {"checked": len(results), "live": len(live),
                             "missing": sum(1 for r in results if r["status"] == 200 and not r["found"]),
                             "errors": sum(1 for r in results if r["error"]),
                             "follow": sum(1 for r in live if r["follow"]),
                             "nofollow_or_sponsored": sum(1 for r in live if r["follow"] is False),
                             "on_noindex_pages": sum(1 for r in live if r["page_indexable"] is False)},
                  "anchor_text": sorted(anchors.items(), key=lambda x: -x[1])[:20]}
        ctx.save_result("backlink_check", "measured", report, source="One-Stop SEO checker")
        return len(results)

    def _prospects(self, ctx: AgentContext) -> dict:
        domains, how = self._candidates(ctx)
        return self._score(ctx, domains, how)

    def _candidates(self, ctx: AgentContext) -> tuple[list[str], str]:
        given = [d.strip() for d in (ctx.inputs.get("prospects") or []) if d.strip()]
        if given:
            return given[:20], "user input"
        p = ctx.project
        seed = p.niche or p.main_keyword
        if seed:
            found = []
            for q in (f"{seed} blog", f"{seed} resources", f"{seed} directory {p.target_country}".strip()):
                serp = seo_provider.serp_domains(q, p.target_country or "United States")
                if not serp:
                    break
                found += [it["domain"] for it in serp["items"] if it.get("domain")]
            if found:
                own = urlparse(normalize_url(p.website_url)).netloc.removeprefix("www.") if p.website_url else ""
                uniq = []
                for d in found:
                    d = d.removeprefix("www.")
                    if d != own and d not in uniq:
                        uniq.append(d)
                return uniq[:15], "DataForSEO SERP discovery"
        raise AgentSkipped("No prospect domains supplied and no SERP provider configured. Add prospect domains.")

    def _score(self, ctx: AgentContext, domains: list[str], how: str) -> dict:
        p = ctx.project
        kws = ctx.db.scalars(select(Keyword.phrase).where(Keyword.project_id == p.id).limit(20)).all()
        topic_terms = [t for t in [p.niche, p.main_keyword, *p.services, *kws] if t]
        crawler = Crawler(max_pages=1, check_links=False)
        results = []
        try:
            for dom in domains:
                url = normalize_url(dom)
                parsed = urlparse(url)
                robots, _ = crawler._load_robots(f"{parsed.scheme}://{parsed.netloc}")
                allowed = robots.can_fetch(crawler.client.headers["User-Agent"], url)
                page = crawler.fetch(url, parsed.netloc.lower().removeprefix("www.")) if allowed else None
                if page is None:
                    factors, ev = {k: None for k in "RCTQOI"}, {"note": "robots.txt disallows crawling homepage"}
                else:
                    factors, ev = measure_factors(page, allowed, topic_terms, p.target_country)
                scored = backlink_score(factors)
                evidence = {"factors": factors, "measurements": ev, "label": "measured", **scored}
                results.append({"domain": dom, "score": scored["score"], "evidence": evidence})
        finally:
            crawler.close()

        drafts = {}
        if llm.settings.llm_enabled and results:
            top = sorted([r for r in results if r["score"] is not None], key=lambda r: -r["score"])[:8]
            try:
                out = llm.complete_json(
                    role="Backlink Checker & Suggestion Agent",
                    task=("Write a short, honest, personalised outreach email draft for each prospect, proposing a "
                          "genuinely useful collaboration (guest article, resource mention, partnership). No "
                          "payment for links, no exaggeration, no invented facts. Under 140 words each."),
                    inputs=llm.wrap_untrusted({"business": ctx.project_facts(), "prospects": [
                        {"domain": r["domain"], "title": r["evidence"]["measurements"].get("title")} for r in top]}),
                    schema_hint='{"drafts": [{"domain": "...", "subject": "...", "body": "..."}]}',
                    required={"drafts": list},
                )
                drafts = {d.get("domain"): f"Subject: {d.get('subject', '')}\n\n{d.get('body', '')}"
                          for d in out["drafts"] if isinstance(d, dict)}
            except (llm.LLMOutputInvalid, RuntimeError):
                drafts = {}
        ctx.db.commit()  # end any read transaction; the replace below is one short write
        ctx.db.execute(delete(BacklinkProspect).where(BacklinkProspect.project_id == p.id))
        for r in results:
            ctx.db.add(BacklinkProspect(project_id=p.id, task_id=ctx.step_task.id, domain=r["domain"],
                                        score=r["score"], evidence=r["evidence"],
                                        outreach_draft=drafts.get(r["domain"], "")))
        ctx.db.commit()
        ctx.save_result("backlink_summary", "measured",
                        {"prospects": len(results), "discovery": how,
                         "formula": "Score = 0.30R + 0.20C + 0.15T + 0.15Q + 0.10O + 0.10I (available factors, renormalised)"},
                        source="One-Stop SEO crawler")
        return {"prospects": len(results), "discovery": how}
