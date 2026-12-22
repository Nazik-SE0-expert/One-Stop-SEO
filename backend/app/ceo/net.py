"""Outgoing requests of the CEO: honest user agent, SSRF guard, robots.txt, per-host pacing, API registry updates."""
from __future__ import annotations

import threading
import time
import urllib.robotparser
from urllib.parse import urlparse

import httpx

from ..config import settings
from ..services.netguard import guard_request
from .db import CeoSession
from .models import ApiStatus, now

_last: dict[str, float] = {}
_lock = threading.Lock()
_robots: dict[str, tuple[float, urllib.robotparser.RobotFileParser | None]] = {}
MIN_GAP = 1.5  # seconds between two requests to the same host


def _pace(host: str) -> None:
    with _lock:
        wait = _last.get(host, 0) + MIN_GAP - time.monotonic()
        _last[host] = max(time.monotonic(), _last.get(host, 0) + MIN_GAP)
    if wait > 0:
        time.sleep(wait)


def client(timeout: float = 20.0) -> httpx.Client:
    return httpx.Client(timeout=timeout, follow_redirects=True, headers={"User-Agent": settings.ceo_user_agent},
                        event_hooks={"request": [guard_request]})


def note(api: str, ok: bool, status: str = "", error: str = "") -> None:
    """Update the API registry (CEO database only)."""
    db = CeoSession()
    try:
        row = db.get(ApiStatus, api) or ApiStatus(name=api, calls=0, errors=0, consecutive_errors=0)
        db.add(row)
        row.calls = (row.calls or 0) + 1
        row.last_status = status[:40]
        if ok:
            row.last_ok_at, row.consecutive_errors = now(), 0
        else:
            row.errors = (row.errors or 0) + 1
            row.consecutive_errors = (row.consecutive_errors or 0) + 1
            row.last_error_at, row.last_error = now(), error[:500]
        db.commit()
    finally:
        db.close()


def allowed(url: str) -> bool:
    """robots.txt check for our user agent (cached 6 h). Unreadable robots.txt = allowed, as crawlers usually treat it."""
    u = urlparse(url)
    base = f"{u.scheme}://{u.netloc}"
    hit = _robots.get(base)
    if not hit or time.time() - hit[0] > 6 * 3600:
        rp = urllib.robotparser.RobotFileParser()
        try:
            _pace(u.netloc)
            with client(10) as c:
                r = c.get(base + "/robots.txt")
            if r.status_code in (401, 403):
                rp = None  # the site refuses robots.txt itself: treat as "do not crawl"
            elif r.status_code >= 400:
                rp.parse([])
            else:
                rp.parse(r.text.splitlines())
        except httpx.HTTPError:
            rp.parse([])
        hit = (time.time(), rp)
        _robots[base] = hit
    rp = hit[1]
    return False if rp is None else rp.can_fetch(settings.ceo_user_agent, url)


def get(url: str, api: str, *, respect_robots: bool = False, timeout: float = 20.0, headers: dict | None = None):
    """GET with pacing and registry update. Returns the response or None (error recorded)."""
    if respect_robots and not allowed(url):
        note(api, False, "robots", f"robots.txt disallows {url}")
        return None
    _pace(urlparse(url).netloc)
    try:
        with client(timeout) as c:
            r = c.get(url, headers=headers or {})
    except httpx.HTTPError as e:
        note(api, False, "error", f"{type(e).__name__}: {e}"[:300])
        return None
    ok = r.status_code < 400
    note(api, ok, str(r.status_code), "" if ok else f"HTTP {r.status_code} for {url}")
    return r if ok else None
