"""Stage 4: code checks on an AI-written draft. The AI is not trusted to check itself.

Runs before a draft is saved and again on every edit. Rules:
  * title <= 60 characters, meta description <= 160
  * main keyword in the title, H1 and first 100 words
  * a direct answer within the first 60 words
  * keyword density under the limit (stuffing is flagged)
  * every content gap from the analysis is covered
  * numbers, phone numbers, emails, names and places not found in the approved facts are flagged
  * the draft cannot be approved while any [FACT NEEDED: ...] marker remains
  * originality: manual review for now (a plagiarism API is future work)

Research-based checks (reports/Content ranking in Google and AI.md), grouped as Google / AI search / Local:
  * leftover chatbot text ("As an AI language model...") blocks approval: Google's rater guidelines name it
  * [WRITE: ...] markers from the no-AI structured draft block approval until the section is written
  * answer-first, self-contained sections and sub-question (fan-out) coverage: AI Overviews / LLM passages
  * evidence density (statistics, quotations, cited sources): GEO paper, KDD 2024
  * author byline, freshness of years mentioned, readability
  * local pages: city in title/H1/opening, and near-duplicate (doorway) check against your other drafts
"""
import re

from ..config import settings

FACT_NEEDED_RE = re.compile(r"\[FACT NEEDED:?\s*([^\]]*)\]", re.I)
NUMBER_RE = re.compile(r"(?<![\w.])(?:[$€£₨]|rs\.?\s?|pkr\s?|usd\s?)?\d[\d,]*(?:\.\d+)?\s?(?:%|percent|k\b|m\b)?", re.I)
PHONE_RE = re.compile(r"(?:\+?\d[\d\s().-]{7,}\d)")
EMAIL_RE = re.compile(r"[\w.+-]+@[\w-]+\.[\w.]+")
CAP_RE = re.compile(r"^[A-Z][a-zA-Z'’-]+$")
STOP = {"the", "and", "for", "with", "that", "this", "from", "your", "you", "are", "what", "how", "why", "when",
        "which", "who", "does", "can", "into", "about", "their", "they", "them", "have", "has", "was", "were",
        "will", "not", "but", "its", "our", "out", "all", "any", "more", "most", "best", "use", "using"}
SENTENCE_STARTERS = {"The", "A", "An", "This", "That", "These", "Those", "It", "If", "When", "What", "How", "Why",
                     "Yes", "No", "For", "In", "On", "To", "You", "Your", "We", "Our", "Most", "Many", "Some",
                     "Each", "Every", "Use", "Check", "Ask", "Key", "FAQ", "Q", "And", "But", "Or", "So", "As",
                     "Do", "Don't", "Is", "Are", "Can", "Should", "Will", "After", "Before", "Then", "Also", "Here",
                     "Not", "One", "Two", "Three", "First", "Second", "Third", "Finally", "Next", "Step"}


def chk(status: str, name: str, detail: str, blocking: bool = False, group: str = "Google", basis: str = "") -> dict:
    return {"status": status, "name": name, "detail": detail, "blocking": blocking, "group": group, "basis": basis}


WRITE_RE = re.compile(r"\[WRITE:?\s*([^\]]*)\]", re.I)
LEFTOVER_RE = re.compile(
    r"as an ai( language model)?|as a (large )?language model|i (cannot|can't|don't have the ability to) "
    r"(browse|access)|my (knowledge|training) (cutoff|cut-off|data)|as of my last (update|training)|"
    r"i don't have real-time|i hope this helps|certainly[!,] here(?:'s| is)|regenerate response|"
    r"here is (an?|the) (article|blog post|draft)", re.I)
CLICHE_RE = re.compile(
    r"\b(delve|delves|delving|tapestry|game[- ]changer|unlock(?:ing)? the (?:power|secrets?)|in today's "
    r"(?:fast-paced |digital )?(?:world|landscape|age)|ever-evolving|navigat(?:e|ing) the (?:world|complexities)|"
    r"comprehensive guide|look no further|embark on|elevate your|seamless(?:ly)?|testament to|"
    r"in conclusion|it'?s important to note)\b", re.I)
