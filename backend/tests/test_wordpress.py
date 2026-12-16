"""WordPress auto-fix: content transforms, SSRF guard, connect -> propose -> approve -> verify -> rollback (fake WP)."""
import base64
import json
import time

import httpx
import pytest

from app.services import wordpress as wp

from .conftest import register

PAGE_HTML = ('<!-- wp:paragraph --><p>We run a private desert safari every evening from Dubai.</p><!-- /wp:paragraph -->'
             '<h2>Private desert safari</h2><figure><img src="https://shop.example.com/wp-content/uploads/red-dunes-sunset-1024x683.jpg" '
             'class="wp-image-7"/></figure><p>Read about <a href="https://shop.example.com/other/">other trips</a>.</p>')


class FakeWP:
    """Minimal WordPress REST API: one page, Application Password auth, meta keys not exposed (like Yoast)."""

    def __init__(self):
        self.pages = {11: {"id": 11, "slug": "evening-safari", "link": "https://shop.example.com/evening-safari/",
                           "title": {"raw": "Evening Safari"}, "content": {"raw": PAGE_HTML}, "meta": {}}}
        self.auth = "Basic " + base64.b64encode(b"editor:abcdabcdabcdabcd").decode()
        self.writes = 0
        self.strip_auth = False  # like Apache/CGI hosts that drop the Authorization header

    def __call__(self, req: httpx.Request) -> httpx.Response:
        if self.strip_auth or "authorization" not in req.headers:  # the login never reached WordPress
            return httpx.Response(401, json={"code": "rest_not_logged_in"})
        if req.headers.get("authorization") != self.auth:
            return httpx.Response(401, json={"code": "incorrect_password"})
        path = req.url.path.removeprefix("/wp-json")
        if path in ("", "/"):
            return httpx.Response(200, json={"name": "Shop", "url": "https://shop.example.com", "namespaces": ["wp/v2", "yoast/v1"]})
        if path == "/wp/v2/users/me":
            return httpx.Response(200, json={"name": "Ed", "roles": ["editor"], "capabilities": {"edit_pages": True}})
        if path == "/wp/v2/posts":
            return httpx.Response(200, json=[])
        if path == "/wp/v2/pages":
            slug = req.url.params.get("slug")
            return httpx.Response(200, json=[p for p in self.pages.values() if not slug or p["slug"] == slug])
        if path.startswith("/wp/v2/pages/"):
            page = self.pages[int(path.rsplit("/", 1)[1])]
            if req.method == "POST":
                body = json.loads(req.content)
                self.writes += 1
                if "content" in body:
                    page["content"]["raw"] = body["content"]
                # unregistered meta is silently ignored by WordPress
            return httpx.Response(200, json=page)
        return httpx.Response(404, json={})


def test_alt_and_link_transforms():
    assert wp.images_missing_alt(PAGE_HTML) == ["https://shop.example.com/wp-content/uploads/red-dunes-sunset-1024x683.jpg"]
    new, n = wp.set_alt(PAGE_HTML, wp.images_missing_alt(PAGE_HTML)[0], 'Red dunes at "sunset"')
    assert n == 1 and 'alt="Red dunes at &quot;sunset&quot;"' in new and wp.images_missing_alt(new) == []
    linked = wp.insert_link(PAGE_HTML, "private desert safari", "https://shop.example.com/private/")
    assert linked.count('href="https://shop.example.com/private/"') == 1
    assert '<p>We run a <a href="https://shop.example.com/private/">private desert safari</a>' in linked
    assert "<h2>Private desert safari</h2>" in linked  # headings are never linked
    assert wp.insert_link(PAGE_HTML, "other trips", "https://shop.example.com/x/") is None  # already inside a link
    assert wp.insert_link(linked, "every evening", "https://shop.example.com/private/") is None  # already links there
    assert wp.alt_from_filename("https://x.com/u/red-dunes-sunset-1024x683.jpg") == "Red dunes sunset"
    assert wp.alt_from_filename("https://x.com/u/IMG_2041.jpg", "Evening Safari") == "Evening Safari"


def test_candidate_anchors_shorten_without_stopword_edges():
    from app.agents.wordpress_fix import candidate_anchors
    c = candidate_anchors("Book the Best Private Desert Safari")
    assert c[0] == "Book the Best Private Desert Safari" and "Private Desert Safari" in c and "Desert Safari" in c
    assert not any(x.lower().startswith(("the ", "best ")) for x in c[1:])


def test_site_url_guard(monkeypatch):
    monkeypatch.setattr(wp, "resolve_host", lambda h: ["10.0.0.5"] if h == "intranet.example.com" else ["93.184.216.34"])
    with pytest.raises(wp.WPError, match="https"):
        wp.check_site_url("http://shop.example.com")
    with pytest.raises(wp.WPError, match="private"):
        wp.check_site_url("https://intranet.example.com")
    assert wp.check_site_url("shop.example.com/blog/") == "https://shop.example.com/blog"


