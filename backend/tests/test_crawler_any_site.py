import os
"""The audit works on any site: bot checks are recognised and reported (never bypassed), a time budget bounds
the crawl, 429 makes the crawler slow down, and a refused audit keeps the previous results."""
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

from app.services.crawler import Crawler, detect_block

from .conftest import register
from .test_api import wait_for


class Handler(BaseHTTPRequestHandler):
    mode = "ok"  # ok | refuse | challenge | slow
    hits: list[str] = []

    def do_GET(self):
        Handler.hits.append(self.headers.get("User-Agent", ""))
        if self.path == "/robots.txt":
            self.send_response(404)
            self.end_headers()
            return
        if Handler.mode == "refuse":
            body, code, extra = b"<html><body>Forbidden</body></html>", 403, {"Server": "cloudflare", "CF-RAY": "x"}
        elif Handler.mode == "challenge":
            body, code, extra = b"<html><head><title>Just a moment...</title></head><body></body></html>", 200, {}
        else:
            if Handler.mode == "slow":
                time.sleep(0.4)
            n = int(self.path.strip("/").removeprefix("p") or 0) if self.path.strip("/").startswith("p") else 0
            links = "".join(f'<a href="/p{n * 3 + k}">Page {n * 3 + k}</a>' for k in (1, 2, 3))
            body = f"<html><head><title>Page {n}</title></head><body><h1>Page {n}</h1>{links}</body></html>".encode()
            code, extra = 200, {}
        self.send_response(code)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        for k, v in extra.items():
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(body)

    do_HEAD = do_GET

    def log_message(self, *args):
        pass


@pytest.fixture()
def site():
    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    Handler.mode, Handler.hits = "ok", []
    yield f"http://127.0.0.1:{server.server_address[1]}/"
    server.shutdown()


def test_detect_block_recognises_refusals_and_bot_checks():
    assert "Cloudflare" in detect_block(403, {"server": "cloudflare"}, "")
    assert "429" in detect_block(429, {}, "")
    assert "bot check" in detect_block(200, {}, "<html><title>Just a moment...</title>")
    assert "bot check" in detect_block(202, {"server": "CloudFront"}, "<script>window.awsWafCookieDomainList = [];</script>")
    assert detect_block(200, {}, "<html><title>Shop</title><p>Welcome</p></html>") == ""
    assert detect_block(404, {}, "Not found") == ""  # a missing page is an audit finding, not a block


@pytest.mark.parametrize("mode", ["refuse", "challenge"])
def test_refused_site_stops_at_once_and_identifies_honestly(site, mode):
    Handler.mode = mode
    c = Crawler(max_pages=50, delay=0)
    try:
        r = c.crawl(site)
    finally:
        c.close()
    assert r.block_reason and len(r.pages) == 1 and r.seconds < 10
    assert all(ua.startswith("OneStopSEO-Bot") for ua in Handler.hits)  # never disguised as a browser


def test_time_budget_bounds_the_crawl(site):
    Handler.mode = "slow"
    c = Crawler(max_pages=500, delay=0, check_links=False, time_budget=2, workers=2)
    t0 = time.monotonic()
    try:
        r = c.crawl(site)
    finally:
        c.close()
    assert time.monotonic() - t0 < 6
    assert not r.crawl_complete and "time limit" in r.stop_reason and 2 <= len(r.pages) < 500


def test_parallel_crawl_finds_every_page(site):
    c = Crawler(max_pages=40, delay=0, check_links=True, workers=4)
    try:
        r = c.crawl(site)
    finally:
        c.close()
    urls = [p.url for p in r.pages]
    assert len(urls) == 40 == len(set(urls)) and r.stop_reason == "page limit (40) reached"
    assert r.pages[0].depth == 0 and all(p.status_code == 200 for p in r.pages)


def test_blocked_audit_explains_and_keeps_previous_results(client, site):
    h = register(client, "blocked-audit@example.com")
    pid = client.post("/api/projects", json={"project_name": "B", "website_url": site}, headers=h).json()["id"]
    t = client.post(f"/api/projects/{pid}/workflows", json={"workflow": "site_audit", "inputs": {"max_pages": 5}}, headers=h).json()
    wait_for(client, h, pid, t["id"])
    first = client.get(f"/api/projects/{pid}/audit/graph", headers=h).json()
    assert len(first["nodes"]) == 5
    Handler.mode = "refuse"
    t = client.post(f"/api/projects/{pid}/workflows", json={"workflow": "site_audit", "inputs": {"max_pages": 5}}, headers=h).json()
    wait_for(client, h, pid, t["id"])
    live = client.get(f"/api/projects/{pid}/audit/live", headers=h).json()
    assert live["status"] == "failed" and live["error"].startswith("Audit stopped: the site refused the crawler")
    assert "OneStopSEO-Bot" in live["error"]
    assert len(client.get(f"/api/projects/{pid}/audit/graph", headers=h).json()["nodes"]) == 5  # previous crawl kept


@pytest.mark.skipif(not os.environ["DATABASE_URL"].startswith("sqlite"), reason="SQLite busy_timeout setting")
def test_database_waits_for_other_writers_instead_of_failing():
    from app.db import engine
    with engine.connect() as conn:
        assert conn.exec_driver_sql("PRAGMA busy_timeout").scalar() == 30000


def test_rate_limited_pages_are_not_reported_as_site_errors():
    from app.services.audit_rules import not_checked, run_audit
    from app.services.crawler import CrawlResult, PageData
    home = PageData(url="https://x.com/", final_url="https://x.com/", status_code=200, content_type="text/html",
                    internal_links=["https://x.com/a", "https://x.com/b"])
    limited = PageData(url="https://x.com/a", status_code=429, block_reason="the site is rate-limiting")
    r = CrawlResult("https://x.com/", [home, limited], True, False, [],
                    {"https://x.com/": 200, "https://x.com/a": 429, "https://x.com/b": 429})
    types = {(i["url"], i["issue_type"]) for i in run_audit(r)}
    assert not any(t in ("http_error", "broken_internal_link") for _, t in types)
    assert not_checked(r) == {"pages": 1, "links": 1, "examples": ["https://x.com/a", "https://x.com/b"]}


def test_429_page_is_retried_once(site):
    calls = {"n": 0}
    orig = Handler.do_GET

    def flaky(self):
        if self.path == "/p1":
            calls["n"] += 1
            if calls["n"] == 1:
                self.send_response(429)
                self.send_header("Retry-After", "0")
                self.end_headers()
                return
        orig(self)

    Handler.do_GET = flaky
    try:
        c = Crawler(max_pages=5, delay=0, check_links=False, workers=1)
        try:
            r = c.crawl(site)
        finally:
            c.close()
    finally:
        Handler.do_GET = orig
    p1 = [p for p in r.pages if p.url.endswith("/p1")]
    assert calls["n"] == 2 and len(p1) == 1 and p1[0].status_code == 200
