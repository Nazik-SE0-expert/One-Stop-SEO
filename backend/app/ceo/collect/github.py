"""GitHub research through the official REST API: relevant repositories and releases of tools the platform uses.

Only metadata is read (name, description, licence, stars, last push, releases). No code is downloaded or run.
Without GITHUB_TOKEN the API allows 60 requests an hour (search: 10 a minute); each run uses about 12.
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

from sqlalchemy.orm import Session

from ...config import settings
from .. import net
from ..findings import New, record
from ..models import SourceItem

API = "https://api.github.com"
QUERIES = [
    ("technical seo audit crawler", ["Website audit"]),
    ("keyword clustering seo", ["Keyword research"]),
    ("serp analysis", ["Keyword research", "Competitor analysis"]),
    ("schema.org structured data validator", ["Schema generation", "Website audit"]),
    ("local seo", ["Local SEO"]),
    ("content quality readability seo", ["Content writing"]),
    ("llms.txt", ["AI visibility"]),
]
# tools the platform already uses: new releases may matter
WATCH = [
    ("GoogleChrome/lighthouse", ["Website audit", "PageSpeed"]),
    ("scrapy/scrapy", ["Website audit"]),
    ("microsoft/playwright-python", ["Website audit"]),
    ("UKPLab/sentence-transformers", ["Keyword research"]),
    ("fastapi/fastapi", ["Platform"]),
    ("vercel/next.js", ["Platform"]),
]
PERMISSIVE = {"mit", "apache-2.0", "bsd-2-clause", "bsd-3-clause", "isc", "0bsd", "unlicense", "mpl-2.0"}
COPYLEFT = {"gpl-2.0", "gpl-3.0", "agpl-3.0", "lgpl-2.1", "lgpl-3.0"}


def _headers() -> dict:
    h = {"Accept": "application/vnd.github+json", "X-GitHub-Api-Version": "2022-11-28"}
    if settings.github_token:
        h["Authorization"] = f"Bearer {settings.github_token}"
    return h


def _dt(s: str | None) -> datetime | None:
    return datetime.fromisoformat(s.replace("Z", "+00:00")) if s else None


def licence_note(spdx: str | None) -> tuple[str, str]:
    s = (spdx or "").lower()
    if s in PERMISSIVE:
        return "permissive", f"{spdx}: can be used in a commercial product with attribution."
    if s in COPYLEFT:
        return "copyleft", f"{spdx}: using its code can oblige you to publish your own code; check before integrating."
    if not s or s == "noassertion":
        return "none", "No licence stated: by default you have no right to reuse the code."
    return "other", f"{spdx}: read the licence before reuse."


def collect(db: Session, per_query: int = 5) -> dict:
    stats = {"repos": 0, "releases": 0, "findings": 0, "failed": []}
    since = (datetime.now(timezone.utc) - timedelta(days=180)).date().isoformat()
    for q, mods in QUERIES:
        r = net.get(f"{API}/search/repositories?q={q.replace(' ', '+')}+pushed:>{since}+archived:false"
                    f"&sort=stars&order=desc&per_page={per_query}", "GitHub API", headers=_headers())
        if r is None:
            stats["failed"].append(q)
            continue
        for repo in r.json().get("items", []):
            key = repo["full_name"]
            if db.query(SourceItem.id).filter(SourceItem.source == "GitHub repositories", SourceItem.item_key == key).first():
                continue
            spdx = (repo.get("license") or {}).get("spdx_id")
            kind, lnote = licence_note(spdx)
            pushed = _dt(repo.get("pushed_at"))
            db.add(SourceItem(source="GitHub repositories", item_key=key, kind="github", official=False,
                              title=key, url=repo.get("html_url", ""), summary=(repo.get("description") or "")[:600],
                              published_at=pushed, modules=mods,
                              data={"stars": repo.get("stargazers_count"), "licence": spdx, "licence_kind": kind,
                                    "language": repo.get("language"), "topics": repo.get("topics", [])[:10],
                                    "query": q, "open_issues": repo.get("open_issues_count")}))
            stats["repos"] += 1
            if (repo.get("stargazers_count") or 0) >= 200 and kind != "none":
                record(db, New(
                    key=f"repo|{key}", category="github", module=", ".join(mods), title=f"Open-source project: {key}",
                    finding=f"{key} ({repo.get('stargazers_count')} stars, {repo.get('language') or 'n/a'}): "
                            f"{(repo.get('description') or '')[:300]}",
                    problem="", impact=f"Could inform the {', '.join(mods)} module(s).",
                    recommendation=f"Read its documentation and compare its approach with ours for “{q}”. "
                                   "Do not copy code without checking the licence.",
                    guidance=f"Licence: {lnote} Last activity: {pushed.date() if pushed else 'unknown'}. "
                             "Review its dependencies and security advisories before any use; never run it unreviewed.",
                    expected_benefit="Ideas or a maintained library instead of in-house code.",
                    verification="Prototype on a copy, compare outputs on the same inputs, check licence compatibility.",
                    difficulty="medium", priority="P3", confidence=55,
                    confidence_note="Relevance comes from a keyword search and star count, not from reading the code.",
                    basis="third_party", sources=[{"url": repo.get("html_url"), "title": key, "published": repo.get("pushed_at")}],
                    published_at=pushed))
                stats["findings"] += 1
        db.commit()
    for full, mods in WATCH:
        r = net.get(f"{API}/repos/{full}/releases?per_page=3", "GitHub API", headers=_headers())
        if r is None:
            stats["failed"].append(full)
            continue
        rels = [x for x in r.json() if not x.get("draft")]
        known_any = db.query(SourceItem.id).filter(SourceItem.source == "GitHub releases",
                                                   SourceItem.item_key.like(f"{full}@%")).first()
        for rel in rels:
            key = f"{full}@{rel.get('tag_name')}"
            if db.query(SourceItem.id).filter(SourceItem.source == "GitHub releases", SourceItem.item_key == key).first():
                continue
            pub = _dt(rel.get("published_at"))
            db.add(SourceItem(source="GitHub releases", item_key=key, kind="github", official=True,
                              title=f"{full} {rel.get('tag_name')}", url=rel.get("html_url", ""),
                              summary=(rel.get("body") or "")[:600], published_at=pub, modules=mods,
                              data={"prerelease": rel.get("prerelease")}))
            stats["releases"] += 1
            if known_any and not rel.get("prerelease"):  # first read stores history only
                record(db, New(
                    key=f"release|{key}", category="github", module=", ".join(mods),
                    title=f"New release: {full} {rel.get('tag_name')}",
                    finding=f"{full} published {rel.get('tag_name')} ({pub.date() if pub else 'date unknown'}). "
                            "The platform uses this project.",
                    impact=f"May change behaviour of: {', '.join(mods)}.",
                    recommendation="Read the release notes for breaking changes and security fixes before upgrading.",
                    guidance="Upgrade on a branch, run the test suite, then compare a known audit or research run.",
                    verification="Tests pass and outputs on a reference project match or improve.",
                    difficulty="low", priority="P3", confidence=95, confidence_note="Official release record.",
                    basis="official", sources=[{"url": rel.get("html_url"), "title": key,
                                                "published": rel.get("published_at")}], published_at=pub))
                stats["findings"] += 1
        db.commit()
    return stats
