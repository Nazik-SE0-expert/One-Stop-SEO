"""WordPress auto-fix through the official REST API with an Application Password (never the account password).

Flow: propose (an Approval per change, with before/after) -> a human approves -> apply -> read back to verify
-> keep a backup -> roll back on request (only if nobody edited the page since; otherwise use WP revisions).

Fix kinds:
  * image_alt      - add alt text to <img> tags in the page content that have none.
  * internal_link  - link the first plain-text mention of an anchor phrase to another page of the site.
  * meta_description - write the SEO plugin's description field (Yoast / Rank Math). Those plugins do not expose
                       the field to the REST API by default, so the write is verified by reading it back; if the site
                       ignores it the change is reported as 'manual_required', never as applied.
"""
from __future__ import annotations

import base64
import hashlib
import html
import ipaddress
import re
import socket
from urllib.parse import urlparse

import httpx

from ..config import settings

META_KEYS = {"yoast": "_yoast_wpseo_metadesc", "rankmath": "rank_math_description"}


class WPError(RuntimeError):
    pass


def resolve_host(host: str) -> list[str]:
    return [ai[4][0] for ai in socket.getaddrinfo(host, None)]


def check_site_url(url: str) -> str:
    """Base URL of a public WordPress site. Refuses private/loopback hosts (SSRF) unless explicitly allowed."""
    url = (url or "").strip()
    if "//" not in url:
        url = "https://" + url
    p = urlparse(url)
    if p.scheme not in ("http", "https") or not p.hostname:
        raise WPError("Enter the site address, e.g. https://example.com")
    if not settings.allow_private_integrations:
        if p.scheme != "https":
            raise WPError("Use https:// - application passwords must not be sent over plain http.")
        try:
            ips = resolve_host(p.hostname)
        except OSError as e:
            raise WPError(f"Cannot resolve {p.hostname}.") from e
        for ip in ips:
            a = ipaddress.ip_address(ip.split("%")[0])
            if a.is_private or a.is_loopback or a.is_link_local or a.is_reserved or a.is_multicast:
                raise WPError("That address points to a private network, which is not allowed.")
    path = p.path.rstrip("/")
    return f"{p.scheme}://{p.netloc}{path}"


def sha(text: str) -> str:
    return hashlib.sha256((text or "").encode()).hexdigest()


API_LINK_HEADER = re.compile(r'<([^>]+)>\s*;\s*rel="https://api\.w\.org/"', re.I)
API_LINK_HTML = re.compile(r'<link[^>]+rel=["\']https://api\.w\.org/["\'][^>]*href=["\']([^"\']+)', re.I)
API_LINK_HTML2 = re.compile(r'<link[^>]+href=["\']([^"\']+)["\'][^>]*rel=["\']https://api\.w\.org/["\']', re.I)


def _is_rest_answer(r: httpx.Response) -> bool:
    """A WordPress REST API answered (its index, or a rest_* error such as 'not logged in')."""
    try:
        j = r.json()
    except ValueError:
        return False
    return isinstance(j, dict) and ("namespaces" in j or str(j.get("code", "")).startswith("rest_"))


def _check_other_host(url: str, base: str) -> None:
    """A redirect or announced API address on another host must pass the same public-https check as the base."""
    p, b = urlparse(url), urlparse(base)
    if (p.hostname or "").lower() != (b.hostname or "").lower() or p.scheme != b.scheme:
        check_site_url(f"{p.scheme}://{p.netloc}")


