"""Read-only review of the platform's source code against current guidance and the project's own rules.

Files are opened for reading only. Matches are reported with file and line; secret values are masked.
"""
from __future__ import annotations

import re
from pathlib import Path

from sqlalchemy.orm import Session

from ..findings import New, find, fingerprint, record, resolve_key
from ..models import Finding

ROOT = Path(__file__).resolve().parents[4]  # repository root
SCAN = [("backend/app", (".py",)), ("frontend/components", (".tsx", ".ts")), ("frontend/app", (".tsx", ".ts")),
        ("frontend/lib", (".ts", ".tsx"))]
SKIP = ("node_modules", ".next", "__pycache__", "/ceo/", "\\ceo\\")

RULES = [
    dict(code="fid_metric", rx=r"\bFID\b|[Ff]irst [Ii]nput [Dd]elay", case=True, priority="P2", module="Website audit",
         title="Code still refers to First Input Delay (FID)",
         problem="FID was replaced by Interaction to Next Paint (INP) as a Core Web Vital in March 2024.",
         recommendation="Report INP instead of FID wherever Core Web Vitals are shown or scored.",
         source={"url": "https://web.dev/blog/inp-cwv-march-12", "title": "INP is a Core Web Vital (web.dev)"}),
    dict(code="browser_ua", rx=r"user[_-]?agent[^\n]{0,40}(Mozilla/5\.0|Chrome/\d|Safari/\d)", priority="P1", module="Crawler",
         title="A request pretends to be a browser",
         problem="The project rule is that the crawler identifies itself honestly; a browser user agent hides who is crawling.",
         recommendation="Use the project's own bot user agent for every outgoing request."),
    dict(code="tls_off", rx=r"verify\s*=\s*False", priority="P1", module="Security",
         title="TLS certificate checks switched off",
         problem="Requests with verify=False can be intercepted.",
         recommendation="Remove verify=False; if a site has a bad certificate, report it instead."),
    dict(code="public_secret", rx=r"NEXT_PUBLIC_[A-Z_]*(KEY|SECRET|TOKEN|PASSWORD)", priority="P0", module="Security",
         title="A secret may be exposed to the browser",
         problem="NEXT_PUBLIC_ variables are bundled into frontend code that anyone can read.",
         recommendation="Keep API keys on the backend; call them through a backend endpoint."),
    dict(code="hardcoded_key", rx=r"(gsk_[A-Za-z0-9]{20,}|sk-[A-Za-z0-9]{20,}|AIza[0-9A-Za-z_\-]{30,}|ghp_[A-Za-z0-9]{30,})",
         priority="P0", module="Security", title="An API key is written in the source code",
         problem="Keys in source code end up in git history and can be copied.",
         recommendation="Move it to backend/.env, rotate the key, and remove it from history."),
    dict(code="random_numbers", rx=r"\brandom\.(randint|uniform|random|choice)\(", priority="P1", module="Data accuracy",
         title="Random numbers in a production code path",
         problem="The project rule is never to show invented figures; random values can end up looking like data.",
         recommendation="Check each use. Randomness is fine for IDs or jitter; never for metrics shown to users.",
         path_filter=r"(services|agents|routers)"),
    dict(code="ranking_promise", rx=r"guarantee[sd]?\s+(#?1|first|top|page one|rankings?)|rank #?1 guaranteed", priority="P1",
         exclude=r"\b(no|not|never|cannot|can't|doesn't|don't|nobody|without)\b[^.]{0,30}guarantee",
         module="Product copy", title="Text promises rankings",
         problem="Nobody can guarantee Google rankings; promising them misleads users.",
         recommendation="Promise measurable work and reporting, not positions."),
    dict(code="ai_detector", rx=r"ai[_ -]?detect(or|ion)|gptzero|originality\.ai", priority="P2", module="Content writing",
         title="AI-detector scores used for content",
         problem="Google does not use AI-detector scores; they are unreliable and not a ranking signal.",
         recommendation="Judge content on usefulness, accuracy and intent instead.",
         source={"url": "https://developers.google.com/search/blog/2023/02/google-search-and-ai-content",
                 "title": "Google Search's guidance about AI-generated content"}),
    dict(code="word_count_rule", rx=r"(google|ranking)[^\n]{0,40}(requires?|needs?|minimum)[^\n]{0,20}\d{3,4}\s*words",
         priority="P2", module="Content writing", title="Text claims Google needs a word count",
         problem="Google has no preferred word count.",
         recommendation="Describe length as ‘enough to answer the query’, based on competing pages if anything.",
         source={"url": "https://developers.google.com/search/docs/fundamentals/creating-helpful-content",
                 "title": "Creating helpful, reliable, people-first content"}),
]


def _mask(line: str) -> str:
    return re.sub(r"(gsk_|sk-|AIza|ghp_)[A-Za-z0-9_\-]{6,}", lambda m: m.group(1) + "…(masked)", line.strip())[:200]


def scan() -> dict[str, list[dict]]:
    hits: dict[str, list[dict]] = {}
    for rel, exts in SCAN:
        base = ROOT / rel
        if not base.exists():
            continue
        for p in base.rglob("*"):
            sp = str(p)
            if not p.is_file() or p.suffix not in exts or any(s in sp for s in SKIP):
                continue
            try:
                text = p.read_text(encoding="utf-8", errors="ignore")
            except OSError:
                continue
            relp = p.relative_to(ROOT).as_posix()
            for rule in RULES:
                if rule.get("path_filter") and not re.search(rule["path_filter"], relp):
                    continue
                rx = re.compile(rule["rx"], 0 if rule.get("case") else re.I)
                ex = re.compile(rule["exclude"], re.I) if rule.get("exclude") else None
                for i, line in enumerate(text.splitlines(), 1):
                    if rx.search(line) and not (ex and ex.search(line)):
                        hits.setdefault(rule["code"], []).append({"file": relp, "line": i, "text": _mask(line)})
    return hits


def collect(db: Session) -> dict:
    hits = scan()
    n = 0
    for rule in RULES:
        found = hits.get(rule["code"])
        key = f"code|{rule['code']}"
        # earlier versions put the match count in the key (a new finding whenever it changed): adopt that finding
        legacy = db.query(Finding).filter(Finding.category == "product", Finding.module == rule["module"],
                                          Finding.title == rule["title"]).order_by(Finding.id.desc()).first()
        if legacy and legacy.fingerprint != fingerprint(f"product|{key}") and not find(db, "product", key):
            legacy.fingerprint = fingerprint(f"product|{key}")
            db.flush()
        if not found:
            resolve_key(db, "product", key, "the code review no longer finds this pattern in the source code.")
            continue
        _, is_new = record(db, New(
            key=key, category="product", module=rule["module"], title=rule["title"],
            finding=f"{len(found)} place(s) in the source code, e.g. {found[0]['file']}:{found[0]['line']}.",
            evidence={"matches": found[:25]}, problem=rule["problem"], recommendation=rule["recommendation"],
            guidance="Open each file and line listed in the evidence; some matches can be legitimate (comments, tests "
                     "of the rule itself).",
            verification="Re-run the CEO code review: the finding should not come back.",
            difficulty="low", priority=rule["priority"], confidence=70,
            confidence_note="Pattern match on source text; each match needs a human look.",
            basis="rule", sources=[rule["source"]] if rule.get("source") else []))
        n += int(is_new)
    db.commit()
    return {"rules_matched": len(hits), "findings": n, "matches": {k: len(v) for k, v in hits.items()}}
