"""Google Search and industry updates from official feeds (and one third-party news source, labelled as such).

Sources were checked to answer automated readers. Search Engine Land and Search Engine Journal refuse automated
readers (bot check / 403), so they are listed as unavailable rather than worked around.
"""
from __future__ import annotations

import re
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from html import unescape

from sqlalchemy.orm import Session

from .. import net
from ..findings import New, record
from ..models import SourceItem

FEEDS = [
    # name, url, kind, official, parser
    ("Google Search Central Blog", "https://developers.google.com/search/blog/feed.xml", "google", True, "rss"),
    ("Search Central documentation updates", "https://developers.google.com/search/updates/search_docs_updates.rss",
     "google", True, "rss"),
    ("Google Search Status Dashboard", "https://status.search.google.com/incidents.json", "google", True, "incidents"),
    ("Chrome for Developers blog", "https://developer.chrome.com/static/blog/feed.xml", "google", True, "rss"),
    ("web.dev blog", "https://web.dev/static/blog/feed.xml", "google", True, "rss"),
    ("Bing Webmaster blog", "https://blogs.bing.com/webmaster/feed", "industry", True, "rss"),
    ("Search Engine Roundtable", "https://www.seroundtable.com/index.rdf", "industry", False, "rss"),
]
UNAVAILABLE = [
    ("Search Engine Land", "https://searchengineland.com/feed", "refuses automated readers (bot check)"),
    ("Search Engine Journal", "https://www.searchenginejournal.com/feed/", "refuses automated readers (HTTP 403)"),
]

# topic words -> affected platform modules
MODULE_RULES = [
    (r"core update|ranking system|ranking update|helpful content|reviews update", ["SEO strategy", "Content writing", "Keyword research"]),
    (r"spam|scaled content|site reputation|expired domain|link spam|cloaking", ["Content writing", "Backlinks"]),
    (r"structured data|schema|rich result|markup|json-ld", ["Schema generation", "Content writing", "Website audit"]),
    (r"ai mode|ai overview|ai feature|generative|gemini|llm|ai optimi", ["AI visibility", "Content writing"]),
    (r"crawl|googlebot|robots|indexing|index(ed|ing)? |sitemap|canonical|noindex|render", ["Website audit", "Site monitoring"]),
    (r"core web vitals|\binp\b|\blcp\b|\bcls\b|page experience|lighthouse|pagespeed|performance", ["Website audit", "PageSpeed"]),
    (r"search console|url inspection|search analytics", ["Search Console connection", "Keyword research"]),
    (r"local|business profile|maps|merchant|reviews", ["Local SEO", "Google Business Profile"]),
    (r"image|video|discover|news", ["Content writing", "Website audit"]),
    (r"title link|snippet|meta description|favicon|site name|breadcrumb", ["On-page SEO", "Content writing"]),
    (r"hreflang|international|language", ["Website audit", "Keyword research"]),
    (r"bing|indexnow|copilot", ["Website audit", "AI visibility"]),
]


def modules_for(text: str) -> list[str]:
    t = (text or "").lower()
    out: list[str] = []
    for rx, mods in MODULE_RULES:
        if re.search(rx, t):
            out += [m for m in mods if m not in out]
    return out


def _clean(html: str, n: int = 600) -> str:
    t = unescape(re.sub(r"<[^>]+>", " ", html or ""))
    return re.sub(r"\s+", " ", t).strip()[:n]


def _date(s: str | None) -> datetime | None:
    if not s:
        return None
    try:
        d = parsedate_to_datetime(s)
    except (TypeError, ValueError):
        try:
            d = datetime.fromisoformat(s.strip().replace("Z", "+00:00"))
        except ValueError:
            return None
    return d if d.tzinfo else d.replace(tzinfo=timezone.utc)


