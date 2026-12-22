"""Independent review of one generated article (the platform's `content_draft` output).

Rules on the text itself. It does not use AI-detector scores (they are not a Google signal), does not require a
word count or keyword density, and does not invent authors, credentials or sources: missing ones are reported.
An optional AI review (CEO_AI_REVIEW=true) adds a labelled opinion on intent and gaps.
"""
from __future__ import annotations

import json
import re
from collections import Counter

PLACEHOLDER = re.compile(r"\[(insert|add|your|todo|tbd|placeholder|company|city|phone|name)[^\]]*\]|lorem ipsum|\bTODO\b|XXX",
                         re.I)
CLAIM = re.compile(r"\b(\d{1,3}(?:[.,]\d+)?\s?%|\d{2,}[,\d]*\s+(?:people|customers|users|visitors|studies|years)|"
                   r"studies show|research shows|experts agree|scientifically proven|guaranteed|best in the world|"
                   r"#1|number one|100% safe)\b", re.I)
LINK = re.compile(r"\[[^\]]+\]\((https?://[^)]+)\)|https?://\S+")


def _issue(code, severity, title, detail, **evidence) -> dict:
    return {"code": code, "severity": severity, "title": title, "detail": detail, "evidence": evidence}


def _words(t: str) -> list[str]:
    return re.findall(r"[a-zA-Z\u00C0-\u024F']+", (t or "").lower())


def evaluate(out: dict, keyword: str) -> dict:
    d = out.get("draft") or {}
    body = d.get("body_markdown") or ""
    title, meta, h1 = d.get("title_tag") or "", d.get("meta_description") or "", d.get("h1") or ""
    kw = (keyword or "").lower().strip()
    kw_words = [w for w in _words(kw) if len(w) > 2]
    words = _words(body)
    n = len(words)
    issues: list[dict] = []
    m: dict = {"words": n}

    # A. Search intent: is the topic in the title / H1, is there a direct answer early on
    def covers(text: str) -> bool:
        tw = set(_words(text))
        return bool(kw_words) and sum(1 for w in kw_words if w in tw or w.rstrip("s") in tw) / len(kw_words) >= 0.6
    if kw and not covers(title + " " + h1):
        issues.append(_issue("title_off_topic", "high", "Title and H1 do not match the target keyword",
                             f"Neither the title “{title}” nor the H1 “{h1}” contains most words of “{keyword}”."))
    if not (d.get("direct_answer") or "").strip():
        first = body.split("\n\n", 2)[0] if body else ""
        if not covers(first):
            issues.append(_issue("no_direct_answer", "medium", "No direct answer near the top",
                                 "The first paragraph does not address the keyword; searchers may not see the answer quickly."))

    # B. Structure
    heads = re.findall(r"^(#{1,6})\s+(.+)$", body, re.M)
    levels = [len(h[0]) for h in heads]
    m["headings"] = len(heads)
    skips = [f"H{a} → H{b}" for a, b in zip(levels, levels[1:]) if b > a + 1]
    if n > 600 and sum(1 for lv in levels if lv == 2) < 2:
        issues.append(_issue("few_sections", "medium", "Long article with few sections",
                             f"{n} words but {sum(1 for lv in levels if lv == 2)} H2 sections; hard to scan."))
    if skips:
        issues.append(_issue("heading_skips", "low", "Heading levels skip", ", ".join(skips[:5])))
    dup_heads = [h for h, c in Counter(h[1].strip().lower() for h in heads).items() if c > 1]
    if dup_heads:
        issues.append(_issue("duplicate_headings", "low", "Repeated headings", ", ".join(dup_heads[:5])))

    # C. Repetition and stuffing
    sentences = [s.strip().lower() for s in re.split(r"(?<=[.!?])\s+", re.sub(r"[#*>`_-]", " ", body)) if len(s.split()) >= 6]
    rep = [s for s, c in Counter(sentences).items() if c > 1]
    m["repeated_sentences"] = len(rep)
    if rep:
        issues.append(_issue("repeated_sentences", "medium", "Sentences repeated word for word",
                             f"{len(rep)} sentences appear more than once.", examples=[s[:120] for s in rep[:3]]))
    if kw and n:
        hits = len(re.findall(r"\b" + re.escape(kw) + r"\b", body.lower()))
        density = round(hits * max(1, len(kw.split())) * 100 / n, 2)
        m["keyword_share_pct"] = density
        if density > 3.0 and hits >= 8:
            issues.append(_issue("stuffing", "medium", "Keyword repeated very often",
                                 f"“{keyword}” appears {hits} times ({density}% of words). Reads as keyword stuffing."))
    trigrams = Counter(zip(words, words[1:], words[2:]))
    common = [" ".join(t) for t, c in trigrams.most_common(3) if c >= 12 and not set(t) <= {"the", "of", "and", "to", "a", "in"}]
    if common:
        issues.append(_issue("phrase_repetition", "low", "Same phrases repeated", ", ".join(common)))

    # D. Claims, placeholders, sources (trust)
    ph = PLACEHOLDER.findall(body + " " + title + " " + meta)
    if ph:
        issues.append(_issue("placeholders", "high", "Unfilled placeholders",
                             f"{len(ph)} placeholders such as “{ph[0] if isinstance(ph[0], str) else ph[0][0]}” remain."))
    claims = sorted({c if isinstance(c, str) else c[0] for c in CLAIM.findall(body)})
    links = LINK.findall(body)
    m.update({"claims": len(claims), "links": len(links)})
    to_verify = d.get("claims_to_verify") or []
    if claims and not links:
        issues.append(_issue("claims_without_sources", "high" if len(claims) >= 3 else "medium",
                             "Figures and strong claims with no sources",
                             f"{len(claims)} figures or strong claims and no outbound source links.", examples=claims[:8]))
    if to_verify:
        issues.append(_issue("unverified_claims", "medium", "Claims the writer flagged for checking",
                             f"{len(to_verify)} claims are marked ‘to verify’ and must be checked before publishing.",
                             examples=[str(c)[:120] for c in to_verify[:5]]))
    facts = (out.get("checks") or {}).get("facts_needed") or d.get("facts_needed") or []
    if facts:
        issues.append(_issue("facts_needed", "medium", "Business facts still needed",
                             "The article needs facts only the business can give: " + ", ".join(map(str, facts[:6]))))

    # E. On-page basics
    if not (10 <= len(title) <= 65):
        issues.append(_issue("title_length", "low", "Title length", f"{len(title)} characters (aim for about 30–60)."))
    if not (70 <= len(meta) <= 165):
        issues.append(_issue("meta_length", "low", "Meta description length", f"{len(meta)} characters (aim for about 120–160)."))
    if not (d.get("internal_link_suggestions") or re.search(r"\]\(/", body)):
        issues.append(_issue("no_internal_links", "low", "No internal links", "No links to other pages of the site."))
    schema = d.get("schema_jsonld")
    if schema:
        try:
            obj = json.loads(schema) if isinstance(schema, str) else schema
            types = [x.get("@type") for x in (obj if isinstance(obj, list) else obj.get("@graph", [obj]))
                     if isinstance(x, dict)]
            m["schema_types"] = types
            if "FAQPage" in types and not d.get("faq"):
                issues.append(_issue("faq_schema_without_faq", "medium", "FAQ markup without a visible FAQ",
                                     "Structured data must describe content that is visible on the page."))
        except (ValueError, AttributeError):
            issues.append(_issue("schema_invalid", "medium", "Structured data is not valid JSON",
                                 "The JSON-LD block could not be parsed."))

    # F. E-E-A-T signals that must come from the business (reported, never invented)
    if not re.search(r"\b(author|written by|reviewed by|about us|our team)\b", body, re.I):
        issues.append(_issue("no_author", "low", "No author or reviewer shown",
                             "Readers cannot see who wrote or checked this. Add the real author; do not invent one."))
    label = (out.get("label") or {}).get("data_label")
    m["label"] = label

    weights = {"high": 18, "medium": 7, "low": 2}
    score = max(0, 100 - sum(weights[i["severity"]] for i in issues))
    return {"score": score, "issues": issues, "metrics": m}


