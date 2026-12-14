"""Internal linking for a new draft: which of your own pages to link to, with which anchor text, and where.

Pages come from your website (the last site audit's crawl, or a small fresh crawl that respects robots.txt).
Nothing is invented: every target URL is a page that was actually fetched (label: measured); the choice of
anchor and placement is a rule-based heuristic.

Anchor rules (Google link best practices: descriptive, concise, relevant to the target page; no generic
"click here"; avoid stuffing):
  * the anchor describes the TARGET page's topic, not this page's main keyword (using your own main keyword to
    point elsewhere tells Google another page is about it)
  * prefer a phrase that already appears in the draft, so the link reads naturally
  * 2-6 words, every anchor different, one link per target page, at most ~1 link per 150 words
"""
import re
from urllib.parse import urlparse

from sqlalchemy import select

from ..models import CrawledPage
from .content_checks import STOP, _norm, _stem, sections
from .crawler import Crawler

UTILITY = re.compile(r"/(privacy|terms|cookie|login|log-in|signin|sign-in|register|signup|cart|checkout|account|"
                     r"wp-admin|wp-login|feed|tag|author|page/\d+|search)(/|$|\?)", re.I)
GENERIC = {"click here", "read more", "learn more", "here", "this page", "more", "link", "website", "home", "homepage"}
SEPARATORS = re.compile(r"\s+[|\-–—:·]\s+")
EXTRA_STOP = STOP | {"home", "page", "official", "site", "welcome", "services", "service", "company", "best",
                     "top", "near", "our", "we", "us"}
FUNCTION = EXTRA_STOP | {"a", "an", "on", "in", "of", "to", "at", "by", "so", "or", "is", "be", "it", "as", "if",
                         "across", "around", "over", "under", "per", "via", "than", "then", "also", "just", "very",
                         "order", "get", "make", "need", "needs", "handle", "many", "much", "some", "day", "first"}


SHORT_STOP = {"to", "of", "in", "on", "at", "by", "or", "is", "be", "it", "as", "if", "an", "vs", "my", "me", "do",
              "so", "no", "up", "we", "us", "a"}
PRONOUN = {"our", "your", "their", "my", "a", "an", "the", "we", "you", "they", "is", "are", "was", "it", "this", "that"}


def _words(s: str) -> list[str]:
    return [w for w in _norm(s).split() if len(w) >= 2 and w not in EXTRA_STOP and w not in SHORT_STOP]


def topic_of(page: dict) -> str:
    """A page's topic phrase: its H1, else the first part of its title (brand suffix removed)."""
    def head(t: str) -> str:  # "Private vs Shared Desert Safari Dubai: Which One..." -> before the subtitle
        t = re.split(r"\s*[:|–—(]\s*|\s+-\s+|\s*\?\s*", t or "")[0]
        return t.strip()
    h1 = next((head(h) for h in page.get("h1") or [] if h and len(head(h).split()) <= 10), "")
    title = head(SEPARATORS.split(page.get("title") or "")[0]) if page.get("title") else ""
    return (h1 or title or "").strip()


