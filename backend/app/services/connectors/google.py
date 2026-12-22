"""Google account connection (OAuth 2.0, web server flow) shared by Search Console and Google Ads.

The user signs in on Google's own page; we never see or store a Google password. Only the refresh token is kept,
encrypted, per workspace. Access tokens are short-lived and held in memory.
"""
import time
from datetime import datetime, timedelta, timezone
from urllib.parse import urlencode

import httpx
import jwt

from ...config import settings
from . import ApiError, NotConnected, creds, save, stored

AUTH_URL = "https://accounts.google.com/o/oauth2/v2/auth"
TOKEN_URL = "https://oauth2.googleapis.com/token"
REVOKE_URL = "https://oauth2.googleapis.com/revoke"
USERINFO_URL = "https://openidconnect.googleapis.com/v1/userinfo"
SCOPES = {"search_console": "https://www.googleapis.com/auth/webmasters.readonly",
          "google_ads": "https://www.googleapis.com/auth/adwords"}
_tokens: dict[int, tuple[str, float]] = {}


def client(org_id: int | None) -> tuple[str, str]:
    c = creds(org_id, "google")
    if not c.get("client_id") or not c.get("client_secret"):
        raise NotConnected("Add your Google OAuth client ID and secret first (Settings > Data connections > Google account).")
    return c["client_id"], c["client_secret"]


def auth_url(org_id: int, user_id: int, products: list[str]) -> str:
    """Google's consent page. `state` is signed and expires in 10 minutes, so the callback knows the workspace."""
    cid, _ = client(org_id)
    scopes = ["openid", "email"] + [SCOPES[p] for p in products if p in SCOPES]
    state = jwt.encode({"org": org_id, "uid": user_id, "products": products, "purpose": "google-oauth",
                        "exp": datetime.now(timezone.utc) + timedelta(minutes=10)}, settings.secret_key, algorithm="HS256")
    return AUTH_URL + "?" + urlencode({
        "client_id": cid, "redirect_uri": settings.google_redirect_uri, "response_type": "code",
        "scope": " ".join(scopes), "access_type": "offline", "prompt": "consent", "include_granted_scopes": "true",
        "state": state})


def read_state(state: str) -> dict:
    data = jwt.decode(state, settings.secret_key, algorithms=["HS256"])
    if data.get("purpose") != "google-oauth":
        raise jwt.InvalidTokenError("wrong purpose")
    return data


def finish(code: str, state: dict) -> str:
    """Exchange the code for tokens and store the refresh token. Returns the Google account e-mail."""
    org_id = int(state["org"])
    cid, secret = client(org_id)
    r = httpx.post(TOKEN_URL, data={"code": code, "client_id": cid, "client_secret": secret,
                                    "redirect_uri": settings.google_redirect_uri, "grant_type": "authorization_code"},
                   timeout=30)
    if r.status_code >= 400:
        raise ApiError(f"Google refused the sign-in: {r.text[:300]}")
    tok = r.json()
    refresh = tok.get("refresh_token")
    if not refresh:
        raise ApiError("Google did not return a refresh token. Remove One-Stop SEO from your Google account's "
                       "third-party access and connect again.")
    email = ""
    try:
        u = httpx.get(USERINFO_URL, headers={"Authorization": f"Bearer {tok['access_token']}"}, timeout=15)
        email = u.json().get("email", "") if u.status_code == 200 else ""
    except httpx.HTTPError:
        pass
    granted = tok.get("scope", "")
    save(org_id, "google", {"refresh_token": refresh, "scopes": granted}, user_id=state.get("uid"), account=email)
    _tokens[org_id] = (tok["access_token"], time.time() + int(tok.get("expires_in", 3600)) - 60)
    return email


def has_scope(org_id: int | None, product: str) -> bool:
    return SCOPES[product] in (stored(org_id, "google").get("scopes") or "")


def access_token(org_id: int | None) -> str:
    if org_id is None:
        raise NotConnected("No workspace.")
    hit = _tokens.get(org_id)
    if hit and hit[1] > time.time():
        return hit[0]
    refresh = stored(org_id, "google").get("refresh_token")
    if not refresh:
        raise NotConnected("Google account not connected.")
    cid, secret = client(org_id)
    r = httpx.post(TOKEN_URL, data={"client_id": cid, "client_secret": secret, "refresh_token": refresh,
                                    "grant_type": "refresh_token"}, timeout=30)
    if r.status_code >= 400:
        raise ApiError(f"Google access could not be renewed ({r.status_code}): reconnect the Google account.")
    tok = r.json()
    _tokens[org_id] = (tok["access_token"], time.time() + int(tok.get("expires_in", 3600)) - 60)
    return tok["access_token"]


def revoke(org_id: int) -> None:
    """Revoke the token at Google too (best effort), then forget it."""
    refresh = stored(org_id, "google").get("refresh_token")
    _tokens.pop(org_id, None)
    if refresh:
        try:
            httpx.post(REVOKE_URL, data={"token": refresh}, timeout=15)
        except httpx.HTTPError:
            pass
