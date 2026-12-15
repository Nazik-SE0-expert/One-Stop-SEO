"""Site-level content analysis over a finished crawl. Every result is MEASURED from the crawled HTML.

* near-duplicate pages        5-word shingles, Jaccard similarity
* keyword cannibalisation     needs ALL of: same topic in title/H1, similar body text (TF-IDF cosine) and the
                              same search intent. Sharing one keyword is never enough (brief rule).
* keyword stuffing            one phrase taking an unnatural share of the words
* internal-link suggestions   related pages (TF-IDF cosine) that don't link to each other yet, favouring pages
                              with few inbound links; anchor taken from the target's own H1/title; at most 3 per
                              source page and 5 per target page (no excessive linking)
* AI-crawler access           robots.txt rules for AI search and training bots

Pure Python (no ML models): transparent, deterministic and testable (DECISIONS.md D4).
"""
import math
import re
from collections import Counter, defaultdict
from urllib.robotparser import RobotFileParser

STOP = set("""a about above after again against all also am an and any are as at be because been before being
below between both but by can could did do does doing down during each few for from further had has have having
he her here hers him his how i if in into is it its itself just me more most my no nor not now of off on once only
or other our ours out over own same she should so some such than that the their theirs them then there these they
this those through to too under until up very was we were what when where which while who whom why will with you
your yours us get got one two may might must shall would per via etc vs best top new free online near me page home
""".split())
WORD = re.compile(r"[a-z0-9][a-z0-9'\-]*[a-z0-9]|[a-z0-9]")

NEAR_DUP_MIN = 0.80          # shingle Jaccard
CANNIBAL_TOPIC_MIN = 0.50    # title/H1 term overlap
CANNIBAL_BODY_MIN = 0.45     # body TF-IDF cosine
LINK_SIM_MIN = 0.20          # body cosine for a link suggestion
STUFF_MIN_WORDS = 150
STUFF_TERM_SHARE = 0.045     # one content word > 4.5% of all words
STUFF_PHRASE_SHARE = 0.03    # one 2-3 word phrase > 3% of words (counted as phrase occurrences x length)
STUFF_TOPIC_FACTOR = 2       # the page's own topic words may be used twice as often before they count

AI_BOTS = {
    "OAI-SearchBot": ("search", "ChatGPT search"),
    "ChatGPT-User": ("search", "ChatGPT browsing for a user"),
    "PerplexityBot": ("search", "Perplexity answers"),
    "Claude-SearchBot": ("search", "Claude search"),
    "Claude-User": ("search", "Claude browsing for a user"),
    "Bingbot": ("search", "Bing and Microsoft Copilot"),
    "GPTBot": ("training", "OpenAI model training"),
    "ClaudeBot": ("training", "Anthropic model training"),
    "Google-Extended": ("training", "Gemini training and grounding"),
    "Applebot-Extended": ("training", "Apple Intelligence training"),
    "CCBot": ("training", "Common Crawl datasets"),
}


def words(text: str) -> list[str]:
    return WORD.findall((text or "").lower())


def content_terms(text: str) -> list[str]:
    return [w for w in words(text) if w not in STOP and len(w) > 2 and not w.isdigit()]


def _stem(w: str) -> str:
    for suf in ("ings", "ing", "ies", "es", "s"):
        if w.endswith(suf) and len(w) - len(suf) >= 3:
            return w[: -len(suf)] + ("y" if suf == "ies" else "")
    return w


def topic_terms(title: str | None, h1: list[str] | None) -> set[str]:
    """Main topic of a page from its title (brand part after | or - removed) and first H1."""
    t = re.split(r"\s[|–—-]\s", title or "")[0]
    return {_stem(w) for w in content_terms(f"{t} {(h1 or [''])[0]}")}


def jaccard(a: set, b: set) -> float:
    return len(a & b) / len(a | b) if a and b else 0.0


def shingles(text: str, n: int = 5, mask: set[str] = frozenset()) -> set[int]:
    """n-word chunks. Words in `mask` (e.g. the city names two pages differ by) are replaced by one token, so
    template pages that only swap a name are still recognised as near-duplicates (doorway pages)."""
    w = ["_" if _stem(x) in mask else x for x in words(text)]
    return {hash(" ".join(w[i:i + n])) for i in range(max(0, len(w) - n + 1))}