def discover_api_root(client: httpx.Client, base: str) -> str:
    """Where this site's REST API lives. WordPress announces it on every page (Link header / <link rel=
    "https://api.w.org/">): /wp-json/ normally, ?rest_route=/ with 'Plain' permalinks, or a custom prefix.
    Falls back to trying both standard addresses, also at the domain root when a page address was entered."""
    url, html_text = base.rstrip("/") + "/", ""
    for _ in range(4):  # follow redirects by hand, checking every hop is a public https site
        try:
            r = client.get(url, auth=None, follow_redirects=False)
        except httpx.HTTPError:
            break
        if r.status_code in (301, 302, 303, 307, 308) and r.headers.get("location"):
            url = str(r.url.join(r.headers["location"]))
            _check_other_host(url, base)
            continue
        m = API_LINK_HEADER.search(r.headers.get("link", ""))
        if not m and "html" in r.headers.get("content-type", ""):
            html_text = r.text[:300_000]
            m = API_LINK_HTML.search(html_text) or API_LINK_HTML2.search(html_text)
        if m:
            root = html.unescape(m.group(1))
            _check_other_host(root, base)
            return root
        break
    p = urlparse(base)
    origin = f"{p.scheme}://{p.netloc}"
    candidates = [base.rstrip("/") + "/wp-json/", base.rstrip("/") + "/?rest_route=/"]
    if base.rstrip("/") != origin:
        candidates += [origin + "/wp-json/", origin + "/?rest_route=/"]
    for c in candidates:
        try:
            if _is_rest_answer(client.get(c, auth=None, follow_redirects=False)):
                return c
        except httpx.HTTPError:
            continue
    looks_wp = "wp-content" in html_text or "wp-includes" in html_text
    raise WPError(
        f"Could not find the WordPress REST API at {base}. "
        + ("The site looks like WordPress, so the REST API is probably switched off by a security plugin "
           "(Wordfence, Solid Security, 'Disable REST API', Perfmatters...): allow it for logged-in users. "
           if looks_wp else
           "Check that this is the WordPress site's home address (as in Settings > General > Site Address), "
           "and that the site runs WordPress 5.6 or newer. ")
        + "You can test it by opening " + origin + "/?rest_route=/ in a browser: it should show JSON text.")


APP_NAME = "One-Stop SEO"
APP_ID = "7f3c2a9e-5b1d-4e8a-9c6f-0d2b4a1e8f37"  # fixed, so WordPress groups this app's passwords together


def authorize_url(site_url: str, return_url: str | None = None, transport: httpx.BaseTransport | None = None) -> dict:
    """WordPress's own 'Authorize Application' page for this site (WordPress 5.6+). The user logs in there with their
    normal password, on their own site, and approves; WordPress then makes an application password for this app.
    Their normal password never reaches One-Stop SEO. WordPress only sends the new password back to an https
    address; otherwise it shows it on screen to copy."""
    base = check_site_url(site_url)
    with httpx.Client(timeout=20, follow_redirects=False, transport=transport,
                      headers={"User-Agent": "OneStopSEO-WordPress/1.0"}) as c:
        root = discover_api_root(c, base)
        try:
            index = c.get(root, auth=None).json()
        except (httpx.HTTPError, ValueError):
            index = {}
    auth = (index or {}).get("authentication") if isinstance(index, dict) else None
    if isinstance(auth, (dict, list)) and "application-passwords" not in auth:
        raise WPError("Application passwords are switched off on this site, so no app can log in to it. WordPress "
                      "turns them off when the site is not served over https, and some security plugins (Wordfence, "
                      "Solid Security, 'Disable Application Passwords') turn them off too. Turn them back on, then try again.")
    page = None
    if isinstance(auth, dict):
        page = ((auth.get("application-passwords") or {}).get("endpoints") or {}).get("authorization")
    if page:
        _check_other_host(page, base)
    else:
        prefix = root.split("/wp-json", 1)[0] if "/wp-json" in root else root.split("?", 1)[0].rstrip("/")
        page = prefix + "/wp-admin/authorize-application.php"
    params = {"app_name": APP_NAME, "app_id": APP_ID}
    auto = bool(return_url and return_url.startswith("https://"))
    if auto:
        params |= {"success_url": return_url, "reject_url": return_url}
    url = str(httpx.URL(page, params=params))
    home = index.get("home") or index.get("url") if isinstance(index, dict) else None
    site = home.rstrip("/") if isinstance(home, str) and urlparse(home).hostname == urlparse(base).hostname \
        and home.startswith("https://") else base
    login = _login_form_at(site_url.strip(), transport) if base != site else None
    if login:  # the address entered is the site's (custom) login page: log in there, then straight to approval
        return {"authorize_url": str(httpx.URL(login, params={"redirect_to": url})), "auto_return": auto,
                "site_url": site, "login_hidden": False, "login_page": login}
    return {"authorize_url": url, "auto_return": auto, "site_url": site,
            "login_hidden": _login_page_hidden(url, transport)}


