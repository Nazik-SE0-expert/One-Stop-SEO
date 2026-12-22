"""Central integration layer for external data APIs (Keyword Research v2, free-API plan).

Every external data API goes through here, so all of them get the same:
  * credentials   per workspace (organisation), Fernet-encrypted in `api_credentials`; values in backend/.env are
                  the fallback for API keys only. OAuth tokens (Google account) are never shared between workspaces.
  * usage         one row per workspace, provider and day in `api_usage` (calls, cache hits, errors, last error)
  * caching       responses in `api_cache` with a time-to-live, so repeating a search costs no quota
  * rate limits   a minimum gap between calls per provider, and retries with back-off on 429 / 5xx
  * provenance    `meta()` builds the record every metric carries: source, collection date, country, language,
                  data type and whether it is verified (reported by the source) or estimated.

Nothing here invents a value: a provider that is not connected or fails raises `NotConnected` / `ApiError`, and
callers show the metric as unavailable.
"""
import hashlib
import json
import threading
import time
from datetime import datetime, timedelta, timezone
from typing import Any

import httpx
from sqlalchemy import select

from ...config import settings
from ...db import SessionLocal
from ...models import ApiCache, ApiCredential, ApiUsage


class NotConnected(RuntimeError):
    """The provider has no credentials for this workspace."""


class ApiError(RuntimeError):
    """The provider answered with an error (after retries)."""


# ------------------------------------------------------------------------------------------------ provider registry
# fields: (name, label, secret, env fallback setting or None, help)
PROVIDERS: dict[str, dict] = {
    "google": {
        "label": "Google account (Search Console + Google Ads)", "kind": "oauth", "priority": "Essential",
        "fields": [("client_id", "OAuth client ID", False, "google_client_id", "Google Cloud > APIs & Services > Credentials > OAuth client (Web application)"),
                   ("client_secret", "OAuth client secret", True, "google_client_secret", "Shown next to the client ID")],
        "used_for": "Sign-in to your own Google account (no password is ever stored): Search Console data and Google Ads Keyword Planner.",
        "free": "Free. Needs your own Google Cloud project with the Search Console API and Google Ads API enabled.",
        "docs": "https://developers.google.com/identity/protocols/oauth2/web-server",
    },
    "google_ads": {
        "label": "Google Ads API (Keyword Planner)", "kind": "key", "priority": "Essential", "needs": ["google"],
        "fields": [("developer_token", "Developer token", True, "google_ads_developer_token", "Google Ads manager account > Tools > API Center"),
                   ("customer_id", "Google Ads customer ID", False, "google_ads_customer_id", "10 digits, the account the ideas are requested for (dashes are fine)"),
                   ("login_customer_id", "Manager account ID (optional)", False, "google_ads_login_customer_id", "Only when you reach the account through a manager account")],
        "used_for": "Keyword ideas, average monthly searches, 12-month history, advertising competition, top-of-page bid range, country and language targeting.",
        "free": "Free API. Needs a Google Ads account and a developer token with Basic access (a test-only token returns no real data). "
                "Accounts without active campaigns may see search volumes as ranges.",
        "docs": "https://developers.google.com/google-ads/api/docs/keyword-planning/generate-keyword-ideas",
    },
    "search_console": {
        "label": "Google Search Console API", "kind": "uses", "priority": "Essential", "needs": ["google"],
        "fields": [],
        "used_for": "Your real search queries: clicks, impressions, CTR, average position, by country and device; URL inspection; sitemaps.",
        "free": "Free. Uses the Google account connection above; the site must be verified in Search Console.",
        "docs": "https://developers.google.com/webmaster-tools/v1/searchanalytics/query",
    },
    "gemini": {
        "label": "Gemini API", "kind": "key", "priority": "Essential",
        "fields": [("api_key", "API key", True, "gemini_api_key", "Google AI Studio > Get API key"),
                   ("model", "Model (optional)", False, "gemini_model", "Leave empty for the default")],
        "used_for": "AI keyword suggestions, intent help, cluster names, related questions and entities, content briefs. Always labelled AI-written.",
        "free": "Free tier with per-minute and per-day limits per Google Cloud project (see Google AI Studio). Google Search grounding is not in the free tier.",
        "docs": "https://ai.google.dev/gemini-api/docs/rate-limits",
    },
    "bing": {
        "label": "Bing Webmaster Tools API", "kind": "key", "priority": "High",
        "fields": [("api_key", "API key", True, "bing_webmaster_api_key", "Bing Webmaster Tools > Settings > API access")],
        "used_for": "Your site's Bing search queries (clicks, impressions, positions, weekly), traffic, crawl statistics, inbound link counts.",
        "free": "Free. The site must be verified in Bing Webmaster Tools.",
        "docs": "https://learn.microsoft.com/en-us/bingwebmaster/getting-access",
    },
    "pagespeed": {
        "label": "Google PageSpeed Insights API", "kind": "key", "priority": "High", "optional_key": True,
        "fields": [("api_key", "API key (optional)", True, "pagespeed_api_key", "Google Cloud > Credentials > API key, with the PageSpeed Insights API enabled")],
        "used_for": "Lighthouse performance, SEO, accessibility and best-practice audits with optimisation suggestions.",
        "free": "Free. Works without a key at low volume; a free key raises the daily limit.",
        "docs": "https://developers.google.com/speed/docs/insights/v5/get-started",
    },
    "trends": {
        "label": "Google Trends", "kind": "none", "priority": "Later",
        "fields": [],
        "used_for": "Relative interest over 12 months, for comparing keywords and seeing seasonality.",
        "free": "The official Google Trends API is an invitation-only alpha, so it is not used. The public Trends website data is "
                "used instead; it is unofficial and can be rate-limited, in which case trends show as unavailable.",
        "docs": "https://developers.google.com/search/apis/trends",
    },
}

