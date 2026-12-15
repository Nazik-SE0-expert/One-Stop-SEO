"""Polite same-site crawler. Respects robots.txt, a page limit, and a request delay.

Everything this module returns is MEASURED data: collected directly from the website.
"""
import fnmatch
import hashlib
import ipaddress
import json
import re
import socket
import ssl
import time
from dataclasses import dataclass, field
from datetime import datetime, timezone
from urllib.parse import urldefrag, urljoin, urlparse
from urllib.robotparser import RobotFileParser

import httpx
from bs4 import BeautifulSoup

from ..config import settings
from .netguard import guard_request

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


class Crawler:
    def __init__(self, max_pages: int | None = None, delay: float | None = None, check_links: bool = True,
                 include: list[str] | None = None, exclude: list[str] | None = None, sitemap_url: str = "",
                 on_page=None, on_stage=None):
        self.max_pages = max_pages or settings.crawl_max_pages
        self.delay = settings.crawl_delay_seconds if delay is None else delay
        self.check_links = check_links
        self.include = [x for x in (include or []) if x.strip()]
        self.exclude = [x for x in (exclude or []) if x.strip()]
        self.sitemap_url = (sitemap_url or "").strip()
        self.on_page = on_page  # called after every crawled page: on_page(pages, queued)
        self.on_stage = on_stage  # called when the crawl moves to a new stage: on_stage(text)
        self.client = httpx.Client(
            timeout=settings.crawl_timeout_seconds,
            follow_redirects=True,
            headers={"User-Agent": settings.crawler_user_agent},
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
            r = self.client.get(urljoin(base, "/robots.txt"))
            if r.status_code == 200 and "html" not in r.headers.get("content-type", ""):
                rp.parse(r.text.splitlines())
                return rp, r.text[:20000], True
        except httpx.HTTPError:
            pass
        rp.parse([])  # no robots.txt -> everything allowed
        return rp, "", False

    def _sitemap_urls(self, base: str, robots_txt: str) -> tuple[bool, list[str]]:
        """Read sitemap.xml (and sitemaps listed in robots.txt), following one level of sitemap indexes."""
        candidates = ([self.sitemap_url] if self.sitemap_url else []) + [urljoin(base, "/sitemap.xml")]
        candidates += [ln.split(":", 1)[1].strip() for ln in robots_txt.splitlines()
                       if ln.lower().startswith("sitemap:")]
        found, urls, seen = False, [], set()
        queue = list(dict.fromkeys(candidates))
        while queue and len(seen) < 8 and len(urls) < 2000:
            sm = queue.pop(0)
            if sm in seen:
                continue
            seen.add(sm)
            try:
                r = self.client.get(sm)
            except httpx.HTTPError:
                continue
            if r.status_code != 200 or "<" not in r.text[:300]:
                continue
            found = True
            try:
                soup = BeautifulSoup(r.content, "xml")
            except Exception:  # noqa: BLE001 - a broken sitemap is reported as no URLs
                continue
            if soup.find("sitemapindex"):
                queue += [loc.get_text(strip=True) for loc in soup.find_all("loc")][:10]
            else:
                urls += [loc.get_text(strip=True) for loc in soup.find_all("loc")]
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
            if r.status_code == 200 and "html" in page.content_type:
                for k, v in parse_html(page.final_url, r.text, host).items():
                    setattr(page, k, v)
                if not page.charset:
                    m = re.search(r"charset=([\w-]+)", page.content_type)
                    page.charset = m.group(1) if m else None
        except httpx.HTTPError as e:
            page.error = f"{type(e).__name__}: {e}"
        return page

    def _status(self, url: str) -> tuple[int | None, int | None, str]:
        """HEAD (falling back to GET) a URL. Returns (status, content-length, error)."""
        try:
            r = self.client.head(url)
            if r.status_code in (403, 405, 501):
                with self.client.stream("GET", url) as r2:
                    r = r2
            size = r.headers.get("content-length")
            return r.status_code, int(size) if size and size.isdigit() else None, ""
        except httpx.TimeoutException:
            return None, None, "timeout"
        except httpx.HTTPError as e:
            return None, None, type(e).__name__

    def site_checks(self, start_url: str, home: PageData | None) -> dict:
        """Site-level measurements: security headers, compression, favicon, soft 404, HTTPS/www, SSL."""
        parsed = urlparse(start_url)
        base = f"{parsed.scheme}://{parsed.netloc}"
        host = parsed.hostname or ""
        out: dict = {"checked_at": datetime.now(timezone.utc).isoformat()}
        try:
            r = self.client.get(start_url)
            h = {k.lower(): v for k, v in r.headers.items()}
            out["headers"] = {k: h.get(k, "") for k in (
                "strict-transport-security", "x-content-type-options", "x-frame-options",
                "content-security-policy", "referrer-policy", "content-encoding", "cache-control", "server")}
            out["final_scheme"] = urlparse(str(r.url)).scheme
            out["home_bytes"] = len(r.content)
        except httpx.HTTPError as e:
            out["headers_error"] = type(e).__name__
        # Favicon: <link rel=icon> on the homepage, else /favicon.ico.
        has_icon = bool(home and home.has_icon_link)
        try:
            if not has_icon:
                fr = self.client.get(urljoin(base, "/favicon.ico"))
                has_icon = fr.status_code == 200 and "html" not in fr.headers.get("content-type", "")
        except httpx.HTTPError:
            pass
        out["favicon"] = has_icon
        # Soft 404: a made-up URL should return 404/410, not 200.
        try:
            fake = urljoin(base, f"/onestopseo-check-{int(time.time())}-not-a-real-page")
            out["missing_page_status"] = self.client.get(fake).status_code
        except httpx.HTTPError:
            out["missing_page_status"] = None
        if parsed.scheme == "https" and not _is_private_host(host):
            try:
                hr = self.client.get(f"http://{parsed.netloc}{parsed.path or '/'}")
                out["http_redirects_to_https"] = str(hr.url).startswith("https://")
            except httpx.HTTPError:
                out["http_redirects_to_https"] = None
            out["ssl_days_left"] = ssl_days_left(host)
        if not _is_private_host(host) and host.count(".") >= 1:
            alt = host[4:] if host.startswith("www.") else "www." + host
            try:
                ar = self.client.get(f"{parsed.scheme}://{alt}/")
                final_host = (urlparse(str(ar.url)).hostname or "").lower()
                out["www_variant"] = {"host": alt, "status": ar.status_code,
                                      "redirects_to_main": final_host == host.lower()}
            except httpx.HTTPError:
                out["www_variant"] = {"host": alt, "status": None, "redirects_to_main": None}
        return out

    def crawl(self, start_url: str) -> CrawlResult:
        start_url = normalize_url(start_url)
        parsed = urlparse(start_url)
        host = parsed.netloc.lower().removeprefix("www.")
        base = f"{parsed.scheme}://{parsed.netloc}"
        self._stage("Reading robots.txt and the sitemap")
        robots, robots_text, robots_found = self._load_robots_text(base)
        sitemap_found, sitemap_urls = self._sitemap_urls(base, robots_text)
        self._stage("Crawling pages")

        queue: list[tuple[str, int | None]] = [(start_url, 0)]
        seen = {start_url}
        # Sitemap URLs are queued after linked pages, so link-discovered pages keep their click depth.
        sitemap_queue = [u for u in sitemap_urls if _same_site(u, host) and u not in seen]
        pages, blocked, crawled, skipped = [], [], set(), []
        ua = settings.crawler_user_agent
        while (queue or sitemap_queue) and len(pages) < self.max_pages:
            url, depth = queue.pop(0) if queue else (sitemap_queue.pop(0), None)
            if url in crawled or url in blocked or url in skipped:
                continue
            seen.add(url)
            if url != start_url and not self._wanted(url):
                skipped.append(url)
                continue
            if not robots.can_fetch(ua, url):
                blocked.append(url)
                continue
            page = self.fetch(url, host)
            page.depth = depth
            pages.append(page)
            crawled.add(url)
            for link in page.internal_links:
                if link not in seen and not urlparse(link).path.lower().endswith(SKIP_EXTENSIONS):
                    seen.add(link)
                    queue.append((link, None if depth is None else depth + 1))
            if self.on_page:
                self.on_page(pages, len(queue) + len(sitemap_queue))
            if self.delay:
                time.sleep(self.delay)
        complete = not queue and not [u for u in sitemap_queue if u not in crawled and u not in skipped]
        if self.check_links:
            self._stage("Checking links, images and site settings")

        link_status: dict[str, int | None] = {p.url: p.status_code for p in pages}
        external_status: dict = {}
        image_status: dict = {}
        if self.check_links:
            # Internal links that were discovered but not crawled (bounded).
            unchecked = [u for u in seen if u not in link_status and robots.can_fetch(ua, u)][:100]
            for u in unchecked:
                link_status[u] = self._status(u)[0]
            # External links and images (bounded samples).
            ext = sorted({u for p in pages for u in p.external_links})[:50]
            for u in ext:
                status, _, err = self._status(u)
                external_status[u] = status if status is not None else err
            imgs = sorted({u for p in pages for u in p.image_urls})[:60]
            for u in imgs:
                status, size, err = self._status(u)
                image_status[u] = {"status": status, "bytes": size, "error": err}
        site = self.site_checks(start_url, pages[0] if pages else None) if self.check_links else {}
        return CrawlResult(start_url, pages, robots_found, sitemap_found, blocked, link_status,
                           robots_txt=robots_text, sitemap_urls=sitemap_urls, crawl_complete=complete,
                           external_status=external_status, image_status=image_status, site=site,
                           skipped_by_pattern=skipped)

    def _wanted(self, url: str) -> bool:
        if any(url_matches(url, p) for p in self.exclude):
            return False
        return not self.include or any(url_matches(url, p) for p in self.include)

    def _stage(self, text: str) -> None:
        if self.on_stage:
            self.on_stage(text)