def _login_form_at(url: str, transport: httpx.BaseTransport | None) -> str | None:
    """The address of the WordPress login form at url (e.g. a custom login address such as /special set by a
    'hide login' plugin), or None if the page there is not a WordPress login form."""
    try:
        base = check_site_url(url)
        with httpx.Client(timeout=15, follow_redirects=False, transport=transport,
                          headers={"User-Agent": "OneStopSEO-WordPress/1.0"}) as c:
            r, target = None, base
            for _ in range(3):
                r = c.get(target)
                if r.status_code in (301, 302, 303, 307, 308) and r.headers.get("location"):
                    nxt = str(r.url.join(r.headers["location"]))
                    if urlparse(nxt).hostname != urlparse(base).hostname:
                        return None
                    target = nxt
                    continue
                break
    except (httpx.HTTPError, WPError):
        return None
    if r is None or r.status_code != 200 or 'id="loginform"' not in r.text or 'name="pwd"' not in r.text:
        return None
    return str(r.url).split("?", 1)[0]


def _login_page_hidden(url: str, transport: httpx.BaseTransport | None) -> bool:
    """Signed out, WordPress sends the authorize page to wp-login.php. Security plugins that hide the login page
    (WPS Hide Login and others) send it to a 404 instead: then the user must log in at their own login address first."""
    try:
        with httpx.Client(timeout=15, follow_redirects=False, transport=transport,
                          headers={"User-Agent": "OneStopSEO-WordPress/1.0"}) as c:
            r = c.get(url)
    except httpx.HTTPError:
        return False
    if r.status_code in (301, 302, 303, 307, 308):
        return "wp-login.php" not in r.headers.get("location", "")
    return r.status_code == 404


LOGIN_ERROR = re.compile(r'id="login_error"[^>]*>(.*?)</div>', re.S | re.I)
REST_NONCE_PAGE = re.compile(r'wpApiSettings\s*=\s*\{[^}]*"nonce"\s*:\s*"([0-9a-f]{6,20})"')


def app_password_by_login(login_or_site: str, username: str, password: str,
                          transport: httpx.BaseTransport | None = None) -> tuple[str, str]:
    """Log in to the user's own WordPress with their normal username and password (sent once, over https, to that
    site only), have WordPress create an application password for One-Stop SEO, then log out. Returns (site home
    address, application password). The normal password is not stored, logged or returned."""
    base = check_site_url(login_or_site)
    with httpx.Client(timeout=30, follow_redirects=False, transport=transport,
                      headers={"User-Agent": "OneStopSEO-WordPress/1.0"}) as c:
        root = discover_api_root(c, base)
        try:
            index = c.get(root).json()
        except (httpx.HTTPError, ValueError):
            index = {}
        index = index if isinstance(index, dict) else {}
        auth = index.get("authentication")
        if isinstance(auth, (dict, list)) and "application-passwords" not in auth:
            raise WPError("Application passwords are switched off on this site (by WordPress on non-https sites, or "
                          "by a security plugin), so One-Stop SEO cannot get access. Turn them back on, then try again.")
        host = urlparse(base).hostname

        def same_site(u) -> str | None:
            return u.rstrip("/") if isinstance(u, str) and u.startswith("https://") and urlparse(u).hostname == host else None
        origin = f"https://{urlparse(base).netloc}"
        home = same_site(index.get("home")) or origin
        admin = same_site(index.get("url")) or home  # wp-admin lives under the WordPress address
        login = _login_form_at(login_or_site.strip(), transport) or _login_form_at(admin + "/wp-login.php", transport)
        if not login:
            raise WPError("Could not find this site's WordPress login form. Enter the address you normally open to log "
                          "in (for example https://your-site.com/wp-login.php, or your own login address if a security "
                          "plugin moved it).")
        try:
            c.get(login)  # WordPress sets its test cookie here and refuses logins without it
            c.cookies.set("wordpress_test_cookie", "WP Cookie check", domain=host, path="/")
            r = c.post(login, data={"log": username, "pwd": password, "wp-submit": "Log In",
                                    "redirect_to": admin + "/wp-admin/", "testcookie": "1"})
        except httpx.HTTPError as e:
            raise WPError(f"Could not reach the login page: {str(e)[:150]}") from e
        if not any(k.startswith("wordpress_logged_in_") for k in c.cookies.keys()):
            m = LOGIN_ERROR.search(r.text or "")
            if m:
                why = re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", m.group(1)))).strip()
                why = re.sub(r"Lost your password\??", "", why).strip()
                raise WPError(f"WordPress did not accept the login: {why[:200] or 'wrong username or password'}")
            raise WPError("WordPress did not finish the login: this site asks for an extra step (a two-factor code, "
                          "captcha or security check) that only a person can do. Use 'Open WordPress login in a new "
                          "tab' below instead.")
        try:
            nonce = c.get(admin + "/wp-admin/admin-ajax.php", params={"action": "rest-nonce"}).text.strip()
            if not re.fullmatch(r"[0-9a-f]{6,20}", nonce):
                m = REST_NONCE_PAGE.search(c.get(admin + "/wp-admin/").text)
                nonce = m.group(1) if m else ""
            if not nonce:
                raise WPError("Logged in, but WordPress did not give access to its REST API (a security plugin may "
                              "block it). Use 'Open WordPress login in a new tab' below instead.")
            route = "/wp/v2/users/me/application-passwords"
            url, params = (root.split("?", 1)[0], {"rest_route": route}) if "rest_route=" in root \
                else (root.rstrip("/") + route, {})
            made = c.post(url, params=params, headers={"X-WP-Nonce": nonce}, json={"name": APP_NAME, "app_id": APP_ID})
            try:
                body = made.json()
            except ValueError:
                body = {}
            if made.status_code not in (200, 201) or not isinstance(body, dict) or not body.get("password"):
                msg = body.get("message") if isinstance(body, dict) else ""
                raise WPError(f"Logged in, but WordPress did not create the access key for One-Stop SEO "
                              f"(HTTP {made.status_code}{': ' + str(msg)[:150] if msg else ''}).")
            return home, body["password"]
        finally:
            _log_out(c, admin)