DAY_SECONDS = 86400
_last_call: dict[str, float] = {}
_gap_lock = threading.Lock()
MIN_GAP = {"google_ads": 1.1, "search_console": 0.25, "bing": 0.5, "gemini": 0.5, "pagespeed": 0.5}


def now() -> datetime:
    return datetime.now(timezone.utc)


def now_iso() -> str:
    return now().isoformat()


# ------------------------------------------------------------------------------------------------------ credentials
def _row(db, org_id: int | None, provider: str) -> ApiCredential | None:
    if org_id is None:
        return None
    return db.scalars(select(ApiCredential).where(ApiCredential.org_id == org_id, ApiCredential.provider == provider)).first()


def stored(org_id: int | None, provider: str) -> dict:
    """The workspace's saved values for a provider (decrypted). Empty dict when nothing is saved."""
    from ...security import decrypt_secret
    with SessionLocal() as db:
        row = _row(db, org_id, provider)
        if not row or not row.data_enc:
            return {}
        try:
            return json.loads(decrypt_secret(row.data_enc))
        except ValueError:
            return {}


def creds(org_id: int | None, provider: str) -> dict:
    """Saved values, falling back field by field to backend/.env. OAuth tokens never fall back."""
    spec = PROVIDERS.get(provider, {})
    values = stored(org_id, provider)
    for name, _label, _secret, env, _help in spec.get("fields", []):
        if not values.get(name) and env:
            values[name] = str(getattr(settings, env, "") or "")
    return values


def save(org_id: int, provider: str, values: dict, user_id: int | None = None, account: str | None = None) -> None:
    """Merge `values` into the saved ones (an empty string removes a field)."""
    from ...security import encrypt_secret
    current = stored(org_id, provider)
    for k, v in values.items():
        if v in ("", None):
            current.pop(k, None)
        else:
            current[k] = v
    with SessionLocal() as db:
        row = _row(db, org_id, provider) or ApiCredential(org_id=org_id, provider=provider)
        row.data_enc = encrypt_secret(json.dumps(current)) if current else ""
        if account is not None:
            row.account = account
        row.updated_by, row.updated_at = user_id, now()
        db.add(row)
        db.commit()


def disconnect(org_id: int, provider: str) -> None:
    with SessionLocal() as db:
        row = _row(db, org_id, provider)
        if row:
            db.delete(row)
            db.commit()
    with SessionLocal() as db:  # cached answers of a disconnected account are not shown again
        for c in db.scalars(select(ApiCache).where(ApiCache.org_id == org_id, ApiCache.provider == provider)).all():
            db.delete(c)
        db.commit()


def record_test(org_id: int, provider: str, ok: bool, error: str = "") -> None:
    with SessionLocal() as db:
        row = _row(db, org_id, provider) or ApiCredential(org_id=org_id, provider=provider)
        row.last_test_at, row.last_test_ok, row.last_error = now(), ok, error[:1000]
        db.add(row)
        db.commit()


def info(org_id: int | None, provider: str) -> dict:
    """Public status of one provider: which fields are set (never their values), account, last test."""
    spec = PROVIDERS[provider]
    saved = stored(org_id, provider)
    fields = []
    for name, label, secret, env, help_ in spec["fields"]:
        in_env = bool(env and getattr(settings, env, ""))
        val = saved.get(name)
        fields.append({"name": name, "label": label, "secret": secret, "help": help_,
                       "set": bool(val) or in_env, "from_env": not val and in_env,
                       "value": None if secret or not val else val})
    with SessionLocal() as db:
        row = _row(db, org_id, provider)
        test = {"at": row.last_test_at.isoformat() if row and row.last_test_at else None,
                "ok": row.last_test_ok if row else None, "error": row.last_error if row else ""}
        account = row.account if row else ""
    return {"provider": provider, **{k: v for k, v in spec.items() if k != "fields"}, "fields": fields,
            "account": account, "test": test, "configured": configured(org_id, provider)}