REFERENTIAL_START = re.compile(r"^(as (mentioned|noted|discussed) (above|earlier|before)|this|these|that|those|it|they|"
                               r"he|she|also|however|furthermore|moreover|additionally)\b", re.I)
STAT_RE = re.compile(r"\b\d[\d,.]*\s?(%|percent|per cent|times|x\b|million|billion|thousand|km|miles|hours?|"
                     r"days?|minutes?|years?|people|customers|users|aed|usd|pkr|rs|\$)|[$€£]\s?\d", re.I)
QUOTE_RE = re.compile(r"(^>\s.+|[\"“][^\"”]{25,}[\"”])", re.M)
CITE_RE = re.compile(r"\[[^\]]+\]\(https?://[^)]+\)|\baccording to\b|\bsource:|\(source\b|\bstudy by\b|"
                     r"\breport(ed)? by\b|\bdata from\b", re.I)
YEAR_RE = re.compile(r"\b(19[5-9]\d|20[0-4]\d)\b")


def sections(md: str) -> list[tuple[str, str]]:
    """(H2 heading, section text) pairs from the body markdown."""
    parts = re.split(r"^##\s+(.+)$", md or "", flags=re.M)
    return [(parts[i].strip(), parts[i + 1]) for i in range(1, len(parts) - 1, 2)]


def first_paragraph(text: str) -> str:
    for block in re.split(r"\n\s*\n", text or ""):
        b = block.strip()
        if b and not b.startswith("#"):
            return b
    return ""


def shingles(text: str, n: int = 5) -> set:
    w = _norm(text).split()
    return {" ".join(w[i:i + n]) for i in range(max(0, len(w) - n + 1))}


def similarity(a: str, b: str, mask: list[str] | None = None) -> float:
    """Jaccard similarity of 5-word shingles, with place names masked (so only the city swap is ignored)."""
    for m in mask or []:
        if m and m.strip():
            rx = re.compile(re.escape(m.strip()), re.I)
            a, b = rx.sub(" PLACE ", a), rx.sub(" PLACE ", b)
    sa, sb = shingles(a), shingles(b)
    return len(sa & sb) / len(sa | sb) if sa and sb else 0.0


def fingerprint(text: str, keep: int = 4, cap: int = 4000) -> list[int]:
    """Stable sample of a page's 5-word phrases (CRC32, keep 1 in `keep`), stored with the research so a draft
    can later be checked for copied phrasing without storing competitors' full text."""
    import zlib
    out = sorted({h for h in (zlib.crc32(s.encode()) for s in shingles(text)) if h % keep == 0})
    return out[:cap]


def originality(draft: dict, research: dict | None) -> dict | None:
    """Share of the draft's sampled 5-word phrases that also appear on each competitor page (measured)."""
    pages = [p for p in (research or {}).get("top_pages") or [] if p.get("fingerprint")]
    if not pages:
        return None
    mine = set(fingerprint(full_text(draft), cap=100000))
    if not mine:
        return None
    worst = max(({"url": p["url"], "share": len(mine & set(p["fingerprint"])) / len(mine)} for p in pages),
                key=lambda x: x["share"])
    return {"max_share": round(worst["share"], 3), "url": worst["url"], "pages_compared": len(pages)}