def parse_rss(xml: str) -> list[dict]:
    if "<!ENTITY" in xml[:5000]:  # refuse entity tricks in untrusted XML
        return []
    root = ET.fromstring(xml)
    items = []
    for it in root.iter():
        tag = it.tag.split("}")[-1]
        if tag not in ("item", "entry"):
            continue
        f = {c.tag.split("}")[-1]: c for c in it}
        link = f.get("link")
        href = (link.get("href") if link is not None and link.get("href") else (link.text if link is not None else "")) or ""
        title = (f["title"].text if "title" in f and f["title"].text else "").strip()
        summary = ""
        for k in ("description", "summary", "content", "encoded"):
            if k in f and (f[k].text or "").strip():
                summary = f[k].text
                break
        date = None
        for k in ("pubDate", "published", "updated", "date"):
            if k in f and f[k].text:
                date = _date(f[k].text)
                break
        guid = (f["guid"].text if "guid" in f and f["guid"].text else "") or (f["id"].text if "id" in f and f["id"].text else "")
        items.append({"key": (guid or href or title)[:400], "title": unescape(title)[:500], "url": href.strip()[:1000],
                      "summary": _clean(summary), "published": date})
    return items


def parse_incidents(data: list) -> list[dict]:
    out = []
    for x in data or []:
        upd = (x.get("most_recent_update") or {}).get("text") or ""
        out.append({"key": x.get("id", ""), "title": x.get("external_desc", "")[:500],
                    "url": "https://status.search.google.com/" + (x.get("uri") or ""), "summary": _clean(upd),
                    "published": _date(x.get("begin") or x.get("created")),
                    "data": {"service": x.get("service_name"), "severity": x.get("severity"), "end": x.get("end"),
                             "status_impact": x.get("status_impact")}})
    return out


def _priority(name: str, official: bool, title: str, mods: list[str]) -> str:
    t = title.lower()
    if official and re.search(r"core update|spam update|ranking", t):
        return "P1"
    if name == "Google Search Status Dashboard":
        return "P1" if "rank" in t or "update" in t else "P2"
    if official and mods:
        return "P2"
    return "P3"


def collect(db: Session, names: set[str] | None = None, first_run_limit: int = 3) -> dict:
    """Read each feed; new items become source items and findings. On a source's first read only the latest
    `first_run_limit` items become findings (older ones are stored as history)."""
    stats = {"new": 0, "findings": 0, "failed": []}
    for name, url, kind, official, parser in FEEDS:
        if names and name not in names:
            continue
        r = net.get(url, name, timeout=25)
        if r is None:
            stats["failed"].append(name)
            continue
        try:
            items = parse_incidents(r.json()) if parser == "incidents" else parse_rss(r.text)
        except (ValueError, ET.ParseError) as e:
            net.note(name, False, "parse", str(e)[:200])
            stats["failed"].append(name)
            continue
        known = {k for (k,) in db.query(SourceItem.item_key).filter(SourceItem.source == name)}
        first = not known
        items.sort(key=lambda i: i["published"] or datetime.min.replace(tzinfo=timezone.utc), reverse=True)
        for i, it in enumerate(items):
            if not it["key"] or it["key"] in known:
                continue
            mods = modules_for(it["title"] + " " + it["summary"])
            db.add(SourceItem(source=name, item_key=it["key"], kind=kind, official=official, title=it["title"],
                              url=it["url"], summary=it["summary"], published_at=it["published"], modules=mods,
                              data=it.get("data") or {}))
            stats["new"] += 1
            if first and i >= first_run_limit:
                continue
            pri = _priority(name, official, it["title"], mods)
            status = "Official source" if official else "Third-party report (not an official Google statement)"
            record(db, New(
                key=f"{name}|{it['key']}", category=kind, module=", ".join(mods[:3]), title=it["title"] or name,
                finding=f"{name}: {it['title']}. {it['summary'][:400]}",
                problem=("This changes how Google describes or runs Search; features that rely on the old behaviour may "
                         "give outdated advice." if official else "Industry report; treat as unconfirmed until Google "
                         "documents it."),
                impact=("Could affect: " + ", ".join(mods)) if mods else "No platform module matched the topic words.",
                recommendation=(f"Read the source and check the {', '.join(mods[:3])} module(s) against it."
                                if mods else "Read for awareness; no module change suggested."),
                guidance="Compare the module's rules, prompts and checks with the update; update help texts that quote "
                         "the old guidance. Record the decision here (accept / reject / defer).",
                verification="After a change, rerun the affected module on a known project and compare outputs.",
                priority=pri, confidence=90 if official else 50,
                confidence_note=f"{status}. Affected modules are matched by topic words, not checked against the code.",
                basis="official" if official else "third_party",
                sources=[{"url": it["url"], "title": it["title"], "published": it["published"].isoformat() if it["published"] else None,
                          "source": name}],
                published_at=it["published"]))
            stats["findings"] += 1
        db.commit()
    return stats
