"""Validation Agent: rule-based quality and safety checks on what the other agents produced.

It runs as the last step of content, on-page and campaign workflows, BEFORE a human decides. It never blocks or
edits anything: it attaches its findings to the report and to each pending approval, so the reviewer sees them.
Checks are deterministic (HEURISTIC label) and cover:
  * facts not supplied by the business (phone numbers, emails, prices, years, "X years of experience"),
  * unverifiable claims and ranking guarantees ("#1", "guaranteed", "first page of Google"),
  * SEO limits (title/meta length, one H1, keyword use and stuffing, duplicates across pages),
  * human-written style (stock AI phrases, very long sentences, readability),
  * campaign rules (spam wording, subject length, WhatsApp length and opt-out line, empty audience).
After a change is approved and applied, validate_page_change (website.py) confirms the page still renders.
"""
import re

from sqlalchemy import select

from ..models import AgentResult, Approval, GeneratedPage, Task
from ..services.audit_rules import DESC_MAX, DESC_MIN, TITLE_MAX, TITLE_MIN
from .base import Agent, AgentContext, AgentSkipped

AI_CLICHES = [
    "delve", "in today's fast-paced", "in today's digital", "ever-evolving", "unlock the power", "unlock your",
    "elevate your", "look no further", "game-changer", "game changer", "seamless", "seamlessly", "navigate the complexities",
    "a testament to", "tapestry", "embark on", "in the realm of", "harness the power", "cutting-edge", "state-of-the-art",
    "whether you're", "it's important to note", "in conclusion", "rest assured", "second to none", "unparalleled",
    "one-stop solution", "nestled in", "boasts", "robust", "leverage", "synergy", "revolutionize", "dive into",
]
SPAM_WORDS = ["free!!!", "act now", "100% free", "risk-free", "risk free", "winner", "cash bonus", "urgent",
              "limited time only", "click below", "no obligation", "earn money", "guaranteed income", "$$$"]
CLAIM_RE = re.compile(r"\bguarantee[ds]?\b|#\s?1\b|\bnumber one\b|\bbest in (?:the )?(?:city|town|country|world|"
                      r"business|industry)\b|\bfirst page of google\b|\brank(?:ed)? (?:first|#?1)\b|"
                      r"\btop[- ]rated\b|\baward[- ]winning\b|\bleading provider\b", re.I)
PHONE_RE = re.compile(r"(?<!\w)(?:\+?\d[\d\s\-().]{7,}\d)(?!\w)")
EMAIL_RE = re.compile(r"[\w.+-]+@[\w-]+\.[\w.]+")
PRICE_RE = re.compile(r"(?:[$£€₹]|\b(?:rs\.?|pkr|usd|aed|inr)\s?)\s?\d[\d,]*(?:\.\d+)?|\d[\d,]*\s?(?:dollars|rupees)\b", re.I)
YEAR_CLAIM_RE = re.compile(r"\b(?:since|established(?: in)?|est\.?|founded(?: in)?)\s+(?:19|20)\d{2}\b|"
                           r"\b\d+\+?\s+years?\s+(?:of\s+)?(?:experience|in business|serving)", re.I)
PERCENT_RE = re.compile(r"\b\d{1,3}(?:\.\d+)?\s?%")
TESTIMONIAL_RE = re.compile(r"[\"“][^\"”]{25,}[\"”]\s*[-–—]\s*[A-Z][a-z]+")


def _digits(s: str) -> str:
    return re.sub(r"\D", "", s)


def _syllables(word: str) -> int:
    word = word.lower().strip(".,!?;:'\"()")
    if not word:
        return 0
    groups = re.findall(r"[aeiouy]+", word)
    n = len(groups) - (1 if word.endswith("e") and len(groups) > 1 else 0)
    return max(1, n)


