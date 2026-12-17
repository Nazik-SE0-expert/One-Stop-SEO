"""Data sources for the Local SEO audit, each with its own error handling, status and attribution.

Free first: OpenStreetMap (Nominatim, Overpass), Google search suggestions, Google PageSpeed Insights, local
Lighthouse. Optional keys: Geoapify (free plan, no card), Google Places API (New)
(billable after Google's monthly free cap; needs a billing account), DataForSEO (paid). A provider without a key is
reported as "not configured", never simulated.

Nothing here bypasses a website's bot protection: the crawler identifies itself, and when a site refuses it the audit
says so and explains how the owner can allow it (it never fetches the pages some other way).
"""
from __future__ import annotations

import json
import math
import os
import re
import shutil
import subprocess
import tempfile
import threading
import time
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlparse

import httpx

from ..config import settings

UA = "OneStopSEO/1.0 (open-source local SEO research tool)"
NOMINATIM = "https://nominatim.openstreetmap.org/search"
ROOT = Path(__file__).resolve().parents[3]

# ------------------------------------------------------------------ provider catalogue and live status
PROVIDERS = [
    # id, name, category, cost, key setting ("" = no key needed), what it gives, docs
    ("crawler", "One-Stop SEO crawler", "Website", "Free", "", "Pages, metadata, links, schema, NAP (identifies itself, obeys robots.txt)", ""),
    ("pagespeed", "Google PageSpeed Insights", "Performance", "Free (API key recommended)", "pagespeed_api_key", "Lighthouse scores, Core Web Vitals, real-user (CrUX) data", "https://developers.google.com/speed/docs/insights/v5/get-started"),
    ("lighthouse", "Lighthouse (local, open source)", "Performance", "Free", "", "Lab performance/SEO scores when PageSpeed Insights is unavailable", "https://github.com/GoogleChrome/lighthouse"),
    ("nominatim", "OpenStreetMap Nominatim", "Location", "Free (1 request/second)", "", "Address -> map location", "https://operations.osmfoundation.org/policies/nominatim/"),
    ("overpass", "OpenStreetMap Overpass", "Competitors / areas", "Free", "", "Nearby businesses and place names (no ratings)", "https://wiki.openstreetmap.org/wiki/Overpass_API"),
    ("geoapify", "Geoapify Places", "Competitors", "Free plan: 3,000 credits/day, no card", "geoapify_api_key", "Nearby businesses by category (no ratings)", "https://apidocs.geoapify.com/docs/places/"),
    ("google_places", "Google Places API (New)", "Competitors", "Paid after 1,000 free calls/month (Text Search Enterprise); billing account needed", "google_places_api_key", "Google ratings, review counts, websites of nearby businesses", "https://developers.google.com/maps/documentation/places/web-service/text-search"),
    ("suggest", "Google search suggestions", "Keywords", "Free (public, unofficial)", "", "What people type (no volumes)", ""),
    ("dataforseo", "DataForSEO", "Keywords / ranks", "Paid (pay as you go)", "dataforseo_login", "Search volume, keyword difficulty, Maps ranks", "https://dataforseo.com/apis"),
    ("llm", "AI model (your LLM_PROVIDER)", "Recommendations", "Free tier of your provider", "", "Recommendations written from the collected evidence only", ""),
    ("gbp_api", "Google Business Profile API", "Business Profile", "Free, needs Google's access approval + owner OAuth", "google_client_id", "Owner's live profile, reviews, posts", "https://developers.google.com/my-business"),
]
_status: dict[str, dict] = {}
_lock = threading.Lock()


def record(pid: str, ok: bool, detail: str = "") -> None:
    now = datetime.now(timezone.utc).isoformat()
    with _lock:
        s = _status.setdefault(pid, {"last_ok": None, "last_error": None, "last_error_at": None, "calls": 0})
        s["calls"] += 1
        if ok:
            s["last_ok"] = now
        else:
            s["last_error"], s["last_error_at"] = detail[:300], now


def configured(pid: str) -> bool:
    key = next(p[4] for p in PROVIDERS if p[0] == pid)
    if pid == "lighthouse":
        return bool(lighthouse_bin() and chrome_path())
    if pid == "llm":
        from . import llm
        return llm.enabled()
    return not key or bool(getattr(settings, key, ""))


