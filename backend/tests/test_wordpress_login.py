"""Connect with the normal WordPress login: used once on the user's own site to have WordPress create an application
password for One-Stop SEO, then dropped. Only the application password is stored (encrypted)."""
import json

import httpx
import pytest

from app.services import wordpress as wp

HOST = "https://shop.example.com"
LOGIN_FORM = '<form name="loginform" id="loginform" action="/special/" method="post"><input name="log"><input name="pwd"></form>'


class LoginSite:
    """WordPress with its login moved to /special/ (a hide-login plugin)."""

    def __init__(self, password="right-pass", two_factor=False):
        self.password, self.two_factor = password, two_factor
        self.created, self.logged_out, self.seen_passwords = [], False, []

    def __call__(self, req: httpx.Request) -> httpx.Response:
        path, cookies = req.url.path, req.headers.get("cookie", "")
        logged_in = "wordpress_logged_in_abc=" in cookies
        if path.rstrip("/") == "/wp-json" and req.method == "GET":
            return httpx.Response(200, json={"name": "Shop", "url": HOST, "home": HOST, "namespaces": ["wp/v2"],
                                             "authentication": {"application-passwords": {"endpoints": {
                                                 "authorization": HOST + "/wp-admin/authorize-application.php"}}}})
        if path == "/special":
            return httpx.Response(301, headers={"location": HOST + "/special/"})
        if path == "/special/" and req.method == "GET" and "action" not in req.url.params:
            return httpx.Response(200, html=LOGIN_FORM, headers={"set-cookie": "wordpress_test_cookie=WP%20Cookie%20check; path=/"})
        if path == "/special/" and req.method == "POST":
            form = dict(x.split("=", 1) for x in req.content.decode().split("&"))
            self.seen_passwords.append(form.get("pwd"))
            if "wordpress_test_cookie" not in cookies:
                return httpx.Response(200, html='<div id="login_error">Cookies are blocked.</div>' + LOGIN_FORM)
            if form.get("pwd") != self.password:
                return httpx.Response(200, html='<div id="login_error"><strong>Error:</strong> The password you entered '
                                                'for the username <strong>admin</strong> is incorrect. <a href="#">Lost your password?</a></div>' + LOGIN_FORM)
            if self.two_factor:
                return httpx.Response(200, html='<form id="loginform"><input name="authcode"></form>')
            return httpx.Response(302, headers=[("location", HOST + "/wp-admin/"),
                                                ("set-cookie", "wordpress_logged_in_abc=admin%7Ctoken; path=/; secure"),
                                                ("set-cookie", "wordpress_sec_abc=admin%7Ctoken; path=/wp-admin; secure")])
        if path == "/wp-admin/admin-ajax.php" and logged_in:
            return httpx.Response(200, text="a1b2c3d4e5")
        if path == "/wp-json/wp/v2/users/me/application-passwords" and req.method == "POST":
            if not logged_in or req.headers.get("x-wp-nonce") != "a1b2c3d4e5":
                return httpx.Response(401, json={"code": "rest_cookie_invalid_nonce", "message": "Cookie check failed"})
            self.created.append(json.loads(req.content))
            return httpx.Response(201, json={"uuid": "u1", "name": "One-Stop SEO", "password": "AbCd EfGh IjKl MnOp QrSt UvWx"})
        if path == "/wp-admin/profile.php" and logged_in:
            return httpx.Response(200, html='<a href="/special/?action=logout&amp;_wpnonce=ff00">Log Out</a>')
        if path == "/special/" and req.url.params.get("action") == "logout":  # handled before the form
            self.logged_out = True
            return httpx.Response(302, headers={"location": HOST + "/special/?loggedout=true"})
        return httpx.Response(404, html="<html>Not found</html>")


@pytest.fixture(autouse=True)
def public_dns(monkeypatch):
    monkeypatch.setattr(wp, "resolve_host", lambda host: ["93.184.216.34"])


def _run(site, url=HOST + "/special", pw="right-pass"):
    real = httpx.Client.__init__

    def init(self, *a, **kw):  # every client the service opens talks to the fake site
        kw["transport"] = httpx.MockTransport(site)
        real(self, *a, **kw)
    with pytest.MonkeyPatch.context() as m:
        m.setattr(httpx.Client, "__init__", init)
        return wp.app_password_by_login(url, "admin", pw)


def test_login_creates_an_application_password_and_logs_out():
    site = LoginSite()
    home, app_pw = _run(site)
    assert home == HOST and app_pw == "AbCd EfGh IjKl MnOp QrSt UvWx"
    assert site.created == [{"name": "One-Stop SEO", "app_id": wp.APP_ID}]
    assert site.logged_out


def test_wrong_password_shows_wordpress_own_message():
    with pytest.raises(wp.WPError, match="did not accept the login: Error: The password you entered for the username admin is incorrect"):
        _run(LoginSite(), pw="wrong")


def test_two_factor_sites_are_sent_to_the_browser_way():
    with pytest.raises(wp.WPError, match="extra step"):
        _run(LoginSite(two_factor=True))


def test_only_the_application_password_is_stored(client, monkeypatch):
    """The route stores the application password (encrypted); the normal password is nowhere in the database."""
    from app.db import SessionLocal
    from app.models import Integration
    from app.security import decrypt_secret
    monkeypatch.setattr(wp, "app_password_by_login", lambda u, n, p: (HOST, "AbCd EfGh IjKl MnOp QrSt UvWx"))
    monkeypatch.setattr(wp.WPClient, "site_info", lambda self: {"name": "Shop", "url": HOST, "seo_plugin": "",
                        "helper_plugin": False, "user": "Admin", "roles": ["administrator"], "can_edit": True})
    from .conftest import register
    auth_headers = register(client, "wp-login-owner@example.com")
    pid = client.post("/api/projects", json={"project_name": "wp-login", "website_url": HOST}, headers=auth_headers).json()["id"]
    r = client.post(f"/api/projects/{pid}/integrations/wordpress/login", headers=auth_headers,
                    json={"login_url": HOST + "/special", "username": "admin", "password": "my-normal-secret-pass"})
    assert r.status_code == 200 and r.json()["connected"] and r.json()["base_url"] == HOST
    with SessionLocal() as db:
        integ = db.query(Integration).filter_by(project_id=pid).one()
        assert decrypt_secret(integ.secret_enc) == "AbCdEfGhIjKlMnOpQrStUvWx"
        dump = json.dumps([str(getattr(integ, c.name)) for c in Integration.__table__.columns])
    assert "my-normal-secret-pass" not in dump