def research_checks(draft: dict, keyword: str, opts: dict | None = None) -> list[dict]:
    """Checks from the content-ranking research. opts: author, city, fan_out, other_drafts, current_year."""
    o = opts or {}
    out: list[dict] = []
    text = full_text(draft)
    raw_all = " ".join([draft.get("title_tag", ""), draft.get("meta_description", ""), draft.get("h1", ""),
                        draft.get("direct_answer", ""), draft.get("body_markdown", ""),
                        " ".join(f"{f.get('q', '')} {f.get('a', '')}" for f in draft.get("faq") or []
                                 if isinstance(f, dict))])
    body = draft.get("body_markdown", "")

    # Google: leftover chatbot text (rater guidelines, Jan 2025) blocks approval.
    left = sorted({m.group(0) for m in LEFTOVER_RE.finditer(raw_all)})
    out.append(chk("fail" if left else "pass", "leftover_chatbot_text",
                   ("Remove: " + "; ".join(left[:6])) if left else "None found", blocking=bool(left),
                   basis="Google Search Quality Rater Guidelines (Jan 2025) give leftover AI phrasing as a "
                         "lowest-quality example"))
    writes = [m.strip() or "section" for m in WRITE_RE.findall(raw_all)]
    if writes:
        out.append(chk("fail", "sections_to_write", f"{len(writes)} [WRITE] placeholder(s) left to write in "
                       "your own words", blocking=True,
                       basis="No-AI structured draft: these parts need your own words"))
    cl = sorted({m.group(0).lower() for m in CLICHE_RE.finditer(text)})
    out.append(chk("warn" if cl else "pass", "ai_style_phrases", ("Rewrite: " + ", ".join(cl[:10])) if cl else
                   "None found", basis="Editorial: stock phrases read as mass-produced; heuristic list"))

    # Google: author byline (Google 'Who' question, E-E-A-T).
    author = (o.get("author") or "").strip()
    out.append(chk("pass" if author else "warn", "author_byline",
                   f"Byline: {author}" if author else "No author given. Add a real author name and their "
                   "relevant experience (Google's 'Who created it?' question).",
                   basis="Google: Creating helpful, reliable, people-first content"))

    # Google: freshness of years mentioned.
    year = int(o.get("current_year") or 0)
    if year:
        old = sorted({int(y) for y in YEAR_RE.findall(text) if int(y) < year - 2})
        out.append(chk("warn" if old else "pass", "dated_references",
                       f"Years mentioned: {', '.join(map(str, old[:8]))}. Check these are still current or "
                       "clearly historical." if old else "No old years mentioned",
                       basis="Ahrefs (vendor): AI-cited pages are fresher than Google's top results"))

    # Readability.
    sents = [s for s in re.split(r"(?<=[.!?])\s+", text) if len(s.split()) > 2]
    avg = round(sum(len(s.split()) for s in sents) / len(sents), 1) if sents else 0
    long_paras = [p for p in re.split(r"\n\s*\n", _strip_md(body)) if len(p.split()) > 120]
    out.append(chk("pass" if avg <= 22 and not long_paras else "warn", "readability",
                   f"Average sentence {avg} words (aim <= 22); {len(long_paras)} paragraph(s) over 120 words",
                   basis="Editorial heuristic"))

    # AI search: answer-first, self-contained sections (judged only once the sections are written).
    secs = sections(body) if not writes else []
    if writes:
        out.append(chk("manual", "ai_search_checks_pending", "Answer-first sections, sub-questions and evidence are "
                       "checked once the [WRITE] sections are written", group="AI search"))
    if secs:
        good, weak = 0, []
        for h, t in secs:
            fp = _strip_md(first_paragraph(t)).strip()
            n = len(fp.split())
            if 12 <= n <= 90 and not REFERENTIAL_START.match(fp) and not fp.startswith(("-", "*", "|", "1.")):
                good += 1
            else:
                weak.append(h)
        ratio = good / len(secs)
        out.append(chk("pass" if ratio >= 0.7 else "warn", "answer_first_sections",
                       f"{good} of {len(secs)} H2 sections open with a self-contained answer"
                       + (f". Rework: {'; '.join(weak[:6])}" if weak else ""), group="AI search",
                       basis="Google AI features docs + citation studies: AI answers quote standalone passages "
                             "(heuristic; no causal proof)"))
    # AI search: sub-question (query fan-out) coverage.
    fan = [q for q in o.get("fan_out") or [] if q] if not writes else []
    if fan:
        stems = {_stem(w) for w in _norm(text).split()}
        miss = [q for q in fan if not gap_covered(q, stems)[0]]
        cov = (len(fan) - len(miss)) / len(fan)
        out.append(chk("pass" if cov >= 0.6 else "warn", "sub_questions_answered",
                       f"{len(fan) - len(miss)} of {len(fan)} related searches answered"
                       + (f". Missing: {'; '.join(miss[:8])}" if miss else ""), group="AI search",
                       basis="Google: AI Mode/AI Overviews run 'query fan-out' over related sub-questions"))
    # AI search: evidence density (GEO paper).
    stats = len(STAT_RE.findall(FACT_NEEDED_RE.sub(" ", text)))
    quotes = len(QUOTE_RE.findall(body))
    cites = len(CITE_RE.findall(body))
    score = (stats >= 2) + (cites >= 2) + (quotes >= 1)
    if not writes:
        out.append(chk("pass" if score >= 2 else "warn", "evidence_for_ai_citation",
                       f"{stats} statistic(s), {cites} cited source(s), {quotes} quotation(s). Add sourced numbers, "
                       "named sources and expert quotes where true." if score < 2 else
                       f"{stats} statistic(s), {cites} cited source(s), {quotes} quotation(s)", group="AI search",
                       basis="GEO paper (KDD 2024): statistics, quotations and cited sources raised visibility "
                             "~28-43% in generative engines"))

    # Google: internal links point to real pages of your site, with descriptive anchors.
    if o.get("website"):
        from .internal_links import check as link_check
        c = link_check(draft, [{"url": u} for u in o.get("site_urls") or []], o["website"])
        if c:
            out.append(c)

    # Local.
    city = (o.get("city") or "").strip()
    if city:
        first100 = " ".join(text.split()[:100])
        where = [n for n, t in (("title", draft.get("title_tag", "")), ("H1", draft.get("h1", "")),
                                ("first 100 words", first100)) if _contains(t, city)]
        out.append(chk("pass" if len(where) >= 2 else "warn", "city_in_key_places",
                       f"'{city}' in: {', '.join(where) or 'none'} (aim: title, H1, opening)", group="Local",
                       basis="Whitespark 2026 expert survey: city/neighbourhood relevance is a top local-organic "
                             "factor (opinion, not measured)"))
    others = [d for d in o.get("other_drafts") or [] if d.get("text")]
    if others:
        mask = [city] + [d.get("city", "") for d in others]
        worst = max(((similarity(text, d["text"], mask), d.get("title", "another draft")) for d in others),
                    key=lambda x: x[0])
        pct = round(worst[0] * 100)
        out.append(chk("fail" if pct >= 60 else "warn" if pct >= 35 else "pass", "doorway_page_risk",
                       f"{pct}% the same as '{worst[1]}' after masking city names"
                       + (". Add details unique to this place or service." if pct >= 35 else ""), group="Local",
                       basis="Google spam policies: near-duplicate city pages are 'doorway' abuse. Threshold "
                             "is our own (Google publishes none)"))
    return out


