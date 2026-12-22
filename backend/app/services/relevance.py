"""Keeps keyword research on what the user asked for: their service area and their business.

Google Autocomplete returns suggestions from the whole world for an English phrase (asking it for the United States
barely changes "desert safari j..."), so research for a Dubai safari company used to be full of Jaisalmer, Egypt and
Pokemon. This module works out the service area from what the user gave us and sorts every keyword:

  service area  1. the City / area field;  2. otherwise the places the user's own website talks about.
                The target country is where the searchers are (the audience), not the service area.
  in_area       the keyword names a place in the service area, or the area's country
  nearby        the keyword names another place in the same country (kept, flagged)
  none          the keyword names no place (kept)
  other_location the keyword names only places outside the area's country (hidden, listed with the reason)
  off_topic     downloads, games, jobs, captions, news, other languages... (hidden, listed with the reason)

Places are recognised with GeoNames (CC BY 4.0) names: cities over 15,000 people, regions and countries
(app/data/places.json.gz, built by scripts/build_places.py). Every decision is a rule and is labelled heuristic.
"""
from __future__ import annotations

import gzip
import json
import re
from collections import Counter
from pathlib import Path

DATA = Path(__file__).resolve().parents[1] / "data" / "places.json.gz"
_db: dict | None = None

OFF_TOPIC = [
    (r"\b(mp3|mp4|download|ringtone|song|songs|lyrics|music|video song|movie|film|trailer|wallpaper|wallpapers|png|clipart|"
     r"drawing|coloring|colouring|emoji|logo|icon|gif|meme|memes|captions?|quotes?|shayari|poem|essay|images|pics|pictures|ootd|inspo)\b",
     "media, images or captions, not a customer search"),
    (r"\b(game|games|pokemon|minecraft|roblox|gta|walkthrough|cheats?|apk)\b", "a game, not the service"),
    (r"\b(jobs?|vacanc(y|ies)|salary|salaries|hiring|recruitment|career|careers|internship|cv|resume)\b",
     "job seekers, not customers"),
    (r"\b(license|licence|licensing|permit renewal|license renewal|trade license)\b", "business licensing, not customers"),
    (r"\b(accident|accidents|died|death|killed|crash|news|yesterday|today news|viral)\b", "news, not a customer search"),
    (r"\b(meaning|meaning in|translation|synonym|antonym|definition|in hindi|in urdu|in arabic)\b", "word meaning"),
    (r"\b(kya|hai|kaha|kahan|kaise|kitna|mein|ka|ki|ke liye|wala|par)\b", "written in Hindi/Urdu (search language is English)"),
]

GENERIC_WORDS = {"desert", "safari", "safaris", "tour", "tours", "trip", "trips", "price", "prices", "best", "near", "me",
                 "the", "and", "for", "with", "from", "in", "to", "of", "a", "an", "is", "what", "how", "where", "which"}


def _load() -> dict:
    global _db
    if _db is None:
        try:
            with gzip.open(DATA, "rt", encoding="utf-8") as fh:
                _db = json.load(fh)
        except OSError:
            _db = {"places": {}, "countries": {}, "regions": {}}
    return _db


def available() -> bool:
    return bool(_load()["places"])


def _norm(s: str) -> str:
    return " ".join(re.sub(r"[^a-z0-9 ]+", " ", s.lower().replace("-", " ").replace("'", "")).split())


def find_places(text: str, max_words: int = 4) -> list[tuple[str, list]]:
    """Place names in the text, longest match first, non-overlapping: [(name, [[cc, kind, pop, admin], ...])]."""
    places = _load()["places"]
    toks = _norm(text).split()
    out, i = [], 0
    while i < len(toks):
        for n in range(min(max_words, len(toks) - i), 0, -1):
            name = " ".join(toks[i:i + n])
            if name in places:
                out.append((name, places[name]))
                i += n
                break
        else:
            i += 1
    return out


def _label(name: str, entries: list) -> str:
    db = _load()
    e = max(entries, key=lambda x: x[2])
    if e[1] == "country":
        return db["countries"].get(e[0], name.title())
    country = db["countries"].get(e[0], e[0])
    return f"{name.title()}, {country}"


