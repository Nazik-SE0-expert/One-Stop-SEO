"""Scrapy crawl engine (open source), used when CRAWLER_ENGINE=scrapy.

Runs in its own process (Scrapy's Twisted reactor cannot be restarted inside the web server) and prints one JSON line
per fetched page; app.services.crawler turns each line into the same PageData the built-in engine produces, so the
audit rules are identical. Politeness is Scrapy's own: robots.txt is obeyed, AutoThrottle adapts the pace to the
site's response times, HTTP 429/503 are retried after a pause, and the crawler always sends its real User-Agent.
Requests to private or local network addresses are dropped (same rule as the built-in crawler).

    python -m app.services.scrapy_engine '<json job>'
"""
from __future__ import annotations

import json
import sys
import time
from urllib.parse import urlparse


def run(job: dict) -> None:
    import scrapy
    from scrapy.crawler import CrawlerProcess
    from scrapy.exceptions import IgnoreRequest

    from ..config import settings
    from .crawler import SKIP_EXTENSIONS, _same_site, normalize_url, parse_html, url_matches
    from .netguard import is_public_host

    host = job["host"]
    include, exclude = job.get("include") or [], job.get("exclude") or []

    def wanted(url: str) -> bool:
        if include and not any(url_matches(url, p) for p in include):
            return False
        return not any(url_matches(url, p) for p in exclude)

    class GuardMiddleware:
        def process_request(self, request, spider=None):
            h = urlparse(request.url).hostname or ""
            if not settings.allow_private_crawl and h and not is_public_host(h):
                raise IgnoreRequest(f"private address {h}")
            request.meta["t0"] = time.perf_counter()
            return None

    seen: set[str] = set(job.get("seen") or [])

    class SiteSpider(scrapy.Spider):
        name = "onestopseo"

        async def start(self):
            for url, depth in job["start"]:
                yield scrapy.Request(url, callback=self.parse, meta={"depth_click": depth}, dont_filter=True)

        def parse(self, response):
            ctype = response.headers.get(b"Content-Type", b"").decode("latin-1")
            t0 = response.meta.get("t0")
            depth = response.meta.get("depth_click")
            body = response.text if ("html" in ctype or not ctype) and hasattr(response, "text") else ""
            print(json.dumps({
                "url": response.meta.get("redirect_urls", [response.url])[0], "final_url": response.url,
                "status": response.status, "hops": len(response.meta.get("redirect_urls", [])),
                "content_type": ctype, "x_robots_tag": response.headers.get(b"X-Robots-Tag", b"").decode("latin-1"),
                "bytes": len(response.body), "ms": int((time.perf_counter() - t0) * 1000) if t0 else None,
                "depth": depth, "html": body[:2_000_000],
            }), flush=True)
            if response.status != 200 or not body:
                return
            for link in parse_html(response.url, body, host).get("internal_links", []):
                link = normalize_url(link)
                if link in seen or not _same_site(link, host) or urlparse(link).path.lower().endswith(SKIP_EXTENSIONS):
                    continue
                seen.add(link)
                if wanted(link):
                    yield scrapy.Request(link, callback=self.parse,
                                         meta={"depth_click": None if depth is None else depth + 1})

    proc = CrawlerProcess(settings={
        "USER_AGENT": settings.crawler_user_agent,
        "ROBOTSTXT_OBEY": True,
        "ROBOTSTXT_USER_AGENT": job["robots_token"],
        "AUTOTHROTTLE_ENABLED": True,
        "AUTOTHROTTLE_START_DELAY": max(0.5, job["delay"]),
        "AUTOTHROTTLE_TARGET_CONCURRENCY": float(job["workers"]),
        "DOWNLOAD_DELAY": job["delay"],
        "CONCURRENT_REQUESTS_PER_DOMAIN": job["workers"],
        "DOWNLOAD_TIMEOUT": settings.crawl_timeout_seconds,
        "CLOSESPIDER_PAGECOUNT": job["max_pages"],
        "CLOSESPIDER_TIMEOUT": int(job["time_budget"]),
        "HTTPERROR_ALLOW_ALL": True,
        "RETRY_TIMES": 1,
        "COOKIES_ENABLED": False,
        "TELNETCONSOLE_ENABLED": False,
        "LOG_LEVEL": "ERROR",
        "DOWNLOADER_MIDDLEWARES": {GuardMiddleware: 50},
        "DEFAULT_REQUEST_HEADERS": {"Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
                                    "Accept-Language": "en-US,en;q=0.9"},
    })
    proc.crawl(SiteSpider)
    proc.start()


if __name__ == "__main__":
    run(json.loads(sys.argv[1]))
