"""Live status of every data source (Settings & Integrations -> System Status).

Free sources are actually called with a tiny request, and the result says whether that call worked. Paid or quota-limited
services are NOT called (that would spend the user's credits): they show "configured" or "not configured" only.
"""
import os
import time
from concurrent.futures import ThreadPoolExecutor

import httpx
from sqlalchemy import text

from ..config import settings
from . import llm

UA = {"User-Agent": "OneStopSEO/1.0 (status check)"}
_cache: dict = {"at": 0.0, "data": None}
CHROME_PATHS = [r"C:\Program Files\Google\Chrome\Application\chrome.exe",
                r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
                "/usr/bin/google-chrome", "/usr/bin/chromium", "/usr/bin/chromium-browser",
                "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"]


def chrome_path() -> str | None:
    env = os.environ.get("CHROME_PATH") or settings.chrome_path
    return next((p for p in ([env] if env else []) + CHROME_PATHS if p and os.path.exists(p)), None)


def _row(group, name, status, detail, used_for, ms=None) -> dict:
    return {"group": group, "name": name, "status": status, "detail": detail, "used_for": used_for, "ms": ms}


def _http(group, name, used_for, url, ok, **kw):
    t = time.monotonic()
    try:
        r = httpx.get(url, timeout=10, headers={**UA, **kw.pop("headers", {})}, follow_redirects=True, **kw)
        ms = round((time.monotonic() - t) * 1000)
        good, detail = ok(r)
        return _row(group, name, "ok" if good else "error", detail, used_for, ms)
    except httpx.HTTPError as e:
        return _row(group, name, "error", f"{type(e).__name__}: {str(e)[:120] or 'no response'}", used_for)


