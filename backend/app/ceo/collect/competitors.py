"""Competitor change monitoring from public pages that robots.txt allows: home page facts and sitemap URLs.

Per check: robots.txt, the home page, sitemap.xml (and up to 4 child sitemaps), and up to 5 newly listed pages.
1.5 s between requests to a host. Nothing private is claimed (no traffic, no rankings without a data source).
"""
from __future__ import annotations

import gzip
import re
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone
from urllib.parse import urlparse

from sqlalchemy.orm import Session

from ...services import relevance
from .. import net, platform
from ..checks.audit import page_facts
from ..findings import New, fingerprint, record
from ..models import Competitor, Snapshot, now

MAX_URLS = 3000
SERVICE_WORDS = re.compile(r"/(services?|pricing|prices?|packages?|tours?|book(ing)?|locations?|areas?|near|offers?|deals?)\b", re.I)


def norm_domain(d: str) -> str:
    d = (d or "").strip().lower()
    d = re.sub(r"^https?://", "", d).split("/")[0]
    return d[4:] if d.startswith("www.") else d


def sync_from_platform(db: Session) -> int:
    """Competitors users already saved in their projects are monitored too (read from the platform)."""
    added = 0
    known = {d for (d,) in db.query(Competitor.domain)}
    for c in platform.platform_competitors():
        dom = norm_domain(c["domain"])
        if not dom or "." not in dom or dom in known:
            continue
        known.add(dom)
        db.add(Competitor(domain=dom, label=dom, tier="secondary", our_domain=norm_domain(c.get("website_url") or ""),
                          source="platform"))
        added += 1
    db.commit()
    return added


def _schema_types(html: str) -> list[str]:
    return sorted(set(re.findall(r'"@type"\s*:\s*"([A-Za-z]+)"', html)))[:20]


def _sitemap_urls(base: str) -> tuple[list[str], str]:
    seen, queue, urls = set(), [base + "/sitemap.xml"], []
    r = net.get(base + "/robots.txt", "Competitor sites")
    if r is not None:
        queue = [m.strip() for m in re.findall(r"(?im)^sitemap:\s*(\S+)", r.text)][:3] or queue
    note = ""
    while queue and len(seen) < 5 and len(urls) < MAX_URLS:
        sm = queue.pop(0)
        if sm in seen:
            continue
        seen.add(sm)
        r = net.get(sm, "Competitor sites", respect_robots=True)
        if r is None:
            note = note or f"sitemap not readable: {sm}"
            continue
        body = r.content
        if sm.endswith(".gz"):
            try:
                body = gzip.decompress(body)
            except OSError:
                continue
        if b"<!ENTITY" in body[:5000]:
            continue
        try:
            root = ET.fromstring(body)
        except ET.ParseError:
            note = note or f"sitemap not valid XML: {sm}"
            continue
        locs = [e.text.strip() for e in root.iter() if e.tag.endswith("loc") and e.text]
        if root.tag.endswith("sitemapindex"):
            queue += locs[:4]
        else:
            urls += locs[: MAX_URLS - len(urls)]
    return sorted(set(urls)), note


def snapshot(domain: str) -> dict:
    base = f"https://{domain}"
    if not net.allowed(base + "/"):
        return {"error": "robots.txt does not allow our reader on this site; it is not monitored."}
    r = net.get(base + "/", "Competitor sites", respect_robots=True)
    if r is None:
        r = net.get(f"https://www.{domain}/", "Competitor sites", respect_robots=True)
        if r is None:
            return {"error": "home page not reachable (or the site refuses automated readers)"}
        base = f"https://www.{domain}"
    html = r.text
    home = page_facts(html)
    home.update({"status": r.status_code, "final_url": str(r.url), "schema_types": _schema_types(html),
                 "internal_links": len(set(re.findall(r'href="(/[^"#?]*)', html))), "bytes": len(r.content)})
    urls, note = _sitemap_urls(base)
    return {"home": home, "urls": urls, "note": note, "base": base}


def _place_words(url: str) -> list[str]:
    path = urlparse(url).path.replace("-", " ").replace("/", " ").replace("_", " ")
    return [n for n, _ in relevance.find_places(path)] if relevance.available() else []


