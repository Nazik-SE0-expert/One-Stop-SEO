"""Client Hunter engine: plan -> (human approval) -> find / analyze / rank / draft / send / follow up.

Honesty rules (same as the rest of the platform):
- Businesses come from Google Places (only if the owner added a key: billable after Google's free monthly cap) or
  from free OpenStreetMap (+ Geoapify with a free key). The source of every lead is stored and shown.
- A filter the data cannot confirm (e.g. minimum Google rating on OpenStreetMap data, which has no ratings) is never
  'assumed passed': such a business is excluded and counted under that reason, and the plan warns before approval.
- Scores are rule-based (label: heuristic) with every component shown; parts that could not be measured are left
  out, and with too little data there is no score.
- Nothing is sent without approval. See services/whatsapp.py for the WhatsApp rules.
"""
from __future__ import annotations

import logging
import re
import threading
import time
from datetime import datetime, timedelta, timezone
from urllib.parse import urlparse

import httpx
from sqlalchemy import func, select

from ..config import settings
from ..db import SessionLocal
from ..models import AuditLog, ChatMessage, HuntCampaign, Integration, Lead, OutreachMessage, Project
from . import hunt_prompt, llm, local_seo, local_sources
from . import leads as leadsvc
from . import whatsapp as wa

log = logging.getLogger("onestopseo.hunter")
UA = local_seo.UA if hasattr(local_seo, "UA") else "OneStopSEO-Bot/1.0"

POOR_SEO_MIN = 30          # home-page opportunity score at or above this = "poorly optimised" (stated in the plan)
HOT, WARM = 65, 40
MAX_QUANTITY = 200
GOOGLE_PAGES_PER_QUERY = 3  # Text Search returns at most 60 places (3 pages of 20) per query
SCORE_PARTS = [("website", "Website opportunity", 35), ("listing", "Google listing gaps", 20),
               ("activity", "Business activity (reviews)", 15), ("contact", "Contact availability", 15),
               ("fit", "Fit for your services", 15)]

# Niche words -> exact OpenStreetMap tags (much better than name matching). Generic words are dropped.
NICHE_OSM = [
    (r"plumb", ['["craft"="plumber"]', '["name"~"plumb",i]']),
    (r"\bmov(?:ing|ers?)\b|removal", ['["office"="moving_company"]', '["shop"="moving"]', '["name"~"moving|movers|removal",i]']),
    (r"junk|rubbish|hauling|waste", ['["name"~"junk|rubbish|hauling|waste removal",i]']),
    (r"car rental|rent a car|car hire|rental car", ['["amenity"="car_rental"]']),
    (r"roof", ['["craft"="roofer"]', '["name"~"roof",i]']),
    (r"restaurant", ['["amenity"="restaurant"]']), (r"\bcafe|coffee", ['["amenity"="cafe"]']),
    (r"dentist|dental", ['["amenity"="dentist"]', '["healthcare"="dentist"]']),
    (r"lawyer|attorney|law firm|solicitor", ['["office"="lawyer"]']),
    (r"electric", ['["craft"="electrician"]', '["name"~"electrician|electrical services|electrical contractor",i]']),
    (r"hvac|air condition|heating|cooling", ['["craft"="hvac"]', '["name"~"hvac|air condition|heating",i]']),
    (r"salon|hair|barber", ['["shop"="hairdresser"]', '["shop"="beauty"]']),
    (r"gym|fitness", ['["leisure"="fitness_centre"]']), (r"real estate|realtor|estate agent", ['["office"="estate_agent"]']),
    (r"hotel", ['["tourism"="hotel"]']), (r"clinic|doctor|medical", ['["amenity"~"^(clinic|doctors)$"]']),
    (r"car repair|mechanic|auto repair|garage", ['["shop"="car_repair"]']), (r"travel|tour", ['["shop"="travel_agency"]', '["office"="travel_agent"]']),
    (r"clean", ['["name"~"clean",i]', '["shop"="dry_cleaning"]']), (r"landscap|garden", ['["craft"="gardener"]', '["name"~"landscap",i]']),
    (r"pest", ['["name"~"pest",i]']), (r"bakery", ['["shop"="bakery"]']), (r"pharmac", ['["amenity"="pharmacy"]']),
    (r"painter|painting", ['["craft"="painter"]']), (r"carpent", ['["craft"="carpenter"]']),
    (r"locksmith", ['["craft"="locksmith"]', '["shop"="locksmith"]']), (r"photograph", ['["craft"="photographer"]']),
    (r"accountant|accounting", ['["office"="accountant"]']), (r"insurance", ['["office"="insurance"]']),
    (r"vet\b|veterinar", ['["amenity"="veterinary"]']), (r"florist|flower", ['["shop"="florist"]']),
    (r"liquor|alcohol", ['["shop"="alcohol"]']), (r"smoke|tobacco|vape", ['["shop"~"^(tobacco|e-cigarette)$"]']),
]
NOT_A_BUSINESS = {"school", "kindergarten", "college", "university", "place_of_worship", "parking", "bus_station", "fuel",
                  "townhall", "library", "community_centre", "social_facility", "grave_yard", "post_office", "police"}
GENERIC = r"\b(companies|company|businesses|business|services|service|shops?|stores?|contractors?|firms?|agencies|providers?|local)\b"

_workers: dict[int, threading.Thread] = {}
_wlock = threading.Lock()


def now() -> datetime:
    return datetime.now(timezone.utc)


def _aware(d: datetime | None) -> datetime | None:
    return d.replace(tzinfo=timezone.utc) if d and d.tzinfo is None else d