def _norm(s: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"[^\w\s]", " ", (s or "").lower())).strip()


def _strip_md(md: str) -> str:
    md = re.sub(r"```.*?```", " ", md or "", flags=re.S)
    md = re.sub(r"!\[[^\]]*\]\([^)]*\)", " ", md)
    md = re.sub(r"\[([^\]]+)\]\([^)]*\)", r"\1", md)
    md = re.sub(r"^#{1,6}\s*", "", md, flags=re.M)
    md = re.sub(r"[*_`>|]", " ", md)
    return md


def full_text(draft: dict) -> str:
    """The article as a reader sees it: H1, direct answer, body, FAQ."""
    faq = "\n".join(f"{f.get('q', '')}\n{f.get('a', '')}" for f in draft.get("faq") or [] if isinstance(f, dict))
    return "\n".join([draft.get("h1", ""), draft.get("direct_answer", ""), _strip_md(draft.get("body_markdown", "")), faq])


def proper_names(text: str) -> list[str]:
    """Capitalised word runs that do not start a sentence or line (likely names, brands, places)."""
    names = []
    for sentence in re.split(r"[.!?:\n]+", text or ""):
        tokens = [t.strip(",;()\"'“”") for t in sentence.split()]
        run: list[str] = []
        for i, tok in enumerate(tokens + [""]):
            if i > 0 and CAP_RE.match(tok):
                run.append(tok)
            else:
                if run:
                    names.append(" ".join(run))
                run = []
    return names


