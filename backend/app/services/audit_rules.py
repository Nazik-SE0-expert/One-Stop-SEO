"""Website Audit Agent rules: technical and on-page SEO checks over crawled pages. All findings are MEASURED.

Each rule is deterministic so audit precision/recall can be tested against a site with seeded issues
(report Section 6.5).
"""
import re
from collections import defaultdict
from urllib.parse import urlparse

from .crawler import HREFLANG_RE, CrawlResult, _is_private_host

TITLE_MIN, TITLE_MAX = 15, 60
DESC_MIN, DESC_MAX = 50, 160
THIN_CONTENT_WORDS = 200
SLOW_MS = 1500
LARGE_HTML_BYTES = 500_000
LARGE_IMAGE_BYTES = 300_000
MAX_DEPTH = 3
MAX_LINKS = 300
URL_MAX_LEN = 115

CATEGORIES = {
    "crawl": "Crawlability and indexing",
    "content": "Titles, descriptions and content",
    "links": "Links",
    "images": "Images",
    "performance": "Speed and performance",
    "security": "Security",
    "mobile": "Mobile and accessibility",
    "structured": "Structured data and social",
    "international": "International",
}

# issue_type: (severity, category, description)
ISSUE_TYPES = {
    # --- crawlability and indexing ---
    "fetch_error": ("high", "crawl", "Page could not be fetched"),
    "http_error": ("high", "crawl", "Page returned an HTTP error status"),
    "missing_robots_txt": ("low", "crawl", "No robots.txt file found"),
    "missing_sitemap": ("medium", "crawl", "No XML sitemap found (sitemap.xml or robots.txt Sitemap line)"),
    "robots_no_sitemap": ("low", "crawl", "robots.txt does not list the sitemap"),
    "sitemap_url_error": ("medium", "crawl", "URL listed in the sitemap returns an error or redirects"),
    "orphan_page": ("low", "crawl", "Page is in the sitemap but no crawled page links to it"),
    "blocked_by_robots": ("low", "crawl", "Internal URL is blocked by robots.txt"),
    "noindex": ("medium", "crawl", "Page is marked noindex (meta robots or X-Robots-Tag)"),
    "nofollow_page": ("low", "crawl", "Page tells search engines not to follow its links"),
    "redirect": ("low", "crawl", "URL redirects to another URL"),
    "redirect_chain": ("medium", "crawl", "URL redirects more than once before reaching the final page"),
    "multiple_canonical": ("medium", "crawl", "Page has more than one canonical tag"),
    "missing_canonical": ("low", "crawl", "No canonical link element"),
    "canonical_mismatch": ("low", "crawl", "Canonical tag points to a different URL"),
    "meta_refresh": ("medium", "crawl", "Page uses a meta refresh redirect"),
    "soft_404": ("medium", "crawl", "A page that does not exist returns status 200 instead of 404"),
    "deep_page": ("low", "crawl", f"Page is more than {MAX_DEPTH} clicks from the start page"),
    "www_duplicate": ("medium", "crawl", "Both www and non-www versions load without redirecting to one"),
    "url_format": ("low", "crawl", "URL contains uppercase letters, underscores, spaces or is very long"),
    # --- titles, descriptions, content ---
    "missing_title": ("high", "content", "Page has no <title>"),
    "duplicate_title": ("medium", "content", "Title is used on more than one page"),
    "title_too_long": ("low", "content", f"Title longer than {TITLE_MAX} characters"),
    "title_too_short": ("low", "content", f"Title shorter than {TITLE_MIN} characters"),
    "missing_meta_description": ("medium", "content", "Page has no meta description"),
    "duplicate_meta_description": ("medium", "content", "Meta description used on more than one page"),
    "meta_description_length": ("low", "content", f"Meta description outside {DESC_MIN}-{DESC_MAX} characters"),
    "missing_h1": ("medium", "content", "Page has no H1 heading"),
    "multiple_h1": ("low", "content", "Page has more than one H1 heading"),
    "heading_skip": ("low", "content", "Heading levels are skipped (for example H1 straight to H3)"),
    "empty_heading": ("low", "content", "Page has empty heading tags"),
    "thin_content": ("low", "content", f"Fewer than {THIN_CONTENT_WORDS} words of visible text"),
    "duplicate_content": ("medium", "content", "Page text is identical to another page"),
    # --- links ---
    "broken_internal_link": ("high", "links", "Internal link points to a page that returns an error"),
    "broken_external_link": ("medium", "links", "External link points to a page that returns an error"),
    "internal_link_redirects": ("low", "links", "Internal link points to a URL that redirects"),
    "generic_anchor_text": ("low", "links", "Links use vague text such as 'click here' or 'read more'"),
    "empty_anchor": ("medium", "links", "Links with no text or accessible label"),
    "nofollow_internal_link": ("low", "links", "Internal links marked nofollow"),
    "dead_end_page": ("low", "links", "Page has no links to other pages on the site"),
    "too_many_links": ("low", "links", f"More than {MAX_LINKS} links on the page"),
    # --- images ---
    "images_missing_alt": ("low", "images", "Images without an alt attribute"),
    "broken_image": ("medium", "images", "Image URL returns an error"),
    "images_missing_dimensions": ("low", "images", "Images without width and height (can cause layout shift)"),
    "large_image": ("low", "images", f"Image file larger than {LARGE_IMAGE_BYTES // 1000} KB"),
    # --- performance ---
    "slow_response": ("low", "performance", f"Server response slower than {SLOW_MS} ms"),
    "large_html": ("low", "performance", f"HTML document larger than {LARGE_HTML_BYTES // 1000} KB"),
    "render_blocking_scripts": ("low", "performance", "Scripts in <head> without async or defer block rendering"),
    "no_compression": ("low", "performance", "HTML is not served with gzip or brotli compression"),
    # --- security ---
    "not_https": ("high", "security", "Site is not served over HTTPS"),
    "http_not_redirected": ("high", "security", "The http:// version does not redirect to https://"),
    "mixed_content": ("high", "security", "HTTPS page loads resources over insecure http://"),
    "ssl_expiring": ("high", "security", "SSL certificate expires within 30 days"),
    "missing_hsts": ("low", "security", "No Strict-Transport-Security header"),
    "missing_security_headers": ("low", "security", "Recommended security headers are missing"),
    # --- mobile and accessibility ---
    "missing_viewport": ("medium", "mobile", "No viewport meta tag (mobile rendering)"),
    "viewport_not_responsive": ("low", "mobile", "Viewport is not width=device-width or blocks zooming"),
    "missing_lang": ("low", "mobile", "<html> element has no lang attribute"),
    "missing_charset": ("low", "mobile", "No character encoding declared"),
    "inputs_missing_label": ("low", "mobile", "Form fields without an accessible label"),
    "deprecated_html": ("low", "mobile", "Page uses deprecated HTML tags"),
    "missing_favicon": ("low", "mobile", "No favicon found"),
    # --- structured data and social ---
    "no_structured_data": ("low", "structured", "No structured data (schema.org) found on any crawled page"),
    "invalid_structured_data": ("medium", "structured", "JSON-LD block could not be parsed"),
    "missing_og_tags": ("low", "structured", "Missing Open Graph tags for social sharing"),
    # --- site-level content analysis (services/site_analysis.py) ---
    "near_duplicate_content": ("medium", "content", "Page text is almost the same as another page"),
    "keyword_cannibalization": ("high", "content", "Pages compete for the same topic and search intent"),
    "keyword_stuffing": ("medium", "content", "A word or phrase is repeated unnaturally often"),
    "weak_internal_links": ("low", "links", "Page has 0-1 inbound internal links"),
    "ai_search_crawler_blocked": ("high", "crawl", "AI search crawlers are blocked in robots.txt"),
    "ai_training_crawler_blocked": ("low", "crawl", "AI training crawlers are blocked in robots.txt (a choice)"),
    "missing_llms_txt": ("low", "crawl", "No /llms.txt file (optional, emerging proposal)"),
    # --- international ---
    "hreflang_invalid": ("low", "international", "hreflang value is not a valid language/region code"),
}