def catalogue() -> list[dict]:
    out = []
    for pid, name, cat, cost, key, gives, docs in PROVIDERS:
        s = _status.get(pid, {})
        out.append({"id": pid, "name": name, "category": cat, "cost": cost, "gives": gives, "docs": docs,
                    "key_setting": key.upper() if key else "", "configured": configured(pid),
                    "last_ok": s.get("last_ok"), "last_error": s.get("last_error"), "last_error_at": s.get("last_error_at"),
                    "calls_since_start": s.get("calls", 0)})
    return out


def _retry(fn, tries: int = 2, wait: float = 2.0):
    """Call fn(); on an HTTP/timeout error wait and try again (exponential backoff)."""
    for i in range(tries):
        try:
            return fn()
        except (httpx.HTTPError, ValueError):
            if i == tries - 1:
                raise
            time.sleep(wait * (2 ** i))


# ------------------------------------------------------------------ location
_last_nominatim = [0.0]


def _nominatim_wait() -> None:  # usage policy: at most one request a second
    with _lock:
        d = time.time() - _last_nominatim[0]
        if d < 1.1:
            time.sleep(1.1 - d)
        _last_nominatim[0] = time.time()


def geocode_detailed(query: str, country: str = "") -> list[dict]:
    """Nominatim search with precision: place_rank 4 = country, 8 = state, 12-16 = city/town, 26+ = street/address."""
    _nominatim_wait()
    r = httpx.get(NOMINATIM, params={"q": query, "format": "jsonv2", "limit": 3, "accept-language": "en", "addressdetails": 1},
                  headers={"User-Agent": UA}, timeout=20)
    r.raise_for_status()
    record("nominatim", True)
    return [{"name": x.get("display_name"), "lat": float(x["lat"]), "lng": float(x["lon"]),
             "place_rank": x.get("place_rank"), "type": x.get("addresstype") or x.get("type"),
             "country": (x.get("address") or {}).get("country", "")} for x in r.json()]


def precision(rank) -> str:
    if rank is None:
        return "exact"
    rank = int(rank)
    return "country" if rank <= 4 else "region" if rank <= 11 else "city" if rank <= 20 else "street" if rank <= 27 else "exact"


def address_candidates(address: str, location: str, country: str) -> list[str]:
    """Full address first, then each comma part without postcodes (messy addresses often fail as a whole)."""
    out = [address.strip()] if address.strip() else []
    for part in address.split(","):
        p = re.sub(r"\b\d{3,}\b", " ", part).strip(" -")
        p = re.sub(r"\s+", " ", p)
        if len(p) >= 3 and _norm(p) != _norm(country):
            out.append(f"{p}, {country}" if country and _norm(country) not in _norm(p) else p)
    if location.strip():
        out.append(location.strip() if not country or _norm(country) in _norm(location) else f"{location.strip()}, {country}")
    return list(dict.fromkeys(x for x in out if x))[:6]