def _log_out(c: httpx.Client, admin: str) -> None:
    """End the WordPress session that was opened to create the application password (best effort)."""
    try:
        page = c.get(admin + "/wp-admin/profile.php").text
        m = re.search(r'href="([^"]*action=logout[^"]*)"', page)
        if m:
            c.get(str(httpx.URL(admin + "/").join(html.unescape(m.group(1)))))
    except httpx.HTTPError:
        pass
    c.cookies.clear()


def refused_message(code: str, username: str) -> str:
    """WordPress says why it refused an application-password login: tell the user which part to fix."""
    if code in ("invalid_username", "invalid_email"):
        return (f"WordPress has no user called '{username}'. Use the login username exactly as in WordPress "
                "(Users > Profile > Username - not the display name), or the account's email address.")
    if code == "incorrect_password":
        return (f"WordPress found the user '{username}', but the password is not one of this user's application "
                "passwords. Your normal login password never works here. Click 'Log in with WordPress', approve, and "
                "paste the password WordPress shows - or in WordPress go to Users > Profile > Application Passwords, "
                "type 'One-Stop SEO', click Add, and paste that.")
    if code.startswith("application_passwords_disabled"):
        return ("Application passwords are switched off for this site or this user (often by a security plugin). "
                "Turn them back on, then connect again.")
    return ("WordPress refused the username or password" + (f" ({code})" if code else "") + ". It only accepts an "
            "application password here, never your normal login password: use 'Log in with WordPress' to have "
            "WordPress create one for you, then connect again.")


