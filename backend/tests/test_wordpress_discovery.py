"""WordPress connection: the REST API is found where the site says it is ('Plain' permalinks use ?rest_route=),
a page address still finds the site, and a site without the API gets a clear explanation."""
import base64

import httpx
import pytest

from app.services import wordpress as wp

from .test_wordpress import FakeWP

AUTH = "Basic " + base64.b64encode(b"editor:abcdabcdabcdabcd").decode()


class PlainPermalinks(FakeWP):
    """WordPress with Settings > Permalinks = Plain: /wp-json/ is a 404 page, ?rest_route= works."""

    def __init__(self, announce: bool = True):
        super().__init__()
        self.announce = announce
        self.seen: list[str] = []

    def __call__(self, req: httpx.Request) -> httpx.Response:
        self.seen.append(str(req.url))
        route = req.url.params.get("rest_route")
        if route is not None:
            inner = httpx.Request(req.method, "https://shop.example.com/wp-json" + route,
                                  params={k: v for k, v in req.url.params.items() if k != "rest_route"},
                                  headers=req.headers, content=req.content)
            return super().__call__(inner)
        if req.url.path in ("", "/"):
            head = '<link rel="https://api.w.org/" href="https://shop.example.com/?rest_route=/" />' if self.announce else ""
            return httpx.Response(200, html=f"<html><head>{head}<link href='/wp-content/x.css'></head></html>")
        return httpx.Response(404, html="<html>Page not found</html>")


def client(transport, base="https://shop.example.com"):
    return wp.WPClient(base, "editor", "abcd abcd abcd abcd", transport=httpx.MockTransport(transport))


@pytest.mark.parametrize("announce", [True, False])
def test_plain_permalinks_site_connects(announce):
    site = PlainPermalinks(announce)
    c = client(site)
    info = c.site_info()
    assert info["name"] == "Shop" and info["seo_plugin"] == "yoast" and info["can_edit"]
    assert c.api_root == "https://shop.example.com/?rest_route=/"
    assert any("rest_route=%2Fwp%2Fv2%2Fusers%2Fme" in u or "rest_route=/wp/v2/users/me" in u for u in site.seen)
    kind, page = c.find_by_url("https://shop.example.com/evening-safari/")
    assert kind == "pages" and page["id"] == 11


def test_page_address_still_finds_the_site():
    fake = FakeWP()

    def site(req):  # like a real site: only /wp-json/ is the API, other unknown paths are theme 404 pages
        if req.url.path.startswith("/wp-json"):
            return fake(req)
        return httpx.Response(404, html="<html>Not found</html>")
    c = client(site, base="https://shop.example.com/evening-safari")
    assert c.api_root == "https://shop.example.com/wp-json/" and c.site_info()["name"] == "Shop"


def test_site_without_rest_api_gets_a_clear_message():
    def not_wordpress(req):
        return httpx.Response(200 if req.url.path in ("", "/") else 404, html="<html><body>Shop</body></html>")
    with pytest.raises(wp.WPError, match="Could not find the WordPress REST API"):
        client(not_wordpress).site_info()

    def wp_with_rest_blocked(req):
        if req.url.path in ("", "/"):
            return httpx.Response(200, html="<html><script src='/wp-includes/js/x.js'></script></html>")
        return httpx.Response(403, json={"code": "forbidden"})
    with pytest.raises(wp.WPError, match="security plugin"):
        client(wp_with_rest_blocked).site_info()


def _index_site(auth: dict | list | None):
    def site(req):
        if req.url.path.startswith("/wp-json"):
            body = {"name": "Shop", "namespaces": ["wp/v2"]}
            if auth is not None:
                body["authentication"] = auth
            return httpx.Response(200, json=body)
        if req.url.path == "/wp-admin/authorize-application.php":
            return httpx.Response(302, headers={"location": "https://shop.example.com/wp-login.php?redirect_to=x"})
        return httpx.Response(404, html="<html>Not found</html>")
    return httpx.MockTransport(site)


@pytest.fixture
def public_dns(monkeypatch):
    monkeypatch.setattr(wp, "resolve_host", lambda host: ["93.184.216.34"])


def test_log_in_with_wordpress_uses_the_sites_authorize_page(public_dns):
    """'Log in with WordPress': the user signs in on their own site; One-Stop SEO never sees that password."""
    page = "https://shop.example.com/wp-admin/authorize-application.php"
    t = _index_site({"application-passwords": {"endpoints": {"authorization": page}}})
    local = wp.authorize_url("https://shop.example.com", "http://localhost:3000/wordpress?project=1", transport=t)
    assert local["authorize_url"].startswith(page + "?") and "app_name=One-Stop+SEO" in local["authorize_url"]
    assert not local["auto_return"] and "success_url" not in local["authorize_url"] and not local["login_hidden"]  # WordPress rejects http return
    live = wp.authorize_url("https://shop.example.com", "https://app.example.org/wordpress?project=1", transport=t)
    assert live["auto_return"] and "success_url=https%3A%2F%2Fapp.example.org" in live["authorize_url"]
    # no endpoint listed: the standard page next to the API
    assert wp.authorize_url("https://shop.example.com", None, transport=_index_site(None))["authorize_url"].startswith(page)


def test_log_in_with_wordpress_explains_when_app_passwords_are_off(public_dns):
    with pytest.raises(wp.WPError, match="Application passwords are switched off"):
        wp.authorize_url("https://shop.example.com", None, transport=_index_site({"cookie": {}}))


def test_refused_login_says_normal_password_is_not_accepted():
    def site(req):
        if req.url.path.rstrip("/") == "/wp-json":
            return httpx.Response(200, json={"name": "Shop", "namespaces": ["wp/v2"]})
        if req.url.path.startswith("/wp-json"):
            return httpx.Response(401, json={"code": "incorrect_password", "message": "x"})
        return httpx.Response(404)
    with pytest.raises(wp.WPError, match="found the user 'editor', but the password is not one of"):
        client(site).site_info()
    assert "no user called 'bob'" in wp.refused_message("invalid_username", "bob")
    assert "never your normal login password" in wp.refused_message("", "bob")


def test_custom_login_address_opens_login_then_approval(public_dns):
    """A 'hide login' plugin moves the login form (e.g. to /special): entering that address logs in there and then
    goes straight to the approval page; the site's home address is what gets connected."""
    def site(req):
        if req.url.path.startswith("/wp-json"):
            return httpx.Response(200, json={"name": "Shop", "home": "https://shop.example.com", "namespaces": ["wp/v2"],
                                             "authentication": {"application-passwords": {"endpoints": {
                                                 "authorization": "https://shop.example.com/wp-admin/authorize-application.php"}}}})
        if req.url.path == "/special":
            return httpx.Response(301, headers={"location": "https://shop.example.com/special/"})
        if req.url.path == "/special/":
            return httpx.Response(200, html='<form name="loginform" id="loginform"><input name="log"><input name="pwd"></form>')
        return httpx.Response(404, html="<html>Not found</html>")
    r = wp.authorize_url("https://shop.example.com/special", None, transport=httpx.MockTransport(site))
    assert r["site_url"] == "https://shop.example.com" and r["login_page"] == "https://shop.example.com/special/"
    assert r["authorize_url"].startswith("https://shop.example.com/special/?redirect_to=https%3A%2F%2Fshop.example.com%2Fwp-admin%2Fauthorize-application.php")
