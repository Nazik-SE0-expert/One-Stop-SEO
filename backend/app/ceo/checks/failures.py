"""Sort failed platform runs into root-cause classes from their recorded error text."""
from __future__ import annotations

import re

# (class, pattern, is_platform_bug, advice)
RULES = [
    ("blocked_by_site", r"cloudflare|bot check|refused the crawler|403 forbidden|captcha|blocked by robots|disallowed by robots",
     False, "The site refused the crawler. Show the user how to allow the crawler's user agent; never try to get past a bot check."),
    ("missing_credentials", r"needs? (dataforseo|google|api key|credentials)|not configured|neither is configured|"
     r"need either|no api key|_login|_password|"
     r"set [A-Z_]{4,}|connect .* in settings",
     False, "A required data source is not connected. Show this before the run starts (disable the button with a reason) "
     "instead of failing afterwards."),
    ("upstream_unavailable", r"not reachable|timed? ?out|timeout|http 5\d\d|\b50[234]\b|busy|rate limit|429|"
                             r"temporarily|connection (reset|refused|error)",
     False, "An outside service was down or rate-limited. Retry with back-off and fall back to another source; tell the "
     "user it was the service, not their input."),
    ("database", r"database is locked|operationalerror|deadlock|could not serialize|too many connections",
     True, "Database contention. On PostgreSQL this should disappear; keep write transactions short and retry once."),
    ("interrupted", r"interrupted|server restarted|session running it ended|cancelled|canceled",
     False, "Runs cut off by a restart. Resume from the last checkpoint (already supported) or run workers separately "
     "from the web server so deploys do not stop jobs."),
    ("bad_input", r"invalid url|could not resolve|name or service not known|not a valid|no such host|blocked: .* private",
     False, "Validate the input before starting (URL format, DNS lookup) and explain the problem in the form."),
    ("ai_provider", r"groq|gemini|openai|anthropic|ollama|llm|model .* (not found|unavailable)|json (decode|parse)",
     False, "The AI provider failed or returned unusable output. Add a fallback model and validate its JSON."),
    ("code_error", r"\b(TypeError|KeyError|AttributeError|IndexError|ValueError|NameError|ZeroDivisionError|"
                   r"UnboundLocalError|AssertionError)\b",
     True, "A programming error. Reproduce it with the run's inputs and add a regression test."),
]
_COMPILED = [(c, re.compile(p, re.I), bug, adv) for c, p, bug, adv in RULES]


def info(cls: str) -> tuple[bool, str]:
    for c, _, bug, adv in _COMPILED:
        if c == cls:
            return bug, adv
    return True, "No known cause matched. Read the full error and logs of the run."


def classify(error: str) -> tuple[str, bool, str]:
    for c, rx, bug, adv in _COMPILED:
        if rx.search(error or ""):
            return c, bug, adv
    return "unknown", True, "No known cause matched. Read the full error and logs of the run."


LABELS = {
    "blocked_by_site": "site blocked the crawler", "missing_credentials": "data source not connected",
    "upstream_unavailable": "outside service unavailable", "database": "database contention",
    "interrupted": "interrupted by a restart", "bad_input": "invalid input", "ai_provider": "AI provider failure",
    "code_error": "programming error", "unknown": "unknown cause",
}