class WPClient:
    def __init__(self, base_url: str, username: str, app_password: str, transport: httpx.BaseTransport | None = None):
        self.base = base_url.rstrip("/")
        password = app_password.replace(" ", "")
        basic = "Basic " + base64.b64encode(f"{username}:{password}".encode()).decode()
        # The same credentials also go in X-OneStop-Authorization: many shared hosts strip the standard header,
        # and the One-Stop SEO Helper plugin reads this one instead (https only, see check_site_url).
        self.client = httpx.Client(auth=(username, password), timeout=30, follow_redirects=False, transport=transport,
                                   headers={"User-Agent": "OneStopSEO-WordPress/1.0", "X-OneStop-Authorization": basic})
        self._root: str | None = None
        self.username = username

    def close(self):
        self.client.close()

    @property
    def api_root(self) -> str:
        if self._root is None:
            self._root = discover_api_root(self.client, self.base)
        return self._root

    def _url(self, path: str, params: dict | None) -> tuple[str, dict]:
        root, params = self.api_root, dict(params or {})
        if "rest_route=" in root:  # 'Plain' permalinks: the route goes in the query string
            return root.split("?", 1)[0], {"rest_route": path or "/", **params}
        return root.rstrip("/") + path, params

    def _req(self, method: str, path: str, **kw) -> dict | list:
        url, kw["params"] = self._url(path, kw.get("params"))
        try:
            r = self.client.request(method, url, **kw)
        except httpx.HTTPError as e:
            raise WPError(f"Could not reach WordPress: {str(e)[:150]}") from e
        if r.status_code in (301, 302, 307, 308):
            raise WPError("The REST API redirected. Use the exact site address (with or without www) shown in WordPress.")
        if r.status_code == 401:
            code = ""
            try:
                code = (r.json() or {}).get("code", "")
            except ValueError:
                pass
            if code == "rest_not_logged_in":  # credentials were sent but WordPress did not log anyone in
                raise WPError(self._why_not_logged_in())
            raise WPError(refused_message(code, self.username))
        if r.status_code == 403:
            raise WPError("This WordPress user is not allowed to do that (needs the Editor or Administrator role).")
        if r.status_code == 404:
            raise WPError(f"WordPress could not find {path or '/'}: the page or post may have been deleted, or a "
                          "security plugin hides this part of the REST API.")
        if r.status_code >= 400:
            raise WPError(f"WordPress returned HTTP {r.status_code}: {r.text[:200]}")
        try:
            return r.json()
        except ValueError as e:
            raise WPError("WordPress did not return JSON. A security plugin may block the REST API.") from e

    def _why_not_logged_in(self) -> str:
        """Tell apart the two usual reasons, from the public REST index: application passwords switched off, or the
        server removing the login header (and whether the Helper plugin, which works around that, is installed)."""
        index: dict = {}
        try:
            url, params = self._url("/", None)
            req = self.client.build_request("GET", url, params=params)
            del req.headers["X-OneStop-Authorization"]  # a public page: send no login at all
            data = self.client.send(req, auth=None).json()
            index = data if isinstance(data, dict) else {}
        except (httpx.HTTPError, ValueError):
            pass
        auth_methods = index.get("authentication")
        if index and isinstance(auth_methods, (dict, list)) and "application-passwords" not in auth_methods:
            return ("Application passwords are switched off on this site, so WordPress ignored the login. WordPress "
                    "turns them off when the site is not served over https, and some security plugins (Wordfence, "
                    "Solid Security, 'Disable Application Passwords') turn them off too. Turn them back on, create a new "
                    "application password under Users > Profile, then connect again.")
        if "onestop-seo/v1" in (index.get("namespaces") or []):
            return ("WordPress did not receive the login, even with the One-Stop SEO Helper plugin installed, so the "
                    "server or a firewall in front of it removes both login headers. Add this line to the site's "
                    ".htaccess, above the WordPress block: SetEnvIf Authorization \"(.*)\" HTTP_AUTHORIZATION=$1 - or ask "
                    "your host to pass the Authorization header to PHP. Then connect again.")
        return ("WordPress did not receive the login: your web server removes the Authorization header (common on "
                "shared Apache/CGI hosting). Easiest fix, no file editing: install the One-Stop SEO Helper plugin "
                "(download it below, then in WordPress go to Plugins > Add New > Upload Plugin and activate it) and "
                "connect again. Or add this line to the site's .htaccess, above the WordPress block: "
                "SetEnvIf Authorization \"(.*)\" HTTP_AUTHORIZATION=$1")

    def site_info(self) -> dict:
        root = self._req("GET", "/")
        ns = root.get("namespaces") or [] if isinstance(root, dict) else []
        seo = "yoast" if any(n.startswith("yoast") for n in ns) else "rankmath" if any(n.startswith("rankmath") for n in ns) else ""
        me = self._req("GET", "/wp/v2/users/me", params={"context": "edit"})
        caps = me.get("capabilities") or {}
        return {"name": root.get("name", ""), "url": root.get("url", ""), "seo_plugin": seo,
                "helper_plugin": "onestop-seo/v1" in ns,
                "user": me.get("name", ""), "roles": me.get("roles", []),
                "can_edit": bool(caps.get("edit_others_posts") or caps.get("edit_pages") or caps.get("edit_posts"))}

    def find_by_url(self, url: str) -> tuple[str, dict] | None:
        """The page or post whose public link is this URL (matched on the slug, then the full link)."""
        want = url.rstrip("/").lower().replace("://www.", "://")
        slug = urlparse(url).path.rstrip("/").split("/")[-1]
        for kind in ("pages", "posts"):
            params = {"context": "edit", "per_page": 20, **({"slug": slug} if slug else {})}
            items = self._req("GET", f"/wp/v2/{kind}", params=params)
            for it in items if isinstance(items, list) else []:
                if (it.get("link") or "").rstrip("/").lower().replace("://www.", "://") == want:
                    return kind, it
        return None

    def get(self, kind: str, wp_id: int) -> dict:
        return self._req("GET", f"/wp/v2/{kind}/{wp_id}", params={"context": "edit"})

    def update(self, kind: str, wp_id: int, data: dict) -> dict:
        return self._req("POST", f"/wp/v2/{kind}/{wp_id}", json=data)


