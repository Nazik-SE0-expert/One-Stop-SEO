"""Client Hunter: commands are read literally, nothing runs or sends without approval, filters are never relaxed or
assumed, scores show their parts, WhatsApp sends only through the official API with opt-in, replies/opt-outs are
honoured, and the webhook rejects unsigned calls."""
import hashlib
import hmac
import json

from app.config import settings
from app.services import hunt_prompt, hunter
from app.services import leads as leadsvc
from app.services import whatsapp as wa

from .conftest import register

BRIEF = "Find 100 plumbing companies in New York that have a Google Business Profile, but either don't have a website or have a poorly optimized website."


def test_commands_from_the_brief_are_read_literally():
    p = hunt_prompt.parse(BRIEF, use_ai=False)
    assert (p["intent"], p["niche"], p["location"], p["quantity"]) == ("find", "plumbing companies", "New York", 100)
    assert p["website"] == "none_or_poor" and p["require_gbp"]
    p = hunt_prompt.parse("Find 50 moving companies in Chicago with no website and collect their contact information.", use_ai=False)
    assert (p["niche"], p["location"], p["quantity"], p["website"]) == ("moving companies", "Chicago", 50, "none")
    p = hunt_prompt.parse("Create personalized WhatsApp messages for all hot leads, but don't send them yet.", use_ai=False)
    assert p["intent"] == "draft" and p["segment"] == "hot" and p["no_send"]
    p = hunt_prompt.parse("Send the approved messages to selected leads and monitor their responses.", use_ai=False)
    assert p["intent"] == "send" and p["selected_only"]
    p = hunt_prompt.parse("Analyze all collected leads and show me the 20 businesses with the highest potential", use_ai=False)
    assert p["intent"] == "analyze" and p["quantity"] == 20
    p = hunt_prompt.parse("Find 30 roofers in Texas rated at least 4.5 with fewer than 20 reviews", use_ai=False)
    assert p["min_rating"] == 4.5 and p["max_reviews"] == 20


def test_ai_reading_cannot_change_the_request(monkeypatch):
    monkeypatch.setattr(hunt_prompt, "ai_parse", lambda prompt: {"intent": "find", "niche": "plumbers", "location": "Brooklyn",
                                                                  "quantity": 60, "min_rating": 4.0})
    p = hunt_prompt.parse("Find 100 plumbing companies in New York", use_ai=True)
    assert (p["niche"], p["location"], p["quantity"], p["min_rating"]) == ("plumbing companies", "New York", 100, None)
    assert len(p["parse_notes"]) == 4  # every invented value is refused and reported


def test_plan_asks_instead_of_guessing_and_warns_about_unverifiable_filters(client, monkeypatch):
    monkeypatch.setattr(settings, "google_places_api_key", "")
    me = register(client, "hunter-plan@example.com")
    pid = client.post("/api/projects/default", headers=me).json()["id"]
    r = client.post(f"/api/projects/{pid}/hunt/commands", headers=me, json={"prompt": "Restaurants in Dubai"}).json()
    assert r["status"] == "needs_input" and any("How many" in n for n in r["plan"]["needs_input"])
    assert client.post(f"/api/hunt/campaigns/{r['id']}/approve", headers=me).status_code == 409
    r = client.post(f"/api/projects/{pid}/hunt/commands", headers=me,
                    json={"prompt": "Find 20 dentists in Lahore with a rating of at least 4.5"}).json()
    assert r["status"] == "awaiting_approval" and r["plan"]["ready"]
    assert any("EXCLUDED, not assumed" in w for w in r["plan"]["warnings"])
    other = register(client, "hunter-other@example.com")
    assert client.get(f"/api/hunt/campaigns/{r['id']}", headers=other).status_code in (403, 404)


def _fake_places(niche, cell):
    mk = lambda name, web="", phone="", rating=None, reviews=None, g=None: {  # noqa: E731
        "name": name, "category": "Plumber", "website": web, "phone": phone, "email": "", "address": "1 Main St",
        "rating": rating, "reviews": reviews, "maps_url": "https://maps.google.com/?cid=1" if g else "", "hours": "",
        "source": "Google Places" if g else "OpenStreetMap", "source_url": "", "on_google_maps": g, "sources": ["test"]}
    return {"google_calls": 0, "notes": [], "places": [
        mk("No Site Plumbing", phone="+1 212 555 0101", rating=4.1, reviews=12, g=True),
        mk("Good Site Plumbing", web="https://good.example", phone="+1 212 555 0102", rating=4.8, reviews=300, g=True),
        mk("Bad Site Plumbing", web="https://bad.example", phone="(212) 555-0103", rating=3.9, reviews=8, g=True),
        mk("Map Only Plumbing", phone="212 555 0104"),  # OpenStreetMap: profile status unknown
        mk("Blocked Site Plumbing", web="https://blocked.example", g=True, rating=4.0, reviews=40),
    ]}