def _norm(s: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", (s or "").lower()).strip()


def locate(address: str, location: str, country: str, geocode=None) -> dict:
    """Find the business on the map, preferring the most precise hit. A whole country or region is too broad to look
    for competitors around (its centre is usually nowhere near the business), so it is reported, not used."""
    geocode = geocode or (lambda q: geocode_detailed(q, country))
    tried, coarse = [], None
    for q in address_candidates(address, location, country):
        try:
            hits = geocode(q)
        except Exception as e:
            record("nominatim", False, str(e))
            hits = []
        tried.append(q)
        for h in hits:
            prec = precision(h.get("place_rank"))
            if prec in ("country", "region"):
                coarse = coarse or {**h, "precision": prec, "query": q}
                continue
            return {"status": "ok", "label": "provider", "source": "OpenStreetMap Nominatim", "place": h["name"],
                    "lat": h["lat"], "lng": h["lng"], "precision": prec, "query": q, "tried": tried}
    if coarse:
        return {"status": "too_broad", "label": "provider", "source": "OpenStreetMap Nominatim", "score": None,
                "place": coarse["name"], "precision": coarse["precision"], "tried": tried,
                "why": (f"Only '{coarse['query']}' was found, which is a whole {coarse['precision']}: its centre point is "
                        "not where the business is, so nearby competitors cannot be searched. Enter the city or town "
                        "(for example 'Marrakech') in Location, or a simpler street address, and run the audit again.")}
    return {"status": "unavailable", "source": "OpenStreetMap Nominatim", "score": None, "tried": tried,
            "why": "Neither the address nor the location could be found on the map: " + "; ".join(f"'{t}'" for t in tried)}


def dist_km(lat1, lng1, lat2, lng2) -> float:
    p1, p2 = math.radians(lat1), math.radians(lat2)
    a = math.sin((p2 - p1) / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(math.radians(lng2 - lng1) / 2) ** 2
    return round(2 * 6371.0 * math.asin(math.sqrt(a)), 2)


# ------------------------------------------------------------------ target-area suggestions
def suggest_areas(lat: float, lng: float, radius_km: float, exclude: str = "", limit: int = 12) -> dict:
    """Named neighbourhoods, suburbs, towns and villages around the business (OpenStreetMap Overpass)."""
    from . import local_seo
    rad = int(max(3, min(radius_km * 2.5, 40)) * 1000)
    q = (f'[out:json][timeout:25];(node(around:{rad},{lat},{lng})["place"~"^(city|town|suburb|quarter|neighbourhood|village)$"]["name"];);'
         "out 120;")
    errs = []
    for server in local_seo.OVERPASS:
        data, err = local_seo._overpass_once(server, q)
        if data is None:
            errs.append(err)
            continue
        record("overpass", True)
        rows, seen = [], {_norm(exclude.split(",")[0])}
        for el in data.get("elements") or []:
            t = el.get("tags") or {}
            name = t.get("name:en") or t.get("name:fr") or t.get("int_name") or t.get("name")
            if not name or _norm(name) in seen:
                continue
            seen.add(_norm(name))
            rows.append({"name": name, "kind": t.get("place"), "lat": el.get("lat"), "lng": el.get("lon"),
                         "distance_km": dist_km(lat, lng, el["lat"], el["lon"]) if el.get("lat") else None,
                         "population": int(t["population"]) if str(t.get("population", "")).isdigit() else None})
        order = {"suburb": 0, "quarter": 0, "neighbourhood": 1, "town": 0, "city": 0, "village": 2}
        rows.sort(key=lambda r: (order.get(r["kind"], 3), r["distance_km"] or 99))
        return {"status": "ok" if rows else "no_data", "label": "provider", "areas": rows[:limit],
                "source": "OpenStreetMap contributors (ODbL), Overpass API", "radius_km": rad / 1000}
    record("overpass", False, "; ".join(errs))
    try:  # fallback: ask Nominatim which neighbourhood/town lies at points around the business
        rows = reverse_ring(lat, lng, radius_km, exclude)
    except (httpx.HTTPError, ValueError) as e:
        record("nominatim", False, str(e))
        rows = []
    if rows:
        return {"status": "ok", "label": "provider", "areas": rows[:limit], "radius_km": radius_km,
                "source": "OpenStreetMap contributors (ODbL), Nominatim reverse lookups (the Overpass servers were busy)"}
    return {"status": "unavailable", "areas": [], "why": "OpenStreetMap servers are busy: " + "; ".join(errs[:3]),
            "source": "OpenStreetMap Overpass"}


def reverse_ring(lat: float, lng: float, radius_km: float, exclude: str = "") -> list[dict]:
    """Names of the areas at 8 points on two rings around the business (8 Nominatim reverse calls, 1 a second)."""
    rows, seen = [], {_norm(exclude.split(",")[0])}
    for i in range(8):
        d = radius_km * (0.45 if i % 2 else 0.9)
        ang = math.radians(i * 45)
        plat = lat + d * math.cos(ang) / 110.574
        plng = lng + d * math.sin(ang) / (111.320 * max(0.2, math.cos(math.radians(lat))))
        _nominatim_wait()
        r = httpx.get("https://nominatim.openstreetmap.org/reverse", headers={"User-Agent": UA}, timeout=20,
                      params={"lat": plat, "lon": plng, "format": "jsonv2", "zoom": 14, "accept-language": "en"})
        r.raise_for_status()
        a = r.json().get("address") or {}
        for kind in ("suburb", "neighbourhood", "quarter", "city_district", "town", "village"):
            name = a.get(kind)
            if name and _norm(name) not in seen:
                seen.add(_norm(name))
                rows.append({"name": name, "kind": kind, "lat": round(plat, 5), "lng": round(plng, 5),
                             "distance_km": round(d, 1), "population": None})
                break
    record("nominatim", True)
    return sorted(rows, key=lambda r: r["distance_km"])


# ------------------------------------------------------------------ local Lighthouse
def lighthouse_bin() -> str:
    env = os.environ.get("LIGHTHOUSE_BIN", "")
    if env and Path(env).exists():
        return env
    for name in ("lighthouse.cmd", "lighthouse"):
        p = ROOT / "tools" / "lighthouse" / "node_modules" / ".bin" / name
        if p.exists():
            return str(p)
    return shutil.which("lighthouse") or ""


def chrome_path() -> str:
    if settings.chrome_path and Path(settings.chrome_path).exists():
        return settings.chrome_path
    for p in (r"C:\Program Files\Google\Chrome\Application\chrome.exe", r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
              r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe", "/usr/bin/google-chrome", "/usr/bin/chromium",
              "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"):
        if Path(p).exists():
            return p
    return ""


def lighthouse_run(url: str, form_factor: str = "mobile", timeout: int = 100) -> dict:
    """Run Lighthouse locally (lab data only: no real-user data). Raises RuntimeError when it cannot run."""
    from . import pagespeed
    binp, chrome = lighthouse_bin(), chrome_path()
    if not binp or not chrome:
        raise RuntimeError("Lighthouse is not installed (run 'npm install' in tools/lighthouse) or Chrome was not found.")
    with tempfile.TemporaryDirectory() as tmp:
        out = Path(tmp) / "lh.json"
        cmd = [binp, url, "--quiet", "--output=json", f"--output-path={out}",
               "--only-categories=performance,accessibility,best-practices,seo", "--max-wait-for-load=30000",
               "--chrome-flags=--headless=new --no-sandbox --disable-gpu"]
        if form_factor == "desktop":
            cmd.append("--preset=desktop")
        env = {**os.environ, "CHROME_PATH": chrome}
        try:
            proc = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout, env=env, shell=False)
        except subprocess.TimeoutExpired:
            record("lighthouse", False, "timed out")
            raise RuntimeError("Lighthouse timed out.")
        if not out.exists():
            record("lighthouse", False, proc.stderr[-300:])
            raise RuntimeError(f"Lighthouse failed: {(proc.stderr or proc.stdout)[-200:]}")
        lh = json.loads(out.read_text(encoding="utf-8"))
    if lh.get("runtimeError", {}).get("code"):
        record("lighthouse", False, lh["runtimeError"].get("message", ""))
        raise RuntimeError(f"Lighthouse could not load the page: {lh['runtimeError'].get('message', '')[:200]}")
    record("lighthouse", True)
    res = pagespeed.parse_lighthouse(lh, {}, url, form_factor)
    res.update(provider="Lighthouse (run locally)", field=None,
               field_note="Lab test on this computer: no real-user (Chrome UX Report) data. Add PAGESPEED_API_KEY for Google's data.")
    return res


# ------------------------------------------------------------------ extra competitor providers (optional keys)
GEOAPIFY_CATEGORIES = {  # verified against apidocs.geoapify.com/docs/places (2026)
    "travel": "service.travel_agency,office.travel_agent", "tour": "service.travel_agency,office.travel_agent",
    "liquor": "commercial.food_and_drink.drinks", "wine": "commercial.food_and_drink.drinks",
    "smoke": "commercial.smoking", "tobacco": "commercial.smoking", "vape": "commercial.smoking",
    "hospital": "healthcare.hospital", "clinic": "healthcare.clinic_or_praxis", "dentist": "healthcare.dentist",
    "dental": "healthcare.dentist", "restaurant": "catering.restaurant", "cafe": "catering.cafe", "hotel": "accommodation.hotel",
    "lawyer": "office.lawyer", "attorney": "office.lawyer", "car repair": "service.vehicle.repair.car",
    "mechanic": "service.vehicle.repair.car", "hairdresser": "service.beauty.hairdresser", "salon": "service.beauty",
    "barber": "service.beauty.hairdresser", "pharmacy": "healthcare.pharmacy", "bakery": "commercial.food_and_drink.bakery",
    "supermarket": "commercial.supermarket", "gym": "sport.fitness",
}


def geoapify_categories(category: str) -> str:
    c = category.lower()
    cats = [v for k, v in GEOAPIFY_CATEGORIES.items() if k in c]
    return ",".join(dict.fromkeys(",".join(cats).split(","))) if cats else ""


def geoapify_places(category: str, lat: float, lng: float, radius_km: float) -> dict:
    if not settings.geoapify_api_key:
        return {"status": "not_configured", "places": []}
    cats = geoapify_categories(category)
    if not cats:
        return {"status": "no_data", "places": [], "why": f"No Geoapify category matches '{category}'."}
    try:
        r = _retry(lambda: httpx.get("https://api.geoapify.com/v2/places", timeout=25, params={
            "categories": cats, "filter": f"circle:{lng},{lat},{int(radius_km * 1000)}", "bias": f"proximity:{lng},{lat}",
            "limit": 40, "apiKey": settings.geoapify_api_key}))
        r.raise_for_status()
    except httpx.HTTPError as e:
        record("geoapify", False, str(e))
        return {"status": "error", "places": [], "why": f"Geoapify did not answer: {type(e).__name__}"}
    record("geoapify", True)
    rows = []
    for f in r.json().get("features") or []:
        p = f.get("properties") or {}
        if not p.get("name"):
            continue
        rows.append(_place(p["name"], p.get("categories", [""])[0] if p.get("categories") else "", "", "", p.get("formatted", ""),
                           p.get("lat"), p.get("lon"), lat, lng, "Geoapify", None, None, ""))
    return {"status": "ok" if rows else "no_data", "places": rows}


def google_places(query: str, lat: float, lng: float, radius_km: float) -> dict:
    """One Text Search (New) call. Billable: Text Search Enterprise SKU (rating/reviews/website fields)."""
    if not settings.google_places_api_key:
        return {"status": "not_configured", "places": []}
    try:
        r = httpx.post("https://places.googleapis.com/v1/places:searchText", timeout=25, headers={
            "X-Goog-Api-Key": settings.google_places_api_key,
            "X-Goog-FieldMask": "places.displayName,places.formattedAddress,places.rating,places.userRatingCount,"
                                "places.websiteUri,places.primaryTypeDisplayName,places.location,places.googleMapsUri,"
                                "places.nationalPhoneNumber"},
            json={"textQuery": query, "pageSize": 20, "locationBias": {"circle": {
                "center": {"latitude": lat, "longitude": lng}, "radius": min(50000.0, radius_km * 1000)}}})
        r.raise_for_status()
    except httpx.HTTPError as e:
        record("google_places", False, str(e))
        return {"status": "error", "places": [], "why": f"Google Places did not answer: {str(e)[:150]}"}
    record("google_places", True)
    rows = []
    for p in r.json().get("places") or []:
        loc = p.get("location") or {}
        rows.append(_place((p.get("displayName") or {}).get("text", ""), (p.get("primaryTypeDisplayName") or {}).get("text", ""),
                           p.get("websiteUri", ""), p.get("nationalPhoneNumber", ""), p.get("formattedAddress", ""),
                           loc.get("latitude"), loc.get("longitude"), lat, lng, "Google Places", p.get("rating"),
                           p.get("userRatingCount"), p.get("googleMapsUri", "")))
    return {"status": "ok" if rows else "no_data", "places": [x for x in rows if x["name"]]}


def _place(name, category, website, phone, address, plat, plng, lat, lng, source, rating, reviews, url) -> dict:
    dom = urlparse(website if "//" in website else "//" + website).netloc.lower().removeprefix("www.") if website else ""
    fields = {"website": bool(website), "phone": bool(phone), "opening_hours": False, "address": bool(address)}
    return {"name": name, "category": category, "website": website, "domain": dom, "is_you": False, "phone": phone,
            "address": address, "opening_hours": "", "email": "", "lat": plat, "lng": plng,
            "distance_km": dist_km(lat, lng, plat, plng) if plat is not None and plng is not None else None,
            "osm_url": url, "listing_completeness": round(100 * sum(fields.values()) / len(fields)), "fields": fields,
            "sources": [source], "rating": rating, "reviews": reviews}


def merge_places(*lists: list[dict]) -> list[dict]:
    """Combine providers, de-duplicated by website domain or normalised name; keep each provider's facts."""
    out: list[dict] = []
    for rows in lists:
        for r in rows:
            key_n, key_d = _norm(r["name"]), r.get("domain")
            same = next((o for o in out if (key_d and o.get("domain") == key_d) or _norm(o["name"]) == key_n), None)
            if not same:
                out.append({**r, "sources": list(r.get("sources") or ["OpenStreetMap"])})
                continue
            for k in ("website", "domain", "phone", "address", "rating", "reviews", "lat", "lng", "category"):
                if not same.get(k) and r.get(k):
                    same[k] = r[k]
            if r.get("osm_url") and "google" in r["osm_url"]:
                same["maps_url"] = r["osm_url"]
            same["sources"] = list(dict.fromkeys(same["sources"] + list(r.get("sources") or [])))
            same["fields"] = {k: same["fields"].get(k) or r["fields"].get(k) for k in same["fields"]}
    return sorted(out, key=lambda r: (r["distance_km"] is None, r["distance_km"] or 0))