# ------------------------------------------------------------------ content transforms (pure)
IMG_RE = re.compile(r"<img\b[^>]*>", re.I)


def _attr(tag: str, name: str) -> str | None:
    m = re.search(rf'\s{name}\s*=\s*"([^"]*)"', tag, re.I) or re.search(rf"\s{name}\s*=\s*'([^']*)'", tag, re.I)
    return html.unescape(m.group(1)) if m else None


def images_missing_alt(content: str) -> list[str]:
    out = []
    for tag in IMG_RE.findall(content or ""):
        if not (_attr(tag, "alt") or "").strip() and _attr(tag, "src"):
            out.append(_attr(tag, "src"))
    return list(dict.fromkeys(out))


def set_alt(content: str, src: str, alt: str) -> tuple[str, int]:
    """Set alt on <img> tags with this src that have no (or empty) alt. Returns the new content and the count."""
    count = 0
    safe = html.escape(alt.strip(), quote=True)

    def fix(m):
        nonlocal count
        tag = m.group(0)
        if _attr(tag, "src") != src or (_attr(tag, "alt") or "").strip():
            return tag
        count += 1
        if re.search(r'\salt\s*=\s*("|\')\s*\1', tag, re.I):
            return re.sub(r'\salt\s*=\s*("|\')\s*\1', f' alt="{safe}"', tag, count=1, flags=re.I)
        return re.sub(r"^<img\b", f'<img alt="{safe}"', tag, count=1, flags=re.I)

    return IMG_RE.sub(fix, content or ""), count


_SKIP = re.compile(r"<(a|h[1-6]|script|style|code|pre|button|figcaption)\b.*?</\1>|<!--.*?-->|<[^>]+>", re.I | re.S)


def insert_link(content: str, anchor: str, href: str) -> str | None:
    """Link the first plain-text mention of `anchor` (not inside a link, heading, code or tag). None if not found
    or the page already links to href."""
    if not anchor.strip() or href.rstrip("/") in {h.rstrip("/") for h in re.findall(r'href="([^"]+)"', content or "")}:
        return None
    pattern = re.compile(r"(?<![\w-])(" + re.escape(anchor.strip()) + r")(?![\w-])", re.I)
    pos = 0
    for m in _SKIP.finditer(content):
        seg = content[pos:m.start()]
        hit = pattern.search(seg)
        if hit:
            a, b = pos + hit.start(1), pos + hit.end(1)
            return content[:a] + f'<a href="{html.escape(href, quote=True)}">' + content[a:b] + "</a>" + content[b:]
        pos = m.end()
    hit = pattern.search(content[pos:])
    if hit:
        a, b = pos + hit.start(1), pos + hit.end(1)
        return content[:a] + f'<a href="{html.escape(href, quote=True)}">' + content[a:b] + "</a>" + content[b:]
    return None