def tfidf_vectors(docs: list[str]) -> list[dict[str, float]]:
    tfs = [Counter(_stem(w) for w in content_terms(d)) for d in docs]
    df = Counter(t for tf in tfs for t in tf)
    n = len(docs)
    out = []
    for tf in tfs:
        total = sum(tf.values()) or 1
        vec = {t: (c / total) * (math.log((1 + n) / (1 + df[t])) + 1) for t, c in tf.items()}
        norm = math.sqrt(sum(v * v for v in vec.values())) or 1
        out.append({t: v / norm for t, v in vec.items()})
    return out


def cosine(a: dict[str, float], b: dict[str, float]) -> float:
    if len(a) > len(b):
        a, b = b, a
    return sum(v * b.get(t, 0.0) for t, v in a.items())


def top_shared(a: dict[str, float], b: dict[str, float], k: int = 5) -> list[str]:
    return [t for t, _ in sorted(((t, a[t] * b[t]) for t in a.keys() & b.keys()), key=lambda x: (-round(x[1], 9), x[0]))[:k]]


def intent_of(text: str) -> str:
    t = (text or "").lower()
    if re.search(r"\b(buy|price|prices|pricing|cost|order|book|booking|hire|quote|deal|cheap|shop|for sale)\b", t):
        return "transactional"
    if re.search(r"\b(best|top|vs|versus|review|reviews|compare|comparison|alternatives?)\b", t):
        return "commercial"
    if re.search(r"\b(how|what|why|when|guide|tips|ideas|learn|tutorial|meaning|definition)\b", t):
        return "informational"
    return "general"


def stuffing(text: str, title: str | None) -> dict | None:
    """The single strongest repetition signal on a page, or None when the text reads naturally."""
    w = words(text)
    if len(w) < STUFF_MIN_WORDS:
        return None
    n = len(w)
    terms = Counter(_stem(x) for x in w if x not in STOP and len(x) > 2 and not x.isdigit())
    worst = None
    own = {_stem(x) for x in words(title)}
    limit = lambda phrase, base: base * (STUFF_TOPIC_FACTOR if set(map(_stem, phrase.split())) <= own else 1)  # noqa: E731
    for term, c in terms.most_common(3):
        share = c / n
        if share > limit(term, STUFF_TERM_SHARE) and c >= 12:
            worst = {"phrase": term, "count": c, "share": round(share * 100, 1), "words": n}
            break
    for size in (3, 2):
        grams = Counter(" ".join(w[i:i + size]) for i in range(n - size + 1)
                        if not any(x in STOP for x in w[i:i + size]))
        for g, c in grams.most_common(1):
            share = c * size / n
            if share > limit(g, STUFF_PHRASE_SHARE) and c >= 6 and (not worst or share * 100 > worst["share"]):
                worst = {"phrase": g, "count": c, "share": round(share * 100, 1), "words": n}
    if worst:
        in_title = set(map(_stem, worst["phrase"].split())) <= own
        worst["note"] = ("the page's own topic, but far above natural use" if in_title
                         else "phrase repeated unnaturally")
    return worst


def ai_crawler_access(robots_txt: str, url: str) -> list[dict]:
    rp = RobotFileParser()
    rp.parse((robots_txt or "").splitlines())
    rows = []
    for bot, (kind, purpose) in AI_BOTS.items():
        allowed = rp.can_fetch(bot, url) if robots_txt else True
        rows.append({"bot": bot, "kind": kind, "purpose": purpose, "allowed": allowed,
                     "evidence": "robots.txt rule" if robots_txt else "no robots.txt (allowed by default)"})
    return rows


def strip_boilerplate(texts: list[str]) -> list[str]:
    """Drop text blocks (lines) that appear on many pages: menus, footers, widgets, cookie banners."""
    if len(texts) < 3:
        return [" ".join((t or "").split("\n")) for t in texts]
    blocks = [[b.strip() for b in (t or "").split("\n") if b.strip()] for t in texts]
    seen = Counter(b for bl in blocks for b in set(bl))
    limit = max(3, int(len(texts) * 0.3))
    return [" ".join(b for b in bl if seen[b] < limit) for bl in blocks]