def configured(org_id: int | None, provider: str) -> bool:
    if provider == "trends":
        return True
    if provider == "pagespeed":
        return True  # works without a key
    if provider == "search_console":
        return bool(stored(org_id, "google").get("refresh_token"))
    if provider == "google":
        return bool(stored(org_id, "google").get("refresh_token"))
    if provider == "google_ads":
        c = creds(org_id, "google_ads")
        return bool(stored(org_id, "google").get("refresh_token") and c.get("developer_token") and c.get("customer_id"))
    c = creds(org_id, provider)
    return all(c.get(name) for name, _l, _s, _e, h in PROVIDERS[provider]["fields"] if "optional" not in _l.lower())


# ------------------------------------------------------------------------------------------------------- usage/cache
def _usage(org_id: int | None, provider: str, *, call: bool = False, cached: bool = False, error: str = "") -> None:
    day = now().strftime("%Y-%m-%d")
    try:
        with SessionLocal() as db:
            row = db.scalars(select(ApiUsage).where(ApiUsage.org_id == org_id, ApiUsage.provider == provider,
                                                    ApiUsage.day == day)).first()
            if not row:
                row = ApiUsage(org_id=org_id, provider=provider, day=day, calls=0, cached=0, errors=0)
                db.add(row)
            row.calls += int(call)
            row.cached += int(cached)
            if error:
                row.errors += 1
                row.last_error = error[:1000]
            row.updated_at = now()
            db.commit()
    except Exception:  # noqa: BLE001 - usage tracking must never break a request
        pass


def usage(org_id: int | None, days: int = 30) -> list[dict]:
    since = (now() - timedelta(days=days)).strftime("%Y-%m-%d")
    with SessionLocal() as db:
        rows = db.scalars(select(ApiUsage).where(ApiUsage.org_id == org_id, ApiUsage.day >= since)
                          .order_by(ApiUsage.day.desc())).all()
        return [{"provider": r.provider, "day": r.day, "calls": r.calls, "cached": r.cached, "errors": r.errors,
                 "last_error": r.last_error} for r in rows]


def cache_key(provider: str, *parts: Any) -> str:
    return hashlib.sha256(json.dumps([provider, *parts], sort_keys=True, default=str).encode()).hexdigest()


def cache_get(org_id: int | None, provider: str, key: str) -> Any | None:
    with SessionLocal() as db:
        row = db.scalars(select(ApiCache).where(ApiCache.provider == provider, ApiCache.key == key,
                                                ApiCache.org_id == org_id)).first()
        if not row:
            return None
        exp = row.expires_at if row.expires_at.tzinfo else row.expires_at.replace(tzinfo=timezone.utc)
        if exp < now():
            db.delete(row)
            db.commit()
            return None
        return row.value.get("v")


def cache_put(org_id: int | None, provider: str, key: str, value: Any, ttl: int) -> None:
    try:
        with SessionLocal() as db:
            for old in db.scalars(select(ApiCache).where(ApiCache.provider == provider, ApiCache.key == key,
                                                         ApiCache.org_id == org_id)).all():
                db.delete(old)
            db.add(ApiCache(org_id=org_id, provider=provider, key=key, value={"v": value},
                            expires_at=now() + timedelta(seconds=ttl)))
            db.commit()
    except Exception:  # noqa: BLE001 - a cache write failure only costs a repeat call later
        pass


def _wait_turn(provider: str) -> None:
    gap = MIN_GAP.get(provider, 0)
    if not gap:
        return
    with _gap_lock:
        wait = _last_call.get(provider, 0) + gap - time.monotonic()
        if wait > 0:
            time.sleep(wait)
        _last_call[provider] = time.monotonic()


def http_json(provider: str, org_id: int | None, method: str, url: str, *, ttl: int = 0, cache_parts: Any = None,
              retries: int = 2, timeout: float = 60, **kw) -> Any:
    """One API call with cache, rate limit, retries and usage tracking. Returns parsed JSON.
    `cache_parts` must identify the request without secrets (it is hashed)."""
    key = cache_key(provider, method, url.split("?")[0], cache_parts) if ttl and cache_parts is not None else None
    if key:
        hit = cache_get(org_id, provider, key)
        if hit is not None:
            _usage(org_id, provider, cached=True)
            return hit
    last = ""
    for attempt in range(retries + 1):
        _wait_turn(provider)
        try:
            r = httpx.request(method, url, timeout=timeout, **kw)
        except httpx.HTTPError as e:
            last = f"{type(e).__name__}: {e}"
            _usage(org_id, provider, call=True, error=last)
            time.sleep(1.5 * (attempt + 1))
            continue
        _usage(org_id, provider, call=True)
        if r.status_code in (429, 500, 502, 503, 504) and attempt < retries:
            try:
                delay = min(10.0, float(r.headers.get("Retry-After", "")))
            except ValueError:
                delay = 2.0 * (attempt + 1)
            last = f"HTTP {r.status_code}"
            time.sleep(delay)
            continue
        if r.status_code >= 400:
            last = f"HTTP {r.status_code}: {_error_text(r)}"
            _usage(org_id, provider, error=last)
            raise ApiError(last)
        data = r.json() if r.content else {}
        if key:
            cache_put(org_id, provider, key, data, ttl)
        return data
    raise ApiError(last or "request failed")