def load_site_pages(db, project_id: int, website: str, max_pages: int = 40) -> dict:
    """Your pages, from the last audit crawl of this site or a fresh small crawl."""
    host = urlparse(website if "//" in website else f"https://{website}").netloc.lower().removeprefix("www.")
    rows = db.scalars(select(CrawledPage).where(CrawledPage.project_id == project_id)
                      .order_by(CrawledPage.id.desc()).limit(400)).all() if host else []
    seen, pages = set(), []
    for r in rows:
        d = r.data or {}
        if urlparse(r.url).netloc.lower().removeprefix("www.") != host or r.url in seen:
            continue
        seen.add(r.url)
        if (r.status_code or 0) == 200:
            pages.append({"url": r.url, "title": d.get("title"), "h1": d.get("h1") or [], "h2": d.get("h2") or [],
                          "text_sample": d.get("text_sample", ""), "word_count": d.get("word_count", 0)})
    if pages:
        return {"status": "ok", "source": "your last site audit crawl", "pages": pages[:200], "error": ""}
    if not host:
        return {"status": "no_website", "source": "", "pages": [], "error": "No website given"}
    try:
        crawler = Crawler(max_pages=max_pages, check_links=False)
        try:
            res = crawler.crawl(website if "//" in website else f"https://{website}")
        finally:
            crawler.close()
    except Exception as e:  # noqa: BLE001 - network problems are reported, not hidden
        return {"status": "error", "source": "fresh crawl", "pages": [], "error": str(e)[:300]}
    pages = [{"url": p.url, "title": p.title, "h1": p.h1, "h2": p.h2, "text_sample": p.text_sample,
              "word_count": p.word_count} for p in res.pages if p.status_code == 200 and "html" in (p.content_type or "html")]
    return {"status": "ok" if pages else "no_data", "source": f"fresh crawl ({len(res.pages)} pages, robots.txt respected)",
            "pages": pages, "error": "" if pages else "No readable pages found"}


def _candidate_phrases(text: str, target_words: set[str]) -> list[tuple[str, int]]:
    """2-6 word phrases from the draft that contain the target's topic words (natural anchors), with a score:
    more target words is better, words that are not about the target cost a little."""
    out = []
    for sent in re.split(r"(?<=[.!?])\s+|\n", text):
        toks = re.findall(r"[A-Za-z0-9'’-]+", sent)
        for n in range(6, 1, -1):
            for i in range(len(toks) - n + 1):
                span = toks[i:i + n]
                if span[0].lower() in FUNCTION or span[-1].lower() in FUNCTION or span[-1].isdigit() or span[0].isdigit():
                    continue
                stems = [_stem(w.lower()) for w in span]
                if stems[-1] not in target_words or (stems[0] not in target_words and len(span) > 2):
                    continue  # "desert safari Dubai offers" -> rejected; anchors start and end on the topic
                hits = len(set(stems) & target_words)
                if hits >= max(1, min(2, len(target_words))):
                    other = sum(1 for st, w in zip(stems, span) if st not in target_words and w.lower() not in FUNCTION)
                    func = sum(1 for w in span if w.lower() in FUNCTION)
                    out.append((" ".join(span), hits * 3 - 2 * other - 1.5 * func))
    return out


def _case(anchor: str, proper: set[str]) -> str:
    """Sentence-style anchor: lower-case title-cased words, keep place names and acronyms."""
    out = []
    for w in anchor.split():
        out.append(w if w.isupper() and len(w) > 1 or _norm(w) in proper else w.lower())
    return " ".join(out)