def issue(url: str, issue_type: str, detail: str = "") -> dict:
    severity, _, label = ISSUE_TYPES[issue_type]
    return {"url": url, "issue_type": issue_type, "severity": severity, "detail": detail or label}


def category_of(issue_type: str) -> str:
    return ISSUE_TYPES.get(issue_type, ("", "crawl", ""))[1]


def _broken(status) -> bool:
    """Treat only clear failures as broken. 401/403/429/999 often mean 'bots not allowed', not 'broken'."""
    if isinstance(status, str):
        return status != "timeout"  # DNS/connection failure; timeouts are 'unverified'
    return status is not None and (status in (404, 410) or status >= 500)


def _site_issues(result: CrawlResult) -> list[dict]:
    issues: list[dict] = []
    site, url = result.site or {}, result.start_url
    scheme = urlparse(url).scheme
    host = urlparse(url).hostname or ""
    if scheme != "https":
        issues.append(issue(url, "not_https"))
    if not result.robots_txt_found:
        issues.append(issue(url, "missing_robots_txt"))
    elif result.sitemap_found and "sitemap:" not in result.robots_txt.lower():
        issues.append(issue(url, "robots_no_sitemap"))
    if not result.sitemap_found:
        issues.append(issue(url, "missing_sitemap"))
    if not site:
        return issues
    headers = site.get("headers") or {}
    if headers and "headers_error" not in site:
        if (site.get("home_bytes") or 0) > 1400 and not headers.get("content-encoding"):
            issues.append(issue(url, "no_compression"))
        if scheme == "https":
            if not headers.get("strict-transport-security"):
                issues.append(issue(url, "missing_hsts"))
            missing = [h for h in ("x-content-type-options", "referrer-policy") if not headers.get(h)]
            if not headers.get("x-frame-options") and "frame-ancestors" not in headers.get("content-security-policy", ""):
                missing.append("x-frame-options / CSP frame-ancestors")
            if missing:
                issues.append(issue(url, "missing_security_headers", "Missing: " + ", ".join(missing)))
    if site.get("favicon") is False:
        issues.append(issue(url, "missing_favicon"))
    if site.get("missing_page_status") == 200:
        issues.append(issue(url, "soft_404", "A made-up URL on this site returned status 200"))
    if site.get("http_redirects_to_https") is False:
        issues.append(issue(url, "http_not_redirected"))
    days = site.get("ssl_days_left")
    if days is not None and days < 30:
        issues.append(issue(url, "ssl_expiring", f"Certificate expires in {days} day(s)"))
    www = site.get("www_variant") or {}
    if www.get("status") == 200 and www.get("redirects_to_main") is False and not _is_private_host(host):
        issues.append(issue(url, "www_duplicate", f"{www['host']} also loads without redirecting to {host}"))
    return issues