def _fake_audit(url):
    if "blocked" in url:
        return leadsvc.not_checked("HTTP 403: the site blocks automated checkers")
    page = {"status_code": 200, "final_url": url, "title": "Plumber" if "bad" in url else "Good Plumbing Services in New York",
            "meta_description": "" if "bad" in url else "Reliable plumbers", "h1": ["x"], "has_viewport": "good" in url,
            "word_count": 50 if "bad" in url else 900, "jsonld_types": [] if "bad" in url else ["Plumber"],
            "phones": ["1"], "images_total": 0, "og": "good" in url, "meta_robots": ""}
    return leadsvc.evaluate(page, 3000 if "bad" in url else 400)


def test_find_campaign_waits_for_approval_filters_honestly_and_never_fills_the_number(client, monkeypatch):
    monkeypatch.setattr(hunter, "search_cells", lambda loc: {"status": "ok", "place": "New York, USA", "precision": "city",
                                                            "country_code": "us", "cells": [{"name": "New York", "lat": 40.7, "lng": -74, "radius_km": 12}]})
    monkeypatch.setattr(hunter, "find_places", _fake_places)
    monkeypatch.setattr(leadsvc, "audit_site", _fake_audit)
    monkeypatch.setattr(hunter, "start", lambda cid: hunter._run(cid))  # run now, not in a thread
    me = register(client, "hunter-find@example.com")
    pid = client.post("/api/projects/default", headers=me).json()["id"]
    c = client.post(f"/api/projects/{pid}/hunt/commands", headers=me, json={"prompt": BRIEF}).json()
    assert c["status"] == "awaiting_approval"
    assert client.get(f"/api/projects/{pid}/hunt/leads", headers=me).json() == []  # nothing ran before approval
    c = client.post(f"/api/hunt/campaigns/{c['id']}/approve", headers=me).json()
    c = client.get(f"/api/hunt/campaigns/{c['id']}", headers=me).json()
    assert c["status"] == "done", c
    names = {x["name"]: x for x in client.get(f"/api/projects/{pid}/hunt/leads", headers=me).json()}
    assert set(names) == {"No Site Plumbing", "Bad Site Plumbing"}
    ex = c["result"]["excluded"]
    assert ex["Google profile not confirmed (no Google data)"] == 1
    assert ex["website SEO is already decent"] == 1
    assert ex["website could not be checked (blocked or timed out)"] == 1
    assert c["result"]["short"] and c["result"]["added"] == 2 and "Nothing was relaxed" in c["result"]["summary"]
    ns = names["No Site Plumbing"]
    assert ns["lead_score"] is not None and ns["temperature"] in ("hot", "warm", "cold") and ns["wa_number"] == "12125550101"
    assert names["Bad Site Plumbing"]["wa_number"] == "12125550103"  # country known from the search area
    detail = client.get(f"/api/hunt/leads/{ns['id']}", headers=me).json()
    assert detail["score_detail"]["parts"]["website"]["points"] == 35 and "method" in detail["score_detail"]
    # same command again: duplicates are skipped, not re-added
    c2 = client.post(f"/api/projects/{pid}/hunt/commands", headers=me, json={"prompt": BRIEF}).json()
    client.post(f"/api/hunt/campaigns/{c2['id']}/approve", headers=me)
    c2 = client.get(f"/api/hunt/campaigns/{c2['id']}", headers=me).json()
    assert c2["result"]["added"] == 0 and c2["result"]["duplicates"] == 2
    d = client.get(f"/api/projects/{pid}/hunt/dashboard", headers=me).json()
    assert d["total"] == 2 and d["website"] == {"with": 1, "without": 1}
    xl = client.get(f"/api/projects/{pid}/hunt/export.xlsx", headers=me)
    assert xl.status_code == 200 and xl.content[:2] == b"PK"
    assert "No Site Plumbing" in client.get(f"/api/projects/{pid}/hunt/export.csv", headers=me).text
    acts = [a["action"] for a in client.get(f"/api/projects/{pid}/hunt/activity", headers=me).json()]
    assert "hunt_command" in acts and "hunt_approved" in acts and "hunt_find_done" in acts


