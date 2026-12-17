"""Local SEO: NAP consistency, LocalBusiness schema, location pages, nearby competitors (OpenStreetMap) and a
Google Business Profile audit.

Data honesty:
  * NAP, schema and location pages are measured from the crawl.
  * Competitors come from OpenStreetMap (community data, ODbL): coverage varies by city and it holds no ratings or
    rankings. It is a list of nearby businesses, not a Google Maps ranking.
  * The Business Profile audit scores what the owner typed in (Google gives no free read API to third parties for
    profiles you don't manage). Its score is a project-defined checklist share, labelled heuristic.
  * Nothing is changed on Google: suggestions are copied by the owner (GBP API access needs Google's approval).
"""
from __future__ import annotations

import json
import math
import re
import time
from collections import Counter
from datetime import datetime, timezone
from urllib.parse import urlparse

import httpx

UA = "OneStopSEO/1.0 (open-source local SEO research tool)"
# Public instances listed on the OSM wiki. Only the category words and map coordinates are sent.
OVERPASS = ["https://overpass-api.de/api/interpreter", "https://overpass.private.coffee/api/interpreter",
            "https://overpass.kumi.systems/api/interpreter", "https://maps.mail.ru/osm/tools/overpass/api/interpreter"]
NOMINATIM = "https://nominatim.openstreetmap.org/search"
_OSM_CACHE: dict[tuple, tuple[float, dict]] = {}  # successful map searches, kept for a few hours
OSM_CACHE_SECONDS = 6 * 3600


# ------------------------------------------------------------------ NAP
def phone_key(phone: str) -> str:
    """Compare phones by their last 9 digits, so +971 4 123 4567 and 04-1234567 count as one number."""
    d = re.sub(r"\D", "", phone or "")
    return d[-9:] if len(d) >= 7 else ""