def check(db: Session, comp: Competitor) -> dict:
    snap = snapshot(comp.domain)
    comp.last_checked = now()
    if "error" in snap:
        comp.last_status = snap["error"][:300]
        db.commit()
        return {"domain": comp.domain, "error": snap["error"]}
    prev = db.query(Snapshot).filter(Snapshot.domain == comp.domain).order_by(Snapshot.id.desc()).first()
    new_urls = sorted(set(snap["urls"]) - set(prev.urls)) if prev else []
    removed = sorted(set(prev.urls) - set(snap["urls"])) if prev else []
    pages = {}
    for u in new_urls[:5]:
        r = net.get(u, "Competitor sites", respect_robots=True)
        if r is not None and "html" in r.headers.get("content-type", ""):
            f = page_facts(r.text)
            pages[u] = {"title": f["title"], "h1": f["h1"][:2], "description": (f["meta_description"] or "")[:200]}
    db.add(Snapshot(domain=comp.domain, home=snap["home"], urls=snap["urls"], pages=pages,
                    notes=[snap["note"]] if snap["note"] else []))
    comp.last_status = f"ok: {len(snap['urls'])} sitemap URLs" + (f"; {snap['note']}" if snap["note"] else "")
    out = {"domain": comp.domain, "urls": len(snap["urls"]), "new": len(new_urls), "removed": len(removed), "findings": 0}
    if not prev:
        db.commit()
        return out  # first snapshot is the baseline

    ours: list[str] = []
    if comp.our_domain:
        for p in platform.projects():
            if norm_domain(p.get("website_url") or "") == comp.our_domain:
                ours = platform.crawled_urls(p["id"])
                break
    ours_text = " ".join(ours).lower().replace("-", " ")
    src = [{"url": f"https://{comp.domain}/", "title": comp.domain, "published": None}]

    def find(**kw):
        row, is_new = record(db, New(category="competitor", basis="measured", sources=src, **kw))
        out["findings"] += int(is_new)

    loc_pages = [u for u in new_urls if _place_words(u) or SERVICE_WORDS.search(urlparse(u).path)]
    if loc_pages:
        gaps = [u for u in loc_pages if not any(p in ours_text for p in _place_words(u))] if ours else []
        find(key=f"{comp.domain}|newpages|{','.join(loc_pages[:20])}", module="Local SEO, Content writing",
             title=f"{comp.domain} published {len(loc_pages)} new service or location page(s)",
             finding=f"New in their sitemap since {prev.taken_at.date()}: " + ", ".join(loc_pages[:8]),
             evidence={"new_pages": loc_pages[:30], "titles": {u: pages[u]["title"] for u in pages if u in loc_pages},
                       "pages_we_lack": gaps[:20]},
             problem="Dedicated service/location pages can match local searches better than a general page.",
             impact=("Our crawled pages do not mention: " + ", ".join(sorted({p for u in gaps for p in _place_words(u)})[:8])
                     if gaps else "Compare with our own pages; no crawl of our site was found to compare." if not ours
                     else "We appear to have matching pages."),
             recommendation="Evaluate whether a genuinely useful page for the same service/area fits our strategy. "
                            "Do not copy their text.",
             guidance="Check search demand for the place, write original details (prices, routes, real photos), link it "
                      "from the main service page.",
             verification="After publishing, watch impressions for the place keywords in Search Console.",
             priority="P2" if gaps or not ours else "P3", confidence=75,
             confidence_note="New URLs are measured from their sitemap; ‘service/location’ is inferred from the URL.")
    elif len(new_urls) >= 5:
        find(key=f"{comp.domain}|bulk|{len(snap['urls'])}|{prev.id}", module="Content writing",
             title=f"{comp.domain} added {len(new_urls)} pages",
             finding="New URLs in their sitemap: " + ", ".join(new_urls[:8]),
             evidence={"new_pages": new_urls[:40], "titles": {u: v["title"] for u, v in pages.items()}},
             recommendation="Skim the new pages for topics we do not cover yet.",
             priority="P3", confidence=80, confidence_note="Measured from their sitemap.")
    if len(removed) >= 10:
        find(key=f"{comp.domain}|removed|{len(removed)}|{prev.id}", module="Competitor analysis",
             title=f"{comp.domain} removed {len(removed)} pages from its sitemap",
             finding="Removed URLs include: " + ", ".join(removed[:8]), evidence={"removed": removed[:40]},
             recommendation="If these pages ranked for keywords we target, there may be an opening.",
             priority="P3", confidence=70, confidence_note="Sitemap changes can also be a sitemap rebuild, not deletions.")
    a, b = prev.home or {}, snap["home"]
    changes = {k: {"before": a.get(k), "after": b.get(k)} for k in ("title", "meta_description", "h1", "schema_types")
               if a.get(k) != b.get(k)}
    if changes:
        find(key=f"{comp.domain}|home|{fingerprint(repr(sorted((k, str(v)) for k, v in changes.items())))}", module="On-page SEO",
             title=f"{comp.domain} changed its home page " + ", ".join(changes),
             finding="; ".join(f"{k}: “{str(v['before'])[:80]}” → “{str(v['after'])[:80]}”" for k, v in changes.items()),
             evidence=changes, recommendation="Note the new positioning or markup; consider whether ours is clearer.",
             priority="P3", confidence=90, confidence_note="Measured on their public home page.")
    db.commit()
    return out


def run_due(db: Session, min_hours: int = 20, limit: int = 6) -> dict:
    sync_from_platform(db)
    cutoff = datetime.now(timezone.utc) - timedelta(hours=min_hours)
    comps = [c for c in db.query(Competitor).filter(Competitor.enabled.is_(True), Competitor.tier != "own").all()
             if not c.last_checked or (c.last_checked if c.last_checked.tzinfo else c.last_checked.replace(tzinfo=timezone.utc)) < cutoff]
    comps.sort(key=lambda c: (c.tier != "primary", c.last_checked or datetime.min.replace(tzinfo=timezone.utc)))
    res = [check(db, c) for c in comps[:limit]]
    return {"checked": len(res), "results": res}