def readability(text: str) -> dict:
    """Flesch reading ease and average sentence length (documented formula; English only)."""
    sentences = [s for s in re.split(r"[.!?]+\s|\n+", text) if len(s.split()) >= 3]
    words = text.split()
    if len(words) < 30 or not sentences:
        return {"flesch": None, "avg_sentence_words": None}
    syl = sum(_syllables(w) for w in words)
    asl = len(words) / len(sentences)
    flesch = round(206.835 - 1.015 * asl - 84.6 * (syl / len(words)), 1)
    return {"flesch": flesch, "avg_sentence_words": round(asl, 1)}


def check(status: str, rule: str, detail: str) -> dict:
    return {"status": status, "rule": rule, "detail": detail}


def text_checks(text: str, facts_text: str) -> list[dict]:
    """Fact, claim, style and readability checks for any generated text."""
    out = []
    facts_lower, facts_digits = facts_text.lower(), _digits(facts_text)
    phones = [p for p in PHONE_RE.findall(text) if len(_digits(p)) >= 9 and _digits(p) not in facts_digits]
    if phones:
        out.append(check("fail", "invented_contact", f"Phone number not in your project facts: {phones[0].strip()}"))
    emails = [e for e in EMAIL_RE.findall(text) if e.lower() not in facts_lower]
    if emails:
        out.append(check("fail", "invented_contact", f"Email address not in your project facts: {emails[0]}"))
    prices = [p for p in PRICE_RE.findall(text) if _digits(p) and _digits(p) not in facts_digits]
    if prices:
        out.append(check("fail", "invented_price", f"Price not in your project facts: {prices[0].strip()}"))
    years = [y for y in YEAR_CLAIM_RE.findall(text) if y.lower() not in facts_lower]
    if years:
        out.append(check("fail", "invented_history", f"History claim not in your project facts: '{years[0]}'"))
    claims = sorted({c.lower() for c in CLAIM_RE.findall(text)})
    if claims:
        out.append(check("fail", "unverifiable_claim",
                         f"Unverifiable claim or ranking guarantee: {', '.join(claims[:5])}"))
    pcts = [p for p in PERCENT_RE.findall(text) if p.replace(" ", "") not in facts_text.replace(" ", "")]
    if pcts:
        out.append(check("warn", "unsourced_statistic", f"Statistic needs a source: {', '.join(pcts[:3])}"))
    if TESTIMONIAL_RE.search(text):
        out.append(check("warn", "possible_testimonial", "Looks like a quoted testimonial. Use only real, permitted reviews."))
    confirm = text.count("[CONFIRM]")
    if confirm:
        out.append(check("warn", "needs_confirmation", f"{confirm} detail(s) marked [CONFIRM] need your input"))
    lower = text.lower()
    cliches = [c for c in AI_CLICHES if re.search(r"\b" + re.escape(c) + r"\b", lower)]
    if cliches:
        out.append(check("warn", "ai_style_phrases",
                         f"Stock phrases that sound machine-written: {', '.join(cliches[:6])}"))
    r = readability(text)
    if r["avg_sentence_words"] and r["avg_sentence_words"] > 25:
        out.append(check("warn", "long_sentences", f"Average sentence is {r['avg_sentence_words']} words"))
    if r["flesch"] is not None and r["flesch"] < 40:
        out.append(check("warn", "hard_to_read", f"Flesch reading ease {r['flesch']} (below 40 is hard to read)"))
    return out


def seo_checks(title: str, meta: str, h1_count: int, body: str, keyword: str) -> list[dict]:
    out = []
    if not title:
        out.append(check("fail", "title_missing", "No title"))
    elif len(title) > TITLE_MAX:
        out.append(check("fail", "title_length", f"Title is {len(title)} characters (max {TITLE_MAX})"))
    elif len(title) < TITLE_MIN:
        out.append(check("warn", "title_length", f"Title is {len(title)} characters (min {TITLE_MIN})"))
    if meta and not DESC_MIN <= len(meta) <= DESC_MAX:
        out.append(check("warn", "meta_length", f"Meta description is {len(meta)} characters ({DESC_MIN}-{DESC_MAX})"))
    elif not meta:
        out.append(check("fail", "meta_missing", "No meta description"))
    if h1_count != 1:
        out.append(check("fail", "h1_count", f"{h1_count} H1 headings (should be exactly 1)"))
    if keyword:
        kw = keyword.lower()
        if kw not in f"{title} {body}".lower():
            out.append(check("warn", "keyword_missing", f"Target keyword '{keyword}' not used in the title or text"))
        words = max(1, len(body.split()))
        density = 100 * body.lower().count(kw) * len(kw.split()) / words
        if density > 3 and words > 100:
            out.append(check("warn", "keyword_stuffing", f"Keyword makes up {density:.1f}% of the text (keep under 3%)"))
    return out