def _error_text(r: httpx.Response) -> str:
    try:
        d = r.json()
    except ValueError:
        return r.text[:300]
    err = d.get("error") if isinstance(d, dict) else None
    if isinstance(err, dict):
        msg = err.get("message") or ""
        for det in err.get("details") or []:  # Google Ads puts the real reason here
            for e in det.get("errors") or []:
                msg += f" | {e.get('message', '')}"
        return msg[:500]
    if isinstance(d, dict) and d.get("Message"):  # Bing
        return str(d["Message"])[:500]
    return json.dumps(d)[:300]


# ------------------------------------------------------------------------------------------------------- provenance
def meta(source: str, data_type: str, verified: bool, country: str = "", language: str = "",
         collected_at: str | None = None, note: str = "") -> dict:
    """The record every metric carries. data_type: search_volume, cpc, competition, difficulty, trend, position..."""
    out = {"source": source, "type": data_type, "verified": verified, "collected_at": collected_at or now_iso(),
           "country": country, "language": language}
    if note:
        out["note"] = note
    return out


# ------------------------------------------------------------------------------- countries and languages (targeting)
# ISO 3166 alpha-2 and numeric. Google's geo target ID for a country is 2000 + the numeric code.
COUNTRIES = {
    "united states": ("US", 840), "united kingdom": ("GB", 826), "canada": ("CA", 124), "australia": ("AU", 36),
    "united arab emirates": ("AE", 784), "pakistan": ("PK", 586), "india": ("IN", 356), "saudi arabia": ("SA", 682),
    "germany": ("DE", 276), "france": ("FR", 250), "spain": ("ES", 724), "italy": ("IT", 380), "netherlands": ("NL", 528),
    "ireland": ("IE", 372), "new zealand": ("NZ", 554), "singapore": ("SG", 702), "south africa": ("ZA", 710),
    "qatar": ("QA", 634), "kuwait": ("KW", 414), "oman": ("OM", 512), "bahrain": ("BH", 48), "egypt": ("EG", 818),
    "turkey": ("TR", 792), "malaysia": ("MY", 458), "bangladesh": ("BD", 50), "nigeria": ("NG", 566),
    "brazil": ("BR", 76), "mexico": ("MX", 484), "japan": ("JP", 392), "sweden": ("SE", 752), "switzerland": ("CH", 756),
    "belgium": ("BE", 56), "austria": ("AT", 40), "poland": ("PL", 616), "portugal": ("PT", 620), "kenya": ("KE", 404),
    "philippines": ("PH", 608), "indonesia": ("ID", 360), "thailand": ("TH", 764), "vietnam": ("VN", 704),
}
COUNTRY_ALIASES = {"usa": "united states", "us": "united states", "uk": "united kingdom", "uae": "united arab emirates",
                   "ksa": "saudi arabia"}
# Google Ads language constants.
LANGUAGES = {"english": ("en", 1000), "german": ("de", 1001), "french": ("fr", 1002), "spanish": ("es", 1003),
             "italian": ("it", 1004), "japanese": ("ja", 1005), "dutch": ("nl", 1010), "portuguese": ("pt", 1014),
             "arabic": ("ar", 1019), "hindi": ("hi", 1023), "russian": ("ru", 1031), "turkish": ("tr", 1037),
             "urdu": ("ur", 1041)}


def country(name: str) -> tuple[str, int] | None:
    """('US', 2840) for 'United States' (alpha-2, Google geo target ID), or None when unknown."""
    n = (name or "").strip().lower()
    n = COUNTRY_ALIASES.get(n, n)
    hit = COUNTRIES.get(n)
    if not hit and len(n) == 2:
        hit = next((v for v in COUNTRIES.values() if v[0].lower() == n), None)
    return (hit[0], 2000 + hit[1]) if hit else None


def language(name: str) -> tuple[str, int] | None:
    n = (name or "").strip().lower()
    hit = LANGUAGES.get(n) or next((v for v in LANGUAGES.values() if v[0] == n), None)
    return hit
