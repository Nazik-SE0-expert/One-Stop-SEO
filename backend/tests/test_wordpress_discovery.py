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