NOT_CHECKED_STATUS = 429  # Too Many Requests: the site asked the crawler to slow down


def not_checked(result: CrawlResult) -> dict:
    """Pages and links the site would not let the crawler check (rate limits, bot checks)."""
    pages = [p.url for p in result.pages if p.status_code == NOT_CHECKED_STATUS or p.block_reason]
    links = [u for u, s in result.link_status.items() if s == NOT_CHECKED_STATUS and u not in pages]
    return {"pages": len(pages), "links": len(links), "examples": (pages + links)[:5]}


def run_audit(result: CrawlResult) -> list[dict]:
    issues = _site_issues(result)
    titles, descs, bodies = defaultdict(list), defaultdict(list), defaultdict(list)
    html_pages = []
    redirected = {p.url: p.final_url for p in result.pages if p.redirected}
    for p in result.pages:
        if p.status_code == 429 or p.block_reason:
            continue  # the site refused or rate-limited the crawler: not checked, and not the page's fault
        if p.error:
            issues.append(issue(p.url, "fetch_error", p.error))
            continue
        if p.status_code and p.status_code >= 400:
            issues.append(issue(p.url, "http_error", f"Status {p.status_code}"))
            continue
        if p.redirected:
            issues.append(issue(p.url, "redirect", f"Redirects to {p.final_url}"))
            if p.redirect_hops > 1:
                issues.append(issue(p.url, "redirect_chain", f"{p.redirect_hops} redirects to {p.final_url}"))
        if p.status_code != 200 or "html" not in p.content_type:
            continue
        html_pages.append(p)
        path = urlparse(p.final_url or p.url).path
        if len(p.url) > URL_MAX_LEN or any(c.isupper() for c in path) or "_" in path or " " in path:
            issues.append(issue(p.url, "url_format", f"{len(p.url)} characters" if len(p.url) > URL_MAX_LEN else path))
        if p.response_ms and p.response_ms > SLOW_MS:
            issues.append(issue(p.url, "slow_response", f"{p.response_ms} ms"))
        if p.html_bytes > LARGE_HTML_BYTES:
            issues.append(issue(p.url, "large_html", f"{p.html_bytes // 1000} KB"))
        if p.render_blocking_scripts:
            issues.append(issue(p.url, "render_blocking_scripts", f"{p.render_blocking_scripts} script(s)"))

        # Titles, descriptions, headings, content.
        if not p.title:
            issues.append(issue(p.url, "missing_title"))
        else:
            titles[p.title.strip().lower()].append(p.url)
            if len(p.title) > TITLE_MAX:
                issues.append(issue(p.url, "title_too_long", f"{len(p.title)} characters: {p.title}"))
            elif len(p.title) < TITLE_MIN:
                issues.append(issue(p.url, "title_too_short", f"{len(p.title)} characters: {p.title}"))
        if not p.meta_description:
            issues.append(issue(p.url, "missing_meta_description"))
        else:
            descs[p.meta_description.strip().lower()].append(p.url)
            if not DESC_MIN <= len(p.meta_description) <= DESC_MAX:
                issues.append(issue(p.url, "meta_description_length", f"{len(p.meta_description)} characters"))
        if not p.h1:
            issues.append(issue(p.url, "missing_h1"))
        elif len(p.h1) > 1:
            issues.append(issue(p.url, "multiple_h1", f"{len(p.h1)} H1 headings"))
        if p.heading_skips:
            issues.append(issue(p.url, "heading_skip", ", ".join(p.heading_skips[:5])))
        if p.empty_headings:
            issues.append(issue(p.url, "empty_heading", f"{p.empty_headings} empty heading(s)"))
        if p.word_count < THIN_CONTENT_WORDS:
            issues.append(issue(p.url, "thin_content", f"{p.word_count} words"))
        if p.content_hash and p.word_count >= 50:
            bodies[p.content_hash].append(p.url)

        # Indexing signals.
        robots_directives = f"{p.meta_robots},{p.x_robots_tag}"
        if "noindex" in robots_directives or "none" in robots_directives.split(","):
            issues.append(issue(p.url, "noindex", "X-Robots-Tag header" if "noindex" in p.x_robots_tag else ""))
        if "nofollow" in robots_directives:
            issues.append(issue(p.url, "nofollow_page"))
        if p.meta_refresh:
            issues.append(issue(p.url, "meta_refresh"))
        if p.canonical_count > 1:
            issues.append(issue(p.url, "multiple_canonical", f"{p.canonical_count} canonical tags"))
        if not p.canonical:
            issues.append(issue(p.url, "missing_canonical"))
        elif p.canonical.rstrip("/") not in (p.url.rstrip("/"), (p.final_url or "").rstrip("/")):
            issues.append(issue(p.url, "canonical_mismatch", f"Canonical: {p.canonical}"))
        if p.depth is not None and p.depth > MAX_DEPTH:
            issues.append(issue(p.url, "deep_page", f"{p.depth} clicks from the start page"))

        # Links.
        if p.generic_anchors:
            issues.append(issue(p.url, "generic_anchor_text", ", ".join(f"'{a}'" for a in p.generic_anchors[:5])))
        if p.empty_anchors:
            issues.append(issue(p.url, "empty_anchor", f"{p.empty_anchors} link(s)"))
        if p.nofollow_internal:
            issues.append(issue(p.url, "nofollow_internal_link", f"{p.nofollow_internal} link(s)"))
        if not [u for u in p.internal_links if u.rstrip("/") != p.url.rstrip("/")]:
            issues.append(issue(p.url, "dead_end_page"))
        if p.links_total > MAX_LINKS:
            issues.append(issue(p.url, "too_many_links", f"{p.links_total} links"))
        redirecting = [u for u in p.internal_links if u in redirected]
        if redirecting:
            issues.append(issue(p.url, "internal_link_redirects", f"{redirecting[0]} -> {redirected[redirecting[0]]}"
                                + (f" (+{len(redirecting) - 1} more)" if len(redirecting) > 1 else "")))
        broken_ext = [u for u in p.external_links if _broken(result.external_status.get(u))]
        if broken_ext:
            issues.append(issue(p.url, "broken_external_link", "; ".join(
                f"{u} -> {result.external_status[u]}" for u in broken_ext[:3])))

        # Images.
        if p.images_missing_alt:
            issues.append(issue(p.url, "images_missing_alt", f"{p.images_missing_alt} of {p.images_total} images"))
        if p.images_missing_dimensions:
            issues.append(issue(p.url, "images_missing_dimensions",
                                f"{p.images_missing_dimensions} of {p.images_total} images"))
        img_checks = [(u, result.image_status[u]) for u in p.image_urls if u in result.image_status]
        broken_imgs = [u for u, s in img_checks if _broken(s.get("status") if s.get("status") is not None else s.get("error"))]
        if broken_imgs:
            issues.append(issue(p.url, "broken_image", "; ".join(broken_imgs[:3])))
        large = [(u, s["bytes"]) for u, s in img_checks if (s.get("bytes") or 0) > LARGE_IMAGE_BYTES]
        if large:
            issues.append(issue(p.url, "large_image", "; ".join(f"{u} ({b // 1000} KB)" for u, b in large[:3])))

        # Security, mobile, accessibility.
        if p.mixed_content:
            issues.append(issue(p.url, "mixed_content", "; ".join(p.mixed_content[:3])))
        if not p.has_viewport:
            issues.append(issue(p.url, "missing_viewport"))
        else:
            vp = (p.viewport or "").replace(" ", "").lower()
            max_scale = re.search(r"maximum-scale=(\d*\.?\d+)", vp)
            blocks_zoom = "user-scalable=no" in vp or "user-scalable=0" in vp or \
                (max_scale is not None and float(max_scale.group(1)) < 2)  # WCAG 1.4.4: allow 200% zoom
            if "width=device-width" not in vp or blocks_zoom:
                issues.append(issue(p.url, "viewport_not_responsive", p.viewport or ""))
        if not p.lang:
            issues.append(issue(p.url, "missing_lang"))
        if not p.charset:
            issues.append(issue(p.url, "missing_charset"))
        if p.inputs_missing_label:
            issues.append(issue(p.url, "inputs_missing_label", f"{p.inputs_missing_label} field(s)"))
        if p.deprecated_tags:
            issues.append(issue(p.url, "deprecated_html", ", ".join(f"<{t}>" for t in p.deprecated_tags)))

        # Structured data, social, international.
        if p.jsonld_invalid:
            issues.append(issue(p.url, "invalid_structured_data", f"{p.jsonld_invalid} block(s)"))
        missing_og = [k for k in ("og:title", "og:description", "og:image") if k not in (p.og or {})]
        if missing_og:
            issues.append(issue(p.url, "missing_og_tags", "Missing " + ", ".join(missing_og)))
        bad_hreflang = [h for h in p.hreflang if not HREFLANG_RE.match(h)]
        if bad_hreflang:
            issues.append(issue(p.url, "hreflang_invalid", ", ".join(bad_hreflang[:5])))

    if html_pages and not any(p.structured_data for p in html_pages):
        issues.append(issue(result.start_url, "no_structured_data"))

    for urls in titles.values():
        if len(urls) > 1:
            for u in urls:
                issues.append(issue(u, "duplicate_title", f"Shared with {len(urls) - 1} other page(s)"))
    for urls in descs.values():
        if len(urls) > 1:
            for u in urls:
                issues.append(issue(u, "duplicate_meta_description", f"Shared with {len(urls) - 1} other page(s)"))
    for urls in bodies.values():
        if len(urls) > 1:
            for u in urls:
                issues.append(issue(u, "duplicate_content", f"Same text as {', '.join(x for x in urls if x != u)[:300]}"))

    # Broken internal links: report on the page that contains the link.
    # 429 means the site rate-limited the checker, so the link was not really checked.
    broken = {u for u, s in result.link_status.items() if s is None or (s >= 400 and s != NOT_CHECKED_STATUS)}
    for p in html_pages:
        for link in p.internal_links:
            if link in broken:
                issues.append(issue(p.url, "broken_internal_link",
                                    f"{link} -> {result.link_status.get(link) or 'no response'}"))

    # Robots-blocked internal URLs, sitemap errors and orphans.
    for u in result.blocked_by_robots[:50]:
        issues.append(issue(u, "blocked_by_robots"))
    by_url = {p.url: p for p in result.pages}
    linked = {u.rstrip("/") for p in html_pages for u in p.internal_links}
    for u in result.sitemap_urls:
        p = by_url.get(u)
        if p and (p.status_code == NOT_CHECKED_STATUS or p.block_reason):
            continue
        if p and (p.error or (p.status_code or 0) >= 400 or p.redirected):
            issues.append(issue(u, "sitemap_url_error",
                                p.error or (f"Status {p.status_code}" if (p.status_code or 0) >= 400
                                            else f"Redirects to {p.final_url}")))
        elif p and result.crawl_complete and u.rstrip("/") not in linked and u.rstrip("/") != result.start_url.rstrip("/"):
            issues.append(issue(u, "orphan_page"))
    return issues


def audit_score(issues: list[dict], pages_crawled: int) -> int | None:
    """Simple project-defined health score (0-100). Documented heuristic, not an industry standard."""
    if pages_crawled == 0:
        return None
    weights = {"high": 5, "medium": 2, "low": 0.5}
    penalty = sum(weights[i["severity"]] for i in issues) / pages_crawled
    return max(0, round(100 - penalty * 5))