def test_meta_write_ignored_by_wordpress_is_manual_not_applied():
    fake = FakeWP()
    c = wp.WPClient("https://shop.example.com", "editor", "abcd abcd abcd abcd", transport=httpx.MockTransport(fake))
    res = wp.apply_change(c, {"kind": "meta_description", "wp_type": "pages", "wp_id": 11, "meta_key": "_yoast_wpseo_metadesc"},
                          "A description")
    assert res["status"] == "manual_required" and not res["backup"]


def test_connect_propose_approve_verify_rollback(client, monkeypatch):
    from app.db import SessionLocal
    from app.models import AgentResult, CrawledPage, Integration, Task
    from .conftest import register
    fake = FakeWP()
    real = wp.WPClient
    monkeypatch.setattr(wp, "WPClient", lambda base, u, pw, transport=None: real(base, u, pw, transport=httpx.MockTransport(fake)))
    monkeypatch.setattr(wp, "resolve_host", lambda h: ["93.184.216.34"])
    h = register(client, "wp-owner@example.com")
    pid = client.post("/api/projects", headers=h, json={"project_name": "WP", "website_url": "https://shop.example.com"}).json()["id"]
    bad = client.post(f"/api/projects/{pid}/integrations/wordpress", headers=h,
                      json={"site_url": "https://shop.example.com", "username": "editor", "app_password": "wrongwrongwrong"})
    assert bad.status_code == 400 and "not one of this user's application passwords" in bad.json()["detail"]
    ok = client.post(f"/api/projects/{pid}/integrations/wordpress", headers=h,
                     json={"site_url": "https://shop.example.com", "username": "editor", "app_password": "abcd abcd abcd abcd"})
    assert ok.status_code == 200 and ok.json()["connected"] and ok.json()["info"]["seo_plugin"] == "yoast"
    assert "abcd" not in json.dumps(ok.json())
    db = SessionLocal()
    integ = db.query(Integration).filter_by(project_id=pid).one()
    assert "abcd" not in integ.secret_enc  # stored encrypted
    t = Task(project_id=pid, task_type="site_audit", status="completed")
    db.add(t)
    db.flush()
    url = "https://shop.example.com/evening-safari"
    db.add(CrawledPage(project_id=pid, task_id=t.id, url=url, data={"url": url, "images_missing_alt": 1,
                                                                     "meta_description": "A fine meta description that is long enough to pass the length check ok."}))
    db.add(AgentResult(task_id=t.id, project_id=pid, agent_name="x", result_type="site_analysis", data_label="measured",
                       output={"link_suggestions": [{"source": url, "target": "https://shop.example.com/private/",
                                                     "anchor": "Private Desert Safari Tours", "reason": "similar"}]}))
    db.commit()
    db.close()
    task = client.post(f"/api/projects/{pid}/workflows", headers=h, json={"workflow": "wordpress_fixes"}).json()
    for _ in range(100):
        st = next(x for x in client.get(f"/api/projects/{pid}/tasks", headers=h).json() if x["id"] == task["id"])
        if st["status"] in ("completed", "failed", "awaiting_approval"):
            break
        time.sleep(0.2)
    assert st["status"] == "awaiting_approval", st
    approvals = {a["field"]: a for a in client.get(f"/api/projects/{pid}/approvals", headers=h).json()}
    assert set(approvals) == {"image_alt", "internal_link"} and fake.writes == 0  # nothing written before approval
    assert approvals["image_alt"]["proposed_value"] == "Red dunes sunset"
    assert approvals["internal_link"]["payload"]["anchor"] == "Private Desert Safari"
    a = client.post(f"/api/approvals/{approvals['image_alt']['id']}/decision", headers=h,
                    json={"decision": "approved", "proposed_value": "Red sand dunes at sunset"}).json()
    assert a["execution_status"] == "applied" and "verified" in a["execution_detail"]
    assert 'alt="Red sand dunes at sunset"' in fake.pages[11]["content"]["raw"]
    rb = client.post(f"/api/approvals/{approvals['image_alt']['id']}/rollback", headers=h).json()
    assert rb["execution_status"] == "rolled_back" and fake.pages[11]["content"]["raw"] == PAGE_HTML
    link = client.post(f"/api/approvals/{approvals['internal_link']['id']}/decision", headers=h, json={"decision": "approved"}).json()
    assert link["execution_status"] == "applied" and 'href="https://shop.example.com/private/"' in fake.pages[11]["content"]["raw"]
    fake.pages[11]["content"]["raw"] += "<p>edited by a human</p>"
    refused = client.post(f"/api/approvals/{approvals['internal_link']['id']}/rollback", headers=h)
    assert refused.status_code == 400 and "Revisions" in refused.json()["detail"]
    assert client.delete(f"/api/projects/{pid}/integrations/wordpress", headers=h).json() == {"connected": False}