def _checks() -> list:
    c = []
    # ---- free web sources (called live)
    c.append(lambda: _http("Search", "DuckDuckGo (free web results)", "Keyword Research, Content Writer, Design competitors",
                           "https://html.duckduckgo.com/html/?q=seo", lambda r: (r.status_code == 200 and "result" in r.text,
                           f"HTTP {r.status_code}" + ("" if "result" in r.text else " - no results page (rate-limited?)"))))
    c.append(lambda: _http("Search", "Google Autocomplete", "Keyword ideas, questions",
                           "https://suggestqueries.google.com/complete/search?client=firefox&q=seo",
                           lambda r: (r.status_code == 200 and r.text.startswith("["), f"HTTP {r.status_code}")))
    c.append(lambda: _http("Search", "Google Trends (unofficial)", "Keyword trend lines",
                           "https://trends.google.com/trends/", lambda r: (r.status_code == 200,
                           f"HTTP {r.status_code} (site reachable; the data API may still rate-limit)")))
    c.append(lambda: _http("Local", "OpenStreetMap Overpass", "Local competitors, lead discovery",
                           "https://overpass-api.de/api/status", lambda r: (r.status_code == 200,
                           (r.text.split("\n")[3] if r.status_code == 200 and len(r.text.split("\n")) > 3 else f"HTTP {r.status_code}")[:120])))
    c.append(lambda: _http("Local", "OpenStreetMap Nominatim", "Geocoding cities",
                           "https://nominatim.openstreetmap.org/search?q=Dubai&format=json&limit=1",
                           lambda r: (r.status_code == 200, f"HTTP {r.status_code}")))
    c.append(lambda: _http("Knowledge", "Wikidata", "Entity linking in the Content Writer",
                           "https://www.wikidata.org/w/api.php?action=wbsearchentities&search=Dubai&language=en&format=json&limit=1",
                           lambda r: (r.status_code == 200 and "search" in r.text, f"HTTP {r.status_code}")))
    c.append(lambda: _http("Knowledge", "Openverse (openly licensed images)", "Images in design previews",
                           "https://api.openverse.org/v1/images/?q=desert&page_size=1",
                           lambda r: (r.status_code == 200, f"HTTP {r.status_code}")))
    c.append(lambda: _http("Performance", "Google PageSpeed Insights", "Audit speed checks (on request)",
                           "https://www.googleapis.com/discovery/v1/apis/pagespeedonline/v5/rest",
                           lambda r: (r.status_code == 200, f"API reachable (HTTP {r.status_code}); "
                                      + ("API key set" if settings.pagespeed_api_key else "no key: limited free quota"))))

    # ---- AI writers (free tiers: list models with the user's key, which costs nothing)
    for name, (base, key_attr, *_rest) in llm.FREE_CLOUD.items():
        key = getattr(settings, key_attr, "")
        if not key:
            c.append(lambda name=name: _row("AI models", name.capitalize(), "not_configured",
                                            f"Add {name.upper()}_API_KEY in backend/.env (free tier)", "Writing, AI visibility"))
            continue
        c.append(lambda name=name, base=base, key=key: _http(
            "AI models", name.capitalize(), "Writing, AI visibility", f"{base}/models",
            lambda r: (r.status_code == 200, f"key accepted (HTTP {r.status_code})" if r.status_code == 200 else
                       f"HTTP {r.status_code}: key rejected or service down"), headers={"Authorization": f"Bearer {key}"}))
    c.append(lambda: _row("AI models", "Ollama (local)", "ok" if llm._ollama_ready() else "not_configured",
                          f"model {settings.ollama_model} ready" if llm._ollama_ready() else
                          "Ollama app not running or model not pulled (optional, free, offline)", "Writing (offline)"))
    for label, key, use in (("Anthropic Claude", settings.anthropic_api_key, "Writing, research, AI visibility"),
                            ("OpenAI", settings.openai_api_key, "Writing, research, AI visibility"),
                            ("Perplexity", settings.perplexity_api_key, "AI visibility, research"),
                            ("xAI Grok", settings.xai_api_key, "AI visibility, research")):
        c.append(lambda label=label, key=key, use=use: _row(
            "AI models", label, "configured" if key else "not_configured",
            "key set (not called here: paid per use)" if key else "optional, paid", use))
    active = llm.provider()
    c.append(lambda: _row("AI models", f"Active writer: {active}", "ok" if settings.llm_enabled else "error",
                          llm.model_name() if settings.llm_enabled else
                          "LLM_PROVIDER is 'none' or its key is missing: AI steps are skipped", "All AI steps"))

    # ---- paid / OAuth data (never called here)
    c.append(lambda: _row("SEO data", "DataForSEO", "configured" if settings.seo_provider_enabled else "not_configured",
                          "login set (not called: paid per request)" if settings.seo_provider_enabled else
                          "optional, paid: search volume, CPC, vendor difficulty", "Keyword metrics"))
    c.append(lambda: _row("SEO data", "Serper.dev", "configured" if settings.serper_api_key else "not_configured",
                          "key set" if settings.serper_api_key else "optional: 2,500 free Google searches once", "Google results"))
    google_ok = bool(settings.google_client_id and settings.google_client_secret)
    c.append(lambda: _row("Google account", "Google OAuth client", "configured" if google_ok else "not_configured",
                          "client id set" if google_ok else "Add GOOGLE_CLIENT_ID / GOOGLE_CLIENT_SECRET to connect "
                          "Search Console and Business Profile (free; GBP also needs Google's API approval)",
                          "Search Console, Business Profile"))
    c.append(lambda: _row("Delivery", "Email (SMTP)", "configured" if settings.smtp_host and settings.smtp_from else "not_configured",
                          settings.smtp_host or "optional: approved outreach is marked 'send manually' without it", "Outreach e-mails"))
    path = chrome_path()
    c.append(lambda: _row("Browser", "Chrome / Chromium", "ok" if path else "error",
                          path or "not found: set CHROME_PATH in backend/.env", "Rendered design analysis, screenshots"))
    return c


def _db() -> dict:
    from ..db import engine
    t = time.monotonic()
    try:
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
        return _row("Platform", "Database", "ok", engine.url.get_backend_name(), "Everything",
                    round((time.monotonic() - t) * 1000))
    except Exception as e:  # noqa: BLE001
        return _row("Platform", "Database", "error", str(e)[:150], "Everything")


def live_status(refresh: bool = False) -> dict:
    if not refresh and _cache["data"] and time.time() - _cache["at"] < 60:
        return _cache["data"]
    checks = _checks()
    with ThreadPoolExecutor(max_workers=8) as pool:
        rows = [_db()] + list(pool.map(lambda f: f(), checks))
    data = {"checked_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "checks": rows,
            "note": "Free sources were called just now. Paid services are never called by this page."}
    _cache.update(at=time.time(), data=data)
    return data
