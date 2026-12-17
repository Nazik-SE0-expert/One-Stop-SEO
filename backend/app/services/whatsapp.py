"""WhatsApp Business Platform (Cloud API, Meta) - the only WhatsApp channel this app uses.

No WhatsApp Web automation, no session hijacking, no unofficial libraries. Rules enforced here and at send time:
- A message is sent only after a human approved it.
- Cloud API sends only to leads with a recorded opt-in, or who wrote to us first (WhatsApp Business Messaging
  Policy). Outside the 24-hour customer-service window a pre-approved message TEMPLATE is required (Meta rule).
- 'do not contact' / opt-out replies stop all further messages. A daily cap limits volume.
Leads without opt-in can still be messaged BY THE USER from their own phone: the app only builds a wa.me
click-to-chat link (official WhatsApp feature) with the approved text; the user presses send themselves.
"""
from __future__ import annotations

import hashlib
import hmac
import re
from datetime import datetime, timedelta, timezone
from urllib.parse import quote

import httpx

from ..config import settings

GRAPH = "https://graph.facebook.com"

# ITU calling codes for the countries this app is most used with (a number without '+' needs its country).
DIAL = {"us": "1", "ca": "1", "gb": "44", "uk": "44", "ae": "971", "pk": "92", "in": "91", "sa": "966", "ma": "212",
        "au": "61", "nz": "64", "ie": "353", "de": "49", "fr": "33", "es": "34", "it": "39", "nl": "31", "be": "32",
        "pt": "351", "ch": "41", "at": "43", "se": "46", "no": "47", "dk": "45", "fi": "358", "pl": "48", "tr": "90",
        "eg": "20", "za": "27", "ng": "234", "ke": "254", "qa": "974", "kw": "965", "bh": "973", "om": "968",
        "jo": "962", "bd": "880", "lk": "94", "my": "60", "sg": "65", "ph": "63", "id": "62", "th": "66", "mx": "52",
        "br": "55", "ar": "54", "co": "57", "cl": "56", "jp": "81", "kr": "82", "cn": "86", "hk": "852"}

OPT_OUT = re.compile(r"^\s*(stop|unsubscribe|opt[\s-]?out|remove me|cancel)\b|\b(stop messaging|don'?t (?:contact|message|text) me|"
                     r"do not (?:contact|message)|not interested|no thanks|no thank you|leave me alone|spam)\b", re.I)
INTERESTED = re.compile(r"\b(yes|interested|tell me more|more info|details|how much|price|pricing|cost|quote|call me|"
                        r"sounds good|let'?s talk|available|book|meeting|send (?:me )?(?:info|details|proposal))\b", re.I)


def to_wa_number(phone: str, country_code: str = "") -> str:
    """E.164 digits without '+', or '' when the country cannot be known. Never guesses a country."""
    if not phone:
        return ""
    raw = phone.split(";")[0].split(",")[0].strip()
    digits = re.sub(r"\D", "", raw)
    if raw.startswith("+"):
        n = digits
    elif raw.startswith("00"):
        n = digits[2:]
    else:
        dial = DIAL.get((country_code or "").lower())
        if not dial:
            return ""
        n = digits
        if dial == "1" and len(n) == 11 and n.startswith("1"):
            pass
        else:
            n = dial + (n[1:] if n.startswith("0") and dial != "39" else n)
    return n if 8 <= len(n) <= 15 else ""


def click_to_chat(number: str, text: str) -> str:
    return f"https://wa.me/{number}?text={quote(text)}" if number else ""


def classify_reply(text: str) -> str:
    if OPT_OUT.search(text or ""):
        return "opt_out"
    if INTERESTED.search(text or ""):
        return "interested"
    if "?" in (text or ""):
        return "question"
    return "other"


def verify_signature(raw_body: bytes, header: str) -> bool:
    secret = settings.whatsapp_app_secret
    if not secret or not header or not header.startswith("sha256="):
        return False
    good = hmac.new(secret.encode(), raw_body, hashlib.sha256).hexdigest()
    return hmac.compare_digest(good, header.split("=", 1)[1])