def _contains(text: str, keyword: str) -> bool:
    return bool(keyword) and f" {_norm(keyword)} " in f" {_norm(text)} "


def _stem(w: str) -> str:
    return w[:5] if len(w) > 5 else w


def gap_covered(gap: str, text_norm_words: set[str]) -> tuple[bool, list[str]]:
    words = [w for w in _norm(gap).split() if len(w) > 3 and w not in STOP]
    if not words:
        return True, []
    missing = [w for w in words if _stem(w) not in text_norm_words]
    return len(missing) <= len(words) * 0.4, missing


def _gap_text(g) -> str:
    if isinstance(g, str):
        return g
    if isinstance(g, dict):
        return str(g.get("topic") or g.get("gap") or g.get("question") or g.get("name") or next(iter(g.values()), ""))
    return str(g)


def content_score(draft: dict, research: dict | None, seo_checks: list[dict]) -> dict:
    if any(c["name"] == "sections_to_write" for c in seo_checks):
        return {"score": None, "parts": [], "label": "heuristic",
                "note": "Not scored yet: write the [WRITE] sections first, then save to score the draft."}
    """0-100 score against the collected SERP research (heuristic, like SERP-based editors).

    Parts that have no research data are left out and the weights re-balanced, so a missing source never
    counts as a zero or as a pass.
    """
    research = research or {}
    text = full_text(draft)
    stems = {_stem(w) for w in _norm(text).split()}
    words = len(text.split())
    parts: list[dict] = []

    core = [c for c in seo_checks if c["name"] in ("title_length", "meta_length", "keyword_in_title", "keyword_in_h1",
                                                   "keyword_in_first_100_words", "keyword_in_an_h2", "direct_answer",
                                                   "keyword_density", "content_gaps_covered", "fact_needed_markers")]
    if core:
        ok = sum(1 if c["status"] == "pass" else 0.5 if c["status"] == "warn" else 0 for c in core)
        parts.append({"name": "SEO basics", "weight": 35, "value": ok / len(core),
                      "detail": f"{sum(c['status'] == 'pass' for c in core)} of {len(core)} checks pass"})

    def coverage(name, weight, items, label):
        items = [i for i in items if i]
        if not items:
            return
        hit = [i for i in items if gap_covered(i, stems)[0]]
        missing = [i for i in items if i not in hit]
        parts.append({"name": name, "weight": weight, "value": len(hit) / len(items),
                      "detail": f"{len(hit)} of {len(items)} {label} used", "missing": missing[:15]})

    coverage("Competitor topics", 20, [c["topic"] for c in research.get("common_headings") or []][:25],
             "topics covered by 3+ top pages")
    coverage("Entities", 15, [e["name"] for e in (research.get("entities") or {}).get("items") or []][:20],
             "top entities")
    coverage("Related terms", 10, [t["term"] for t in research.get("related_terms") or []][:20], "related terms")
    coverage("Questions answered", 10, [f["question"] for f in research.get("faqs") or []][:10], "top questions")

    ai = [c for c in seo_checks if c.get("group") == "AI search"]
    if ai:
        parts.append({"name": "AI-search readiness", "weight": 15,
                      "value": sum(1 if c["status"] == "pass" else 0.4 if c["status"] == "warn" else 0 for c in ai) / len(ai),
                      "detail": "Answer-first sections, sub-questions answered, evidence (statistics, sources, quotes)"})

    # Readability: average sentence length (shorter reads easier; 20 words or fewer is ideal).
    sents = [x for x in re.split(r"(?<=[.!?])\s+", text) if len(x.split()) > 2]
    if sents:
        avg = sum(len(x.split()) for x in sents) / len(sents)
        parts.append({"name": "Readability", "weight": 10, "value": max(0.0, min(1.0, (35 - avg) / 15)),
                      "detail": f"average sentence {avg:.1f} words (20 or fewer is easiest to read)"})

    # Internal links: about one relevant link per 300 words, at least 2.
    site = ((draft.get("internal_links_source") or {}).get("website") or "").lower()
    host = re.sub(r"^https?://(www\.)?", "", site).split("/")[0]
    links = re.findall(r"\]\((https?://[^)\s]+)\)", draft.get("body_markdown") or "")
    if host:
        internal = [u for u in links if host in u.lower()]
        want = max(2, words // 300)
        parts.append({"name": "Internal links", "weight": 10, "value": min(1.0, len(internal) / want),
                      "detail": f"{len(internal)} links to your site (aim for about {want})"})
    external = [u for u in links if not host or host not in u.lower()]

    # E-E-A-T signals that can be checked in the text.
    by_name = {c["name"]: c["status"] for c in seo_checks}
    eeat = [("author byline", by_name.get("author_byline") == "pass"),
            ("evidence (statistics, sources, quotes)", by_name.get("evidence_for_ai_citation") == "pass"),
            ("no unfilled facts", by_name.get("fact_needed_markers") == "pass"),
            ("cites outside sources", bool(external))]
    parts.append({"name": "E-E-A-T signals", "weight": 10, "value": sum(ok for _, ok in eeat) / len(eeat),
                  "detail": ", ".join(f"{n}: {'yes' if ok else 'no'}" for n, ok in eeat),
                  "missing": [n for n, ok in eeat if not ok]})

    orig = originality(draft, research)
    if orig is not None:
        parts.append({"name": "Originality", "weight": 10, "value": max(0.0, 1 - orig["max_share"] / 0.25),
                      "detail": f"{round(orig['max_share'] * 100, 1)}% phrase overlap with the closest competitor page"})

    counts = sorted(p["word_count"] for p in research.get("top_pages") or [] if p.get("word_count"))
    if counts:
        median = counts[len(counts) // 2]
        ratio = words / median if median else 1
        value = 1.0 if 0.8 <= ratio <= 1.6 else max(0.0, min(ratio / 0.8, 1.0)) if ratio < 0.8 else 0.8
        parts.append({"name": "Length vs top pages", "weight": 10, "value": value,
                      "detail": f"{words} words; top-page median {median}"})

    total_w = sum(p["weight"] for p in parts) or 1
    score = round(sum(p["value"] * p["weight"] for p in parts) / total_w * 100)
    for p in parts:
        p["value"] = round(p["value"] * 100)
    return {"score": score, "parts": parts, "label": "heuristic",
            "note": "Compares the draft with the stored SERP research. A guide for editing, not a ranking prediction."}


def check_draft(draft: dict, keyword: str, content_gaps: list, facts_text: str, research_text: str = "",
                density_limit: float | None = None, research: dict | None = None, opts: dict | None = None) -> dict:
    limit = settings.keyword_density_limit if density_limit is None else density_limit
    checks: list[dict] = []
    title, meta, h1 = draft.get("title_tag", ""), draft.get("meta_description", ""), draft.get("h1", "")
    text = full_text(draft)
    words = text.split()

    # Lengths.
    checks.append(chk("pass" if 0 < len(title) <= 60 else "fail", "title_length", f"{len(title)} characters (max 60)"))
    checks.append(chk("pass" if 0 < len(meta) <= 160 else "fail", "meta_length", f"{len(meta)} characters (max 160)"))

    # Keyword placement.
    first100 = " ".join(words[:100])
    for name, where in (("keyword_in_title", title), ("keyword_in_h1", h1), ("keyword_in_first_100_words", first100),
                        ("keyword_in_meta", meta)):
        ok = _contains(where, keyword)
        checks.append(chk("pass" if ok else ("warn" if name == "keyword_in_meta" else "fail"), name,
                          f"'{keyword}' {'found' if ok else 'not found'}"))
    h2s = re.findall(r"^##\s+(.+)$", draft.get("body_markdown", ""), re.M)
    ok = any(_contains(h, keyword) for h in h2s)
    checks.append(chk("pass" if ok else "warn", "keyword_in_an_h2", f"{len(h2s)} H2 heading(s); keyword "
                      f"{'in at least one' if ok else 'in none'}"))

    # Direct answer within the first 60 words.
    da_words = len((draft.get("direct_answer") or "").split())
    if da_words == 0:
        checks.append(chk("fail", "direct_answer", "No direct answer at the top of the article"))
    elif da_words > 60:
        checks.append(chk("fail", "direct_answer", f"Direct answer is {da_words} words; it must fit in the first 60"))
    else:
        checks.append(chk("pass" if da_words >= 40 else "warn", "direct_answer",
                          f"{da_words} words (target 40-60), shown first after the H1"))

    # Keyword density.
    kw_len = max(1, len(_norm(keyword).split()))
    hits = f" {_norm(text)} ".count(f" {_norm(keyword)} ") if keyword else 0
    density = round(hits * kw_len / max(1, len(words)) * 100, 2)
    checks.append(chk("pass" if density <= limit else "fail", "keyword_density",
                      f"{density}% ({hits} uses in {len(words)} words; limit {limit}%)"
                      + ("; looks like keyword stuffing" if density > limit else "")))

    # Content gaps (heuristic word match).
    stems = {_stem(w) for w in _norm(text).split()}
    missing_gaps = []
    for g in content_gaps or []:
        gt = _gap_text(g)
        covered, miss = gap_covered(gt, stems)
        if not covered:
            missing_gaps.append(gt)
    if content_gaps:
        checks.append(chk("pass" if not missing_gaps else "fail", "content_gaps_covered",
                          f"{len(content_gaps) - len(missing_gaps)} of {len(content_gaps)} covered"
                          + (f". Missing: {'; '.join(missing_gaps[:8])}" if missing_gaps else "")))
    else:
        checks.append(chk("warn", "content_gaps_covered", "No content gaps were supplied by the analysis"))

    # Facts not in the approved facts.
    facts_norm = _norm(facts_text)
    facts_digits = re.sub(r"[^\d]", " ", facts_text or "")
    research_norm = _norm(research_text)
    flagged: list[dict] = []
    body_no_markers = FACT_NEEDED_RE.sub(" ", text)
    for m in PHONE_RE.findall(body_no_markers):
        digits = re.sub(r"\D", "", m)
        if len(digits) >= 8 and digits not in re.sub(r"\D", "", facts_text or ""):
            flagged.append({"kind": "phone", "value": m.strip(), "found_in": "nowhere"})
    for m in EMAIL_RE.findall(body_no_markers):
        if m.lower() not in (facts_text or "").lower():
            flagged.append({"kind": "email", "value": m, "found_in": "nowhere"})
    seen_nums = set()
    for m in NUMBER_RE.findall(body_no_markers):
        num = re.sub(r"[^\d.]", "", m).strip(".")
        if not num or num in seen_nums or len(num.replace(".", "")) < 2 and "%" not in m:
            continue  # single digits ("3 steps") are too common to flag
        seen_nums.add(num)
        if f" {num} " in f" {facts_digits} " or num in (facts_text or ""):
            continue
        found = "research data" if num in research_text else "nowhere"
        flagged.append({"kind": "number", "value": m.strip(), "found_in": found})
    seen_names = set()
    kw_words = set(_norm(keyword).split())
    for name in proper_names(body_no_markers):
        if name in SENTENCE_STARTERS or name.split()[0] in SENTENCE_STARTERS or name in seen_names:
            continue
        seen_names.add(name)
        n = _norm(name)
        if not n or set(n.split()) <= kw_words or f" {n} " in f" {facts_norm} ":
            continue
        found = "research data" if f" {n} " in f" {research_norm} " else "nowhere"
        flagged.append({"kind": "name/place", "value": name, "found_in": found})
    nowhere = [f for f in flagged if f["found_in"] == "nowhere"]
    invented = [f for f in nowhere if f["kind"] in ("number", "phone", "email")]
    checks.append(chk("pass" if not flagged else ("fail" if nowhere else "warn"), "facts_not_in_approved_facts",
                      "None" if not flagged else
                      f"{len(flagged)} item(s) not in your approved facts ({len(nowhere)} not in any source). "
                      "Verify each before approving."
                      + (f" Numbers/contacts found in no source must be removed or added to your facts: "
                         f"{', '.join(f['value'] for f in invented[:8])}" if invented else ""),
                      blocking=bool(invented)))

    # [FACT NEEDED] markers block approval.
    markers = [m.strip() or "unspecified" for m in FACT_NEEDED_RE.findall(
        " ".join([title, meta, h1, draft.get("direct_answer", ""), draft.get("body_markdown", ""),
                  " ".join(f"{f.get('q', '')} {f.get('a', '')}" for f in draft.get("faq") or [] if isinstance(f, dict))]))]
    checks.append(chk("pass" if not markers else "fail", "fact_needed_markers",
                      "None" if not markers else f"{len(markers)} [FACT NEEDED] marker(s) must be filled in: "
                      + "; ".join(markers[:10]), blocking=bool(markers)))

    # Originality.
    orig = originality(draft, research)
    if orig is not None:
        pct = round(orig["max_share"] * 100, 1)
        checks.append(chk("pass" if pct < 10 else "warn" if pct < 25 else "fail", "originality",
                          f"{pct}% of the draft's 5-word phrases also appear on {orig['url']} (most similar of "
                          f"{orig['pages_compared']} competitor pages). Under 10% is normal overlap.",
                          blocking=pct >= 25, basis="Measured: phrase fingerprints of the crawled top pages"))
    else:
        checks.append(chk("manual", "originality", "Manual review required. Automatic plagiarism checking is future "
                      "work (needs a plagiarism API)."))
    checks.append(chk("manual", "human_fact_check", "A person must check every claim, title, meta description and "
                      "schema before publishing.", basis="Google: guidance on AI-generated content"))
    fact_names = {"facts_not_in_approved_facts", "fact_needed_markers"}
    for c in checks:
        if c["name"] in fact_names:
            c["group"] = "Facts"
    checks += research_checks(draft, keyword, opts)

    failed = [c for c in checks if c["status"] == "fail"]
    blockers = [c for c in checks if c.get("blocking")]
    return {"checks": checks, "flagged_facts": flagged[:60], "facts_needed": markers,
            "missing_gaps": missing_gaps, "keyword_density": density, "word_count": len(words),
            "content_score": content_score(draft, research, checks),
            "blocking": [f"{c['name'].replace('_', ' ')}: {c['detail']}" for c in blockers],
            "can_approve": not blockers, "status": "fail" if failed else (
                "warn" if any(c["status"] == "warn" for c in checks) else "pass"),
            "label": "heuristic", "note": "Code checks, not AI. They flag problems; you make the final decision."}