def _norm(s: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", (s or "").lower()).strip()


def address_text(addr: dict | None) -> str:
    if not addr:
        return ""
    if "text" in addr:
        return addr["text"]
    return ", ".join(addr[k] for k in ("streetAddress", "addressLocality", "addressRegion", "postalCode", "addressCountry")
                     if addr.get(k))


def nap_consistency(pages: list[dict], business_name: str = "", gbp: dict | None = None) -> dict:
    """Which phones, names and addresses the site shows, on how many pages, and where they disagree."""
    phones, shown = Counter(), {}
    names, addrs = Counter(), Counter()
    # Text matches can run into the next number ("+971 54 589 4902 499"): fold a number into a shorter one it starts with.
    all_digits = sorted({re.sub(r"\D", "", x) for p in pages for x in p.get("phones") or []}, key=len)
    canon = {}
    for d in all_digits:
        canon[d] = next((canon[o] for o in all_digits if len(o) >= 9 and len(o) < len(d) and d.startswith(o)), d)

    def key(x):
        return phone_key(canon.get(re.sub(r"\D", "", x), x))

    for p in pages:
        for ph in set(key(x) for x in p.get("phones") or []):
            if ph:
                phones[ph] += 1
                shown.setdefault(ph, next(x for x in p["phones"] if key(x) == ph))
        lb = p.get("local_business") or {}
        if lb.get("name"):
            names[lb["name"].strip()] += 1
        if address_text(lb.get("address")):
            addrs[address_text(lb["address"])] += 1
    issues = []
    if not phones:
        issues.append({"severity": "high", "issue": "No phone number found on the site (tel: link, schema or +number).",
                       "fix": "Show your phone number as a clickable tel: link in the header or footer of every page."})
    elif len(phones) > 1:
        issues.append({"severity": "medium", "issue": f"{len(phones)} different phone numbers appear on the site.",
                       "fix": "Use one main number everywhere (site, Business Profile, directories) unless each is a "
                              "separate branch with its own page."})
    if not addrs:
        issues.append({"severity": "high", "issue": "No address found in LocalBusiness structured data.",
                       "fix": "Add LocalBusiness JSON-LD with your full address (the generator below builds it)."})
    elif len({_norm(a) for a in addrs}) > 1:
        issues.append({"severity": "medium", "issue": f"Structured data shows {len(addrs)} different addresses.",
                       "fix": "Make the address identical on every page, matching your Business Profile exactly."})
    if business_name and names and not any(_norm(business_name) == _norm(n) for n in names):
        issues.append({"severity": "low", "issue": f"Schema name ({names.most_common(1)[0][0]}) differs from the business name "
                                                   f"({business_name}).", "fix": "Use the exact same business name."})
    gbp_check = []
    if gbp:
        site_phones = set(phones)
        if gbp.get("phone"):
            ok = phone_key(gbp["phone"]) in site_phones
            gbp_check.append({"field": "Phone", "profile": gbp["phone"], "site": ", ".join(shown.values()) or "none", "match": ok})
        if gbp.get("address"):
            site_a = [a for a in addrs]
            ok = any(_norm(gbp["address"]) in _norm(a) or _norm(a) in _norm(gbp["address"]) for a in site_a) if site_a else False
            gbp_check.append({"field": "Address", "profile": gbp["address"], "site": "; ".join(site_a) or "none", "match": ok})
        if gbp.get("name"):
            ok = any(_norm(gbp["name"]) == _norm(n) for n in [business_name, *names] if n)
            gbp_check.append({"field": "Name", "profile": gbp["name"], "site": business_name or ", ".join(names) or "none",
                              "match": ok})
        for c in gbp_check:
            if not c["match"]:
                issues.append({"severity": "high", "issue": f"{c['field']} on your Business Profile ({c['profile']}) does not "
                                                            f"match the website ({c['site']}).",
                               "fix": f"Make the {c['field'].lower()} identical on the website and the Business Profile."})
    return {"phones": [{"phone": shown[k], "pages": n} for k, n in phones.most_common()],
            "names": [{"name": k, "pages": n} for k, n in names.most_common()],
            "addresses": [{"address": k, "pages": n} for k, n in addrs.most_common()],
            "profile_vs_site": gbp_check, "issues": issues, "pages_checked": len(pages)}


# ------------------------------------------------------------------ schema
SCHEMA_FIELDS = [  # (key in nap_from_jsonld output, label, required by Google?, why)
    ("name", "Business name", True, "Google needs it to match the business."),
    ("address", "Full address", True, "Required for LocalBusiness rich results."),
    ("telephone", "Phone", False, "Recommended; should match your Business Profile."),
    ("has_url", "Website URL", False, "Recommended."),
    ("has_geo", "Latitude / longitude", False, "Recommended; helps map the exact location."),
    ("has_hours", "Opening hours", False, "Recommended; shown in local results."),
    ("has_price_range", "Price range", False, "Recommended for restaurants and services."),
    ("has_image", "Image or logo", False, "Recommended."),
    ("same_as", "Profile links (sameAs)", False, "Connects your site to your social and directory profiles."),
]


def schema_check(pages: list[dict], home_url: str) -> dict:
    with_lb = [p for p in pages if p.get("local_business")]
    home = next((p for p in pages if (p.get("final_url") or p.get("url", "")).rstrip("/") == home_url.rstrip("/")), None)
    lb = (home or {}).get("local_business") or (with_lb[0]["local_business"] if with_lb else {})
    fields = [{"field": label, "required": req, "present": bool(lb.get(k)), "why": why} for k, label, req, why in SCHEMA_FIELDS]
    return {"pages_with_local_business": len(with_lb), "home_has_local_business": bool(home and home.get("local_business")),
            "type": lb.get("type", ""), "fields": fields,
            "missing_required": [f["field"] for f in fields if f["required"] and not f["present"]],
            "missing_recommended": [f["field"] for f in fields if not f["required"] and not f["present"]]}


def build_schema(facts: dict) -> dict:
    """LocalBusiness JSON-LD from the facts given only; missing values are listed, never invented."""
    out: dict = {"@context": "https://schema.org", "@type": facts.get("type") or "LocalBusiness"}
    missing = []
    for key in ("name", "url", "telephone", "priceRange", "image"):
        if facts.get(key):
            out[key] = facts[key]
        elif key in ("name", "telephone", "url"):
            missing.append(key)
    addr = {k: facts[k] for k in ("streetAddress", "addressLocality", "addressRegion", "postalCode", "addressCountry")
            if facts.get(k)}
    if addr:
        out["address"] = {"@type": "PostalAddress", **addr}
    if not addr.get("streetAddress") or not addr.get("addressLocality"):
        missing.append("address (street and city)")
    try:
        lat, lng = float(facts["lat"]), float(facts["lng"])
        out["geo"] = {"@type": "GeoCoordinates", "latitude": lat, "longitude": lng}
    except (KeyError, TypeError, ValueError):
        missing.append("geo (latitude, longitude)")
    if facts.get("hours"):
        out["openingHours"] = [h.strip() for h in re.split(r"[\n;]", facts["hours"]) if h.strip()]
    else:
        missing.append("openingHours (e.g. Mo-Fr 09:00-18:00)")
    same = [s for s in facts.get("sameAs") or [] if str(s).startswith("http")]
    if same:
        out["sameAs"] = same
    return {"jsonld": out, "script": '<script type="application/ld+json">\n' + json.dumps(out, indent=2, ensure_ascii=False)
            + "\n</script>", "missing": missing}


# ------------------------------------------------------------------ location pages
def location_pages(pages: list[dict], areas: list[str]) -> dict:
    out, covered = [], []
    for area in [a.strip() for a in areas if a and a.strip()][:30]:
        key, slug = _norm(area), _norm(area).replace(" ", "-")
        hits = [p for p in pages if slug in (p.get("url") or "").lower() or key in _norm(p.get("title") or "")
                or any(key in _norm(h) for h in p.get("h1") or [])]
        best = max(hits, key=lambda p: p.get("word_count") or 0) if hits else None
        row = {"area": area, "pages": len(hits), "url": best.get("url") if best else None,
               "words": best.get("word_count") if best else None}
        row["status"] = ("missing" if not best else "thin" if (best.get("word_count") or 0) < 300 else "ok")
        out.append(row)
        if best:
            covered.append(area)
    return {"areas": out, "covered": len(covered), "missing": [r["area"] for r in out if r["status"] == "missing"],
            "thin": [r["area"] for r in out if r["status"] == "thin"],
            "note": "A page counts for an area when the area name is in its URL, title or H1. Under 300 words = thin."}


# ------------------------------------------------------------------ competitors (OpenStreetMap)
def _dist_km(lat1, lng1, lat2, lng2) -> float:
    r = 6371.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp, dl = p2 - p1, math.radians(lng2 - lng1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return round(2 * r * math.asin(math.sqrt(a)), 2)


def _overpass_parts(keyword: str) -> str:
    words = [re.escape(w) for w in re.findall(r"[A-Za-z0-9]{3,}", keyword or "")][:4] or ["shop"]
    # tags must match every word of the category, in order, by stem ("Travel Agent" -> trave.*agen matches
    # travel_agency and travel_agent, but not estate_agent)
    stems = [w[:-1] if len(w) > 4 else w for w in words]
    rx = ".*".join(stems).replace('"', "")
    name_all = "".join(f'["name"~"{w}",i]' for w in words)  # names must contain every word
    return (f'nwr.a{name_all};nwr.a["shop"~"{rx}",i];nwr.a["amenity"~"{rx}",i];nwr.a["tourism"~"{rx}",i];'
            f'nwr.a["office"~"{rx}",i];nwr.a["craft"~"{rx}",i];')


def overpass_query(keyword: str, lat: float, lng: float, radius_km: float) -> str:
    """keyword may hold several categories separated by '|': one request finds them all."""
    rad = int(max(0.2, min(radius_km, 25)) * 1000)
    parts = "".join(_overpass_parts(k) for k in [k for k in keyword.split("|") if k.strip()][:6] or ["shop"])
    # One area filter, then cheap tag regexes on that set (much lighter for the public servers than 6 around-scans).
    return f'[out:json][timeout:25];nwr(around:{rad},{lat},{lng})["name"]->.a;({parts});out center tags 80;'


def parse_overpass(data: dict, lat: float, lng: float, own_domain: str = "") -> list[dict]:
    out, seen = [], set()
    for el in data.get("elements") or []:
        t = el.get("tags") or {}
        name = t.get("name")
        if not name or name.lower() in seen:
            continue
        seen.add(name.lower())
        plat, plng = el.get("lat") or (el.get("center") or {}).get("lat"), el.get("lon") or (el.get("center") or {}).get("lon")
        web = t.get("website") or t.get("contact:website") or ""
        dom = urlparse(web if "//" in web else "//" + web).netloc.lower().removeprefix("www.") if web else ""
        fields = {"website": bool(web), "phone": bool(t.get("phone") or t.get("contact:phone")),
                  "opening_hours": bool(t.get("opening_hours")), "address": bool(t.get("addr:street") or t.get("addr:full"))}
        out.append({"name": name, "category": t.get("shop") or t.get("amenity") or t.get("tourism") or t.get("office")
                    or t.get("craft") or "", "website": web, "domain": dom, "is_you": bool(own_domain and dom == own_domain),
                    "phone": t.get("phone") or t.get("contact:phone") or "", "opening_hours": t.get("opening_hours", ""),
                    "email": t.get("email") or t.get("contact:email") or "",
                    "address": ", ".join(x for x in (t.get("addr:housenumber"), t.get("addr:street"), t.get("addr:city")) if x),
                    "distance_km": _dist_km(lat, lng, plat, plng) if plat and plng else None, "lat": plat, "lng": plng,
                    "osm_url": f"https://www.openstreetmap.org/{el.get('type')}/{el.get('id')}",
                    "listing_completeness": round(100 * sum(fields.values()) / len(fields)), "fields": fields})
    return sorted(out, key=lambda r: (r["distance_km"] is None, r["distance_km"] or 0))[:40]


def _overpass_once(server: str, query: str) -> tuple[dict | None, str]:
    """One Overpass server: (data, "") or (None, why it failed)."""
    host = urlparse(server).netloc
    try:
        r = httpx.post(server, data={"data": query}, headers={"User-Agent": UA}, timeout=httpx.Timeout(35, connect=8))
    except httpx.HTTPError as e:
        return None, f"{host}: {type(e).__name__}"
    if r.status_code in (429, 502, 503, 504):
        return None, f"{host}: busy (HTTP {r.status_code})"
    if r.status_code >= 400:
        return None, f"{host}: HTTP {r.status_code}"
    if "json" not in r.headers.get("content-type", ""):  # Overpass reports overload or a broken server as an HTML page
        text = re.sub(r"<[^>]+>|\s+", " ", r.text)
        m = re.search(r"(Error|runtime error|remark)[^.]{0,100}", text, re.I)
        return None, f"{host}: {(m.group(0) if m else 'busy (no JSON)').strip()[:100]}"
    try:
        data = r.json()
    except ValueError:
        return None, f"{host}: unreadable answer"
    if data.get("remark") and not data.get("elements"):
        return None, f"{host}: {str(data['remark'])[:100]}"
    return data, ""


def nominatim_places(keyword: str, lat: float, lng: float, radius_km: float, own_domain: str = "") -> list[dict]:
    """Fallback when every Overpass server is busy: OpenStreetMap's own search (Nominatim), limited to the area.
    One request, within the Nominatim usage policy (identified client, at most 1 request a second)."""
    rad = max(0.5, min(radius_km, 25))
    dlat, dlng = rad / 111.0, rad / (111.0 * max(0.2, math.cos(math.radians(lat))))
    r = httpx.get(NOMINATIM, headers={"User-Agent": UA}, timeout=30, params={
        "q": keyword, "format": "jsonv2", "extratags": 1, "addressdetails": 1, "limit": 40, "bounded": 1,
        "viewbox": f"{lng - dlng},{lat + dlat},{lng + dlng},{lat - dlat}"})
    r.raise_for_status()
    elements = []
    for x in r.json():
        if not x.get("name"):
            continue
        a, t = x.get("address") or {}, dict(x.get("extratags") or {})
        t.update({"name": x["name"], x.get("category") or "amenity": x.get("type") or ""})
        for k_osm, k_addr in (("addr:housenumber", "house_number"), ("addr:street", "road"),
                              ("addr:city", "city")):
            if a.get(k_addr):
                t[k_osm] = a[k_addr]
        elements.append({"type": x.get("osm_type"), "id": x.get("osm_id"), "lat": float(x["lat"]),
                         "lon": float(x["lon"]), "tags": t})
    return parse_overpass({"elements": elements}, lat, lng, own_domain)


def osm_competitors(keyword: str, lat: float, lng: float, radius_km: float = 5, own_domain: str = "") -> dict:
    key = (keyword.lower().strip(), round(lat, 3), round(lng, 3), round(radius_km, 1), own_domain)
    hit = _OSM_CACHE.get(key)
    if hit and time.time() - hit[0] < OSM_CACHE_SECONDS:
        return hit[1]
    query = overpass_query(keyword, lat, lng, radius_km)
    errs, rows, source = [], None, "OpenStreetMap contributors (ODbL), Overpass API"
    for attempt in range(2):  # public servers are often busy: try each, then all once more
        for server in OVERPASS:
            data, err = _overpass_once(server, query)
            if data is not None:
                rows = parse_overpass(data, lat, lng, own_domain)
                break
            errs.append(err)
        if rows is not None:
            break
        if attempt == 0:
            time.sleep(4)
    if rows is None:
        try:
            rows = nominatim_places(keyword.split("|")[0], lat, lng, radius_km, own_domain)
            source = "OpenStreetMap contributors (ODbL), Nominatim search (the Overpass servers were busy)"
        except (httpx.HTTPError, ValueError) as e:
            errs.append(f"nominatim.openstreetmap.org: {type(e).__name__}")
    if rows is None:
        uniq = list(dict.fromkeys(errs))
        return {"status": "error", "places": [], "source": "OpenStreetMap",
                "error": ("All public OpenStreetMap servers are busy or down right now; try again in a few minutes. "
                          f"Details: {'; '.join(uniq)}")}
    out = {"status": "ok" if rows else "no_data", "places": rows, "source": source,
           "note": "Community map data: coverage varies, no ratings or Google rankings. Distances are straight-line.",
           "fetched_at": datetime.now(timezone.utc).isoformat()}
    if rows:
        _OSM_CACHE[key] = (time.time(), out)
    return out


# ------------------------------------------------------------------ Business Profile audit
GBP_CHECKS = [  # id, label, weight, test(profile, ctx) -> (passed|None, evidence), fix
    ("name", "Business name is set and not stuffed with keywords", 3),
    ("primary_category", "Primary category is set", 3),
    ("secondary_categories", "Secondary categories added (1+)", 2),
    ("description", "Description 250-750 characters", 2),
    ("description_location", "Description mentions your city/area", 1),
    ("hours", "Opening hours set", 2),
    ("phone", "Phone set", 2),
    ("website", "Website link points to your site", 2),
    ("photos", "At least 10 photos", 2),
    ("reviews", "At least 10 reviews", 2),
    ("rating", "Average rating 4.0 or higher", 1),
    ("review_replies", "Replies to at least 80% of reviews", 2),
    ("posts", "A post in the last 30 days", 1),
    ("services", "Services or products listed", 1),
    ("qa", "Questions & answers section has answers", 1),
]

GBP_FIX = {
    "name": "Use your real-world business name only. Google's guidelines forbid adding keywords or locations to it.",
    "primary_category": "Pick the most specific category that describes your main service.",
    "secondary_categories": "Add the other categories that match services you really offer.",
    "description": "Write 250-750 characters: what you do, for whom, where, and what makes you different. No links or offers.",
    "description_location": "Mention the city or areas you serve in the description.",
    "hours": "Set regular hours and special hours for holidays.",
    "phone": "Add your main phone number, the same one as on your website.",
    "website": "Link to your own website (a location page if you have several branches).",
    "photos": "Upload real photos: exterior, interior, team, work, products. Add new ones every month.",
    "reviews": "Ask every happy customer for a review with your direct review link. Never buy or gate reviews.",
    "rating": "Fix the issues raised in negative reviews and reply to them politely.",
    "review_replies": "Reply to every review, positive and negative, within a few days.",
    "posts": "Publish an update, offer or event post at least monthly.",
    "services": "List each service with a short description.",
    "qa": "Add the common customer questions and answer them yourself.",
}


def _num(v):
    try:
        return float(str(v).replace(",", "").strip())
    except (TypeError, ValueError):
        return None


def gbp_audit(profile: dict, business_name: str = "", site_domain: str = "", city: str = "") -> dict:
    """Checklist over the profile data the owner entered. Unknown fields are 'not checked', not failures."""
    p = {k: v for k, v in (profile or {}).items() if v not in (None, "", [])}
    res = []

    def add(cid, passed, evidence):
        label, weight = next((lbl, w) for i, lbl, w in GBP_CHECKS if i == cid)
        res.append({"id": cid, "label": label, "weight": weight, "passed": passed, "evidence": evidence,
                    "fix": GBP_FIX[cid] if passed is False else ""})

    name = str(p.get("name", ""))
    if name:
        extra = len(_norm(name).split()) - len(_norm(business_name).split()) if business_name else 0
        stuffed = bool(business_name) and _norm(business_name) in _norm(name) and extra >= 2
        add("name", not stuffed, f'"{name}"' + (" has extra words beyond your business name" if stuffed else ""))
    else:
        add("name", None, "not entered")
    add("primary_category", bool(p.get("primary_category")) if p else None, p.get("primary_category") or "not entered")
    sec = p.get("secondary_categories") or []
    sec = sec if isinstance(sec, list) else [s for s in str(sec).split(",") if s.strip()]
    add("secondary_categories", (len(sec) >= 1) if p else None, f"{len(sec)} added" if p else "not entered")
    desc = str(p.get("description", ""))
    add("description", (250 <= len(desc) <= 750) if desc else None, f"{len(desc)} characters" if desc else "not entered")
    add("description_location", (bool(city) and _norm(city) in _norm(desc)) if desc and city else None,
        f"mentions {city}" if desc and city and _norm(city) in _norm(desc) else "city not mentioned" if desc and city else "not checked")
    add("hours", bool(p.get("hours")) if p else None, "set" if p.get("hours") else "not entered")
    add("phone", bool(p.get("phone")) if p else None, p.get("phone") or "not entered")
    web = str(p.get("website", ""))
    wd = urlparse(web if "//" in web else "//" + web).netloc.lower().removeprefix("www.") if web else ""
    add("website", (not site_domain or wd == site_domain or wd.endswith("." + site_domain)) if web else (False if p else None),
        web or "no website link")
    for cid, key, need in (("photos", "photos", 10), ("reviews", "reviews", 10)):
        n = _num(p.get(key))
        add(cid, None if n is None else n >= need, f"{int(n)}" if n is not None else "not entered")
    rating = _num(p.get("rating"))
    add("rating", None if rating is None else rating >= 4.0, f"{rating}" if rating is not None else "not entered")
    rr = _num(p.get("review_reply_rate"))
    add("review_replies", None if rr is None else rr >= 80, f"{int(rr)}%" if rr is not None else "not entered")
    posts = _num(p.get("days_since_last_post"))
    add("posts", None if posts is None else posts <= 30, f"last post {int(posts)} days ago" if posts is not None else "not entered")
    svc = p.get("services") or []
    add("services", (len(svc if isinstance(svc, list) else str(svc).split(",")) > 0) if svc else (False if p else None),
        f"{len(svc) if isinstance(svc, list) else len(str(svc).split(','))} listed" if svc else "none listed")
    qa = _num(p.get("qa_answered"))
    add("qa", None if qa is None else qa > 0, f"{int(qa)} answered" if qa is not None else "not entered")
    scored = [c for c in res if c["passed"] is not None]
    total = sum(c["weight"] for c in scored)
    score = round(100 * sum(c["weight"] for c in scored if c["passed"]) / total) if total else None
    return {"score": score, "checked": len(scored), "not_checked": len(res) - len(scored), "checks": res,
            "fixes": [c["fix"] for c in sorted(res, key=lambda c: -c["weight"]) if c["passed"] is False],
            "score_note": "Project-defined: share of weighted checklist items passed, from the data you entered. "
                          "Not a Google metric; items you did not enter are not counted.",
            "mode": "audit + suggestions: nothing is changed on Google. Copy the suggestions into your profile yourself."}
