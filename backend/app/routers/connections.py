"""Data connections (Settings > Data connections): credentials, connection tests, Google sign-in, usage.

Credentials belong to the workspace (organisation). Only owners and admins can change them; values of secret fields
are never returned. Every change is written to the audit log (without the values)."""
from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import RedirectResponse
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from ..config import settings
from ..db import get_db
from ..models import User
from ..security import current_org_id, get_current_user, log_action, resolve_org
from ..services import connectors
from ..services.connectors import ApiError, NotConnected, PROVIDERS
from ..services.connectors import bing, gemini, google as google_auth, google_ads, search_console

router = APIRouter(prefix="/api/connections", tags=["connections"])


class CredIn(BaseModel):
    values: dict[str, str] = Field(default_factory=dict)


class GoogleStartIn(BaseModel):
    products: list[str] = Field(default_factory=lambda: ["search_console", "google_ads"])


def _check(provider: str) -> None:
    if provider not in PROVIDERS:
        raise HTTPException(404, "Unknown data source")


@router.get("")
def list_connections(user: User = Depends(get_current_user), db: Session = Depends(get_db),
                     org_id: int | None = Depends(current_org_id)):
    org = resolve_org(db, user, org_id)
    return {"providers": [connectors.info(org.id, p) for p in PROVIDERS],
            "redirect_uri": settings.google_redirect_uri}


@router.put("/{provider}")
def save_credentials(provider: str, body: CredIn, user: User = Depends(get_current_user), db: Session = Depends(get_db),
                     org_id: int | None = Depends(current_org_id)):
    _check(provider)
    org = resolve_org(db, user, org_id, manage=True)
    allowed = {f[0]: f for f in PROVIDERS[provider]["fields"]}
    values = {}
    for k, v in body.values.items():
        if k not in allowed:
            raise HTTPException(400, f"Unknown field {k}")
        v = (v or "").strip()
        if len(v) > 2000:
            raise HTTPException(400, f"{allowed[k][1]} is too long")
        values[k] = v
    connectors.save(org.id, provider, values, user_id=user.id)
    log_action(db, "connection.save", f"{provider}: {', '.join(sorted(values))}", user_id=user.id)
    return connectors.info(org.id, provider)


def _run_test(org_id: int, provider: str) -> str:
    if provider == "google":
        google_auth.access_token(org_id)  # raises NotConnected / ApiError
        return "Connected: Google access is working."
    if provider == "google_ads":
        return google_ads.test(org_id)
    if provider == "search_console":
        return search_console.test(org_id)
    if provider == "bing":
        return bing.test(org_id)
    if provider == "gemini":
        return gemini.test(org_id)
    if provider == "pagespeed":
        key = connectors.creds(org_id, "pagespeed").get("api_key")
        params = {"url": "https://example.com/", "category": "seo", "strategy": "mobile"}
        if key:
            params["key"] = key
        data = connectors.http_json("pagespeed", org_id, "GET", "https://www.googleapis.com/pagespeedonline/v5/runPagespeed",
                                    params=params, timeout=90, retries=1)
        score = ((data.get("lighthouseResult") or {}).get("categories") or {}).get("seo", {}).get("score")
        return f"Connected{' with your key' if key else ' without a key (low daily limit)'}: Lighthouse SEO score for example.com is {round(score * 100) if score is not None else 'n/a'}."
    if provider == "trends":
        from ..services import keyword_free
        r = keyword_free.trends(["seo"], "US")
        if r.get("status") != "ok":
            raise ApiError(f"Google Trends did not answer ({r.get('error') or r.get('status')}). Trends will show as unavailable.")
        return "Google Trends answered (public website data)."
    raise HTTPException(404, "Unknown data source")


@router.post("/{provider}/test")
def test_connection(provider: str, user: User = Depends(get_current_user), db: Session = Depends(get_db),
                    org_id: int | None = Depends(current_org_id)):
    """Makes one small real request to the provider and reports what came back."""
    _check(provider)
    org = resolve_org(db, user, org_id, manage=True)
    try:
        msg = _run_test(org.id, provider)
    except (NotConnected, ApiError) as e:
        connectors.record_test(org.id, provider, False, str(e))
        return {"ok": False, "message": str(e), "info": connectors.info(org.id, provider)}
    connectors.record_test(org.id, provider, True)
    return {"ok": True, "message": msg, "info": connectors.info(org.id, provider)}


@router.delete("/{provider}")
def disconnect(provider: str, user: User = Depends(get_current_user), db: Session = Depends(get_db),
               org_id: int | None = Depends(current_org_id)):
    """Removes the workspace's saved credentials (Google: revokes the sign-in at Google, keeps the OAuth client)."""
    _check(provider)
    org = resolve_org(db, user, org_id, manage=True)
    if provider in ("google", "search_console"):
        google_auth.revoke(org.id)
        connectors.save(org.id, "google", {"refresh_token": "", "scopes": ""}, user_id=user.id, account="")
        connectors.disconnect(org.id, "search_console")  # clears its cached answers
    else:
        connectors.disconnect(org.id, provider)
    log_action(db, "connection.disconnect", provider, user_id=user.id)
    return connectors.info(org.id, provider)


@router.post("/google/start")
def google_start(body: GoogleStartIn, user: User = Depends(get_current_user), db: Session = Depends(get_db),
                 org_id: int | None = Depends(current_org_id)):
    """URL of Google's consent page. The browser goes there; Google sends it back to /google/callback."""
    org = resolve_org(db, user, org_id, manage=True)
    products = [p for p in body.products if p in google_auth.SCOPES] or list(google_auth.SCOPES)
    try:
        return {"url": google_auth.auth_url(org.id, user.id, products)}
    except NotConnected as e:
        raise HTTPException(400, str(e)) from e


@router.get("/google/callback", include_in_schema=False)
def google_callback(code: str = "", state: str = "", error: str = ""):
    """Google redirects the browser here. No bearer token: the signed `state` identifies the workspace."""
    back = settings.app_public_url.rstrip("/") + "/settings"
    if error:
        return RedirectResponse(f"{back}?google=denied#connections")
    try:
        st = google_auth.read_state(state)
        email = google_auth.finish(code, st)
    except Exception as e:  # noqa: BLE001 - shown to the user on the Settings page
        from urllib.parse import quote
        return RedirectResponse(f"{back}?google=error&msg={quote(str(e)[:200])}#connections")
    from urllib.parse import quote
    return RedirectResponse(f"{back}?google=connected&account={quote(email)}#connections")


@router.get("/usage")
def api_usage(days: int = 30, user: User = Depends(get_current_user), db: Session = Depends(get_db),
              org_id: int | None = Depends(current_org_id)):
    org = resolve_org(db, user, org_id)
    return connectors.usage(org.id, max(1, min(days, 90)))


@router.get("/search-console/sites")
def gsc_sites(user: User = Depends(get_current_user), db: Session = Depends(get_db),
              org_id: int | None = Depends(current_org_id)):
    org = resolve_org(db, user, org_id)
    try:
        return search_console.sites(org.id)
    except (NotConnected, ApiError) as e:
        raise HTTPException(400, str(e)) from e