def test_score_needs_enough_data():
    from app.models import Lead
    lead = Lead(name="X", website="https://x.example", audit={}, phone="", email="", on_google_maps=None, reviews=None)
    sd = hunter.score_lead(lead)
    assert sd["score"] is None and sd["temperature"] == ""
    lead = Lead(name="Y", website="", audit={}, phone="+1 555", email="", on_google_maps=True, reviews=3, rating=3.5, hours="")
    sd = hunter.score_lead(lead)
    assert sd["coverage"] == 100 and sd["score"] == round(100 * (35 + 20 + 4 + 10 + 15) / 100)


def test_pause_and_stop_are_honoured(client, monkeypatch):
    from app.db import SessionLocal
    from app.models import HuntCampaign
    me = register(client, "hunter-stop@example.com")
    pid = client.post("/api/projects/default", headers=me).json()["id"]
    c = client.post(f"/api/projects/{pid}/hunt/commands", headers=me, json={"prompt": "Find 5 plumbers in Lahore"}).json()
    monkeypatch.setattr(hunter, "start", lambda cid: True)  # keep it 'running' without a worker
    client.post(f"/api/hunt/campaigns/{c['id']}/approve", headers=me)
    assert client.post(f"/api/hunt/campaigns/{c['id']}/pause", headers=me).json()["status"] == "paused"
    assert client.post(f"/api/hunt/campaigns/{c['id']}/stop", headers=me).json()["status"] == "stopped"
    with SessionLocal() as db:
        row = db.get(HuntCampaign, c["id"])
        try:
            hunter._checkpoint(db, row)
            raise AssertionError("a stopped campaign must not continue")
        except hunter.Stopped:
            pass


def test_phone_numbers_are_never_given_a_guessed_country():
    assert wa.to_wa_number("+44 20 7946 0958") == "442079460958"
    assert wa.to_wa_number("020 7946 0958", "gb") == "442079460958"
    assert wa.to_wa_number("020 7946 0958", "") == ""  # unknown country: not usable, not guessed
    assert wa.classify_reply("STOP") == "opt_out" and wa.classify_reply("Yes, how much would it cost?") == "interested"


def _signed(body: dict, secret: str):
    raw = json.dumps(body).encode()
    return raw, {"X-Hub-Signature-256": "sha256=" + hmac.new(secret.encode(), raw, hashlib.sha256).hexdigest(),
                 "Content-Type": "application/json"}