def _distinct(own: Counter, other: Counter, terms: set[str]) -> bool:
    """True when one of `terms` is used on this page 3+ times and at least 4x more than on the other: the pages target
    different modifiers (e.g. two cities), so they don't compete for the same query."""
    return any(own[t] >= 3 and own[t] >= 4 * other[t] for t in terms)


def analyse(pages: list, robots_txt: str, start_url: str, llms_txt: bool | None,
            max_suggestions: int = 150) -> tuple[list[dict], dict]:
    """pages: crawler PageData for 200-status HTML pages (need .url, .title, .h1, .text, .internal_links).
    Returns (issues, insights)."""
    from .audit_rules import issue  # local import: audit_rules imports this module
    issues: list[dict] = []
    pages = [p for p in pages if (getattr(p, "text", "") or p.text_sample)]
    texts = strip_boilerplate([getattr(p, "text", "") or p.text_sample for p in pages])
    vecs = tfidf_vectors(texts)
    counts = [Counter(_stem(w) for w in content_terms(t)) for t in texts]
    topics = [topic_terms(p.title, p.h1) for p in pages]
    norm = lambda u: (u or "").rstrip("/")  # noqa: E731
    links = [{norm(u) for u in p.internal_links} for p in pages]
    inlinks = Counter(norm(u) for p in pages for u in {norm(x) for x in p.internal_links} if u != norm(p.url))

    near_dups, cannibal_pairs, suggestions = [], [], []
    for i in range(len(pages)):
        for j in range(i + 1, len(pages)):
            a, b = pages[i], pages[j]
            if getattr(a, "content_hash", None) and a.content_hash == b.content_hash:
                continue  # exact duplicates are reported by duplicate_content
            body = cosine(vecs[i], vecs[j])
            sj = 0.0
            if body > 0.6:
                mask = topics[i] ^ topics[j]  # words only one title/H1 has, e.g. "lahore" vs "karachi"
                sj = jaccard(shingles(texts[i], mask=mask), shingles(texts[j], mask=mask))
            if sj >= NEAR_DUP_MIN:
                near_dups.append({"a": a.url, "b": b.url, "similarity": round(sj, 2)})
                continue
            topic = jaccard(topics[i], topics[j])
            ia, ib = intent_of(f"{a.title} {' '.join(a.h1)}"), intent_of(f"{b.title} {' '.join(b.h1)}")
            different = (_distinct(counts[i], counts[j], topics[i] - topics[j])
                         and _distinct(counts[j], counts[i], topics[j] - topics[i]))
            home = norm(start_url) in (norm(a.url), norm(b.url))  # the home page naturally overlaps everything
            if topic >= CANNIBAL_TOPIC_MIN and body >= CANNIBAL_BODY_MIN and ia == ib and not different and not home:
                cannibal_pairs.append((i, j, topic, body, ia))
            for s, t in ((i, j), (j, i)):
                if body >= LINK_SIM_MIN and norm(pages[t].url) not in links[s]:
                    suggestions.append((s, t, body))

    for d in near_dups:
        issues.append(issue(d["a"], "near_duplicate_content", f"{round(d['similarity'] * 100)}% the same text as {d['b']}"))
        issues.append(issue(d["b"], "near_duplicate_content", f"{round(d['similarity'] * 100)}% the same text as {d['a']}"))

    # Group cannibalising pairs (a page can compete with several).
    # Group pages only when EVERY pair in the group competes (no chaining A~B~C into one group).
    pairset = {(i, j) for i, j, *_ in cannibal_pairs}
    competes = lambda x, y: (min(x, y), max(x, y)) in pairset  # noqa: E731
    groups: list[set[int]] = []
    for i, j, *_ in sorted(cannibal_pairs, key=lambda p: -p[3]):
        g = next((g for g in groups if (i in g or j in g) and all(competes(k, n) for k in g for n in (i, j) if k != n)), None)
        if g:
            g.update({i, j})
        elif not any(i in g and j in g for g in groups):
            groups.append({i, j})
    cannibal = []
    for g in groups:
        idx = sorted(g)
        pairs = [p for p in cannibal_pairs if p[0] in g and p[1] in g]
        shared = set.intersection(*(topics[k] for k in idx))
        body_max = max(p[3] for p in pairs)
        rec = ("merge the pages and 301-redirect the weaker one to the stronger one" if body_max >= 0.75 else
               "differentiate: give each page its own primary keyword and intent, and link between them")
        entry = {"urls": [pages[k].url for k in idx], "topic": " ".join(sorted(shared)) or "similar topic",
                 "intent": pairs[0][4],
                 "evidence": [{"a": pages[p[0]].url, "b": pages[p[1]].url, "title_h1_overlap": round(p[2], 2),
                               "body_similarity": round(p[3], 2)} for p in pairs],
                 "titles": {pages[k].url: pages[k].title for k in idx}, "recommendation": rec,
                 "data_note": "Measured from titles, H1s and page text. Connect Search Console to confirm with "
                              "queries where both pages get impressions."}
        cannibal.append(entry)
        for k in idx:
            others = ", ".join(pages[o].url for o in idx if o != k)
            issues.append(issue(pages[k].url, "keyword_cannibalization",
                                f"Competes with {others} for “{entry['topic']}” ({entry['intent']} intent). Fix: {rec}."[:900]))

    stuffed = []
    for p, text in zip(pages, texts):
        s = stuffing(text, p.title)
        if s:
            stuffed.append({"url": p.url, **s})
            issues.append(issue(p.url, "keyword_stuffing",
                                f"“{s['phrase']}” {s['count']}× in {s['words']} words ({s['share']}%), {s['note']}"))

    # Link suggestions: favour targets with few inbound links, max 3 per source page.
    per_source: Counter = Counter()
    per_target: Counter = Counter()
    link_out = []
    for s, t, sim in sorted(suggestions, key=lambda x: (inlinks[norm(pages[x[1]].url)], -x[2], pages[x[0]].url)):
        if per_source[s] >= 3 or per_target[t] >= 5 or len(link_out) >= max_suggestions:
            continue
        per_source[s] += 1
        per_target[t] += 1
        tgt = pages[t]
        anchor = (tgt.h1[0] if tgt.h1 else re.split(r"\s[|–—-]\s", tgt.title or "")[0]).strip()[:80]
        n_in = inlinks[norm(tgt.url)]
        link_out.append({"source": pages[s].url, "target": tgt.url, "anchor": anchor or tgt.url,
                         "reason": f"Both cover {', '.join(top_shared(vecs[s], vecs[t]))} (text similarity {sim:.2f}); "
                                   f"target has {n_in} inbound internal link{'s' if n_in != 1 else ''}.",
                         "priority": "high" if n_in <= 1 else "medium" if n_in <= 3 else "low",
                         "similarity": round(sim, 2)})
    weak = []
    for p in pages:
        n_in = inlinks[norm(p.url)]
        if n_in <= 1 and norm(p.url) != norm(start_url):
            weak.append({"url": p.url, "inbound_links": n_in})
            issues.append(issue(p.url, "weak_internal_links", f"{n_in} inbound internal link{'s' if n_in != 1 else ''}"))

    bots = ai_crawler_access(robots_txt, start_url)
    blocked_search = [b["bot"] for b in bots if b["kind"] == "search" and not b["allowed"]]
    blocked_train = [b["bot"] for b in bots if b["kind"] == "training" and not b["allowed"]]
    if blocked_search:
        issues.append(issue(start_url, "ai_search_crawler_blocked", "Blocked in robots.txt: " + ", ".join(blocked_search)))
    if blocked_train:
        issues.append(issue(start_url, "ai_training_crawler_blocked", "Blocked in robots.txt: " + ", ".join(blocked_train)))
    if llms_txt is False:
        issues.append(issue(start_url, "missing_llms_txt"))

    graph = {"nodes": [{"url": p.url, "title": p.title, "inbound": inlinks[norm(p.url)],
                        "outbound": len(links[k])} for k, p in enumerate(pages)],
             "edges": [{"from": p.url, "to": u} for k, p in enumerate(pages) for u in sorted(links[k])
                       if u in {norm(q.url) for q in pages}][:3000]}
    insights = {"near_duplicates": near_dups, "cannibalization": cannibal, "keyword_stuffing": stuffed,
                "link_suggestions": link_out, "weak_pages": weak, "ai_crawlers": bots, "llms_txt": llms_txt,
                "link_graph": graph, "pages_analysed": len(pages),
                "method": "TF-IDF cosine + 5-word shingles + title/H1 overlap + intent rules (no AI)."}
    return issues, insights
