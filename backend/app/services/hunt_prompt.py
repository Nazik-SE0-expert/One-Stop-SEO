"""Client Hunter: turn one natural-language command into a structured, checkable plan.

Rule: the plan may only contain what the user wrote. Niche, location and numbers are read with fixed rules from the
prompt; an optional AI reading is accepted field by field ONLY if the value appears in the prompt text itself
(numbers: the same number appears). Anything missing is reported as "needs input" - never guessed or replaced.
"""
from __future__ import annotations

import re

from . import llm

INTENTS = ("find", "analyze", "top", "draft", "send", "followup")

_NUM_WORDS = {"ten": 10, "twenty": 20, "thirty": 30, "forty": 40, "fifty": 50, "hundred": 100, "a hundred": 100}
_STOP_AFTER = r"(?:\s+(?:with|that|who|which|having|where|whose|and|but|without|to|for|near|having)\b|[.,;:!?]|$)"
GENERIC_NICHES = {"business", "businesses", "companies", "company", "shops", "stores", "local businesses"}


def _num(text: str) -> int | None:
    m = re.search(r"\b(\d{1,4})\b", text)
    if m:
        return int(m.group(1))
    for w, n in _NUM_WORDS.items():
        if re.search(rf"\b{w}\b", text):
            return n
    return None


def detect_intent(p: str) -> str:
    t = p.lower()
    if re.search(r"\bfollow[\s-]?ups?\b", t):
        return "followup"
    if re.search(r"\bsend\b", t) and not re.search(r"\b(?:don'?t|do not|not yet|without) send", t) \
            and not re.search(r"\bbut don'?t send|\bdon'?t send\b|\bdo not send\b", t):
        return "send"
    if re.search(r"\b(?:create|draft|write|prepare|generate|compose)\b.*\b(?:message|messages|whatsapp|outreach)\b", t):
        return "draft"
    if re.search(r"\b(?:find|search|collect|get|hunt|look for|discover)\b", t) and re.search(r"\bin\s+[A-Za-z]", p):
        return "find"
    if re.search(r"\banaly[sz]e\b|\bre-?score\b", t):
        return "analyze"  # "analyze ... and show me the top 20": analyze first, the top N is part of its result
    if re.search(r"\b(?:show|list|give)\b.*\b(?:top|best|highest)\b|\b(?:top|highest)\s+\d+", t):
        return "top"
    return "find" if re.search(r"\bin\s+[A-Za-z]", p) else ""


def _niche_location(p: str) -> tuple[str, str]:
    m = re.search(r"\b(?:find|search(?: for)?|collect|get|hunt(?: for)?|look for|discover)\s+(?:me\s+)?"
                  r"(?:(?:\d{1,4}|ten|twenty|thirty|forty|fifty|a hundred|hundred)\s+)?(?:of\s+)?(?:the\s+)?(.+?)\s+in\s+(.+?)"
                  + _STOP_AFTER, p, flags=re.I)
    if not m:  # no verb: "Restaurants in Dubai", "20 dentists in Lahore"
        m = re.match(r"^\s*(?:(?:\d{1,4})\s+)?(.+?)\s+in\s+(.+?)" + _STOP_AFTER, p, flags=re.I)
    if not m:
        return "", ""
    niche = re.sub(r"^(?:top|best|local)\s+", "", m.group(1).strip(), flags=re.I)
    loc = m.group(2).strip().strip("'\"")
    return niche, loc


def _website_filter(t: str) -> str:
    no_site = re.search(r"\b(?:no|without(?: a)?|don'?t have(?: a)?|do not have(?: a)?|lack(?:ing)?(?: a)?|missing)\s+websites?\b", t)
    poor = re.search(r"\b(?:poor(?:ly)?|bad(?:ly)?|weak|low|outdated|not)\s*(?:-\s*)?(?:optimi[sz]ed\s+)?(?:seo|websites?|optimi[sz]ed)", t)
    has_site = re.search(r"\b(?:with|have|has|having)\s+(?:a\s+)?websites?\b", t)
    if no_site and poor:
        return "none_or_poor"
    if no_site:
        return "none"
    if poor:
        return "poor_seo"
    if has_site:
        return "has"
    return "any"