def within_service_window(last_inbound: datetime | None) -> bool:
    if not last_inbound:
        return False
    if last_inbound.tzinfo is None:
        last_inbound = last_inbound.replace(tzinfo=timezone.utc)
    return datetime.now(timezone.utc) - last_inbound < timedelta(hours=24)


def _url(phone_number_id: str, path: str = "") -> str:
    return f"{GRAPH}/{settings.whatsapp_api_version}/{phone_number_id}{path}"


def test_connection(token: str, phone_number_id: str) -> dict:
    """Reads the phone number's public details: proves the token and the id belong together. Sends nothing."""
    try:
        r = httpx.get(_url(phone_number_id), params={"fields": "display_phone_number,verified_name,quality_rating"},
                      headers={"Authorization": f"Bearer {token}"}, timeout=20)
    except httpx.HTTPError as e:
        return {"ok": False, "error": f"Could not reach Meta: {type(e).__name__}"}
    if r.status_code != 200:
        return {"ok": False, "error": _meta_error(r)}
    d = r.json()
    return {"ok": True, "display_phone_number": d.get("display_phone_number", ""),
            "verified_name": d.get("verified_name", ""), "quality_rating": d.get("quality_rating", "")}


def _meta_error(r: httpx.Response) -> str:
    try:
        e = r.json().get("error") or {}
        return f"Meta error {e.get('code', r.status_code)}: {e.get('message', '')}"[:300]
    except ValueError:
        return f"HTTP {r.status_code}"


def _flat(s: str) -> str:
    """Template parameters may not contain new lines, tabs or more than 4 spaces in a row (Meta rule)."""
    return re.sub(r"\s{2,}", " ", re.sub(r"[\r\n\t]+", " ", s or "")).strip()[:1000]


def send(token: str, phone_number_id: str, to: str, body: str, *, use_template: bool, template: str = "",
         language: str = "en", name: str = "") -> dict:
    """One message. use_template=False only inside the 24-hour window (the lead wrote to us)."""
    if use_template:
        if not template:
            return {"ok": False, "error": "A message template is required outside the 24-hour window, and none is set."}
        payload = {"messaging_product": "whatsapp", "to": to, "type": "template",
                   "template": {"name": template, "language": {"code": language or "en"},
                                "components": [{"type": "body", "parameters": [
                                    {"type": "text", "text": _flat(name) or "there"},
                                    {"type": "text", "text": _flat(body)}]}]}}
    else:
        payload = {"messaging_product": "whatsapp", "to": to, "type": "text",
                   "text": {"preview_url": False, "body": (body or "")[:4096]}}
    try:
        r = httpx.post(_url(phone_number_id, "/messages"), json=payload,
                       headers={"Authorization": f"Bearer {token}"}, timeout=25)
    except httpx.HTTPError as e:
        return {"ok": False, "error": f"Could not reach Meta: {type(e).__name__}"}
    if r.status_code >= 400:
        return {"ok": False, "error": _meta_error(r)}
    msgs = r.json().get("messages") or [{}]
    return {"ok": True, "id": msgs[0].get("id", ""), "template": use_template}


def parse_webhook(payload: dict) -> dict:
    """Pull incoming messages and delivery statuses out of a webhook body (several may arrive at once)."""
    msgs, statuses = [], []
    for entry in payload.get("entry") or []:
        for ch in entry.get("changes") or []:
            v = ch.get("value") or {}
            pnid = (v.get("metadata") or {}).get("phone_number_id", "")
            for m in v.get("messages") or []:
                body = ((m.get("text") or {}).get("body") or (m.get("button") or {}).get("text")
                        or ((m.get("interactive") or {}).get("button_reply") or {}).get("title") or f"[{m.get('type', 'message')}]")
                msgs.append({"phone_number_id": pnid, "from": m.get("from", ""), "id": m.get("id", ""), "body": body,
                             "timestamp": m.get("timestamp")})
            for s in v.get("statuses") or []:
                err = (s.get("errors") or [{}])[0]
                statuses.append({"phone_number_id": pnid, "id": s.get("id", ""), "status": s.get("status", ""),
                                 "error": f"{err.get('code', '')} {err.get('title', '')}".strip() if s.get("errors") else ""})
    return {"messages": msgs, "statuses": statuses}
