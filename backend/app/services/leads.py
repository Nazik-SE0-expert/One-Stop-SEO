"""Leads + CRM: find local businesses (OpenStreetMap), audit their public home page, score the opportunity.

Score transparency: every check has fixed points; the opportunity score is the sum of points of the checks the
prospect's site FAILS (0-100). Higher = more an SEO service could improve. Checks that could not be measured add
nothing. It is a project-defined, rule-based score (label: heuristic), not a ranking or traffic metric.

Contact data: only what OpenStreetMap or the user provides. We do not scrape e-mail addresses from websites.
Outreach is drafted for a human to review; nothing is sent without approval, and leads marked
'do not contact' are never e-mailed.
"""
from __future__ import annotations

import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from urllib.parse import urlparse

import httpx

from .crawler import Crawler, normalize_url, parse_html

STAGES = ["new", "contacted", "replied", "meeting", "won", "lost"]

# id, label, points, why it matters (shown to the user and usable in outreach)
CHECKS = [
    ("reachable", "Website loads", 15, "Customers and Google cannot see a site that does not load."),
    ("https", "Uses HTTPS", 10, "Browsers mark non-HTTPS sites as 'Not secure'."),
    ("noindex", "Home page can be indexed", 10, "A noindex tag keeps the page out of Google."),
    ("title", "Title tag 15-65 characters", 8, "The title is the clickable headline in Google results."),
    ("meta_description", "Meta description present", 7, "It is the snippet under the title in search results."),
    ("h1", "Exactly one H1 heading", 6, "The main heading tells visitors and search engines what the page is about."),
    ("viewport", "Mobile viewport set", 10, "Without it the site is hard to use on phones."),
    ("speed", "Home page responds in under 2 s", 8, "Slow pages lose visitors."),
    ("content", "At least 300 words on the home page", 6, "Thin pages give search engines little to rank."),
    ("schema", "Business structured data (schema.org)", 8, "Helps Google show business details."),
    ("phone", "Phone number visible (tel: link or schema)", 6, "Local customers want to call directly."),
    ("alt", "Images have alt text", 3, "Needed for accessibility and image search."),
    ("social", "Social sharing tags (Open Graph)", 3, "Controls how links look when shared."),
]


def evaluate(page: dict | None, elapsed_ms: int | None) -> dict:
    """Pure: the checks for one fetched home page (parse_html output)."""
    res = []

    def add(cid, passed, evidence):
        label, pts, why = next((lbl, p, w) for i, lbl, p, w in CHECKS if i == cid)
        res.append({"id": cid, "label": label, "points": pts, "passed": passed, "evidence": evidence, "why": why})

    if not page:
        add("reachable", False, "no response")
        for cid, *_ in CHECKS[1:]:
            add(cid, None, "not checked")
    else:
        add("reachable", True, f"HTTP {page.get('status_code')}")
        url = page.get("final_url") or page.get("url") or ""
        add("https", url.startswith("https://"), url[:80])
        robots = (page.get("meta_robots") or "").lower() + " " + (page.get("x_robots_tag") or "").lower()
        add("noindex", "noindex" not in robots, robots.strip() or "no robots meta")
        t = page.get("title") or ""
        add("title", 15 <= len(t) <= 65, f"{len(t)} characters" if t else "missing")
        add("meta_description", bool((page.get("meta_description") or "").strip()), "present" if page.get("meta_description") else "missing")
        h1 = len(page.get("h1") or [])
        add("h1", h1 == 1, f"{h1} H1 tags")
        add("viewport", bool(page.get("has_viewport")), "set" if page.get("has_viewport") else "missing")
        add("speed", None if elapsed_ms is None else elapsed_ms < 2000, f"{elapsed_ms} ms" if elapsed_ms is not None else "not measured")
        wc = page.get("word_count") or 0
        add("content", wc >= 300, f"{wc} words")
        types = page.get("jsonld_types") or []
        biz = [t for t in types if t not in ("WebSite", "WebPage", "BreadcrumbList", "ImageObject", "SiteNavigationElement")]
        add("schema", bool(biz or page.get("local_business")), ", ".join(biz[:3]) or "none")
        add("phone", bool(page.get("phones")), (page.get("phones") or ["none"])[0])
        imgs, miss = page.get("images_total") or 0, page.get("images_missing_alt") or 0
        add("alt", None if not imgs else miss == 0, f"{miss} of {imgs} missing" if imgs else "no images")
        add("social", bool(page.get("og")), "present" if page.get("og") else "missing")
    score = sum(c["points"] for c in res if c["passed"] is False)
    checked = [c for c in res if c["passed"] is not None]
    return {"opportunity_score": min(100, score), "checks": res, "checked": len(checked),
            "top_issues": [c["label"] for c in sorted(res, key=lambda c: -c["points"]) if c["passed"] is False][:5],
            "audited_at": datetime.now(timezone.utc).isoformat(),
            "method": "Sum of the points of failed checks (max 100). Higher = more room to help. Rule-based, from the public home page."}