def test_whatsapp_drafts_need_approval_opt_in_and_opt_outs_stop_everything(client, monkeypatch):
    from app.db import SessionLocal
    from app.models import Lead
    me = register(client, "hunter-wa@example.com")
    pid = client.post("/api/projects/default", headers=me).json()["id"]
    with SessionLocal() as db:
        a = Lead(project_id=pid, name="Alpha Movers", phone="+1 312 555 0100", wa_number="13125550100", website="", audit={},
                 lead_score=80, temperature="hot")
        b = Lead(project_id=pid, name="Beta Movers", phone="+1 312 555 0101", wa_number="13125550101", website="", audit={},
                 lead_score=70, temperature="hot")
        db.add_all([a, b])
        db.commit()
        aid, bid = a.id, b.id
    r = client.post(f"/api/hunt/leads/{aid}/draft", headers=me)
    assert r.status_code == 400 and "who the messages are from" in r.json()["detail"]  # never the project's name by default
    client.put(f"/api/projects/{pid}/hunt/profile", headers=me, json={"business_name": "Rank Local Studio", "your_name": "Sam",
                                                                       "services": "Local SEO and websites"})
    m = client.post(f"/api/hunt/leads/{aid}/draft", headers=me).json()
    assert "Sam from Rank Local Studio" in m["body"]
    assert m["status"] == "draft" and "STOP" in m["body"] and m["label"] == "template"  # no AI in tests
    assert client.post(f"/api/hunt/messages/{m['id']}/send", headers=me).status_code == 400  # not approved
    client.post(f"/api/hunt/messages/{m['id']}/approve", headers=me)
    # not connected -> stays approved, ready to send by hand with a click-to-chat link
    r = client.post(f"/api/hunt/messages/{m['id']}/send", headers=me)
    assert r.status_code == 400 and "not connected" in r.json()["detail"]
    msgs = client.get(f"/api/projects/{pid}/hunt/messages", headers=me).json()
    assert msgs[0]["status"] == "approved" and msgs[0]["click_to_chat"].startswith("https://wa.me/13125550100?text=")
    # connect (token checked against Meta - faked here) and try the Cloud API: blocked without opt-in
    monkeypatch.setattr(wa, "test_connection", lambda t, p: {"ok": True, "display_phone_number": "+1 555 000", "verified_name": "Me"})
    sent = []
    monkeypatch.setattr(wa, "send", lambda *a, **k: sent.append((a, k)) or {"ok": True, "id": f"wamid.{len(sent)}", "template": k["use_template"]})
    assert client.post(f"/api/projects/{pid}/whatsapp", headers=me, json={"access_token": "x" * 30, "phone_number_id": "123456789",
                                                                          "template_name": "intro_offer"}).status_code == 200
    assert "access_token" not in client.get(f"/api/projects/{pid}/whatsapp", headers=me).text
    r = client.post(f"/api/hunt/messages/{m['id']}/send", headers=me)
    assert r.status_code == 400 and "opt-in" in r.json()["detail"] and not sent
    assert client.patch(f"/api/hunt/leads/{aid}", headers=me, json={"wa_optin": True}).status_code == 422  # must say how
    client.patch(f"/api/hunt/leads/{aid}", headers=me, json={"wa_optin": True, "wa_optin_source": "Asked us via website form 12 Dec"})
    assert client.post(f"/api/hunt/messages/{m['id']}/send", headers=me).json()["status"] == "sent"
    assert sent[0][1]["use_template"] is True  # first contact = approved template (outside the 24-hour window)
    # webhook: unsigned calls are refused; signed STOP reply opts the lead out and cancels pending drafts
    monkeypatch.setattr(settings, "whatsapp_app_secret", "s3cret")
    monkeypatch.setattr(settings, "whatsapp_verify_token", "vt")
    assert client.get("/api/whatsapp/webhook", params={"hub.mode": "subscribe", "hub.verify_token": "vt",
                                                       "hub.challenge": "42"}).text == "42"
    mb = client.post(f"/api/hunt/leads/{bid}/draft", headers=me).json()
    body = {"entry": [{"changes": [{"value": {"metadata": {"phone_number_id": "123456789"},
                                              "messages": [{"from": "13125550101", "id": "wamid.in1", "type": "text", "text": {"body": "STOP"}}],
                                              "statuses": [{"id": "wamid.1", "status": "delivered"}]}}]}]}
    raw, headers = _signed(body, "s3cret")
    assert client.post("/api/whatsapp/webhook", content=raw, headers={"X-Hub-Signature-256": "sha256=bad"}).status_code == 401
    assert client.post("/api/whatsapp/webhook", content=raw, headers=headers).status_code == 200
    client.post("/api/whatsapp/webhook", content=raw, headers=headers)  # Meta retry: stored once
    lb = client.get(f"/api/hunt/leads/{bid}", headers=me).json()
    assert lb["do_not_contact"] and lb["interest"] == "not_interested" and len(lb["chat"]) == 1
    assert [x for x in lb["messages"] if x["id"] == mb["id"]][0]["status"] == "rejected"
    assert client.post(f"/api/hunt/leads/{bid}/draft", headers=me).status_code == 400
    assert client.get(f"/api/hunt/leads/{aid}", headers=me).json()["messages"][0]["status"] == "delivered"
    d = client.get(f"/api/projects/{pid}/hunt/dashboard", headers=me).json()
    assert d["replies"] == 1 and d["unread"] == 1 and d["opted_out"] == 1 and d["sent"] == 1


def test_a_source_outage_is_reported_as_an_outage_not_as_no_businesses(client, monkeypatch):
    monkeypatch.setattr(hunter, "search_cells", lambda loc: {"status": "ok", "place": "Chicago", "precision": "city",
                                                            "country_code": "us", "cells": [{"name": "Chicago", "lat": 41.9, "lng": -87.6, "radius_km": 12}]})
    monkeypatch.setattr(hunter, "find_places", lambda n, c: {"places": [], "notes": ["OpenStreetMap map servers are down"],
                                                            "google_calls": 0, "failed": ["OpenStreetMap"]})
    monkeypatch.setattr(hunter, "start", lambda cid: hunter._run(cid))
    me = register(client, "hunter-outage@example.com")
    pid = client.post("/api/projects/default", headers=me).json()["id"]
    c = client.post(f"/api/projects/{pid}/hunt/commands", headers=me, json={"prompt": "Find 8 movers in Chicago"}).json()
    client.post(f"/api/hunt/campaigns/{c['id']}/approve", headers=me)
    c = client.get(f"/api/hunt/campaigns/{c['id']}", headers=me).json()
    assert c["status"] == "failed" and "did not answer" in c["error"] and "Nothing was assumed" in c["error"]
