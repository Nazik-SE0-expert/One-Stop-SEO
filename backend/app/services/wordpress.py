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


class WPClient:
    def __init__(self, base_url: str, username: str, app_password: str, transport: httpx.BaseTransport | None = None):
        self.base = base_url.rstrip("/")
        self.client = httpx.Client(auth=(username, app_password.replace(" ", "")), timeout=30, follow_redirects=False,
                                   headers={"User-Agent": "OneStopSEO-WordPress/1.0"}, transport=transport)

    def close(self):
        self.client.close()

    def _req(self, method: str, path: str, **kw) -> dict | list:
        url = f"{self.base}/wp-json{path}"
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
            if code == "rest_not_logged_in":  # credentials were sent but never reached WordPress
                raise WPError(
                    "WordPress did not receive the login: your web server is removing the Authorization header "
                    "(common on Apache/CGI hosting). Add this line to the site's .htaccess, above the WordPress block: "
                    "SetEnvIf Authorization \"(.*)\" HTTP_AUTHORIZATION=$1  - or ask your host to pass the Authorization "
                    "header to PHP. Then connect again.")
            raise WPError("WordPress refused the username or application password.")
        if r.status_code == 403:
            raise WPError("This WordPress user is not allowed to do that (needs the Editor or Administrator role).")
        if r.status_code == 404:
            raise WPError("Not found. Is the REST API enabled (Settings > Permalinks not 'Plain')?")
        if r.status_code >= 400:
            raise WPError(f"WordPress returned HTTP {r.status_code}: {r.text[:200]}")
        try:
            return r.json()
        except ValueError as e:
            raise WPError("WordPress did not return JSON. A security plugin may block the REST API.") from e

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