def test_crawler_blocks_private_addresses(monkeypatch):
    from app.services import netguard
    from app.services.crawler import Crawler
    monkeypatch.setattr(netguard.settings, "allow_private_crawl", False)
    netguard._cache.clear()
    c = Crawler(max_pages=1, check_links=False)
    with pytest.raises(netguard.BlockedAddress):
        c.client.get("http://169.254.169.254/latest/meta-data/")
    with pytest.raises(netguard.BlockedAddress):
        c.client.get("http://127.0.0.1:9/")
    c.close()
    assert netguard.is_public_host("93.184.216.34") and not netguard.is_public_host("10.1.2.3")


def test_stripped_authorization_header_is_diagnosed():
    fake = FakeWP()
    fake.strip_auth = True
    c = wp.WPClient("https://shop.example.com", "editor", "abcd abcd abcd abcd", transport=httpx.MockTransport(fake))
    try:
        c.site_info()
        raise AssertionError("should fail")
    except wp.WPError as e:
        assert "Authorization header" in str(e) and ".htaccess" in str(e)
    finally:
        c.close()


def test_helper_plugin_zip(client):
    import io
    import zipfile
    h = register(client, "wp-plugin@example.com")
    r = client.get("/api/integrations/wordpress/helper-plugin.zip", headers=h)
    assert r.status_code == 200 and r.headers["content-type"] == "application/zip"
    z = zipfile.ZipFile(io.BytesIO(r.content))
    php = z.read("onestop-seo-helper/onestop-seo-helper.php").decode()
    assert "Plugin Name:" in php and "register_post_meta" in php and "_yoast_wpseo_metadesc" in php
    assert "current_user_can( 'edit_post'" in php  # only users who may edit the page can change its SEO fields


class StrippingHost(FakeWP):
    """A host that removes the Authorization header. With the Helper plugin, X-OneStop-Authorization still works;
    with a strict firewall both are removed; and a site can have application passwords switched off entirely."""

    def __init__(self, helper=False, firewall=False, app_passwords=True):
        super().__init__()
        self.helper, self.firewall, self.app_passwords = helper, firewall, app_passwords

    def __call__(self, req):
        path = req.url.path.removeprefix("/wp-json")
        if path in ("", "/") and "authorization" not in req.headers and "x-onestop-authorization" not in req.headers:
            ns = ["wp/v2", "yoast/v1"] + (["onestop-seo/v1"] if self.helper else [])
            return httpx.Response(200, json={"name": "Shop", "namespaces": ns, "authentication": (
                {"application-passwords": {"endpoints": {}}} if self.app_passwords else [])})
        if self.app_passwords and self.helper and not self.firewall and req.headers.get("x-onestop-authorization") == self.auth:
            headers = {k: v for k, v in req.headers.items() if k != "x-onestop-authorization"}
            headers["authorization"] = self.auth  # what the plugin does: the login reaches WordPress
            r = super().__call__(httpx.Request(req.method, req.url, headers=headers, content=req.content))
            if path in ("", "/"):  # the plugin's routes are listed in the index
                return httpx.Response(200, json={**r.json(), "namespaces": r.json()["namespaces"] + ["onestop-seo/v1"]})
            return r
        return httpx.Response(401, json={"code": "rest_not_logged_in"})


def _connect(host):
    c = wp.WPClient("https://shop.example.com", "editor", "abcd abcd abcd abcd", transport=httpx.MockTransport(host))
    try:
        return c.site_info()
    finally:
        c.close()


def test_helper_plugin_fixes_a_host_that_strips_the_login_header():
    with pytest.raises(wp.WPError, match="install the One-Stop SEO Helper plugin"):
        _connect(StrippingHost(helper=False))
    info = _connect(StrippingHost(helper=True))
    assert info["name"] == "Shop" and info["can_edit"] and info["helper_plugin"]


def test_login_problems_are_told_apart():
    with pytest.raises(wp.WPError, match="Application passwords are switched off"):
        _connect(StrippingHost(helper=True, app_passwords=False))
    with pytest.raises(wp.WPError, match="even with the One-Stop SEO Helper plugin installed"):
        _connect(StrippingHost(helper=True, firewall=True))


def test_helper_plugin_reads_the_extra_login_header(client):
    import io
    import zipfile
    h = register(client, "wp-plugin-11@example.com")
    php = zipfile.ZipFile(io.BytesIO(client.get("/api/integrations/wordpress/helper-plugin.zip", headers=h).content)) \
        .read("onestop-seo-helper/onestop-seo-helper.php").decode()
    assert "Version: 1.1.0" in php and "HTTP_X_ONESTOP_AUTHORIZATION" in php and "PHP_AUTH_PW" in php
    assert "base64_decode(" in php and ", true )" in php  # strict decoding