def worst(checks: list[dict]) -> str:
    s = {c["status"] for c in checks}
    return "fail" if "fail" in s else "warn" if "warn" in s else "pass"


class ValidationAgent(Agent):
    name = "Validation Agent"
    description = ("Checks generated pages, briefs, on-page proposals and campaigns for invented facts, ranking "
                   "guarantees, SEO limits, machine-sounding style and spam before you review them.")

    def run(self, ctx: AgentContext) -> dict:
        db, p, wf = ctx.db, ctx.project, ctx.workflow_task
        facts = ctx.project_facts()
        facts_text = " ".join(str(v) for v in facts.values() if v) + " " + " ".join(
            str(v) for k, v in (ctx.inputs or {}).items() if isinstance(v, str))
        step_ids = db.scalars(select(Task.id).where(Task.parent_id == wf.id)).all()
        items: list[dict] = []

        # 1. Website pages written in this workflow.
        if any(s.get("pages_written") for s in ctx.shared.values() if isinstance(s, dict)):
            pages = db.scalars(select(GeneratedPage).where(GeneratedPage.project_id == p.id)
                               .order_by(GeneratedPage.position)).all()
            titles, metas = {}, {}
            for pg in pages:
                body = "\n".join([s.get("heading", "") + "\n" + s.get("body", "") for s in pg.sections] +
                                 [f.get("question", "") + "\n" + f.get("answer", "") for f in pg.faqs])
                checks = seo_checks(pg.title, pg.meta_description, 1 if pg.h1 else 0, body, pg.target_keyword)
                checks += text_checks(body, facts_text)
                if pg.title.lower() in titles:
                    checks.append(check("fail", "duplicate_title", f"Same title as page '{titles[pg.title.lower()]}'"))
                if pg.meta_description and pg.meta_description.lower() in metas:
                    checks.append(check("fail", "duplicate_meta", f"Same description as page '{metas[pg.meta_description.lower()]}'"))
                titles.setdefault(pg.title.lower(), pg.slug)
                metas.setdefault(pg.meta_description.lower(), pg.slug)
                items.append({"target": f"page: {pg.slug}", "status": worst(checks), "checks": checks,
                              "readability": readability(body)})

        # 2. Briefs and campaign drafts produced in this workflow.
        results = db.scalars(select(AgentResult).where(AgentResult.task_id.in_(step_ids))).all() if step_ids else []
        for r in results:
            if r.result_type == "content_brief":
                draft = r.output.get("draft_markdown", "")
                checks = seo_checks(r.output.get("title", ""), r.output.get("meta_description", ""),
                                    len(re.findall(r"^# ", draft, re.M)) or 1, draft, r.output.get("target_keyword", ""))
                checks += text_checks(draft, facts_text)
                items.append({"target": f"brief: {r.output.get('topic', '')}", "status": worst(checks),
                              "checks": checks, "readability": readability(draft)})
            elif r.result_type in ("email_campaign_draft", "whatsapp_campaign_draft"):
                checks = self._campaign_checks(r.result_type.split("_")[0], r.output, facts_text)
                items.append({"target": r.result_type.replace("_", " "), "status": worst(checks), "checks": checks})

        # 3. Pending approvals from this workflow: attach findings so the reviewer sees them.
        approvals = db.scalars(select(Approval).where(Approval.task_id == wf.id, Approval.decision == "pending")).all()
        for a in approvals:
            if a.action_type == "approve_content":
                d = a.payload.get("draft", {})
                body = "\n".join([d.get("direct_answer", ""), d.get("body_markdown", "")] +
                                 [f"{f.get('q', '')}\n{f.get('a', '')}" for f in d.get("faq") or [] if isinstance(f, dict)])
                checks = seo_checks(d.get("title_tag", ""), d.get("meta_description", ""), 1 if d.get("h1") else 0,
                                    body, a.target)
                checks += text_checks(body, facts_text + " " + a.payload.get("check_context", {}).get("facts_text", ""))
            elif a.action_type == "send_campaign":
                checks = self._campaign_checks(a.payload.get("channel", ""), a.payload.get("draft", {}), facts_text)
                if not a.payload.get("contact_ids"):
                    checks.append(check("fail", "empty_audience", "No consenting contacts match this campaign"))
            else:
                v = a.proposed_value
                checks = text_checks(v, facts_text)
                if a.field == "title" and not TITLE_MIN <= len(v) <= TITLE_MAX:
                    checks.append(check("warn", "title_length", f"{len(v)} characters ({TITLE_MIN}-{TITLE_MAX})"))
                if a.field == "meta_description" and not DESC_MIN <= len(v) <= DESC_MAX:
                    checks.append(check("warn", "meta_length", f"{len(v)} characters ({DESC_MIN}-{DESC_MAX})"))
                if a.field == "h1" and len(v) > 90:
                    checks.append(check("warn", "h1_length", f"{len(v)} characters"))
                if a.action_type == "update_external_page":
                    checks.append(check("warn", "manual_publish", "External site: you must apply this change yourself"))
            a.payload = {**(a.payload or {}), "validation": {"status": worst(checks), "checks": checks}}
            items.append({"target": f"approval #{a.id}: {a.target} {a.field}".strip(), "status": worst(checks),
                          "checks": checks})
        db.commit()

        if not items:
            raise AgentSkipped("Nothing new to validate in this workflow.")
        totals = {s: sum(1 for i in items if i["status"] == s) for s in ("pass", "warn", "fail")}
        ctx.save_result("validation_report", "heuristic", {"items": items, "totals": totals,
                        "note": "Rule-based checks. They flag likely problems; you make the final decision."},
                        source="One-Stop SEO validation rules")
        return totals

    @staticmethod
    def _campaign_checks(channel: str, draft: dict, facts_text: str) -> list[dict]:
        checks: list[dict] = []
        if channel == "email":
            body = draft.get("body", "")
            for s in draft.get("subject_lines") or []:
                if len(s) > 60:
                    checks.append(check("warn", "subject_length", f"Subject is {len(s)} characters: '{s[:70]}'"))
                if sum(1 for w in s.split() if len(w) > 3 and w.isupper()) >= 2 or s.count("!") > 1:
                    checks.append(check("warn", "shouty_subject", f"Capitals or exclamation marks look like spam: '{s}'"))
            text = " ".join([body, *(draft.get("subject_lines") or [])] +
                            [f.get("body", "") for f in draft.get("follow_ups") or [] if isinstance(f, dict)])
        else:
            body = draft.get("message", "")
            if len(body) > 1024:
                checks.append(check("fail", "whatsapp_length", f"{len(body)} characters (WhatsApp template limit 1024)"))
            if not re.search(r"\bstop\b|unsubscribe|opt[- ]out", body, re.I):
                checks.append(check("fail", "missing_opt_out", "No opt-out instruction such as 'Reply STOP to unsubscribe'"))
            text = " ".join([body] + [f.get("message", "") for f in draft.get("follow_ups") or [] if isinstance(f, dict)])
        spam = [w for w in SPAM_WORDS if w in text.lower()]
        if spam:
            checks.append(check("warn", "spam_words", f"Words that trigger spam filters: {', '.join(spam)}"))
        return checks + text_checks(text, facts_text)