# ------------------------------------------------------------------ plan
def build_plan(parsed: dict, project: Project, lead_ids: list[int] | None = None) -> dict:
    """What will happen, in plain steps, with every warning BEFORE the user approves. Never edits the request."""
    i = parsed["intent"]
    needs, warnings, steps = [], [], []
    google = bool(settings.google_places_api_key)
    sources = (["Google Places API (billable after Google's free monthly cap)"] if google else []) + \
        ["OpenStreetMap (free)"] + (["Geoapify (free key)"] if settings.geoapify_api_key else [])
    if not i:
        needs.append("What should I do? Start with find / analyze / show top / create messages / send / follow up.")
    if i == "find":
        if not parsed.get("niche"):
            needs.append("Which kind of business? e.g. 'Find 50 plumbers in Chicago'.")
        if not parsed.get("location"):
            needs.append("Where? Write 'in <city or state>'.")
        q = parsed.get("quantity")
        if not q:
            needs.append("How many leads? Put the number in the command, e.g. 'Find 50 ...'.")
        elif q > MAX_QUANTITY:
            needs.append(f"{q} leads is more than one campaign can collect ({MAX_QUANTITY}). Lower the number or split it.")
        if parsed.get("niche", "").lower().strip() in hunt_prompt.GENERIC_NICHES:
            warnings.append(f"'{parsed['niche']}' is not a business type, so map search cannot target it. "
                            "Results will only include places whose name or tags contain it. Name the niche for real results.")
        if not google:
            for k, what in (("min_rating", "minimum rating"), ("min_reviews", "minimum reviews"), ("max_reviews", "maximum reviews"),
                            ("require_gbp", "Google Business Profile")):
                if parsed.get(k):
                    warnings.append(f"The '{what}' filter needs Google data (add GOOGLE_PLACES_API_KEY). OpenStreetMap has "
                                    "no ratings, reviews or profile status, so businesses that can't be checked will be "
                                    "EXCLUDED, not assumed to pass. Expect very few or no results.")
        steps += [f"Search {', '.join(sources)} for \"{parsed.get('niche')}\" in \"{parsed.get('location')}\" "
                  "(a state or country is searched city by city, largest first).",
                  f"Keep only businesses that pass: {describe_filters(parsed)}.",
                  "Check each website's public home page (robots.txt respected, no bypassing of bot protection).",
                  "Score each lead 0-100 with the published rule and sort into hot / warm / cold.",
                  f"Stop when {parsed.get('quantity')} new leads are added (duplicates already in your list are skipped)."]
        if google:
            pages = -(-int(parsed.get("quantity") or 20) // 20) * 2
            warnings.append(f"Uses up to about {pages} Google Places Text Search (Enterprise) requests. Google allows "
                            "1,000 free per month, then bills your Google Cloud account.")
    elif i == "analyze":
        steps += ["Re-check the website of every lead" + (f" in the {parsed['segment']} group" if parsed.get("segment") else "") +
                  " and recompute its score and short analysis."]
        if parsed.get("quantity"):
            steps.append(f"Then list the {parsed['quantity']} leads with the highest score.")
        steps.append("Nothing is sent or changed outside this app.")
    elif i == "top":
        if not parsed.get("quantity"):
            needs.append("How many? e.g. 'show me the top 20'.")
        steps += [f"List the {parsed.get('quantity')} leads with the highest score (only leads that have a score)."]
    if i in ("draft", "followup"):
        with SessionLocal() as db:
            if not profile_ready(get_profile(db, project.id)):
                needs.append("Who are the messages from? Fill in 'Your outreach profile' in Settings (your business name "
                             "and services), so messages never go out under the wrong name.")
    if i == "draft":
        seg = parsed.get("segment") or "all scored"
        steps += [f"Write one personalised WhatsApp message for each {seg} lead with a usable phone number, using only "
                  "facts found about that business.", "Save them as DRAFTS for you to read, edit and approve. Nothing is sent."]
        if not llm.enabled():
            warnings.append("No AI model is connected, so messages use a fixed template filled with each lead's facts.")
    elif i == "send":
        if parsed.get("selected_only") and not lead_ids:
            needs.append("You said 'selected': tick the leads in the Leads table first, then run the command again.")
        steps += ["Send only messages you have APPROVED" + (" for the selected leads" if parsed.get("selected_only") else "") + ".",
                  "Via the WhatsApp Cloud API only to leads with recorded opt-in (or who wrote to you first); others "
                  "stay ready for you to send by hand from your own WhatsApp ('Open in WhatsApp').",
                  f"At most {settings.whatsapp_daily_limit} Cloud API messages a day; opt-outs and 'do not contact' are skipped.",
                  "Replies are logged and classified; you are notified in the app."]
        if not _wa_connected(project.id):
            warnings.append("WhatsApp is not connected (Settings tab), so nothing can go out through the Cloud API: "
                            "approved messages stay ready for manual sending.")
        else:
            warnings.append("Meta charges per delivered marketing-template message (rates by country); messages in an "
                            "open 24-hour conversation are free.")
    elif i == "followup":
        steps += [f"Find leads you messaged at least {parsed.get('followup_days', 3)} days ago with no reply "
                  "(max 2 follow-ups each; opt-outs skipped).", "Draft a short follow-up for each as a DRAFT for approval."]
    if parsed.get("no_send") and i != "send":
        steps.append("As you asked: nothing will be sent.")
    return {"parsed": parsed, "needs_input": needs, "warnings": warnings, "steps": steps, "sources": sources,
            "lead_ids": lead_ids or [], "ready": not needs,
            "approval_required": i in ("find", "analyze", "draft", "send", "followup")}


def describe_filters(p: dict) -> str:
    parts = []
    w = p.get("website", "any")
    parts.append({"any": "with or without a website", "none": "NO website", "has": "HAS a website",
                  "poor_seo": f"website with poor SEO (home-page opportunity score >= {POOR_SEO_MIN}/100)",
                  "none_or_poor": f"NO website, or a website with poor SEO (opportunity >= {POOR_SEO_MIN}/100)"}[w])
    if p.get("min_rating"):
        parts.append(f"Google rating >= {p['min_rating']}")
    if p.get("min_reviews"):
        parts.append(f">= {p['min_reviews']} Google reviews")
    if p.get("max_reviews"):
        parts.append(f"< {p['max_reviews']} Google reviews")
    if p.get("require_gbp"):
        parts.append("has a Google Business Profile (Google Maps listing)")
    if p.get("require_phone"):
        parts.append("has a phone number")
    return "; ".join(parts)


# ------------------------------------------------------------------ discovery
def _nominatim(q: str) -> dict | None:
    local_sources._nominatim_wait()
    r = httpx.get(local_sources.NOMINATIM, params={"q": q, "format": "jsonv2", "limit": 1, "addressdetails": 1,
                                                   "accept-language": "en"}, headers={"User-Agent": local_sources.UA}, timeout=20)
    r.raise_for_status()
    hits = r.json()
    if not hits:
        return None
    h = hits[0]
    return {"name": h.get("display_name", ""), "lat": float(h["lat"]), "lng": float(h["lon"]), "rank": h.get("place_rank"),
            "precision": local_sources.precision(h.get("place_rank")), "osm_type": h.get("osm_type"), "osm_id": h.get("osm_id"),
            "country_code": ((h.get("address") or {}).get("country_code") or "").lower()}


def cities_in_area(osm_type: str, osm_id: int, limit: int = 25) -> list[dict]:
    """Cities and towns inside a state/country, largest population first (OpenStreetMap)."""
    if osm_type != "relation":
        return []
    q = (f'[out:json][timeout:40];area({3600000000 + int(osm_id)})->.r;'
         'node(area.r)["place"~"^(city|town)$"]["name"];out tags 400;')
    for server in local_seo.OVERPASS:
        data, _ = local_seo._overpass_once(server, q)
        if data is None:
            continue
        rows = []
        for el in data.get("elements") or []:
            t = el.get("tags") or {}
            try:
                pop = int(re.sub(r"\D", "", t.get("population", "") or "0") or 0)
            except ValueError:
                pop = 0
            rows.append({"name": t.get("name:en") or t.get("name"), "lat": el.get("lat"), "lng": el.get("lon"), "pop": pop,
                         "kind": t.get("place")})
        rows.sort(key=lambda r: (r["kind"] != "city", -r["pop"]))
        return rows[:limit]
    return []


def search_cells(location: str) -> dict:
    """Where to search: one city, or (state / country) its largest cities one by one."""
    try:
        hit = _nominatim(location)
    except httpx.HTTPError as e:
        return {"status": "error", "why": f"OpenStreetMap could not be reached to find '{location}': {type(e).__name__}"}
    if not hit:
        return {"status": "not_found", "why": f"'{location}' was not found on the map. Check the spelling."}
    base = {"place": hit["name"], "precision": hit["precision"], "country_code": hit["country_code"]}
    if hit["precision"] in ("country", "region"):
        cities = cities_in_area(hit["osm_type"], hit["osm_id"])
        if cities:
            return {**base, "status": "ok", "cells": [{"name": f"{c['name']}, {location}", "lat": c["lat"], "lng": c["lng"],
                                                      "radius_km": 15} for c in cities if c["name"]]}
        return {**base, "status": "ok", "note": "The list of cities could not be loaded, so the search runs around the "
                "centre of the area only.", "cells": [{"name": location, "lat": hit["lat"], "lng": hit["lng"], "radius_km": 25}]}
    # a city: the centre first, then (only if more are needed) the wider area around it
    return {**base, "status": "ok", "cells": [{"name": location, "lat": hit["lat"], "lng": hit["lng"], "radius_km": 12},
                                              {"name": f"{location} (wider area, 25 km)", "lat": hit["lat"], "lng": hit["lng"],
                                               "radius_km": 25, "query_name": location}]}


def google_text_search(query: str, lat: float, lng: float, radius_km: float, max_pages: int = GOOGLE_PAGES_PER_QUERY) -> dict:
    """Text Search (New) with pagination. Fields used are on the Enterprise SKU (rating, reviews, phone, website, hours)."""
    if not settings.google_places_api_key:
        return {"status": "not_configured", "places": [], "calls": 0}
    fields = ("places.id,places.displayName,places.formattedAddress,places.rating,places.userRatingCount,places.websiteUri,"
              "places.primaryTypeDisplayName,places.googleMapsUri,places.nationalPhoneNumber,places.internationalPhoneNumber,"
              "places.regularOpeningHours.weekdayDescriptions,places.businessStatus,nextPageToken")
    out, token, calls = [], None, 0
    for _ in range(max_pages):
        body = {"textQuery": query, "pageSize": 20, "locationBias": {"circle": {
            "center": {"latitude": lat, "longitude": lng}, "radius": min(50000.0, radius_km * 1000)}}}
        if token:
            body["pageToken"] = token
        try:
            r = httpx.post("https://places.googleapis.com/v1/places:searchText", timeout=25, json=body,
                           headers={"X-Goog-Api-Key": settings.google_places_api_key, "X-Goog-FieldMask": fields})
            calls += 1
            r.raise_for_status()
        except httpx.HTTPError as e:
            local_sources.record("google_places", False, str(e))
            return {"status": "error" if not out else "ok", "places": out, "calls": calls,
                    "why": f"Google Places stopped answering: {str(e)[:150]}"}
        local_sources.record("google_places", True)
        d = r.json()
        for p in d.get("places") or []:
            if p.get("businessStatus") and p["businessStatus"] != "OPERATIONAL":
                continue
            out.append({"name": (p.get("displayName") or {}).get("text", ""), "category": (p.get("primaryTypeDisplayName") or {}).get("text", ""),
                        "website": p.get("websiteUri", ""), "phone": p.get("internationalPhoneNumber") or p.get("nationalPhoneNumber", ""),
                        "address": p.get("formattedAddress", ""), "rating": p.get("rating"), "reviews": p.get("userRatingCount", 0),
                        "maps_url": p.get("googleMapsUri", ""), "hours": "; ".join((p.get("regularOpeningHours") or {}).get("weekdayDescriptions") or []),
                        "email": "", "source": "Google Places", "source_url": p.get("googleMapsUri", ""), "on_google_maps": True})
        token = d.get("nextPageToken")
        if not token:
            break
        time.sleep(1.5)
    return {"status": "ok" if out else "no_data", "places": [p for p in out if p["name"]], "calls": calls}


def osm_selectors(niche: str) -> list[str]:
    n = niche.lower()
    sel = [s for rx, ss in NICHE_OSM if re.search(rx, n) for s in ss]
    if sel:
        return list(dict.fromkeys(sel))
    core = re.sub(GENERIC, " ", n).strip() or n
    words = [re.escape(w) for w in re.findall(r"[a-z0-9]{3,}", core)][:3]
    return [f'["name"~"{".*".join(words)}",i]'] if words else []


def osm_search(niche: str, lat: float, lng: float, radius_km: float) -> dict:
    sel = osm_selectors(niche)
    if not sel:
        return {"status": "no_data", "places": [], "why": "No searchable words in the niche."}
    rad = int(max(1, min(radius_km, 25)) * 1000)
    parts = "".join(f"nwr.a{s};" for s in sel)
    q = f'[out:json][timeout:40];nwr(around:{rad},{lat},{lng})["name"]->.a;({parts});out center tags 300;'
    errs, data = [], None
    for attempt in range(2):  # the public servers are often busy: try each, wait, then all once more
        for server in local_seo.OVERPASS:
            data, err = local_seo._overpass_once(server, q)
            if data is not None:
                break
            errs.append(err)
        if data is not None:
            break
        if attempt == 0:
            time.sleep(5)
    if data is not None:
        local_sources.record("overpass", True)
        rows, seen = [], set()
        for el in data.get("elements") or []:
            t = el.get("tags") or {}
            name = t.get("name")
            if not name or name.lower() in seen:
                continue
            if t.get("amenity") in NOT_A_BUSINESS or any(k in t for k in ("highway", "railway", "public_transport", "boundary")):
                continue  # matched by name only ("Moving Everest Charter School"): not a business of this niche
            seen.add(name.lower())
            addr = t.get("addr:full") or ", ".join(x for x in (t.get("addr:housenumber"), t.get("addr:street"), t.get("addr:city")) if x)
            rows.append({"name": name, "category": t.get("craft") or t.get("shop") or t.get("amenity") or t.get("office") or t.get("tourism") or "",
                         "website": t.get("website") or t.get("contact:website") or "", "phone": t.get("phone") or t.get("contact:phone") or "",
                         "email": t.get("email") or t.get("contact:email") or "", "address": addr, "rating": None, "reviews": None,
                         "maps_url": "", "hours": t.get("opening_hours", ""), "source": "OpenStreetMap",
                         "source_url": f"https://www.openstreetmap.org/{el.get('type')}/{el.get('id')}", "on_google_maps": None})
        return {"status": "ok" if rows else "no_data", "places": rows}
    local_sources.record("overpass", False, "; ".join(errs))
    # Fallback: OpenStreetMap's own search (Nominatim), one request per query word set, inside the area.
    rows, seen = [], set()
    core = re.sub(GENERIC, " ", niche.lower()).strip() or niche
    for q in dict.fromkeys([niche, core]):
        try:
            local_sources._nominatim_wait()
            found = local_seo.nominatim_places(q, lat, lng, radius_km)
        except (httpx.HTTPError, ValueError):
            continue
        for x in found:
            if x["name"].lower() in seen:
                continue
            seen.add(x["name"].lower())
            rows.append({"name": x["name"], "category": x.get("category", ""), "website": x.get("website", ""),
                         "phone": x.get("phone", ""), "email": x.get("email", ""), "address": x.get("address", ""),
                         "rating": None, "reviews": None, "maps_url": "", "hours": x.get("opening_hours", ""),
                         "source": "OpenStreetMap", "source_url": x.get("osm_url", ""), "on_google_maps": None})
    busy = "OpenStreetMap map servers (Overpass) are down or busy: " + "; ".join(dict.fromkeys(errs))[:300]
    if rows:
        return {"status": "partial", "places": rows, "why": busy + ". Used OpenStreetMap search instead (finds fewer businesses)."}
    return {"status": "error", "places": [], "why": busy + ". OpenStreetMap search found nothing either."}


def find_places(niche: str, cell: dict) -> dict:
    """All configured providers for one search cell, merged (Google facts win where both have a value)."""
    got, notes, calls = [], [], 0
    if settings.google_places_api_key:
        g = google_text_search(f"{niche} in {cell.get('query_name') or cell['name']}", cell["lat"], cell["lng"], cell["radius_km"])
        calls += g.get("calls", 0)
        got.append(g["places"])
        if g.get("why"):
            notes.append(g["why"])
    failed = []
    if settings.google_places_api_key and not got[0] and notes:
        failed.append("Google Places")
    o = osm_search(niche, cell["lat"], cell["lng"], cell["radius_km"])
    got.append(o["places"])
    if o.get("why"):
        notes.append(o["why"])
    if o["status"] == "error":
        failed.append("OpenStreetMap")
    if settings.geoapify_api_key:
        ge = local_sources.geoapify_places(niche, cell["lat"], cell["lng"], cell["radius_km"])
        got.append([{"name": p["name"], "category": p.get("category", ""), "website": "", "phone": "", "email": "",
                     "address": p.get("address", ""), "rating": None, "reviews": None, "maps_url": "", "hours": "",
                     "source": "Geoapify", "source_url": "", "on_google_maps": None} for p in ge.get("places", [])])
    return {"places": merge(*got), "notes": notes, "google_calls": calls, "failed": failed}


def _norm(s: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", (s or "").lower()).strip()


def merge(*lists: list[dict]) -> list[dict]:
    out: list[dict] = []
    for rows in lists:
        for r in rows:
            d = leadsvc.domain_of(r.get("website", ""))
            same = next((o for o in out if (d and leadsvc.domain_of(o.get("website", "")) == d) or _norm(o["name"]) == _norm(r["name"])), None)
            if not same:
                out.append({**r, "sources": [r["source"]]})
                continue
            for k in ("website", "phone", "email", "address", "rating", "reviews", "maps_url", "hours", "category"):
                if same.get(k) in (None, "") and r.get(k) not in (None, ""):
                    same[k] = r[k]
            if r.get("on_google_maps"):
                same["on_google_maps"] = True
            same["sources"] = list(dict.fromkeys(same["sources"] + [r["source"]]))
    return out


def map_filter(p: dict, parsed: dict) -> str:
    """'' = passes the map-level filters; otherwise the reason it was excluded (counted and shown)."""
    w = parsed.get("website", "any")
    has = bool(p.get("website"))
    if w == "none" and has:
        return "has a website"
    if w in ("has", "poor_seo") and not has:
        return "no website"
    if parsed.get("require_phone") and not p.get("phone"):
        return "no phone number"
    if parsed.get("require_gbp") and not p.get("on_google_maps"):
        return "Google profile not confirmed (no Google data)"
    if parsed.get("min_rating"):
        if p.get("rating") is None:
            return "rating unknown (no Google data)"
        if p["rating"] < parsed["min_rating"]:
            return f"rating below {parsed['min_rating']}"
    if parsed.get("min_reviews") is not None and parsed.get("min_reviews"):
        if p.get("reviews") is None:
            return "review count unknown (no Google data)"
        if p["reviews"] < parsed["min_reviews"]:
            return f"fewer than {parsed['min_reviews']} reviews"
    if parsed.get("max_reviews"):
        if p.get("reviews") is None:
            return "review count unknown (no Google data)"
        if p["reviews"] >= parsed["max_reviews"]:
            return f"{parsed['max_reviews']} or more reviews"
    return ""


def seo_filter(audit: dict, parsed: dict, has_site: bool) -> str:
    w = parsed.get("website", "any")
    if w not in ("poor_seo", "none_or_poor") or not has_site:
        return ""
    opp = audit.get("opportunity_score")
    if opp is None:
        return "website could not be checked (blocked or timed out)"
    return "" if opp >= POOR_SEO_MIN else "website SEO is already decent"


# ------------------------------------------------------------------ analysis + score
def score_lead(lead: Lead, services: list[str] | None = None) -> dict:
    """Transparent 0-100 score. Each part: points earned / max, or None when it could not be measured."""
    a = lead.audit or {}
    opp = a.get("opportunity_score")
    parts: dict[str, dict] = {}

    def put(key, pts, why):
        mx = next(m for k, _, m in SCORE_PARTS if k == key)
        parts[key] = {"label": next(lbl for k, lbl, _ in SCORE_PARTS if k == key), "max": mx,
                      "points": None if pts is None else max(0, min(mx, round(pts))), "why": why}

    if not lead.website:
        put("website", 35, "No website: the biggest opportunity.")
    elif opp is not None:
        reach = next((c for c in a.get("checks", []) if c["id"] == "reachable"), {})
        put("website", 30 if reach.get("passed") is False else opp * 0.35,
            "Website does not load." if reach.get("passed") is False else f"Home page fails checks worth {opp}/100.")
    else:
        put("website", None, a.get("error") or "Website not checked yet.")
    if lead.on_google_maps:
        pts, why = 0, []
        if not lead.website:
            pts += 6; why.append("no website on the listing")
        if not lead.hours:
            pts += 5; why.append("no opening hours")
        if lead.rating is None or lead.rating < 4.0:
            pts += 4; why.append("no rating yet" if lead.rating is None else f"rating {lead.rating}")
        if (lead.reviews or 0) < 25:
            pts += 5; why.append(f"only {lead.reviews or 0} reviews")
        put("listing", pts, ("Listing gaps: " + ", ".join(why)) if why else "Listing looks complete.")
    else:
        put("listing", None, "No Google listing data (OpenStreetMap source).")
    if lead.reviews is None:
        put("activity", None, "Review count unknown.")
    else:
        r = lead.reviews
        put("activity", 15 if r >= 100 else 11 if r >= 25 else 7 if r >= 5 else 4 if r >= 1 else 2,
            f"{r} Google reviews (active businesses are likelier to invest).")
    put("contact", (10 if lead.phone else 0) + (5 if lead.email else 0),
        ", ".join(x for x in ("phone" if lead.phone else "", "e-mail" if lead.email else "") if x) or "No phone or e-mail found.")
    if not lead.website:
        put("fit", 15, "Needs a website and local SEO.")
    elif opp is None:
        put("fit", None, "Unknown until the website is checked.")
    else:
        put("fit", 15 if opp >= POOR_SEO_MIN else 8 if opp >= 15 else 0,
            "Clear SEO problems on the home page." if opp >= POOR_SEO_MIN else "Some SEO problems." if opp >= 15 else "Few SEO problems.")
    measured = [p for p in parts.values() if p["points"] is not None]
    possible = sum(p["max"] for p in measured)
    earned = sum(p["points"] for p in measured)
    score = round(100 * earned / possible) if possible >= 50 else None
    temp = "" if score is None else "hot" if score >= HOT else "warm" if score >= WARM else "cold"
    note = ""
    if temp == "hot" and not (lead.phone or lead.email):
        temp, note = "warm", " Capped at warm: no phone or e-mail found, so you cannot reach them yet."
    return {"score": score, "temperature": temp, "parts": parts, "coverage": possible,
            "method": (f"Points earned / points measurable x 100 ({possible} of 100 measurable). Hot >= {HOT}, warm >= {WARM}. "
                       "Rule-based; parts with no data are left out; under 50 measurable points there is no score. "
                       "Hot needs a phone or e-mail." + note)}


def summary(lead: Lead) -> str:
    """Short plain-language analysis from the facts only (label: heuristic)."""
    a = lead.audit or {}
    bits = []
    if not lead.website:
        bits.append(f"{lead.name} has no website" + (" on its Google listing" if lead.on_google_maps else " listed on the map") + ".")
    elif a.get("opportunity_score") is None:
        bits.append(f"The website ({leadsvc.domain_of(lead.website)}) could not be checked: {a.get('error') or 'not checked yet'}.")
    else:
        issues = a.get("top_issues") or []
        bits.append(f"Website {leadsvc.domain_of(lead.website)}: " + (f"fails {', '.join(i.lower() for i in issues[:3])}." if issues
                                                                     else "passes the basic home-page checks."))
    if lead.rating is not None:
        bits.append(f"Google rating {lead.rating} from {lead.reviews or 0} reviews.")
    if lead.on_google_maps and not lead.hours:
        bits.append("No opening hours on the listing.")
    sc = lead.score_detail or {}
    if sc.get("score") is not None:
        bits.append(f"Lead score {sc['score']}/100 ({sc['temperature']}).")
    return " ".join(bits)


def analyze_lead(lead: Lead, services: list[str], audit: bool = True) -> None:
    if audit and lead.website:
        lead.audit = leadsvc.audit_site(lead.website)
        lead.score = lead.audit.get("opportunity_score")
    sd = score_lead(lead, services)
    lead.score_detail, lead.lead_score, lead.temperature = sd, sd["score"], sd["temperature"]
    lead.analysis, lead.analysis_label = summary(lead), "heuristic"
    lead.updated_at = now()


# ------------------------------------------------------------------ messages
MSG_TASK = (
    "Write ONE short WhatsApp message (max 90 words) from the sender business to the prospect business. Use ONLY the "
    "facts supplied (max 2 findings, in plain words). Say we found them on a public map listing. Offer one concrete "
    "next step (a free 10-minute call or a short written report). No exaggeration, no guaranteed rankings, no fake "
    "urgency, no prices, no invented results, no emojis. Last line exactly: 'Reply STOP and I won't message again.'")
FOLLOW_TASK = (
    "Write ONE short, polite WhatsApp follow-up (max 50 words) to a business that has not replied to our first message "
    "(quoted). Do not repeat the whole pitch, no pressure. Last line exactly: 'Reply STOP and I won't message again.'")


def _facts(lead: Lead) -> list[str]:
    f = []
    if not lead.website:
        f.append("no website found on their map listing")
    for c in (lead.audit or {}).get("checks", []):
        if c.get("passed") is False:
            f.append(f"{c['label'].lower()} ({c['evidence']})")
    if lead.on_google_maps and not lead.hours:
        f.append("no opening hours on their Google listing")
    return f[:3]


class NoSenderProfile(ValueError):
    pass


def get_profile(db, project_id: int) -> dict:
    """Who outreach comes FROM (your agency), set by you. Never taken from the project, which may be a client's site."""
    i = db.scalars(select(Integration).where(Integration.project_id == project_id, Integration.kind == "hunter_profile")).first()
    return dict(i.info or {}) if i else {}


def profile_ready(p: dict) -> bool:
    return bool((p.get("business_name") or "").strip() and (p.get("services") or "").strip())


def draft_message(lead: Lead, project: Project, kind: str = "first", previous: str = "", profile: dict | None = None) -> tuple[str, str]:
    if profile is None:
        with SessionLocal() as db:
            profile = get_profile(db, project.id)
    if not profile_ready(profile):
        raise NoSenderProfile("Set who the messages are from (Client Hunter -> Settings -> Your outreach profile) first.")
    sender = profile["business_name"].strip()
    who = f"{profile['your_name'].strip()} from {sender}" if (profile.get("your_name") or "").strip() else sender
    if llm.enabled():
        try:
            out = llm.complete_json(role="Outreach writer", task=FOLLOW_TASK if kind == "followup" else MSG_TASK,
                                    inputs=llm.wrap_untrusted({"sender": {"business": sender, "person": profile.get("your_name", ""),
                                                                          "services": profile.get("services", ""),
                                                                          "website": profile.get("website", "")},
                                                               "prospect": {"name": lead.name, "category": lead.category,
                                                                            "city": lead.city, "website": lead.website},
                                                               "facts": _facts(lead), "previous_message": previous}),
                                    schema_hint='{"message": "..."}', required={"message": str}, max_tokens=500)
            text = out["message"].strip()
            if "STOP" not in text:
                text += "\n\nReply STOP and I won't message again."
            return text[:1000], "ai"
        except Exception as e:  # noqa: BLE001 - fall back to the fixed template below
            log.info("AI draft failed for lead %s: %s", lead.id, e)
    if kind == "followup":
        body = (f"Hi {lead.name}, just following up on my message about your online presence. Happy to send the short "
                "findings if useful.")
    else:
        facts = _facts(lead)
        seen = f"I noticed {facts[0]}" + (f" and {facts[1]}" if len(facts) > 1 else "") + "." if facts else \
            "I took a quick look at your online presence."
        body = (f"Hi {lead.name}, this is {who}. I found your business on a public map listing. {seen} "
                "These are usually quick fixes that help local customers find you. Would a free 10-minute call or a "
                "short written report be useful?")
    return body + "\n\nReply STOP and I won't message again.", "template"


def _wa_integration(db, project_id: int) -> Integration | None:
    return db.scalars(select(Integration).where(Integration.project_id == project_id, Integration.kind == "whatsapp")).first()


def _wa_connected(project_id: int) -> bool:
    with SessionLocal() as db:
        i = _wa_integration(db, project_id)
        return bool(i and i.status == "connected")


def sent_today(db, project_id: int) -> int:
    start = now().replace(hour=0, minute=0, second=0, microsecond=0)
    return db.scalar(select(func.count()).select_from(OutreachMessage).where(
        OutreachMessage.project_id == project_id, OutreachMessage.via == "cloud_api", OutreachMessage.sent_at >= start)) or 0


def can_cloud_send(db, lead: Lead) -> tuple[bool, str, bool]:
    """(allowed, reason if not, inside the 24-hour window)."""
    last_in = db.scalar(select(func.max(ChatMessage.created_at)).where(ChatMessage.lead_id == lead.id, ChatMessage.direction == "in"))
    window = wa.within_service_window(_aware(last_in))
    if lead.do_not_contact or lead.interest == "not_interested":
        return False, "lead opted out / do not contact", window
    if not lead.wa_number:
        return False, "no phone number usable for WhatsApp", window
    if not (lead.wa_optin or last_in):
        return False, "no WhatsApp opt-in recorded (send it yourself with 'Open in WhatsApp')", window
    return True, "", window


def send_one(db, msg: OutreachMessage, user_id: int | None) -> dict:
    """Send ONE approved message through the Cloud API. Every rule is re-checked here, at send time."""
    from ..security import decrypt_secret, log_action
    lead = db.get(Lead, msg.lead_id)
    if msg.status != "approved":
        return {"ok": False, "error": "Only approved messages can be sent."}
    if not lead:
        return {"ok": False, "error": "Lead no longer exists."}
    integ = _wa_integration(db, msg.project_id)
    if not integ or integ.status != "connected":
        return {"ok": False, "error": "WhatsApp is not connected. Use 'Open in WhatsApp' to send it yourself."}
    ok, why, window = can_cloud_send(db, lead)
    if not ok:
        return {"ok": False, "error": why}
    if sent_today(db, msg.project_id) >= settings.whatsapp_daily_limit:
        return {"ok": False, "error": f"Daily limit of {settings.whatsapp_daily_limit} Cloud API messages reached."}
    info = integ.info or {}
    res = wa.send(decrypt_secret(integ.secret_enc), info.get("phone_number_id", ""), lead.wa_number, msg.body,
                  use_template=not window, template=info.get("template_name", ""), language=info.get("template_lang", "en"),
                  name=lead.name)
    if not res["ok"]:
        msg.status, msg.error = "failed", res["error"]
        db.commit()
        log_action(db, "wa_send_failed", f"lead #{lead.id}: {res['error'][:150]}", user_id, msg.project_id)
        return res
    msg.status, msg.via, msg.wa_message_id, msg.sent_at, msg.error = "sent", "cloud_api", res["id"], now(), ""
    lead.last_contacted_at = now()
    if lead.stage == "new":
        lead.stage = "contacted"
    db.add(ChatMessage(project_id=msg.project_id, lead_id=lead.id, direction="out", body=msg.body, wa_message_id=res["id"], seen=True))
    db.commit()
    log_action(db, "wa_sent", f"lead #{lead.id} {lead.name} ({'template' if res['template'] else 'text'})", user_id, msg.project_id)
    return {"ok": True}


# ------------------------------------------------------------------ campaign runner
class Stopped(Exception):
    pass


def _progress(db, c: HuntCampaign, **kw) -> None:
    pr = dict(c.progress or {})
    line = kw.pop("line", None)
    if line:
        pr["log"] = (pr.get("log") or [])[-60:] + [{"at": now().isoformat(), "text": line}]
    pr.update(kw)
    pr["updated_at"] = now().isoformat()
    c.progress = pr
    db.commit()


def _checkpoint(db, c: HuntCampaign) -> None:
    """Honours pause / stop between items."""
    while True:
        db.refresh(c)
        if c.status == "stopped":
            raise Stopped()
        if c.status != "paused":
            return
        time.sleep(1.5)


def start(campaign_id: int) -> bool:
    with _wlock:
        t = _workers.get(campaign_id)
        if t and t.is_alive():
            return False
        t = threading.Thread(target=_run, args=(campaign_id,), daemon=True, name=f"hunt-{campaign_id}")
        _workers[campaign_id] = t
        t.start()
        return True


def is_alive(campaign_id: int) -> bool:
    t = _workers.get(campaign_id)
    return bool(t and t.is_alive())


def _run(campaign_id: int) -> None:
    from ..security import log_action
    db = SessionLocal()
    try:
        c = db.get(HuntCampaign, campaign_id)
        if not c or c.status != "running":
            return
        project = db.get(Project, c.project_id)
        fn = {"find": run_find, "analyze": run_analyze, "draft": run_draft, "send": run_send, "followup": run_followup}[c.intent]
        try:
            result = fn(db, c, project)
            db.refresh(c)
            c.result = result
            c.status = "done" if c.status != "stopped" else "stopped"
            c.finished_at = now()
            _progress(db, c, stage="finished", line="Finished.")
            log_action(db, f"hunt_{c.intent}_done", f"campaign #{c.id}: {result.get('summary', '')}"[:500], c.user_id, c.project_id)
        except Stopped:
            db.refresh(c)
            c.finished_at = now()
            _progress(db, c, stage="stopped", line="Stopped by you. Everything found so far is kept.")
            log_action(db, "hunt_stopped", f"campaign #{c.id}", c.user_id, c.project_id)
    except Exception as e:  # noqa: BLE001 - a crashed run must say so, not hang as 'running'
        log.exception("campaign %s failed", campaign_id)
        db.rollback()
        c = db.get(HuntCampaign, campaign_id)
        if c:
            c.status, c.error, c.finished_at = "failed", f"{type(e).__name__}: {e}"[:500], now()
            db.commit()
    finally:
        db.close()


def run_find(db, c: HuntCampaign, project: Project) -> dict:
    p = c.plan["parsed"]
    want = int(p["quantity"])
    _progress(db, c, stage="locating", line=f"Finding '{p['location']}' on the map...")
    where = search_cells(p["location"])
    if where["status"] != "ok":
        raise RuntimeError(where["why"])
    cells = where["cells"]
    _progress(db, c, stage="searching", cells=[x["name"] for x in cells], place=where.get("place"),
              line=f"'{p['location']}' = {where['place']} ({where['precision']}). Searching {len(cells)} area(s).")
    if where.get("note"):
        _progress(db, c, line=where["note"])
    existing = db.scalars(select(Lead).where(Lead.project_id == c.project_id)).all()
    seen = {leadsvc.domain_of(x.website) for x in existing if x.website} | {_norm(x.name) for x in existing}
    seen.discard("")
    added = int((c.progress or {}).get("added") or 0)
    excluded: dict[str, int] = dict((c.progress or {}).get("excluded") or {})
    google_calls, examined, dupes = 0, 0, 0
    failed_sources: dict[str, int] = {}
    start_cell = int((c.progress or {}).get("cell_index") or 0)
    for ci in range(start_cell, len(cells)):
        if added >= want:
            break
        cell = cells[ci]
        _checkpoint(db, c)
        _progress(db, c, cell_index=ci, line=f"Searching {cell['name']}...")
        found = find_places(p["niche"], cell)
        google_calls += found["google_calls"]
        for f in found.get("failed", []):
            failed_sources[f] = failed_sources.get(f, 0) + 1
        for n in found["notes"]:
            _progress(db, c, line=n)
        _progress(db, c, line=f"{len(found['places'])} businesses on the map in {cell['name']}.")
        for pl in found["places"]:
            if added >= want:
                break
            _checkpoint(db, c)
            examined += 1
            dom = leadsvc.domain_of(pl.get("website", ""))
            if (dom and dom in seen) or _norm(pl["name"]) in seen:
                dupes += 1
                continue
            seen |= {dom, _norm(pl["name"])} - {""}
            why = map_filter(pl, p)
            if why:
                excluded[why] = excluded.get(why, 0) + 1
                continue
            lead = Lead(project_id=c.project_id, campaign_id=c.id, name=pl["name"][:300], website=(pl.get("website") or "")[:500],
                        domain=dom, email=(pl.get("email") or "")[:255], phone=(pl.get("phone") or "")[:60],
                        address=(pl.get("address") or "")[:500], category=(pl.get("category") or p["niche"]).replace("_", " ")[:120],
                        source=" + ".join(pl.get("sources") or [pl["source"]])[:120], source_url=(pl.get("source_url") or "")[:500],
                        city=(cell.get("query_name") or cell["name"])[:160], rating=pl.get("rating"), reviews=pl.get("reviews"), maps_url=(pl.get("maps_url") or "")[:500],
                        hours=pl.get("hours") or "", on_google_maps=pl.get("on_google_maps"),
                        wa_number=wa.to_wa_number(pl.get("phone") or "", where.get("country_code", "")), audit={})
            if lead.website:
                lead.audit = leadsvc.audit_site(lead.website)
                lead.score = lead.audit.get("opportunity_score")
                why = seo_filter(lead.audit, p, True)
                if why:
                    excluded[why] = excluded.get(why, 0) + 1
                    continue
            analyze_lead(lead, project.services or [], audit=False)
            db.add(lead)
            added += 1
            _progress(db, c, added=added, excluded=excluded, examined=examined,
                      line=f"+ {lead.name} ({lead.temperature or 'no score'}{', ' + str(lead.lead_score) if lead.lead_score is not None else ''})")
    _progress(db, c, cell_index=len(cells), added=added, excluded=excluded, examined=examined)
    short = added < want
    s = f"Added {added} of {want} requested leads for '{p['niche']}' in '{p['location']}'."
    if short and failed_sources:
        s += (" INCOMPLETE: a data source was unavailable (" + ", ".join(f"{k} in {v} of {len(cells)} area(s)" for k, v in failed_sources.items())
              + "), so this is not everything that exists. Press Resume later or run the command again; leads already "
              "found are kept and skipped as duplicates.")
    elif short:
        s += (f" The map sources had no more businesses matching your filters ({examined} examined, {dupes} already in "
              f"your list, {sum(excluded.values())} excluded). Nothing was relaxed to fill the number.")
    if examined == 0 and failed_sources and added == 0:
        raise RuntimeError("No business could be searched: " + ", ".join(failed_sources) + " did not answer. "
                           "Nothing was assumed. Try again in a few minutes.")
    return {"summary": s, "added": added, "requested": want, "examined": examined, "duplicates": dupes,
            "excluded": excluded, "google_calls": google_calls, "areas": [x["name"] for x in cells], "short": short,
            "failed_sources": failed_sources}


def _target_leads(db, c: HuntCampaign) -> list[Lead]:
    p, ids = c.plan["parsed"], c.plan.get("lead_ids") or []
    q = select(Lead).where(Lead.project_id == c.project_id)
    if ids:
        q = q.where(Lead.id.in_(ids))
    if p.get("segment"):
        q = q.where(Lead.temperature == p["segment"])
    return db.scalars(q.order_by(Lead.lead_score.desc().nullslast(), Lead.id)).all()


def run_analyze(db, c: HuntCampaign, project: Project) -> dict:
    leads = _target_leads(db, c)
    _progress(db, c, stage="analyzing", total=len(leads), line=f"Re-checking {len(leads)} lead(s)...")
    for n, lead in enumerate(leads, 1):
        _checkpoint(db, c)
        analyze_lead(lead, project.services or [])
        db.commit()
        _progress(db, c, done=n, line=f"{lead.name}: {lead.lead_score if lead.lead_score is not None else 'no score'}")
    temps = {t: sum(1 for x in leads if x.temperature == t) for t in ("hot", "warm", "cold")}
    out = {"summary": f"Analysed {len(leads)} leads: {temps['hot']} hot, {temps['warm']} warm, {temps['cold']} cold.",
           "analysed": len(leads), **temps}
    n = c.plan["parsed"].get("quantity")
    if n:
        top = sorted([x for x in leads if x.lead_score is not None], key=lambda x: -x.lead_score)[:n]
        out["lead_ids"] = [x.id for x in top]
        out["summary"] += f" Top {len(top)} by score listed below" + (f" (you asked for {n})." if len(top) < n else ".")
    return out


def run_draft(db, c: HuntCampaign, project: Project) -> dict:
    profile = get_profile(db, c.project_id)
    if not profile_ready(profile):
        raise NoSenderProfile("Set who the messages are from (Settings -> Your outreach profile), then run the command again.")
    leads = [x for x in _target_leads(db, c) if x.lead_score is not None or c.plan.get("lead_ids")]
    made, skipped = 0, {}
    _progress(db, c, stage="drafting", total=len(leads), line=f"Writing messages for {len(leads)} lead(s)...")
    for n, lead in enumerate(leads, 1):
        _checkpoint(db, c)
        why = ("opted out / do not contact" if lead.do_not_contact or lead.interest == "not_interested"
               else "no phone number usable for WhatsApp" if not lead.wa_number else "")
        if not why and db.scalar(select(func.count()).select_from(OutreachMessage).where(
                OutreachMessage.lead_id == lead.id, OutreachMessage.status.in_(("draft", "approved")))):
            why = "already has a draft waiting"
        if why:
            skipped[why] = skipped.get(why, 0) + 1
            continue
        body, label = draft_message(lead, project, profile=profile)
        db.add(OutreachMessage(project_id=c.project_id, lead_id=lead.id, campaign_id=c.id, kind="first", body=body, label=label))
        db.commit()
        made += 1
        _progress(db, c, done=n, line=f"Draft for {lead.name}")
    return {"summary": f"{made} draft message(s) ready for your review. Nothing was sent.", "drafted": made, "skipped": skipped}


def run_send(db, c: HuntCampaign, project: Project) -> dict:
    q = select(OutreachMessage).where(OutreachMessage.project_id == c.project_id, OutreachMessage.status == "approved")
    ids = c.plan.get("lead_ids") or []
    if ids:
        q = q.where(OutreachMessage.lead_id.in_(ids))
    msgs = db.scalars(q.order_by(OutreachMessage.id)).all()
    seg = c.plan["parsed"].get("segment")
    if seg:
        msgs = [m for m in msgs if (db.get(Lead, m.lead_id) or Lead()).temperature == seg]
    sent, manual, failed = 0, 0, {}
    _progress(db, c, stage="sending", total=len(msgs), line=f"{len(msgs)} approved message(s) to go.")
    for n, m in enumerate(msgs, 1):
        _checkpoint(db, c)
        res = send_one(db, m, c.user_id)
        if res["ok"]:
            sent += 1
            _progress(db, c, done=n, line=f"Sent to lead #{m.lead_id}")
            time.sleep(2)  # pacing
        elif "opt-in" in res["error"] or "not connected" in res["error"]:
            manual += 1
            _progress(db, c, done=n, line=f"Lead #{m.lead_id}: kept for manual sending ({res['error']}).")
        else:
            failed[res["error"]] = failed.get(res["error"], 0) + 1
            _progress(db, c, done=n, line=f"Lead #{m.lead_id}: not sent: {res['error']}")
            if "Daily limit" in res["error"]:
                break
    return {"summary": f"Sent {sent} via WhatsApp Cloud API; {manual} ready for you to send by hand; "
                       f"{sum(failed.values())} not sent.", "sent": sent, "manual": manual, "failed": failed}


def due_followups(db, project_id: int, days: int = 3) -> list[Lead]:
    cutoff = now() - timedelta(days=days)
    out = []
    for lead in db.scalars(select(Lead).where(Lead.project_id == project_id, Lead.last_contacted_at.is_not(None))).all():
        if lead.do_not_contact or lead.interest == "not_interested":
            continue
        if lead.last_reply_at and _aware(lead.last_reply_at) >= _aware(lead.last_contacted_at):
            continue
        if _aware(lead.last_contacted_at) > cutoff:
            continue
        sent = db.scalar(select(func.count()).select_from(OutreachMessage).where(
            OutreachMessage.lead_id == lead.id, OutreachMessage.status.in_(("sent", "delivered", "read", "sent_manually")))) or 0
        pending = db.scalar(select(func.count()).select_from(OutreachMessage).where(
            OutreachMessage.lead_id == lead.id, OutreachMessage.status.in_(("draft", "approved")))) or 0
        if 1 <= sent <= 2 and not pending:
            out.append(lead)
    return out


def run_followup(db, c: HuntCampaign, project: Project) -> dict:
    profile = get_profile(db, c.project_id)
    if not profile_ready(profile):
        raise NoSenderProfile("Set who the messages are from (Settings -> Your outreach profile), then run the command again.")
    leads = due_followups(db, c.project_id, int(c.plan["parsed"].get("followup_days") or 3))
    _progress(db, c, stage="drafting", total=len(leads), line=f"{len(leads)} lead(s) due a follow-up.")
    for n, lead in enumerate(leads, 1):
        _checkpoint(db, c)
        last = db.scalars(select(OutreachMessage).where(OutreachMessage.lead_id == lead.id).order_by(OutreachMessage.id.desc())).first()
        body, label = draft_message(lead, project, "followup", last.body if last else "", profile=profile)
        db.add(OutreachMessage(project_id=c.project_id, lead_id=lead.id, campaign_id=c.id, kind="followup", body=body, label=label))
        db.commit()
        _progress(db, c, done=n, line=f"Follow-up drafted for {lead.name}")
    return {"summary": f"{len(leads)} follow-up draft(s) ready for your review. Nothing was sent.", "drafted": len(leads)}


# ------------------------------------------------------------------ inbound (webhook)
def handle_inbound(db, item: dict) -> None:
    """Store a reply, match it to a lead, classify it, honour opt-outs. Runs for every incoming message."""
    from ..security import log_action
    integ = next((i for i in db.scalars(select(Integration).where(Integration.kind == "whatsapp")).all()
                  if (i.info or {}).get("phone_number_id") == item["phone_number_id"]), None)
    if not integ:
        return
    if item["id"] and db.scalar(select(func.count()).select_from(ChatMessage).where(ChatMessage.wa_message_id == item["id"])):
        return  # Meta retries: store once
    lead = db.scalars(select(Lead).where(Lead.project_id == integ.project_id, Lead.wa_number == item["from"])).first()
    cls = wa.classify_reply(item["body"])
    db.add(ChatMessage(project_id=integ.project_id, lead_id=lead.id if lead else None, direction="in", body=item["body"][:4000],
                       wa_from=item["from"], wa_message_id=item["id"], classification=cls))
    before = None
    if lead:
        from . import flows
        before = flows.lead_snapshot(lead)
        lead.last_reply_at = now()
        if lead.stage in ("new", "contacted"):
            lead.stage = "replied"
        if cls == "opt_out":
            lead.do_not_contact, lead.interest = True, "not_interested"
            for m in db.scalars(select(OutreachMessage).where(OutreachMessage.lead_id == lead.id,
                                                              OutreachMessage.status.in_(("draft", "approved")))).all():
                m.status, m.error = "rejected", "Lead opted out."
        elif cls == "interested":
            lead.interest = "interested"
    db.commit()
    if lead and before is not None:
        flows.lead_changed(db, lead, before, None)
    log_action(db, "wa_reply", f"{'lead #' + str(lead.id) if lead else item['from']}: {cls}", None, integ.project_id)


def handle_status(db, item: dict) -> None:
    m = db.scalars(select(OutreachMessage).where(OutreachMessage.wa_message_id == item["id"])).first() if item["id"] else None
    if not m:
        return
    order = ["sent", "delivered", "read"]
    if item["status"] == "failed":
        m.status, m.error = "failed", item.get("error") or "Meta reported a delivery failure."
    elif item["status"] in order and (m.status not in order or order.index(item["status"]) > order.index(m.status)):
        m.status = item["status"]
    db.commit()


def activity(db, project_id: int, limit: int = 200) -> list[dict]:
    prefixes = ("hunt_", "wa_", "lead_", "outreach_", "flow_")
    rows = db.scalars(select(AuditLog).where(AuditLog.project_id == project_id).order_by(AuditLog.id.desc()).limit(1500)).all()
    return [{"at": r.created_at.isoformat(), "action": r.action, "detail": r.detail}
            for r in rows if r.action.startswith(prefixes)][:limit]
