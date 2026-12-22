"""Polite same-site crawler. Respects robots.txt, a page limit, and a request delay.

Everything this module returns is MEASURED data: collected directly from the website.
"""
import fnmatch
import gzip
import html as html_lib
import hashlib
import ipaddress
import json
import logging
import re
import socket
import ssl
import threading
import time
from concurrent.futures import ThreadPoolExecutor, wait
from concurrent.futures import TimeoutError as FuturesTimeout
from dataclasses import dataclass, field
from datetime import datetime, timezone
from urllib.parse import urldefrag, urljoin, urlparse
from urllib.robotparser import RobotFileParser

import httpx
from bs4 import BeautifulSoup

from ..config import settings
from .netguard import BlockedAddress, guard_request

logger = logging.getLogger(__name__)

GENERIC_ANCHORS = {"click here", "here", "read more", "more", "learn more", "this", "link", "click", "go",
                   "this page", "details", "more info", "continue"}
DEPRECATED_TAGS = ("font", "center", "marquee", "blink", "frame", "frameset", "big", "strike", "tt")
SKIP_EXTENSIONS = (".pdf", ".jpg", ".jpeg", ".png", ".gif", ".webp", ".zip", ".svg", ".mp4", ".mp3", ".avif",
                   ".ico", ".css", ".js", ".xml", ".doc", ".docx", ".xls", ".xlsx")
HREFLANG_RE = re.compile(r"^(x-default|[a-z]{2,3}(-[a-z]{4})?(-([a-z]{2}|\d{3}))?)$", re.I)


@dataclass
class PageData:
    url: str
    final_url: str = ""
    status_code: int | None = None
    redirected: bool = False
    redirect_hops: int = 0
    content_type: str = ""
    response_ms: int | None = None
    html_bytes: int = 0
    depth: int | None = None  # clicks from the start URL (None = found only in the sitemap)
    x_robots_tag: str = ""
    block_reason: str = ""  # the response was a refusal or bot check, not the real page
    retry_after: float = 0.0  # seconds the site asked us to wait (HTTP 429)
    title: str | None = None
    meta_description: str | None = None
    meta_robots: str = ""
    canonical: str | None = None
    canonical_count: int = 0
    lang: str | None = None
    charset: str | None = None
    viewport: str | None = None
    has_viewport: bool = False
    meta_refresh: bool = False
    h1: list[str] = field(default_factory=list)
    h2: list[str] = field(default_factory=list)
    h3: list[str] = field(default_factory=list)
    heading_skips: list[str] = field(default_factory=list)
    empty_headings: int = 0
    question_headings: int = 0
    word_count: int = 0
    content_hash: str = ""
    images_total: int = 0
    images_missing_alt: int = 0
    images_missing_dimensions: int = 0
    image_urls: list[str] = field(default_factory=list)
    internal_links: list[str] = field(default_factory=list)
    external_links: list[str] = field(default_factory=list)
    links_total: int = 0
    generic_anchors: list[str] = field(default_factory=list)
    empty_anchors: int = 0
    nofollow_internal: int = 0
    render_blocking_scripts: int = 0
    scripts_total: int = 0
    stylesheets_total: int = 0
    mixed_content: list[str] = field(default_factory=list)
    inputs_missing_label: int = 0
    deprecated_tags: list[str] = field(default_factory=list)
    hreflang: list[str] = field(default_factory=list)
    og: dict = field(default_factory=dict)
    twitter_card: bool = False
    structured_data: bool = False
    jsonld_types: list[str] = field(default_factory=list)
    jsonld_invalid: int = 0
    jsonld_same_as: int = 0
    microdata: bool = False
    has_author: bool = False
    has_date: bool = False
    lists_tables: int = 0
    has_icon_link: bool = False
    text_sample: str = ""
    phones: list[str] = field(default_factory=list)       # from tel: links, schema and "+.." numbers in the text
    local_business: dict = field(default_factory=dict)    # NAP from the first JSON-LD object with an address/phone
    text: str = ""  # full visible text (up to 40k chars) for site analysis; not stored in the database
    rendered_js: bool = False  # content measured after running the page's JavaScript (raw HTML was almost empty)
    raw_word_count: int | None = None  # words in the raw HTML when the page was rendered
    error: str = ""

    def to_dict(self) -> dict:
        d = self.__dict__.copy()
        d.pop("text", None)
        return d


@dataclass
class CrawlResult:
    start_url: str
    pages: list[PageData]
    robots_txt_found: bool
    sitemap_found: bool
    blocked_by_robots: list[str]
    link_status: dict[str, int | None]  # internal link -> status code (checked links only)
    robots_txt: str = ""
    sitemap_urls: list[str] = field(default_factory=list)
    crawl_complete: bool = True  # False when the page limit stopped the crawl early
    external_status: dict[str, int | str | None] = field(default_factory=dict)
    image_status: dict[str, dict] = field(default_factory=dict)
    site: dict = field(default_factory=dict)  # site-level checks (headers, favicon, soft 404, SSL, ...)
    skipped_by_pattern: list[str] = field(default_factory=list)  # left out by the user's include/exclude patterns
    block_reason: str = ""  # set when the site refused the crawler or could not be reached at all
    stop_reason: str = ""  # why the crawl stopped before covering the whole site (page limit, time limit, refusal)
    seconds: float = 0.0


def normalize_url(url: str) -> str:
    url = url.strip()
    if not urlparse(url).scheme:
        url = "https://" + url
    url, _ = urldefrag(url)
    return url


