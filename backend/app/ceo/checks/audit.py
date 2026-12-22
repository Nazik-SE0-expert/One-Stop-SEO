"""Checks of a website audit run: incomplete crawls, and a cross-check of one page against a fresh fetch."""
from __future__ import annotations

import re
from html.parser import HTMLParser


def evaluate_summary(s: dict) -> dict:
    issues = []

    def add(code, severity, title, detail, **ev):
        issues.append({"code": code, "severity": severity, "title": title, "detail": detail, "evidence": ev})

    pages = s.get("pages_crawled") or 0
    if pages == 0:
        add("no_pages", "high", "Audit measured no pages", f"Stop reason: {s.get('stop_reason') or 'not recorded'}.")
    if s.get("crawl_complete") is False and pages:
        add("incomplete", "low", "Crawl stopped before the end",
            f"{pages} pages crawled; stop reason: {s.get('stop_reason') or 'not recorded'}. Scores cover only these pages.")
    if (s.get("checks_not_finished") or 0) > 0:
        add("checks_unfinished", "medium", "Some checks did not finish",
            f"{s['checks_not_finished']} checks ran out of time; issues may be missing from the report.")
    rl = s.get("not_checked_rate_limited") or {}
    if any(rl.values()) if isinstance(rl, dict) else False:
        add("rate_limited", "low", "Links not checked (rate limited)", str(rl)[:200])
    if pages and s.get("health_score") is not None and (s.get("issues_total") or 0) == 0 and pages < 3:
        add("score_on_tiny_sample", "medium", "Health score from very few pages",
            f"A score of {s['health_score']} from {pages} page(s) is not representative.")
    weights = {"high": 25, "medium": 10, "low": 3}
    return {"score": max(0, 100 - sum(weights[i["severity"]] for i in issues)), "issues": issues,
            "metrics": {"pages": pages, "health_score": s.get("health_score"), "issues_total": s.get("issues_total")}}


class _Head(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.title, self.desc, self.canonical, self.robots, self.h1 = "", None, None, "", []
        self._in_title = self._in_h1 = False

    def handle_starttag(self, tag, attrs):
        a = {k.lower(): (v or "") for k, v in attrs}
        if tag == "title":
            self._in_title = True
        elif tag == "h1":
            self._in_h1 = True
            self.h1.append("")
        elif tag == "meta" and a.get("name", "").lower() == "description":
            self.desc = a.get("content", "")
        elif tag == "meta" and a.get("name", "").lower() == "robots":
            self.robots = a.get("content", "").lower()
        elif tag == "link" and "canonical" in a.get("rel", "").lower():
            self.canonical = a.get("href", "")

    def handle_endtag(self, tag):
        if tag == "title":
            self._in_title = False
        elif tag == "h1":
            self._in_h1 = False

    def handle_data(self, data):
        if self._in_title:
            self.title += data
        if self._in_h1 and self.h1:
            self.h1[-1] += data


def page_facts(html: str) -> dict:
    p = _Head()
    try:
        p.feed(html[:600000])
    except Exception:  # noqa: BLE001 - malformed HTML: use what was parsed
        pass
    return {"title": re.sub(r"\s+", " ", p.title).strip(), "meta_description": p.desc, "canonical": p.canonical,
            "noindex": "noindex" in p.robots, "h1": [re.sub(r"\s+", " ", h).strip() for h in p.h1 if h.strip()]}


def _none(v):
    return None if v in (None, "", "None") else v


def compare(stored: dict, fresh: dict, status_code: int) -> list[dict]:
    """Differences between what the audit stored for a page and a fresh fetch now (both measured)."""
    out = []
    d = stored.get("data") or {}

    def add(field, audit_v, now_v, note):
        out.append({"field": field, "audit": audit_v, "now": now_v, "note": note})

    if str(d.get("status_code") or stored.get("status_code")) != str(status_code):
        add("status", d.get("status_code") or stored.get("status_code"), status_code, "HTTP status differs")
    a_title, n_title = _none(d.get("title")), _none(fresh["title"])
    if bool(a_title) != bool(n_title):
        add("title", a_title, n_title, "title presence differs")
    a_desc, n_desc = _none(d.get("meta_description")), _none(fresh["meta_description"])
    if bool(a_desc) != bool(n_desc):
        add("meta_description", a_desc, n_desc, "meta description presence differs")
    a_h1 = d.get("h1") or []
    if isinstance(a_h1, str):
        a_h1 = [a_h1]
    if bool(a_h1) != bool(fresh["h1"]):
        add("h1", a_h1, fresh["h1"], "H1 presence differs")
    a_can, n_can = _none(d.get("canonical")), _none(fresh["canonical"])
    if bool(a_can) != bool(n_can):
        add("canonical", a_can, n_can, "canonical presence differs")
    a_noidx = "noindex" in str(d.get("meta_robots") or "").lower()
    if a_noidx != fresh["noindex"]:
        add("noindex", a_noidx, fresh["noindex"], "noindex differs")
    return out