def rule_parse(prompt: str) -> dict:
    p = " ".join(prompt.split())
    t = p.lower()
    intent = detect_intent(p)
    niche, location = _niche_location(p) if intent == "find" else ("", "")
    out: dict = {"intent": intent, "niche": niche, "location": location}
    if intent == "find":
        m = re.search(r"\b(?:find|search(?: for)?|collect|get|hunt(?: for)?|look for|discover)\s+(?:me\s+)?"
                      r"(\d{1,4}|ten|twenty|thirty|forty|fifty|a hundred|hundred)\b", t)
        out["quantity"] = _num(m.group(1)) if m else None
        if out["quantity"] is None:
            m = re.match(r"^\s*(\d{1,4})\s+\D", p)
            out["quantity"] = int(m.group(1)) if m else None
    elif intent in ("top", "analyze"):
        m = re.search(r"\b(?:top|best|highest|first)\s+(\d{1,4})\b|\b(\d{1,4})\s+(?:businesses|leads|companies)", t)
        out["quantity"] = int(m.group(1) or m.group(2)) if m else None
    else:
        out["quantity"] = None
    r = re.search(r"(?:rating|rated|stars?)\s*(?:of\s*)?(?:at least|above|over|minimum|min\.?|>=?|of)?\s*(\d(?:\.\d)?)", t) \
        or re.search(r"(\d(?:\.\d)?)\+?\s*(?:stars?|star rating|rating)\b", t)
    out["min_rating"] = float(r.group(1)) if r and 0 < float(r.group(1)) <= 5 else None
    r = re.search(r"(?:at least|more than|over|minimum|min\.?|>=?)\s*(\d{1,5})\s*(?:google\s+)?reviews", t)
    out["min_reviews"] = int(r.group(1)) if r else None
    r = re.search(r"(?:less than|fewer than|under|below|at most|max(?:imum)?\.?)\s*(\d{1,5})\s*(?:google\s+)?reviews", t)
    out["max_reviews"] = int(r.group(1)) if r else None
    out["website"] = _website_filter(t) if intent in ("find", "top", "draft") else "any"
    out["require_gbp"] = bool(re.search(r"google business profile|\bgbp\b|google maps (?:listing|profile)|google my business", t)) \
        and not re.search(r"(?:no|without|don'?t have)\s+(?:a\s+)?(?:google business profile|gbp)", t)
    out["require_phone"] = bool(re.search(r"\bwith (?:a )?phone|phone numbers? (?:required|only)|have (?:a )?phone", t))
    out["analyze_seo"] = intent == "find" and bool(re.search(r"\bseo\b|analy[sz]e|audit|website", t))
    out["no_send"] = bool(re.search(r"don'?t send|do not send|not send|but don'?t|without sending", t))
    seg = "hot" if re.search(r"\bhot\b", t) else "warm" if re.search(r"\bwarm\b", t) else "cold" if re.search(r"\bcold\b", t) else ""
    out["segment"] = seg
    out["selected_only"] = bool(re.search(r"\bselected\b", t))
    out["approved_only"] = intent == "send"
    m = re.search(r"\b(?:no|without)\s+(?:a\s+)?reply\s+(?:for|in|after)\s+(\d{1,2})\s+days?|after\s+(\d{1,2})\s+days?", t)
    out["followup_days"] = int(m.group(1) or m.group(2)) if m else 3
    return out


def _in_prompt(value, prompt: str) -> bool:
    if value in (None, "", False):
        return True
    if isinstance(value, bool):
        return True
    if isinstance(value, (int, float)):
        return bool(re.search(rf"(?<![\d.]){re.escape(str(value).removesuffix('.0'))}(?![\d])", prompt))
    return str(value).lower().strip() in prompt.lower()


def ai_parse(prompt: str) -> dict | None:
    if not llm.enabled():
        return None
    try:
        return llm.complete_json(
            role="Command reader",
            task=("Read the user's lead-generation command and copy its parameters EXACTLY as written. Do not "
                  "translate, expand, correct or add a niche, location or number that is not in the command. Use "
                  "null for anything not stated. intent is one of: find, analyze, top, draft, send, followup."),
            inputs=llm.wrap_untrusted({"command": prompt}),
            schema_hint='{"intent": "find", "niche": "plumbing companies", "location": "New York", "quantity": 100, '
                        '"min_rating": null, "min_reviews": null, "max_reviews": null}',
            required={"intent": str}, max_tokens=300)
    except Exception:  # noqa: BLE001 - the rule reading stands on its own
        return None


def parse(prompt: str, use_ai: bool = True) -> dict:
    """Rule reading, plus AI fields that pass the 'written in the prompt' check. Returns the parsed command and
    notes on every AI value that was refused."""
    base = rule_parse(prompt)
    notes = []
    ai = ai_parse(prompt) if use_ai else None
    if ai:
        for k in ("niche", "location", "quantity", "min_rating", "min_reviews", "max_reviews"):
            v = ai.get(k)
            if v in (None, ""):
                continue
            if not _in_prompt(v, prompt):
                notes.append(f"Ignored an AI reading of {k} ('{v}'): it is not written in your command.")
                continue
            if base.get(k) in (None, ""):
                base[k] = v
        if not base["intent"] and ai.get("intent") in INTENTS:
            base["intent"] = ai["intent"]
    base["parse_notes"] = notes
    base["parsed_by"] = "rules + AI (checked against your words)" if ai else "rules"
    return base