def _same_site(url: str, host: str) -> bool:
    h = urlparse(url).netloc.lower()
    return h == host or h == "www." + host or "www." + h == host


PHONE_RE = re.compile(r"(?:\+|\b00)\d[\d\s().-]{6,17}\d")


def _nap_objects(obj, out: list) -> None:
    """JSON-LD objects that describe a business location (have an address or telephone)."""
    if isinstance(obj, list):
        for o in obj:
            _nap_objects(o, out)
    elif isinstance(obj, dict):
        t = obj.get("@type")
        t = t if isinstance(t, list) else [t]
        if ("address" in obj or "telephone" in obj) and not {"Person", "PostalAddress", "WebSite", "WebPage"} & set(map(str, t)):
            out.append(obj)
        for v in obj.values():
            if isinstance(v, (dict, list)):
                _nap_objects(v, out)


def nap_from_jsonld(obj) -> dict:
    found: list = []
    _nap_objects(obj, found)
    if not found:
        return {}
    o = found[0]
    addr = o.get("address")
    addr = addr[0] if isinstance(addr, list) and addr else addr
    if isinstance(addr, dict):
        addr = {k: str(addr.get(k) or "")[:200] for k in ("streetAddress", "addressLocality", "addressRegion",
                                                          "postalCode", "addressCountry") if addr.get(k)}
    elif addr:
        addr = {"text": str(addr)[:300]}
    t = o.get("@type")
    return {"type": t if isinstance(t, str) else ",".join(map(str, t or [])), "name": str(o.get("name") or "")[:200],
            "telephone": str(o.get("telephone") or "")[:60], "address": addr or {},
            "has_geo": bool(o.get("geo")), "has_hours": bool(o.get("openingHoursSpecification") or o.get("openingHours")),
            "has_price_range": bool(o.get("priceRange")), "has_image": bool(o.get("image") or o.get("logo")),
            "has_url": bool(o.get("url")), "same_as": len(o.get("sameAs") or []) if isinstance(o.get("sameAs"), list) else int(bool(o.get("sameAs"))),
            "has_rating": bool(o.get("aggregateRating"))}


def _jsonld_types(obj, out: list, same_as: list) -> None:
    if isinstance(obj, list):
        for o in obj:
            _jsonld_types(o, out, same_as)
    elif isinstance(obj, dict):
        t = obj.get("@type")
        if isinstance(t, str):
            out.append(t)
        elif isinstance(t, list):
            out += [x for x in t if isinstance(x, str)]
        sa = obj.get("sameAs")
        if sa:
            same_as += sa if isinstance(sa, list) else [sa]
        for k, v in obj.items():
            if k != "sameAs" and isinstance(v, (dict, list)):
                _jsonld_types(v, out, same_as)


