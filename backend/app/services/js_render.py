"""JavaScript rendering for pages whose content is built in the browser (Playwright, open source).

Used by the crawler only when the raw HTML of a page has almost no text but loads scripts, so the audit measures
what visitors see instead of an empty shell. It drives the Chrome already installed on this computer (no browser
download), identifies itself with the crawler's own User-Agent, blocks every request to private or local network
addresses (same rule as the crawler) and skips images, fonts and media. It never fills in forms, never clicks,
and never tries to get past a login or bot check."""
from __future__ import annotations

import threading
from urllib.parse import urlparse

from ..config import settings
from .netguard import is_public_host

_lock = threading.Lock()  # one browser at a time: Playwright's sync API is not shared across threads
_SKIP = {"image", "font", "media"}


def available() -> bool:
    if not settings.crawl_render_js:
        return False
    try:
        import playwright.sync_api  # noqa: F401
    except Exception:  # noqa: BLE001
        return False
    from .local_sources import chrome_path
    return bool(chrome_path())


def looks_client_rendered(html: str, word_count: int) -> bool:
    """Raw HTML with under 60 words of text that loads scripts or has an empty app root."""
    if word_count >= 60:
        return False
    low = html.lower()
    return "<script" in low and (low.count("<script") >= 2 or 'id="root"' in low or 'id="app"' in low
                                 or 'id="__next"' in low or "ng-app" in low or "data-reactroot" in low)


def render(url: str, timeout_s: float = 25.0) -> tuple[str, str, int]:
    """Returns (final_url, rendered_html, status). Raises RuntimeError when Playwright or Chrome is missing."""
    from playwright.sync_api import sync_playwright

    from .local_sources import chrome_path
    chrome = chrome_path()
    if not chrome:
        raise RuntimeError("Chrome was not found for JavaScript rendering.")

    def route(r):
        req = r.request
        host = urlparse(req.url).hostname or ""
        if req.resource_type in _SKIP or (not settings.allow_private_crawl and host and not is_public_host(host)):
            return r.abort()
        return r.continue_()

    with _lock, sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=chrome, headless=True)
        try:
            ctx = browser.new_context(user_agent=settings.crawler_user_agent, java_script_enabled=True)
            page = ctx.new_page()
            page.route("**/*", route)
            resp = page.goto(url, wait_until="domcontentloaded", timeout=int(timeout_s * 1000))
            try:
                page.wait_for_load_state("networkidle", timeout=8000)
            except Exception:  # noqa: BLE001 - long-polling pages never go idle; what has rendered is used
                pass
            return page.url, page.content(), (resp.status if resp else 0)
        finally:
            browser.close()