def service_area(locations: list[str], site_pages: list[dict], audience_country: str) -> dict:
    """{source, places: [{name, label}], countries: [cc], admins: [code], note}. Empty places = unknown area."""
    db = _load()
    names = {v.lower(): k for k, v in db["countries"].items()}
    audience_cc = names.get(audience_country.strip().lower(), "")
    notes = []
    picked: list[tuple[str, list]] = []
    for loc in locations:
        found = find_places(loc)
        for name, entries in found:
            if all(e[1] == "country" for e in entries) and any(e[0] == audience_cc for e in entries):
                notes.append(f"'{loc}' is the target country, so it sets the audience, not a service area.")
                continue
            picked.append((name, entries))
        if not found and loc.strip():
            picked.append((_norm(loc), [["", "custom", 0, ""]]))
            notes.append(f"'{loc}' is not in the place list; keywords containing it are treated as in your area.")
    source = "your City / area field" if picked else ""
    if not picked and site_pages:
        counts: Counter = Counter()
        found_entries: dict[str, list] = {}
        for p in site_pages:
            heads = " ".join([p.get("title") or "", " ".join(p.get("h1") or []), " ".join(p.get("h2") or [])])
            text = heads + " " + heads + " " + (p.get("text") or p.get("text_sample") or "")[:20000]
            for name, entries in find_places(text):
                if any(e[1] in ("city", "region") for e in entries):
                    counts[name] += 1
                    found_entries[name] = entries
        if counts:
            by_cc: Counter = Counter()
            for name, n in counts.items():
                cc = max(found_entries[name], key=lambda e: e[2])[0]
                by_cc[cc] += n
            main_cc, main_n = by_cc.most_common(1)[0]
            keep_cc = {cc for cc, n in by_cc.items() if n >= 0.3 * main_n}
            for name, n in counts.most_common(12):
                ent = found_entries[name]
                if n >= 2 and any(e[0] in keep_cc for e in ent):
                    picked.append((name, [e for e in ent if e[0] in keep_cc]))
            if picked:
                source = "places your website mentions"
    countries = sorted({e[0] for _, ent in picked for e in ent if e[0]})
    admins = sorted({e[3] for _, ent in picked for e in ent if e[3]})
    if not picked:
        notes.append("No service area found (no City / area and no places on your website), so keywords are not "
                     "filtered by location.")
    return {"source": source, "places": [{"name": n, "label": _label(n, ent) if ent[0][0] else n.title()} for n, ent in picked],
            "countries": countries, "admins": admins, "audience_country": audience_country, "notes": notes}


def off_topic(keyword: str, business_words: set[str]) -> str:
    for rx, why in OFF_TOPIC:
        m = re.search(rx, keyword)
        if m and m.group(0) not in business_words:
            return why
    return ""


def classify(keyword: str, area: dict) -> dict:
    """{status, places: [labels]} for one keyword (see module docstring)."""
    found = find_places(keyword)
    custom = {p["name"] for p in area["places"]}
    labels = [_label(n, e) for n, e in found]
    if any(c and re.search(rf"\b{re.escape(c)}\b", keyword) for c in custom):
        return {"status": "in_area", "places": labels or [c.title() for c in custom if c in keyword]}
    if not found:
        return {"status": "none", "places": []}
    if not area["places"]:
        return {"status": "unknown_area", "places": labels}
    countries, admins = set(area["countries"]), set(area["admins"])
    best = "other_location"
    for _, entries in found:
        for cc, kind, _pop, admin in entries:
            if (admin and admin in admins) or (kind == "country" and cc in countries) or \
                    (kind == "region" and admin in admins):
                return {"status": "in_area", "places": labels}
            if cc in countries:
                best = "nearby"
    return {"status": best, "places": labels}


def business_words(seed: str, business_terms: list[str], site_pages: list[dict]) -> set[str]:
    words = set(_norm(seed).split())
    for t in business_terms:
        words |= set(_norm(t).split())
    for p in site_pages[:30]:
        words |= set(_norm(" ".join([p.get("title") or "", " ".join(p.get("h1") or [])])).split())
    return words


def sort_keywords(rows: list[dict], seed: str, area: dict, business_terms: list[str], site_pages: list[dict]) -> tuple[list[dict], list[dict], dict]:
    """Returns (kept rows with row['location'], excluded [{keyword, reason, places}], counts)."""
    biz = business_words(seed, business_terms, site_pages)
    kept, excluded = [], []
    counts: Counter = Counter()
    for r in rows:
        k = r["keyword"]
        why = off_topic(k, biz)
        loc = classify(k, area)
        r["location"] = loc
        if why and k != seed:
            excluded.append({"keyword": k, "reason": f"Off-topic: {why}", "kind": "off_topic", "places": loc["places"]})
            counts["off_topic"] += 1
        elif loc["status"] == "other_location" and k != seed:
            excluded.append({"keyword": k, "reason": "Other location: " + ", ".join(loc["places"]), "kind": "other_location",
                             "places": loc["places"]})
            counts["other_location"] += 1
        else:
            kept.append(r)
            counts[loc["status"]] += 1
    return kept, excluded, dict(counts)


def expansion_queries(seed: str, area: dict, max_places: int = 3) -> list[str]:
    """Extra autocomplete prefixes for the service area: '{seed} {place}' (+ a-z for the main place)."""
    seed_n = _norm(seed)
    out = []
    for i, p in enumerate(area["places"][:max_places]):
        if p["name"] in seed_n:
            continue
        base = f"{seed_n} {p['name']}"
        out.append(base)
        if i == 0:
            out += [f"{base} {c}" for c in "abcdefghijklmnopqrstuvwxyz"]
    return out


def read_site(domain: str, max_pages: int = 6, time_budget: float = 25.0) -> tuple[list[dict], str]:
    """A short, polite read of the user's own website (robots.txt obeyed, real User-Agent) when no Website Audit is
    saved: homepage plus a few linked pages. Returns (pages, error)."""
    from .crawler import Crawler
    url = domain if domain.startswith("http") else f"https://{domain}"
    c = Crawler(max_pages=max_pages, check_links=False, time_budget=time_budget)
    try:
        res = c.crawl(url)
    except Exception as e:  # noqa: BLE001
        return [], str(e)[:200]
    finally:
        c.close()
    pages = [{"url": p.url, "title": p.title, "h1": p.h1, "h2": p.h2[:20], "text": p.text[:20000]}
             for p in res.pages if p.status_code == 200 and not p.block_reason]
    return pages, ("" if pages else (res.block_reason or res.stop_reason or "no pages could be read"))