def parse_html(url: str, html: str, host: str) -> dict:
    soup = BeautifulSoup(html, "lxml")
    out: dict = {}
    head = soup.head or soup
    out["title"] = soup.title.get_text(strip=True) if soup.title else None
    desc = soup.find("meta", attrs={"name": lambda v: v and v.lower() == "description"})
    out["meta_description"] = desc.get("content", "").strip() if desc else None
    robots = soup.find("meta", attrs={"name": lambda v: v and v.lower() in ("robots", "googlebot")})
    out["meta_robots"] = robots.get("content", "").lower() if robots else ""
    canons = soup.find_all("link", rel=lambda v: v and "canonical" in v)
    out["canonical_count"] = len(canons)
    out["canonical"] = urljoin(url, canons[0].get("href", "")) if canons and canons[0].get("href") else None
    out["lang"] = soup.html.get("lang") if soup.html else None
    cs = soup.find("meta", charset=True)
    if cs:
        out["charset"] = cs.get("charset")
    else:
        ct = soup.find("meta", attrs={"http-equiv": lambda v: v and v.lower() == "content-type"})
        m = re.search(r"charset=([\w-]+)", ct.get("content", "")) if ct else None
        out["charset"] = m.group(1) if m else None
    vp = soup.find("meta", attrs={"name": lambda v: v and v.lower() == "viewport"})
    out["viewport"] = vp.get("content", "") if vp else None
    out["has_viewport"] = bool(vp)
    out["meta_refresh"] = bool(soup.find("meta", attrs={"http-equiv": lambda v: v and v.lower() == "refresh"}))

    # Headings: order, skipped levels, empty headings, question-style headings (useful for AI answers).
    headings = soup.find_all(re.compile(r"^h[1-6]$"))
    out["h1"] = [h.get_text(" ", strip=True) for h in soup.find_all("h1")]
    out["h2"] = [h.get_text(" ", strip=True) for h in soup.find_all("h2")][:30]
    out["h3"] = [h.get_text(" ", strip=True) for h in soup.find_all("h3")][:30]
    skips, prev = [], 0
    for h in headings:
        level = int(h.name[1])
        if prev and level > prev + 1:
            skips.append(f"h{prev} -> h{level}")
        prev = level
    out["heading_skips"] = skips[:10]
    out["empty_headings"] = sum(1 for h in headings if not h.get_text(strip=True) and not h.find("img", alt=True))
    out["question_headings"] = sum(1 for h in headings if h.get_text(strip=True).endswith("?"))

    # Images.
    imgs = soup.find_all("img")
    out["images_total"] = len(imgs)
    # alt="" is valid for decorative images; only a missing alt attribute is an issue.
    out["images_missing_alt"] = sum(1 for i in imgs if i.get("alt") is None)
    out["images_missing_dimensions"] = sum(1 for i in imgs if not (i.get("width") and i.get("height")))
    srcs = []
    for i in imgs:
        src = (i.get("src") or "").strip()
        if src and not src.startswith("data:"):
            srcs.append(urldefrag(urljoin(url, src))[0])
    out["image_urls"] = sorted(set(srcs))[:40]

    # Links.
    internal, external, generic, empty, nofollow_int, total = [], [], [], 0, 0, 0
    for a in soup.find_all("a", href=True):
        href = a["href"].strip()
        if href.startswith(("mailto:", "tel:", "javascript:", "#")):
            continue
        absolute, _ = urldefrag(urljoin(url, href))
        if urlparse(absolute).scheme not in ("http", "https"):
            continue
        total += 1
        text = a.get_text(" ", strip=True)
        label = text or a.get("aria-label", "").strip() or a.get("title", "").strip() or \
            " ".join((img.get("alt") or "").strip() for img in a.find_all("img")).strip()
        if not label:
            empty += 1
        elif text.lower().strip(" .!>»") in GENERIC_ANCHORS:
            generic.append(text)
        is_internal = _same_site(absolute, host)
        if is_internal and "nofollow" in (a.get("rel") or []):
            nofollow_int += 1
        (internal if is_internal else external).append(absolute)
    out["internal_links"] = sorted(set(internal))
    out["external_links"] = sorted(set(external))
    out["links_total"] = total
    out["generic_anchors"] = generic[:10]
    out["empty_anchors"] = empty
    out["nofollow_internal"] = nofollow_int

    # Scripts, stylesheets, mixed content.
    scripts = soup.find_all("script", src=True)
    out["scripts_total"] = len(scripts)
    out["render_blocking_scripts"] = sum(
        1 for s in head.find_all("script", src=True)
        if not s.has_attr("async") and not s.has_attr("defer") and s.get("type") != "module")
    out["stylesheets_total"] = len(soup.find_all("link", rel=lambda v: v and "stylesheet" in v))
    mixed = []
    if url.startswith("https://"):
        for tag, attr in (("img", "src"), ("script", "src"), ("link", "href"), ("iframe", "src"),
                          ("source", "src"), ("video", "src"), ("audio", "src")):
            for t in soup.find_all(tag):
                rel = " ".join(t.get("rel") or []).lower()
                if tag == "link" and "stylesheet" not in rel and "icon" not in rel:
                    continue  # plain <link href> (e.g. alternate) does not load a resource
                v = (t.get(attr) or "").strip()
                if v.startswith("http://"):
                    mixed.append(v)
    out["mixed_content"] = sorted(set(mixed))[:10]

    # Accessibility: form fields without an accessible label.
    labelled = {lab.get("for") for lab in soup.find_all("label") if lab.get("for")}
    missing = 0
    for inp in soup.find_all(["input", "select", "textarea"]):
        if inp.name == "input" and inp.get("type", "text").lower() in ("hidden", "submit", "button", "reset", "image"):
            continue
        if inp.get("id") in labelled or inp.get("aria-label") or inp.get("aria-labelledby") or inp.get("title") \
                or inp.find_parent("label"):
            continue
        missing += 1
    out["inputs_missing_label"] = missing
    out["deprecated_tags"] = sorted({t for t in DEPRECATED_TAGS if soup.find(t)})
    out["hreflang"] = [lk.get("hreflang", "") for lk in soup.find_all("link", hreflang=True)][:50]

    # Social and structured data.
    og = {}
    for prop in ("og:title", "og:description", "og:image", "og:type", "og:url"):
        m = soup.find("meta", attrs={"property": prop})
        if m and m.get("content"):
            og[prop] = m["content"][:300]
    out["og"] = og
    out["twitter_card"] = bool(soup.find("meta", attrs={"name": "twitter:card"}))
    types, same_as, invalid = [], [], 0
    for s in soup.find_all("script", attrs={"type": "application/ld+json"}):
        try:
            obj = json.loads(s.string or s.get_text() or "")
            _jsonld_types(obj, types, same_as)
            if not out.get("local_business"):
                out["local_business"] = nap_from_jsonld(obj)
        except (json.JSONDecodeError, TypeError):
            invalid += 1
    out["jsonld_types"] = sorted(set(types))[:20]
    out["jsonld_invalid"] = invalid
    out["jsonld_same_as"] = len(same_as)
    out["microdata"] = bool(soup.find(attrs={"itemscope": True}))
    out["structured_data"] = bool(types or invalid or out["microdata"])
    out["has_author"] = bool(soup.find("meta", attrs={"name": "author"}) or soup.find(rel="author")
                             or "Person" in types or soup.find(class_=re.compile("author", re.I)))
    out["has_date"] = bool(soup.find("time") or soup.find("meta", attrs={"property": re.compile("published_time|modified_time")})
                           or any(t in types for t in ("Article", "BlogPosting", "NewsArticle")))
    out["lists_tables"] = len(soup.find_all(["ul", "ol", "table"]))
    out["has_icon_link"] = bool(soup.find("link", rel=lambda v: v and "icon" in v.lower()))

    for tag in soup(["script", "style", "noscript", "svg", "template"]):
        tag.decompose()
    text = soup.get_text(" ", strip=True)
    out["word_count"] = len(text.split())
    out["content_hash"] = hashlib.sha1(" ".join(text.lower().split()).encode()).hexdigest() if text else ""
    out["text_sample"] = text[:1500]
    phones = [a["href"][4:].strip() for a in soup.find_all("a", href=True) if a["href"].lower().startswith("tel:")]
    phones += [(out.get("local_business") or {}).get("telephone") or ""] + PHONE_RE.findall(text)
    out["phones"] = list(dict.fromkeys(p.strip() for p in phones if len(re.sub(r"\D", "", p)) >= 7))[:10]
    # Main content only, one text block per line, for site analysis: menus, header, footer, sidebars and forms
    # repeat on every page and would make all pages look alike (site_analysis also drops site-wide blocks).
    for tag in soup(["nav", "header", "footer", "aside", "form"]):
        tag.decompose()
    for tag in soup.select('[role="navigation"], [role="banner"], [role="contentinfo"]'):
        tag.decompose()
    out["text"] = soup.get_text("\n", strip=True)[:40000]
    return out