METHOD = ("Rules on the draft text: keyword in title/H1, early answer, section structure, heading order, repeated "
          "sentences and phrases, keyword share, placeholders, figures without sources, claims flagged to verify, "
          "title/meta length, internal links, JSON-LD validity, visible author. No word-count target and no AI-detector "
          "score. Score = 100 − 18 per high, 7 per medium, 2 per low issue.")


def ai_review(out: dict, keyword: str) -> dict | None:
    """Optional opinion from the configured AI model (labelled ai). Returns None when AI is off or fails."""
    from ...config import settings
    if not settings.ceo_ai_review or not settings.llm_enabled:
        return None
    from ...services import llm
    d = out.get("draft") or {}
    text = (d.get("body_markdown") or "")[:12000]
    try:
        return llm.complete_json_system(
            "You review SEO articles for search-intent fit and usefulness. Be specific and brief. Never invent facts.",
            f"Target keyword: {keyword}\nTitle: {d.get('title_tag')}\n\nArticle:\n{llm.wrap_untrusted(text)}\n\n"
            'Return JSON: {"intent_satisfied": true|false, "missing_subtopics": [..max 5], '
            '"unsupported_claims": [..max 5], "verdict": "one sentence"}',
            {"intent_satisfied": bool, "missing_subtopics": list, "verdict": str}, max_tokens=900)
    except Exception:  # noqa: BLE001 - an AI failure must not stop the rule review
        return None