def alt_from_filename(src: str, page_title: str = "") -> str:
    """Fallback alt text from the file name (heuristic, reviewed by a human before it is applied)."""
    name = urlparse(src).path.rsplit("/", 1)[-1].rsplit(".", 1)[0]
    name = re.sub(r"[-_]+", " ", re.sub(r"-\d+x\d+$|-scaled$|\d{6,}", "", name)).strip()
    if not re.search(r"[a-zA-Z]{3,}", name) or re.fullmatch(r"(img|image|dsc|photo|pic|screenshot)\s*\d*", name, re.I):
        return page_title[:100]
    return name[:1].upper() + name[1:120]


# ------------------------------------------------------------------ apply / verify / roll back
def client_for(db, project_id: int, transport=None) -> WPClient:
    from ..models import Integration
    from ..security import decrypt_secret
    integ = db.query(Integration).filter_by(project_id=project_id, kind="wordpress").first()
    if not integ or integ.status != "connected":
        raise WPError("WordPress is not connected for this project.")
    return WPClient(integ.base_url, integ.username, decrypt_secret(integ.secret_enc), transport=transport)


def _transform(content: str, kind: str, payload: dict, value: str) -> str | None:
    if kind == "image_alt":
        new, n = set_alt(content, payload["src"], value)
        return new if n else None
    if kind == "internal_link":
        return insert_link(content, payload["anchor"], value)
    raise WPError(f"Unknown fix kind {kind}")


def apply_change(client: WPClient, payload: dict, value: str) -> dict:
    """Apply on the CURRENT page (re-read now), verify by reading back. Returns status, detail and a backup."""
    kind, wp_type, wp_id = payload["kind"], payload["wp_type"], int(payload["wp_id"])
    obj = client.get(wp_type, wp_id)
    if kind == "meta_description":
        key = payload["meta_key"]
        before = (obj.get("meta") or {}).get(key, "")
        client.update(wp_type, wp_id, {"meta": {key: value}})
        after = (client.get(wp_type, wp_id).get("meta") or {}).get(key)
        if after != value:
            return {"status": "manual_required", "backup": "",
                    "detail": (f"WordPress did not store '{key}' through the REST API (the SEO plugin does not expose it). "
                               "Nothing was changed. Paste the description into the SEO box of the page editor.")}
        return {"status": "applied", "backup": {"field": "meta", "key": key, "before": before, "after_hash": sha(value)},
                "detail": "Meta description saved and verified by reading it back from WordPress."}
    content = (obj.get("content") or {}).get("raw")
    if content is None:
        raise WPError("WordPress did not return the editable content (the user needs edit rights).")
    new = _transform(content, kind, payload, value)
    if new is None or new == content:
        return {"status": "failed", "backup": "",
                "detail": "Nothing to change: the page was edited since the proposal (image already has alt text, the "
                          "anchor text is gone or the link already exists)."}
    client.update(wp_type, wp_id, {"content": new})
    check = (client.get(wp_type, wp_id).get("content") or {}).get("raw")
    if check != new:
        client.update(wp_type, wp_id, {"content": content})
        return {"status": "rolled_back", "backup": "",
                "detail": "WordPress changed the content while saving (a plugin filtered it), so the original was restored."}
    return {"status": "applied", "backup": {"field": "content", "before": content, "after_hash": sha(new)},
            "detail": "Applied and verified by reading the page back from WordPress. WordPress also keeps a revision."}


def rollback_change(client: WPClient, payload: dict, backup: dict) -> str:
    wp_type, wp_id = payload["wp_type"], int(payload["wp_id"])
    obj = client.get(wp_type, wp_id)
    if backup["field"] == "meta":
        current = (obj.get("meta") or {}).get(backup["key"], "")
        if sha(current) != backup["after_hash"]:
            raise WPError("The description was edited after our change, so it was not rolled back. Edit it in WordPress.")
        client.update(wp_type, wp_id, {"meta": {backup["key"]: backup["before"]}})
        return "Previous meta description restored."
    current = (obj.get("content") or {}).get("raw") or ""
    if sha(current) != backup["after_hash"]:
        raise WPError("The page was edited after our change, so it was not rolled back automatically. "
                      "Use Revisions in the WordPress editor.")
    client.update(wp_type, wp_id, {"content": backup["before"]})
    if (client.get(wp_type, wp_id).get("content") or {}).get("raw") != backup["before"]:
        raise WPError("WordPress did not restore the previous content. Use Revisions in the WordPress editor.")
    return "Previous content restored and verified."