def not_checked(reason: str) -> dict:
    out = evaluate(None, None)
    for c in out["checks"]:
        c["passed"], c["evidence"] = None, "not checked"
    out["checks"][0]["evidence"] = reason
    out.update({"opportunity_score": None, "checked": 0, "top_issues": [], "error": reason})
    return out


def audit_site(url: str) -> dict:
    """Fetch the home page (SSRF-guarded crawler client, robots.txt respected) and evaluate it."""
    url = normalize_url(url)
    p = urlparse(url)
    crawler = Crawler(max_pages=1, check_links=False)
    try:
        robots, _, _ = crawler._load_robots_text(f"{p.scheme}://{p.netloc}")
        if not robots.can_fetch(crawler.client.headers["User-Agent"], url):
            return not_checked("robots.txt does not allow fetching this page")
        t = time.perf_counter()
        r = crawler.client.get(url)
        ms = round((time.perf_counter() - t) * 1000)
        if r.status_code in (401, 403, 429):  # the site blocks automated checks: says nothing about visitors
            return not_checked(f"HTTP {r.status_code}: the site blocks automated checkers")
        if r.status_code >= 400 or "html" not in r.headers.get("content-type", ""):
            out = evaluate(None, None)
            out["checks"][0]["evidence"] = f"HTTP {r.status_code}"
            return out
        page = parse_html(str(r.url), r.text, urlparse(str(r.url)).netloc.lower().removeprefix("www."))
        page.update({"url": url, "final_url": str(r.url), "status_code": r.status_code,
                     "x_robots_tag": r.headers.get("x-robots-tag", "")})
        return evaluate(page, ms)
    except httpx.TimeoutException:
        return not_checked("timed out (slow site or blocking automated checks)")
    except httpx.HTTPError as e:
        out = evaluate(None, None)
        out["checks"][0]["evidence"] = str(e)[:120] or type(e).__name__
        return out
    finally:
        crawler.close()


def audit_many(urls: list[str], workers: int = 4) -> list[dict]:
    with ThreadPoolExecutor(max(1, workers)) as pool:
        return list(pool.map(audit_site, urls))


def domain_of(url: str) -> str:
    if not url:
        return ""
    return urlparse(url if "//" in url else "//" + url).netloc.lower().removeprefix("www.")


OUTREACH_TASK = (
    "Write a short, honest first e-mail from the sender business to the prospect. Mention ONLY the website findings "
    "supplied (in plain language, max 3), say how we found them (a public map listing and a look at their home page), "
    "offer one concrete next step, and keep it under 150 words. No exaggeration, no guaranteed rankings, no fake "
    "urgency, no invented results or prices. End with a line saying they can reply 'no thanks' and we will not "
    "contact them again.")