def suggest(draft: dict, keyword: str, pages: list[dict], this_url: str = "", max_links: int | None = None,
            target_words: int = 0, proper: set[str] | None = None) -> list[dict]:
    body = draft.get("body_markdown", "")
    words = max(len(re.findall(r"\w+", body)), target_words) or 1
    limit = max_links or max(2, min(30, words // 200))
    kw_norm = _norm(keyword)
    kw_stems = {_stem(w) for w in _words(keyword)}
    secs = sections(body) or [("Introduction", body)]
    plain = re.sub(r"^#+.*$", " ", re.sub(r"\[[^\]]*\]\([^)]*\)", " ", body), flags=re.M)  # no headings/links
    plain = re.sub(r"\[(WRITE|FACT NEEDED)[^\]]*\]|<!--.*?-->", " ", plain, flags=re.S)
    topics = [{_stem(w) for w in _words(topic_of(p))} for p in pages]
    common = {w for w in set().union(*topics) if sum(w in t for t in topics) > len(topics) * 0.3} if len(topics) >= 5 else set()
    out, used_anchors, used_targets = [], set(), set()
    used_stems: list[set] = []
    sec_uses: dict[str, int] = {}
    proper = {w for w in (proper or set())}
    scored = []
    for p in pages:
        url = p["url"]
        path = urlparse(url).path or "/"
        if UTILITY.search(path) or url.rstrip("/") == this_url.rstrip("/"):
            continue
        topic = topic_of(p)
        t_words = {_stem(w) for w in _words(topic)}  # the page's own topic (H1 / title before the brand)
        if not t_words:
            continue
        sec_scores = []
        for h, t in secs:
            s_words = {_stem(w) for w in _words(h + " " + t)}
            sec_scores.append((len(t_words & s_words) / len(t_words), h))
        best_sec = max(sec_scores, key=lambda x: x[0])
        sec_scores_all = sec_scores
        overall = len(t_words & {_stem(w) for w in _words(body + " " + keyword)}) / len(t_words)
        # Pages about exactly this keyword compete with the new page (cannibalisation), not support it.
        same_topic = _norm(topic) == kw_norm or (t_words and t_words <= kw_stems and len(t_words) >= len(kw_stems))
        is_home = path in ("", "/")
        rel = round((0.6 * overall + 0.4 * best_sec[0]) * 100)
        if is_home:
            rel = min(rel, 30)
        competes = bool(kw_stems) and kw_stems <= t_words and not same_topic
        scored.append((rel, p, topic, t_words, sec_scores_all, same_topic, is_home, competes))
    for rel, p, topic, t_words, sec_scores_all, same_topic, is_home, competes in sorted(scored, key=lambda x: -x[0]):
        if len(out) >= limit or rel < 25:
            break
        if same_topic:
            continue
        distinctive = t_words - common - kw_stems
        if not distinctive:
            continue  # a general hub page about the same words: no anchor would say anything specific
        place = {_stem(w) for w in proper}

        def ok(c: str) -> bool:
            st = {_stem(w) for w in _words(c)}
            if not st & distinctive or len((st & t_words) - place) < 2 or st - t_words - place:
                return False  # only the target's own topic words (plus place names), at least two, one distinctive
            # not generic, not reused, and not (almost) this page's own keyword
            near_dup = any(st <= u or u <= st for u in used_stems)
            if any(w.lower() in PRONOUN for w in c.split()):
                return False  # "booking your group desert safari" reads badly as an anchor
            return (_norm(c) not in used_anchors and _norm(c) not in GENERIC and bool(st) and not near_dup
                    and not st <= kw_stems and len(c.split()) <= 5)
        cands = [(c, sc) for c, sc in _candidate_phrases(plain, t_words) if ok(c)]
        kind = "phrase already in your draft"
        if not cands:  # best descriptive span of the target page's own topic
            cands = [(c, sc) for c, sc in _candidate_phrases(re.sub(r"[?!.]", "", topic), t_words) if ok(c)]
            kind = "target page topic (work this phrase into the section)"
        if not cands:
            continue
        anchor = max(cands, key=lambda c: (c[1], -abs(len(c[0].split()) - 3)))[0]
        if kind.startswith("target"):
            anchor = _case(anchor, proper)
        # spread links: a section that already has links counts for less
        sec = max(sec_scores_all, key=lambda x: x[0] - 0.15 * sec_uses.get(x[1], 0))[1]
        if not anchor or _norm(anchor) in used_anchors or _norm(anchor) in GENERIC or p["url"] in used_targets:
            continue
        used_anchors.add(_norm(anchor))
        used_targets.add(p["url"])
        used_stems.append({_stem(w) for w in _words(anchor)})
        sec_uses[sec] = sec_uses.get(sec, 0) + 1
        out.append({"anchor": anchor, "target_page": p["url"], "target_title": p.get("title") or topic,
                    "section": sec, "relevance": rel, "anchor_type": kind, "label": "heuristic",
                    "reason": f"Your page about '{topic}' shares {rel}% of its topic words with this draft"
                              + (" (homepage: brand or service-area anchor only)" if is_home else ""),
                    "warning": (f"This page's topic also covers '{keyword}'. Make sure only one page targets that "
                                "keyword, or the two may compete (keyword cannibalisation).") if competes else ""})
    return out


def insert(body: str, links: list[dict], add_sentences: bool = True) -> tuple[str, int]:
    """Link the first plain-text occurrence of each anchor (not in headings, not already linked); if the phrase
    is not in the text, add one short sentence carrying the link to the end of the matching section."""
    count = 0
    for link in links:
        anchor = link["anchor"]
        rx = re.compile(r"(?<![\[\w])(" + re.escape(anchor) + r")(?![\w\]])", re.I)
        lines = body.split("\n")
        for idx, line in enumerate(lines):
            if line.lstrip().startswith("#"):
                continue
            m = rx.search(line)
            if m and not re.search(r"\[[^\]]*$", line[:m.start()]):
                lines[idx] = line[:m.start()] + f"[{m.group(1)}]({link['target_page']})" + line[m.end():]
                link["inserted"] = True
                count += 1
                break
        else:
            link["inserted"] = False
        body = "\n".join(lines)
        if not link["inserted"] and add_sentences and link.get("section"):
            body, ok = _add_sentence(body, link, count)
            if ok:
                link["inserted"] = "added as a sentence"
                count += 1
    return body, count


SENTENCES = ("For more, see our {a} page.", "You can also read about {a}.", "Related: {a}.",
             "Planning ahead? Take a look at {a}.")


def _add_sentence(body: str, link: dict, n: int) -> tuple[str, bool]:
    """Append one short sentence with the link to the end of the section's first paragraph."""
    m = re.search(r"^## " + re.escape(link["section"]) + r"\s*$", body, re.M)
    if not m:
        return body, False
    nxt = body.find("\n## ", m.end())
    end = nxt if nxt != -1 else len(body)
    seg = body[m.end():end]
    paras = re.split(r"(\n\s*\n)", seg)
    for i, para in enumerate(paras):
        t = para.strip()
        if (t and not t.startswith(("#", "*", "-", "|", "[FACT", "[WRITE")) and not re.match(r"^\d+\.", t)
                and not t.endswith(":")):  # never between a lead-in and its list
            a = f"[{link['anchor']}]({link['target_page']})"
            paras[i] = para.rstrip() + " " + SENTENCES[n % len(SENTENCES)].format(a=a) + para[len(para.rstrip()):]
            return body[:m.end()] + "".join(paras) + body[end:], True
    return body, False


def check(draft: dict, site_pages: list[dict], website: str) -> dict | None:
    """Internal links in the body: count, and whether each same-site URL is a page we actually found."""
    if not website:
        return None
    host = urlparse(website if "//" in website else f"https://{website}").netloc.lower().removeprefix("www.")
    known = {p["url"].rstrip("/") for p in site_pages}
    links = re.findall(r"\[([^\]]+)\]\((https?://[^)\s]+)\)", draft.get("body_markdown", ""))
    internal = [(a, u) for a, u in links if urlparse(u).netloc.lower().removeprefix("www.") == host]
    unknown = [u for _, u in internal if known and u.rstrip("/") not in known]
    generic = [a for a, _ in internal if _norm(a) in GENERIC]
    words = len(re.findall(r"\w+", draft.get("body_markdown", "")))
    status = "fail" if unknown else ("pass" if len(internal) >= min(2, max(1, len(known))) and not generic else "warn")
    detail = f"{len(internal)} internal link(s) in {words} words"
    if unknown:
        detail += f"; not found on your site: {', '.join(unknown[:5])}"
    if generic:
        detail += f"; generic anchors: {', '.join(generic)}"
    if not internal:
        detail += ". Add the suggested links below."
    return {"status": status, "name": "internal_links", "detail": detail, "blocking": False, "group": "Google",
            "basis": "Google: links help it find pages and understand them through descriptive anchor text"}