def _is_private_host(host: str) -> bool:
    try:
        return ipaddress.ip_address(host).is_private or ipaddress.ip_address(host).is_loopback
    except ValueError:
        return host in ("localhost",) or host.endswith(".local")


def ssl_days_left(host: str, timeout: float = 8.0) -> int | None:
    """Days until the site's TLS certificate expires (measured), or None if it cannot be read."""
    try:
        ctx = ssl.create_default_context()
        with socket.create_connection((host, 443), timeout=timeout) as sock:
            with ctx.wrap_socket(sock, server_hostname=host) as s:
                cert = s.getpeercert()
        expires = ssl.cert_time_to_seconds(cert["notAfter"])
        return int((expires - time.time()) // 86400)
    except (OSError, ssl.SSLError, KeyError, ValueError):
        return None


def url_matches(url: str, pattern: str) -> bool:
    """A user pattern matches a URL's path (and query): '*' is a wildcard, otherwise it is a plain substring.
    '/blog/' matches every blog URL; '/product/*/reviews' matches review pages of any product."""
    pattern = pattern.strip()
    if not pattern:
        return False
    target = urlparse(url)
    path = target.path + (f"?{target.query}" if target.query else "")
    if "*" in pattern:
        return fnmatch.fnmatchcase(path.lower(), pattern.lower() if pattern.startswith(("/", "*")) else "*" + pattern.lower())
    return pattern.lower() in path.lower()


ROBOTS_TOKEN = "OneStopSEO-Bot"
LOC_RE = re.compile(r"<(?:\w+:)?loc>\s*(?:<!\[CDATA\[)?(.*?)(?:\]\]>)?\s*</(?:\w+:)?loc>", re.S | re.I)
# Pages a bot-protection service serves instead of the real page.
CHALLENGE_MARKERS = ("cf-browser-verification", "challenge-platform", "cf_chl_", "<title>just a moment",
                     "attention required! | cloudflare", "captcha-delivery.com", "px-captcha", "_incapsula_resource",
                     "pardon our interruption", "request unsuccessful. incapsula", "/errors/validatecaptcha",
                     "<title>access denied</title>", "sucuri website firewall", "ddos-guard", "awswafcookiedomainlist",
                     "gokuprops", "/cdn-cgi/challenge-platform", "verify you are human")
WAF_SERVERS = {"cloudflare": "Cloudflare", "akamaighost": "Akamai", "sucuri": "Sucuri", "ddos-guard": "DDoS-Guard",
               "imperva": "Imperva", "awselb": "AWS"}


def detect_block(status: int | None, headers, text: str) -> str:
    """Why a response looks like the site refused an automated visitor ("" when it looks like a real page)."""
    if status is None:
        return ""
    server = (headers.get("server") or "").lower()
    via = next((name for key, name in WAF_SERVERS.items() if key in server), "")
    if headers.get("cf-ray") and not via:
        via = "Cloudflare"
    low = (text or "")[:30000].lower()
    challenge = any(m in low for m in CHALLENGE_MARKERS)
    by = f" by {via}" if via else ""
    if status == 429:
        return f"the site is rate-limiting automated requests (HTTP 429{by})"
    if status in (401, 403, 999) or (status == 503 and challenge):
        what = "a bot check" if challenge else f"HTTP {status}"
        return f"the site refused the crawler ({what}{by})"
    if status in (200, 202) and challenge and len(low) < 60000:
        return f"the site answered with a bot check instead of the page{by}"
    if status == 202 and len(text or "") < 5000:
        return "the site answered with an empty holding page (HTTP 202), usually a bot check"
    return ""


class Crawler:
    """Polite same-site crawler: robots.txt rules and Crawl-delay, a few parallel requests, a page limit and a
    time budget, so an audit finishes in about three minutes on any site. It always identifies itself as
    OneStopSEO-Bot; when a site refuses automated visitors the crawl stops early and says so."""

    def __init__(self, max_pages: int | None = None, delay: float | None = None, check_links: bool = True,
                 include: list[str] | None = None, exclude: list[str] | None = None, sitemap_url: str = "",
                 on_page=None, on_stage=None, time_budget: float | None = None, workers: int | None = None,
                 full: bool = False):
        self.full = full  # whole-site audit: larger page and check limits
        self.max_pages = max_pages or (settings.crawl_full_max_pages if full else settings.crawl_max_pages)
        self.delay = settings.crawl_delay_seconds if delay is None else delay
        self.check_links = check_links
        self.include = [x for x in (include or []) if x.strip()]
        self.exclude = [x for x in (exclude or []) if x.strip()]
        self.sitemap_url = (sitemap_url or "").strip()
        self.on_page = on_page  # called after every crawled page: on_page(pages, queued)
        self.on_stage = on_stage  # called when the crawl moves to a new stage: on_stage(text)
        self.time_budget = (settings.crawl_full_time_budget_seconds if full else settings.crawl_time_budget_seconds) \
            if time_budget is None else time_budget
        self.workers = max(1, workers or settings.crawl_workers)
        self._renders = 0
        self._render_lock = threading.Lock()
        from . import js_render
        self._can_render = js_render.available()
        self.client = httpx.Client(
            timeout=httpx.Timeout(settings.crawl_timeout_seconds, connect=8.0),
            follow_redirects=True,
            headers={"User-Agent": settings.crawler_user_agent,
                     "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
                     "Accept-Language": "en-US,en;q=0.9"},
            limits=httpx.Limits(max_connections=16, max_keepalive_connections=8),
            event_hooks={"request": [guard_request]},  # SSRF guard on every request and redirect hop
        )

    def close(self):
        self.client.close()

    def _load_robots(self, base: str) -> tuple[RobotFileParser, bool]:
        rp, _, found = self._load_robots_text(base)
        return rp, found

    def _load_robots_text(self, base: str) -> tuple[RobotFileParser, str, bool]:
        rp = RobotFileParser()
        try:
            r = self.client.get(urljoin(base, "/robots.txt"), timeout=10)
            if r.status_code == 200 and "html" not in r.headers.get("content-type", ""):
                rp.parse(r.text.splitlines())
                return rp, r.text[:20000], True
        except httpx.HTTPError:
            pass
        rp.parse([])  # no robots.txt -> everything allowed
        return rp, "", False

    def _sitemap_urls(self, base: str, robots_txt: str, budget: float = 20.0) -> tuple[bool, list[str]]:
        """Read sitemap.xml (and sitemaps listed in robots.txt), following one level of sitemap indexes."""
        candidates = ([self.sitemap_url] if self.sitemap_url else []) + [urljoin(base, "/sitemap.xml")]
        candidates += [ln.split(":", 1)[1].strip() for ln in robots_txt.splitlines()
                       if ln.lower().startswith("sitemap:")]
        found, urls, seen = False, [], set()
        queue = list(dict.fromkeys(candidates))
        stop = time.monotonic() + budget
        while queue and len(seen) < 8 and len(urls) < 2000 and time.monotonic() < stop:
            sm = queue.pop(0)
            if sm in seen:
                continue
            seen.add(sm)
            try:
                r = self.client.get(sm, timeout=10)
            except (httpx.HTTPError, BlockedAddress):
                continue
            if r.status_code != 200:
                continue
            body = r.content[:8_000_000]
            if body[:2] == b"\x1f\x8b":  # a .xml.gz sitemap served as a raw gzip file
                try:
                    body = gzip.decompress(body)[:20_000_000]
                except OSError:
                    continue
            text = body.decode("utf-8", "replace")
            low = text[:5000].lower()
            if "<urlset" not in low and "<sitemapindex" not in low:
                continue  # not a sitemap (for example an HTML page served at /sitemap.xml)
            found = True
            # A regular expression instead of an XML parser: sitemaps can be tens of megabytes.
            locs = [html_lib.unescape(m.strip()) for m in LOC_RE.findall(text)]
            if "<sitemapindex" in low:
                queue += locs[:10]
            else:
                urls += locs
        return found, list(dict.fromkeys(urls))[:2000]

    def fetch(self, url: str, host: str) -> PageData:
        page = PageData(url=url)
        try:
            t0 = time.perf_counter()
            r = self.client.get(url)
            page.response_ms = int((time.perf_counter() - t0) * 1000)
            page.status_code = r.status_code
            page.final_url = str(r.url)
            page.redirected = bool(r.history)
            page.redirect_hops = len(r.history)
            page.content_type = r.headers.get("content-type", "")
            page.x_robots_tag = r.headers.get("x-robots-tag", "").lower()
            page.html_bytes = len(r.content)
            page.block_reason = detect_block(r.status_code, r.headers, r.text if "html" in page.content_type
                                             or not page.content_type else "")
            if r.status_code == 200 and "html" in page.content_type and not page.block_reason:
                for k, v in parse_html(page.final_url, r.text, host).items():
                    setattr(page, k, v)
                if not page.charset:
                    m = re.search(r"charset=([\w-]+)", page.content_type)
                    page.charset = m.group(1) if m else None
                self._maybe_render(page, r.text, host)
            if r.status_code == 429:
                ra = r.headers.get("retry-after", "")
                page.retry_after = min(float(ra), 15.0) if ra.replace(".", "", 1).isdigit() else 5.0
        except httpx.HTTPError as e:
            page.error = f"{type(e).__name__}: {e}"[:300]
        return page

    def _crawl_scrapy(self, queue, sitemap_queue, seen, pages, host, delay, workers, deadline) -> tuple[str, bool]:
        """Runs app.services.scrapy_engine in its own process; every page it prints becomes a PageData through the same
        parser as the built-in engine. Returns (stop_reason, complete)."""
        import subprocess
        import sys
        from pathlib import Path
        start = [(u, d) for u, d in queue if self._wanted(u)] + [(u, None) for u in sitemap_queue if self._wanted(u)]
        if not start:
            return "", True
        job = {"host": host, "start": start, "seen": sorted(seen), "include": self.include, "exclude": self.exclude,
               "robots_token": ROBOTS_TOKEN, "delay": delay, "workers": workers,
               "max_pages": max(1, self.max_pages - len(pages)), "time_budget": max(10, deadline - time.monotonic())}
        self._stage("Crawling pages (Scrapy engine)")
        proc = subprocess.Popen([sys.executable, "-m", "app.services.scrapy_engine", json.dumps(job)],
                                cwd=str(Path(__file__).resolve().parents[2]), stdout=subprocess.PIPE,
                                stderr=subprocess.PIPE, text=True, encoding="utf-8", errors="replace")
        stop_reason, refused = "", 0
        try:
            for line in proc.stdout:
                if not line.startswith("{"):
                    continue
                d = json.loads(line)
                page = PageData(url=d["url"], final_url=d["final_url"], status_code=d["status"],
                                redirected=d["hops"] > 0, redirect_hops=d["hops"], content_type=d["content_type"],
                                response_ms=d["ms"], html_bytes=d["bytes"], x_robots_tag=d["x_robots_tag"].lower(),
                                depth=d["depth"])
                page.block_reason = detect_block(d["status"], {"content-type": d["content_type"]}, d["html"])
                if d["status"] == 200 and "html" in d["content_type"] and not page.block_reason:
                    for k, v in parse_html(page.final_url, d["html"], host).items():
                        setattr(page, k, v)
                    self._maybe_render(page, d["html"], host)
                pages.append(page)
                refused = refused + 1 if page.status_code in (403, 429, 999) else 0
                if self.on_page:
                    self.on_page(pages, 0)
                if refused >= 6:
                    stop_reason = (f"the site started refusing requests after {len(pages) - refused} pages "
                                   f"(HTTP {page.status_code})")
                    proc.kill()
                    break
                if len(pages) >= self.max_pages:
                    proc.kill()
                    break
            proc.wait(timeout=30)
        except Exception as e:  # noqa: BLE001
            proc.kill()
            stop_reason = stop_reason or f"Scrapy engine stopped: {e}"[:200]
        if proc.returncode not in (0, None) and not stop_reason and len(pages) < self.max_pages:
            err = (proc.stderr.read() if proc.stderr else "")[-300:]
            if err.strip():
                stop_reason = f"Scrapy engine error: {err.strip().splitlines()[-1]}"
        if not stop_reason and time.monotonic() >= deadline - 1:
            stop_reason = f"time limit ({int(self.time_budget)} s) reached"
        return stop_reason, not stop_reason and len(pages) < self.max_pages

    def _maybe_render(self, page: PageData, raw_html: str, host: str) -> None:
        """Pages that are empty without JavaScript are measured again after rendering (bounded per crawl)."""
        from . import js_render
        if not self._can_render or not js_render.looks_client_rendered(raw_html, page.word_count):
            return
        with self._render_lock:
            if self._renders >= settings.crawl_render_max_pages:
                return
            self._renders += 1
        try:
            final, html, status = js_render.render(page.final_url or page.url)
        except Exception as e:  # noqa: BLE001 - rendering is an extra; the raw measurement stays
            logger.info("JS render failed for %s: %s", page.url, e)
            return
        if status and status != 200:
            return
        raw_words = page.word_count
        for k, v in parse_html(final, html, host).items():
            setattr(page, k, v)
        page.rendered_js, page.raw_word_count = True, raw_words

    def _status(self, url: str, timeout: float = 8.0) -> tuple[int | None, int | None, str]:
        """HEAD (falling back to GET) a URL. Returns (status, content-length, error)."""
        try:
            r = self.client.head(url, timeout=timeout)
            if r.status_code in (403, 405, 501):
                with self.client.stream("GET", url, timeout=timeout) as r2:
                    r = r2
            size = r.headers.get("content-length")
            return r.status_code, int(size) if size and size.isdigit() else None, ""
        except httpx.TimeoutException:
            return None, None, "timeout"
        except httpx.HTTPError as e:
            return None, None, type(e).__name__
        except BlockedAddress:
            return None, None, "private address"

    def _polite_status(self, url: str, delay: float = 0.0) -> tuple[int | None, int | None, str]:
        """Status of a link on the audited site: keeps the crawl's pace, and after a 429 waits and tries once more."""
        status, size, err = self._status(url)
        if status == 429:
            time.sleep(3.0)
            status, size, err = self._status(url)
        if delay:
            time.sleep(delay)
        return status, size, err

    def site_checks(self, start_url: str, home: PageData | None) -> dict:
        """Site-level measurements: security headers, compression, favicon, soft 404, HTTPS/www, SSL.
        The requests run in parallel with short timeouts."""
        parsed = urlparse(start_url)
        base = f"{parsed.scheme}://{parsed.netloc}"
        host = parsed.hostname or ""
        out: dict = {"checked_at": datetime.now(timezone.utc).isoformat()}
        T = 8.0

        def headers():
            try:
                r = self.client.get(start_url, timeout=T)
                h = {k.lower(): v for k, v in r.headers.items()}
                out["headers"] = {k: h.get(k, "") for k in (
                    "strict-transport-security", "x-content-type-options", "x-frame-options",
                    "content-security-policy", "referrer-policy", "content-encoding", "cache-control", "server")}
                out["final_scheme"] = urlparse(str(r.url)).scheme
                out["home_bytes"] = len(r.content)
            except httpx.HTTPError as e:
                out["headers_error"] = type(e).__name__

        def favicon():  # <link rel=icon> on the homepage, else /favicon.ico
            has_icon = bool(home and home.has_icon_link)
            try:
                if not has_icon:
                    fr = self.client.get(urljoin(base, "/favicon.ico"), timeout=T)
                    has_icon = fr.status_code == 200 and "html" not in fr.headers.get("content-type", "")
            except httpx.HTTPError:
                pass
            out["favicon"] = has_icon

        def soft404():  # a made-up URL should return 404/410, not 200
            try:
                fake = urljoin(base, f"/onestopseo-check-{int(time.time())}-not-a-real-page")
                out["missing_page_status"] = self.client.get(fake, timeout=T).status_code
            except httpx.HTTPError:
                out["missing_page_status"] = None

        def http_redirect():
            try:
                hr = self.client.get(f"http://{parsed.netloc}{parsed.path or '/'}", timeout=T)
                out["http_redirects_to_https"] = str(hr.url).startswith("https://")
            except httpx.HTTPError:
                out["http_redirects_to_https"] = None

        def ssl_check():
            out["ssl_days_left"] = ssl_days_left(host, timeout=T)

        def www_variant():
            alt = host[4:] if host.startswith("www.") else "www." + host
            try:
                ar = self.client.get(f"{parsed.scheme}://{alt}/", timeout=T)
                final_host = (urlparse(str(ar.url)).hostname or "").lower()
                out["www_variant"] = {"host": alt, "status": ar.status_code,
                                      "redirects_to_main": final_host == host.lower()}
            except (httpx.HTTPError, BlockedAddress):
                out["www_variant"] = {"host": alt, "status": None, "redirects_to_main": None}

        jobs = [headers, favicon, soft404]
        if parsed.scheme == "https" and not _is_private_host(host):
            jobs += [http_redirect, ssl_check]
        if not _is_private_host(host) and host.count(".") >= 1:
            jobs.append(www_variant)
        with ThreadPoolExecutor(len(jobs)) as pool:
            list(pool.map(lambda f: f(), jobs))
        return out

    def _open_start(self, start_url: str, host: str) -> PageData:
        """Fetch the start page. If the address does not connect, try the www / non-www and http variants
        a visitor would reach (example.com -> www.example.com), and continue from the one that works."""
        home = self.fetch(start_url, host)
        if not home.error or "ConnectError" not in home.error and "ConnectTimeout" not in home.error:
            return home
        p = urlparse(start_url)
        alt_host = p.netloc[4:] if p.netloc.startswith("www.") else "www." + p.netloc
        for alt in (f"{p.scheme}://{alt_host}{p.path or '/'}", f"http://{p.netloc}{p.path or '/'}"):
            try:
                page = self.fetch(alt, host)
            except BlockedAddress:
                continue
            if not page.error:
                page.url = start_url  # keep the address the user gave as the crawl root
                return page
        return home

    def crawl(self, start_url: str) -> CrawlResult:
        started = time.monotonic()
        deadline = started + self.time_budget
        start_url = normalize_url(start_url)
        parsed = urlparse(start_url)
        host = parsed.netloc.lower().removeprefix("www.")
        base = f"{parsed.scheme}://{parsed.netloc}"
        self._stage("Reading robots.txt and the sitemap")
        robots, robots_text, robots_found = self._load_robots_text(base)
        ua = settings.crawler_user_agent
        crawl_delay = robots.crawl_delay(ROBOTS_TOKEN) or 0
        delay = max(self.delay, float(crawl_delay))
        workers = 1 if delay >= 1 else self.workers
        self._stage("Crawling pages")

        pages: list[PageData] = []
        blocked, crawled, skipped = [], set(), []
        block_reason, stop_reason = "", ""
        home = None
        if robots.can_fetch(ua, start_url):
            home = self._open_start(start_url, host)
            home.depth = 0
            pages.append(home)
            crawled.add(start_url)
            if home.block_reason:
                block_reason = home.block_reason
            elif home.error:
                block_reason = f"the site could not be reached ({home.error.split(':')[0]})"
        else:
            blocked.append(start_url)
            block_reason = "robots.txt does not allow OneStopSEO-Bot to crawl the start page"
        if self.on_page and pages:
            self.on_page(pages, 0)

        if block_reason:
            # Nothing more can be measured honestly: stop here instead of collecting error pages.
            return CrawlResult(start_url, pages, robots_found, False, blocked, {p.url: p.status_code for p in pages},
                               robots_txt=robots_text, crawl_complete=False, block_reason=block_reason,
                               stop_reason=block_reason, seconds=round(time.monotonic() - started, 1))

        sitemap_found, sitemap_urls = self._sitemap_urls(base, robots_text, budget=min(20.0, self.time_budget / 4))
        seen = {start_url}
        queue: list[tuple[str, int | None]] = []
        for link in home.internal_links:
            if link not in seen and not urlparse(link).path.lower().endswith(SKIP_EXTENSIONS):
                seen.add(link)
                queue.append((link, 1))
        # Sitemap URLs are queued after linked pages, so link-discovered pages keep their click depth.
        sitemap_queue = [u for u in sitemap_urls if _same_site(u, host) and u not in seen]
        refused_streak = 0
        retried: set[str] = set()  # pages answered with 429 get one more try after the pause the site asked for
        if settings.crawler_engine == "scrapy":
            stop_reason, complete_scrapy = self._crawl_scrapy(queue, sitemap_queue, seen, pages, host, delay, workers, deadline)
            crawled.update(p.url for p in pages)
            queue, sitemap_queue = ([], []) if complete_scrapy else (queue, sitemap_queue)
        with ThreadPoolExecutor(workers) as pool:
            while settings.crawler_engine != "scrapy" and (queue or sitemap_queue) and len(pages) < self.max_pages:
                if time.monotonic() >= deadline:
                    stop_reason = f"time limit ({int(self.time_budget)} s) reached"
                    break
                batch: list[tuple[str, int | None]] = []
                while (queue or sitemap_queue) and len(batch) < workers and len(pages) + len(batch) < self.max_pages:
                    url, depth = queue.pop(0) if queue else (sitemap_queue.pop(0), None)
                    if url in crawled or url in blocked or url in skipped:
                        continue
                    seen.add(url)
                    if not self._wanted(url):
                        skipped.append(url)
                        continue
                    if not robots.can_fetch(ua, url):
                        blocked.append(url)
                        continue
                    crawled.add(url)
                    batch.append((url, depth))
                if not batch:
                    continue
                results = list(pool.map(lambda item: self.fetch(item[0], host), batch))
                pause = 0.0
                for (url, depth), page in zip(batch, results):
                    if page.status_code == 429 and url not in retried:
                        retried.add(url)
                        crawled.discard(url)
                        queue.insert(0, (url, depth))
                        pause = max(pause, page.retry_after or 5.0)
                        continue
                    page.depth = depth
                    pages.append(page)
                    refused_streak = refused_streak + 1 if page.status_code in (403, 429, 999) else 0
                    pause = max(pause, page.retry_after or 0)
                    for link in page.internal_links:
                        if link not in seen and not urlparse(link).path.lower().endswith(SKIP_EXTENSIONS):
                            seen.add(link)
                            queue.append((link, None if depth is None else depth + 1))
                    if self.on_page:
                        self.on_page(pages, len(queue) + len(sitemap_queue))
                if refused_streak >= 6:
                    stop_reason = (f"the site started refusing requests after {len(pages) - refused_streak} pages "
                                   f"(HTTP {pages[-1].status_code})")
                    break
                if pause:  # HTTP 429: slow down to one request at a time, as the site asked
                    workers = 1
                    time.sleep(min(pause, max(0.0, deadline - time.monotonic())))
                elif delay:
                    time.sleep(delay)
        complete = not stop_reason and not queue and not [
            u for u in sitemap_queue if u not in crawled and u not in skipped and u not in blocked]
        if not complete and not stop_reason and len(pages) >= self.max_pages:
            stop_reason = f"page limit ({self.max_pages}) reached"

        link_status: dict[str, int | None] = {p.url: p.status_code for p in pages}
        external_status: dict = {}
        image_status: dict = {}
        site: dict = {}
        if self.check_links:
            self._stage("Checking links, images and site settings")
            check_budget = settings.crawl_full_check_budget_seconds if self.full else settings.crawl_check_budget_seconds
            # Internal links that were discovered but not crawled, external links and images (bounded samples).
            n_int, n_ext, n_img = (400, 250, 400) if self.full else (80, 50, 60)
            unchecked = [u for u in seen if u not in link_status and robots.can_fetch(ua, u)][:n_int]
            ext = sorted({u for p in pages for u in p.external_links})[:n_ext]
            imgs = sorted({u for p in pages for u in p.image_urls})[:n_img]
            # Links on the audited site get the same gentle pace as the crawl; other hosts are checked 8 at a time.
            own_pool = ThreadPoolExecutor(workers)
            pool = ThreadPoolExecutor(8)
            site_pool = ThreadPoolExecutor(1)
            checks_started = time.monotonic()
            site_future = site_pool.submit(self.site_checks, start_url, home)
            futures = {own_pool.submit(self._polite_status, u, delay): ("int", u) for u in unchecked}
            futures.update({pool.submit(self._status, u): (kind, u)
                            for kind, u in [("ext", u) for u in ext] + [("img", u) for u in imgs]})
            done, _ = wait(futures, timeout=check_budget)
            for f in done:
                kind, u = futures[f]
                status, size, err = f.result()
                if kind == "int":
                    link_status[u] = status
                elif kind == "ext":
                    external_status[u] = status if status is not None else err
                else:
                    image_status[u] = {"status": status, "bytes": size, "error": err}
            pool.shutdown(wait=False, cancel_futures=True)
            own_pool.shutdown(wait=False, cancel_futures=True)
            try:
                site = site_future.result(timeout=max(5.0, check_budget - (time.monotonic() - checks_started)))
            except FuturesTimeout:
                site = {"checked_at": datetime.now(timezone.utc).isoformat(), "headers_error": "timeout"}
            site_pool.shutdown(wait=False, cancel_futures=True)
            if len(done) < len(futures):
                site["checks_not_finished"] = len(futures) - len(done)
        return CrawlResult(start_url, pages, robots_found, sitemap_found, blocked, link_status,
                           robots_txt=robots_text, sitemap_urls=sitemap_urls, crawl_complete=complete,
                           external_status=external_status, image_status=image_status, site=site,
                           skipped_by_pattern=skipped, stop_reason=stop_reason,
                           seconds=round(time.monotonic() - started, 1))

    def _wanted(self, url: str) -> bool:
        if any(url_matches(url, p) for p in self.exclude):
            return False
        return not self.include or any(url_matches(url, p) for p in self.include)

    def _stage(self, text: str) -> None:
        if self.on_stage:
            self.on_stage(text)
