"""Content Writer engine: competitor term analysis and the live draft analysis behind the editor.

Everything here is computed from the competitor pages the research actually crawled (their extracted text and headings)
and from the draft being edited. Nothing is estimated by an AI model.

* Terms: 1-3-word phrases that several top pages use. The recommended range is the 25th-75th percentile of how often the
  pages that use a term use it, scaled from each page's length to the target length.
* Entities: capitalised names that recur on at least two top pages. Linked to Wikidata when a match is found
  (heuristic detection, Wikidata link = provider data).
* Content Score: a project-defined 0-100 score = 60% SEO part + 40% AI-search part. Every part is listed with its
  weight and how it is measured. It is NOT an industry metric and does not predict rankings.
"""
import math
import re
import statistics
from collections import Counter
from concurrent.futures import ThreadPoolExecutor

import httpx

STOP = set("""a about above after again against all also am an and any are as at be because been before being below
between both but by can could did do does doing down during each few for from further had has have having he her here
hers herself him himself his how i if in into is it its itself just let me more most my myself no nor not now of off on
once only or other our ours ourselves out over own same she should so some such than that the their theirs them themselves
then there these they this those through to too under until up very was we were what when where which while who whom why
will with would you your yours yourself yourselves get got one two can will may might must also us via per etc
""".split())
# Very common words that say little about a topic on their own (single words only).
COMMON = set("""time year people way day man thing woman life child world school state family student group country
problem hand part place case week company system program question work government number night point home water room
mother area money story fact month lot right study book eye job word business issue side kind head house service friend
father power hour game line end member law car city community name president team minute idea kid body information back
parent face others level office door health person art war history party result change morning reason research girl guy
moment air teacher force education new good best great first last long little own other old big high different small
large next early young important few public bad same able use make go know take see come think look want give find tell
ask seem feel try leave call need keep let begin help show hear play run move like live believe hold bring happen write
provide sit stand lose pay meet include continue set learn lead understand watch follow stop create speak read allow add
spend grow open walk win offer remember love consider appear buy wait serve die send expect build stay fall cut reach
kill remain click page site website read more contact us home menu search privacy policy terms cookies login sign
""".split())
WORD = re.compile(r"[a-z0-9][a-z0-9'’-]*[a-z0-9]|[a-z0-9]", re.I)
CAP_SEQ = re.compile(r"\b([A-Z][a-zA-Z0-9&'’.-]+(?:\s+(?:of|the|and|de|al|el)?\s*[A-Z][a-zA-Z0-9&'’.-]+){0,3})")
UA = {"User-Agent": "OneStopSEO/1.0 (content research)"}


def words(text: str) -> list[str]:
    return [w.lower().replace("’", "'") for w in WORD.findall(text or "")]


def ngrams(tokens: list[str], n: int) -> list[str]:
    out = []
    for i in range(len(tokens) - n + 1):
        g = tokens[i:i + n]
        if g[0] in STOP or g[-1] in STOP or any(t.isdigit() for t in g):
            continue
        if n == 1 and (len(g[0]) < 3 or g[0] in COMMON):
            continue
        out.append(" ".join(g))
    return out


CLAUSE = re.compile(r"[.!?;:,()\[\]|\n\u2013\u2014\"]+")


def clause_ngrams(text: str) -> list[str]:
    """1-3-word phrases that do not cross punctuation ('...group. Whether...' is not a phrase)."""
    out = []
    for clause in CLAUSE.split(text or ""):
        tok = words(clause)
        out += ngrams(tok, 1) + ngrams(tok, 2) + ngrams(tok, 3)
    return out


def count_phrase(text_tokens: list[str], phrase: str) -> int:
    p = phrase.split()
    n = len(p)
    return sum(1 for i in range(len(text_tokens) - n + 1) if text_tokens[i:i + n] == p)


def _pct(values: list[float], q: float) -> float:
    v = sorted(values)
    if not v:
        return 0.0
    k = (len(v) - 1) * q
    lo, hi = math.floor(k), math.ceil(k)
    return v[lo] + (v[hi] - v[lo]) * (k - lo)


MIN_WORDS = 150  # below this the page's text was not really extracted (script-rendered, blocked or a stub)


def readable_texts(texts: dict[str, str]) -> dict[str, str]:
    return {u: t for u, t in texts.items() if len(words(t)) >= MIN_WORDS}


def competitor_terms(texts: dict[str, str], keyword: str, target_words: int, limit: int = 60) -> dict:
    """texts: {url: extracted main text}. Returns terms used by several pages with a recommended usage range."""
    pages = {u: words(t) for u, t in texts.items() if len(words(t)) >= MIN_WORDS}
    n = len(pages)
    if n < 2:
        return {"status": "insufficient", "pages": n, "terms": [],
                "note": f"Only {n} competitor page{'s' if n != 1 else ''} could be read; at least 2 are needed for term ranges."}
    kw = set(words(keyword))
    per_page = {u: Counter(clause_ngrams(texts[u])) for u in pages}
    df = Counter()
    for c in per_page.values():
        df.update(set(c))
    need = max(2, math.ceil(n * 0.3))
    target = max(300, int(target_words or 1500))
    out = []
    for term, d in df.items():
        if d < need:
            continue
        tw = term.split()
        rates = [per_page[u][term] / len(pages[u]) * target for u in pages if per_page[u][term]]
        lo, hi = max(1, round(_pct(rates, 0.25))), max(1, round(_pct(rates, 0.75)))
        weight = (d / n) * (1 + 0.6 * (len(tw) - 1)) * (1.4 if set(tw) & kw else 1.0)
        out.append({"term": term, "pages": d, "of": n, "min": lo, "max": max(lo, hi),
                    "median_count": statistics.median([per_page[u][term] for u in pages if per_page[u][term]]),
                    "importance": round(weight, 3),
                    "example_urls": [u for u in pages if per_page[u][term]][:2]})
    out.sort(key=lambda t: -t["importance"])
    kept: list[dict] = []
    for t in out:  # drop a shorter term when a kept longer term covers almost all its uses
        if any(t["term"] in k["term"] and k["term"] != t["term"] and k["pages"] >= t["pages"] * 0.8 and
               k["median_count"] >= t["median_count"] * 0.8 for k in kept):
            continue
        kept.append(t)
        if len(kept) >= limit:
            break
    return {"status": "ok", "pages": n, "terms": kept, "label": "measured",
            "method": f"1-3-word phrases used by at least {need} of {n} top pages; range = 25th-75th percentile of uses "
                      f"per page, scaled to {target} words. Stop words and very common words are ignored."}


def structure_benchmarks(top_pages: list[dict], excluded: set[str] = frozenset()) -> dict:
    """Medians and 25th-75th percentile ranges from the crawled top pages' measured structure."""
    pages = [p for p in top_pages if p.get("word_count") and p.get("url") not in excluded]
    if not pages:
        return {"status": "insufficient", "pages": 0}

    def rng(vals):
        vals = [float(v) for v in vals if v is not None]
        return {"min": round(_pct(vals, 0.25)), "median": round(statistics.median(vals)), "max": round(_pct(vals, 0.75))} if vals else None

    lt = [p.get("lists_tables") or {} for p in pages]
    return {"status": "ok", "pages": len(pages), "label": "measured",
            "words": rng([p["word_count"] for p in pages]),
            "h2": rng([len(p.get("h2") or []) for p in pages]),
            "h3": rng([len(p.get("h3") or []) for p in pages]),
            "lists": rng([x.get("lists", 0) if isinstance(x, dict) else 0 for x in lt]),
            "tables": rng([x.get("tables", 0) if isinstance(x, dict) else 0 for x in lt])}


def candidate_entities(texts: dict[str, str], keyword: str, limit: int = 30) -> list[dict]:
    """Capitalised names (places, brands, organisations...) that recur on at least 2 top pages. Heuristic."""
    df, total = Counter(), Counter()
    for text in texts.values():
        found = Counter()
        for sent in re.split(r"(?<=[.!?])\s+|\n+", text or ""):
            for m in CAP_SEQ.finditer(sent):
                name = m.group(1).strip(" .-'")
                first = sent.strip().startswith(name)
                toks = name.split()
                if len(name) < 3 or (first and len(toks) == 1) or toks[0].lower() in STOP or name.isupper() and len(name) > 6:
                    continue
                found[name] += 1
        df.update(set(found))
        total.update(found)
    kw = keyword.lower()
    out = [{"name": n, "pages": d, "mentions": total[n]} for n, d in df.items() if d >= 2 and n.lower() != kw]
    out.sort(key=lambda e: (-e["pages"], -e["mentions"]))
    return out[:limit]


def wikidata_link(names: list[str], language: str = "en", timeout: float = 8.0) -> dict[str, dict]:
    """Free Wikidata search for each name: {name: {id, label, description, url}} for names that match."""
    def one(name):
        try:
            r = httpx.get("https://www.wikidata.org/w/api.php", timeout=timeout, headers=UA, params={
                "action": "wbsearchentities", "search": name, "language": language or "en", "format": "json", "limit": 1})
            hit = (r.json().get("search") or [None])[0]
        except (httpx.HTTPError, ValueError):
            return name, None
        if not hit or hit.get("label", "").lower() != name.lower() and name.lower() not in (hit.get("match") or {}).get("text", "").lower():
            return name, None
        return name, {"id": hit["id"], "label": hit.get("label"), "description": hit.get("description", ""),
                      "url": f"https://www.wikidata.org/wiki/{hit['id']}"}
    with ThreadPoolExecutor(max_workers=6) as pool:
        return {n: v for n, v in pool.map(one, names) if v}


def entities(texts: dict[str, str], keyword: str, language: str = "en", link: bool = True) -> dict:
    cands = candidate_entities(texts, keyword)
    links = wikidata_link([c["name"] for c in cands[:15]], (language or "en")[:2].lower()) if link and cands else {}
    for c in cands:
        c["wikidata"] = links.get(c["name"])
    return {"status": "ok" if cands else "none_found", "items": cands, "label": "heuristic",
            "method": "Capitalised names that appear on at least 2 top pages; Wikidata link where the name matches "
                      "an entry (free Wikidata search API)."}


# ------------------------------------------------------------------ live draft analysis
def _md_parts(md: str) -> dict:
    lines = (md or "").splitlines()
    h1 = [l[2:].strip() for l in lines if l.startswith("# ")]
    h2 = [l[3:].strip() for l in lines if l.startswith("## ")]
    h3 = [l[4:].strip() for l in lines if l.startswith("### ")]
    body = re.sub(r"!\[[^\]]*\]\([^)]*\)", " ", md or "")
    body = re.sub(r"\[([^\]]+)\]\([^)]*\)", r"\1", body)
    body = re.sub(r"[#*_>`|]", " ", body)
    paras = [p for p in re.split(r"\n\s*\n", md or "") if p.strip() and not p.lstrip().startswith(("#", "|", "-", "*", "1."))]
    links = re.findall(r"\[([^\]]+)\]\(([^)]+)\)", md or "")
    return {"h1": h1, "h2": h2, "h3": h3, "text": body, "paragraphs": paras, "links": links,
            "lists": len(re.findall(r"(?m)^(?:\s*[-*] |\s*\d+\. )", md or "")),
            "tables": len(re.findall(r"(?m)^\|.*\|\s*\n\|[\s:|-]+\|", md or "")),
            "images": len(re.findall(r"!\[[^\]]*\]\([^)]*\)", md or ""))}


def _syllables(w: str) -> int:
    return max(1, len(re.findall(r"[aeiouy]+", w.lower().rstrip("e"))))


def readability(text: str) -> dict:
    sents = [s for s in re.split(r"(?<=[.!?])\s+", text or "") if len(words(s)) >= 3]
    ws = words(text)
    if not sents or len(ws) < 30:
        return {"flesch": None, "avg_sentence_words": None, "long_sentences_pct": None}
    syl = sum(_syllables(w) for w in ws)
    asl = len(ws) / len(sents)
    flesch = 206.835 - 1.015 * asl - 84.6 * (syl / len(ws))
    long = sum(1 for s in sents if len(words(s)) > 25)
    return {"flesch": round(flesch, 1), "avg_sentence_words": round(asl, 1), "long_sentences_pct": round(100 * long / len(sents))}


def _in_range(v, r) -> str:
    if not r:
        return "unknown"
    return "low" if v < r["min"] else "high" if v > max(r["max"], r["min"]) * 1.5 else "ok"


def _covers(text_tokens: set[str], phrase: str) -> bool:
    toks = [t for t in words(phrase) if t not in STOP and len(t) > 2]
    if not toks:
        return False
    hit = sum(1 for t in toks if t in text_tokens or t.rstrip("s") in text_tokens or t + "s" in text_tokens)
    return hit / len(toks) >= 0.7


def prepare(keyword: str, research: dict, texts: dict[str, str], excluded: list[str] | None = None,
            target_words: int = 0, density_limit: float = 3.0) -> dict:
    """The competitor-dependent part of the analysis (terms, entities, benchmarks, competitor scores). It changes only
    when competitors are excluded, so the editor computes it once and reuses it on every keystroke."""
    excluded_set = set(excluded or [])
    readable = readable_texts(texts)
    use_texts = {u: t for u, t in readable.items() if u not in excluded_set}
    bench = structure_benchmarks(research.get("top_pages") or [], excluded_set)
    target = target_words or (bench.get("words") or {}).get("median") or 1500
    wd = {e["name"]: e.get("wikidata") for e in (research.get("nlp") or {}).get("entities", {}).get("items", [])}
    pre = {"excluded": sorted(excluded_set), "bench": bench, "target": target,
           "tr": competitor_terms(use_texts, keyword, target),
           "entities": [{**e, "wikidata": wd.get(e["name"])} for e in candidate_entities(use_texts, keyword)],
           "competitors": []}
    for p in research.get("top_pages") or []:
        u = p.get("url")
        if u in use_texts:
            cmd = "\n\n".join([f"# {(p.get('h1') or [p.get('title') or ''])[0]}"] + [f"## {h}" for h in p.get("h2") or []]
                               + [f"### {h}" for h in p.get("h3") or []] + [use_texts[u]])
            r = analyze(cmd, keyword, research, pre=pre, density_limit=density_limit)
            pre["competitors"].append({"url": u, "rank": p.get("rank"), "title": p.get("title"), "words": p.get("word_count"),
                                       "h2": len(p.get("h2") or []), "content_score": r["scores"]["content"]})
    vals = [c["content_score"] for c in pre["competitors"] if c["content_score"] is not None]
    pre["average"] = round(statistics.mean(vals)) if vals else None
    pre["all_competitors"] = [{"url": p.get("url"), "rank": p.get("rank"), "title": p.get("title"),
                               "readable": p.get("url") in readable, "excluded": p.get("url") in excluded_set,
                               "not_readable_reason": "" if p.get("url") in readable else
                               f"only {len(words(texts[p['url']]))} words of text could be extracted (needs {MIN_WORDS})"
                               if p.get("url") in texts else "could not be fetched (blocked or failed)"}
                              for p in research.get("top_pages") or []]
    return pre


def analyze(md: str, keyword: str, research: dict, pre: dict, site_pages: list[dict] | None = None,
            density_limit: float = 3.0) -> dict:
    excluded_set = set(pre["excluded"])
    parts = _md_parts(md)
    tokens = words(parts["text"])
    n_words = len(tokens)
    token_set = set(tokens)
    bench, tr = pre["bench"], pre["tr"]
    terms = []
    for t in tr["terms"]:
        c = count_phrase(tokens, t["term"])
        status = "missing" if c == 0 else "low" if c < t["min"] else "high" if c > t["max"] * 2 + 1 else "ok"
        terms.append({**t, "count": c, "status": status})
    ents = pre["entities"]
    text_lower = parts["text"].lower()
    ent_rows = [{**e, "present": e["name"].lower() in text_lower} for e in ents]

    # keyword usage
    kw_count = count_phrase(tokens, " ".join(words(keyword)))
    kw_density = round(100 * kw_count * max(1, len(words(keyword))) / n_words, 2) if n_words else 0
    first100 = " ".join(tokens[:100])
    placement = {"h1": any(_covers(set(words(h)), keyword) for h in parts["h1"]),
                 "first_100_words": " ".join(words(keyword)) in first100,
                 "an_h2": any(_covers(set(words(h)), keyword) for h in parts["h2"]),
                 "title_tag_or_h1_length_ok": bool(parts["h1"]) and 20 <= len(parts["h1"][0]) <= 70}

    # questions & gaps
    faqs = [f["question"] for f in research.get("faqs") or []][:20]
    heading_tokens = set(words(" ".join(parts["h2"] + parts["h3"])))
    questions = [{"question": q, "covered": _covers(token_set, q), "as_heading": _covers(heading_tokens, q)} for q in faqs]
    common = [c["topic"] for c in research.get("common_headings") or []][:20]
    topics = [{"topic": c, "covered": _covers(token_set, c)} for c in common]

    # structure
    struct = {"words": n_words, "h2": len(parts["h2"]), "h3": len(parts["h3"]), "lists": parts["lists"],
              "tables": parts["tables"], "images": parts["images"], "paragraphs": len(parts["paragraphs"])}
    struct_rows = [{"metric": k, "value": struct[k], "range": bench.get(k), "status": _in_range(struct[k], bench.get(k))}
                   for k in ("words", "h2", "h3", "lists", "tables")]

    # internal links (own site pages from the research)
    linked = {u.rstrip("/") for _, u in parts["links"]}
    links = []
    for p in site_pages or []:
        title = p.get("title") or ""
        ptoks = set(t for t in words(title + " " + " ".join(p.get("h1") or [])) if t not in STOP and len(t) > 3) - set(words(keyword))
        overlap = ptoks & token_set
        if p.get("url") and len(overlap) >= 2:
            links.append({"url": p["url"], "title": title, "anchor": (p.get("h1") or [title])[0][:70] or title[:70],
                          "reason": f"shares {len(overlap)} topic words: {', '.join(sorted(overlap)[:5])}",
                          "linked": p["url"].rstrip("/") in linked})
    links.sort(key=lambda x: (x["linked"], -len(x["reason"])))

    # alerts (over-optimisation, repetition)
    alerts = []
    if kw_density > density_limit:
        alerts.append(f"Main keyword density {kw_density}% is above {density_limit}%: reads as keyword stuffing.")
    for t in terms:
        if t["status"] == "high":
            alerts.append(f"'{t['term']}' is used {t['count']}x; top pages use it {t['min']}-{t['max']}x.")
    sents = [s.strip().lower() for s in re.split(r"(?<=[.!?])\s+", parts["text"]) if len(words(s)) >= 6]
    dup = [s for s, c in Counter(sents).items() if c > 1]
    if dup:
        alerts.append(f"{len(dup)} sentence{'s are' if len(dup) > 1 else ' is'} repeated word for word.")
    starts = Counter(" ".join(words(s)[:3]) for s in sents)
    for s, c in starts.most_common(2):
        if c >= 4 and s:
            alerts.append(f"{c} sentences start with '{s}…'. Vary the openings.")

    read = readability(parts["text"])
    first_para = words(parts["paragraphs"][0]) if parts["paragraphs"] else []
    md_l = (md or "").lower()
    has_faq = bool(re.search(r"(?m)^#{2,3} .*(faq|frequently asked|questions)", md or "", re.I))
    numbers_with_source = len(re.findall(r"\d[\d,.%]*[^\n]{0,120}\]\(https?://", md or ""))

    def frac(a, b):
        return a / b if b else 0.0

    term_cov = frac(sum(1 for t in terms if t["status"] in ("ok", "high")), len(terms)) if terms else None
    q_cov = frac(sum(1 for q in questions if q["covered"]), len(questions)) if questions else None
    topic_cov = frac(sum(1 for t in topics if t["covered"]), len(topics)) if topics else None
    struct_ok = frac(sum(1 for r in struct_rows if r["status"] == "ok"), sum(1 for r in struct_rows if r["status"] != "unknown"))
    ent_cov = frac(sum(1 for e in ent_rows if e["present"]), len(ent_rows)) if ent_rows else None
    kw_ok = frac(sum(placement.values()), len(placement)) * (0.5 if kw_density > density_limit else 1)

    seo_parts = [("Term coverage", 35, term_cov, "share of competitor terms used at least the recommended minimum"),
                 ("Topic coverage", 20, topic_cov, "share of headings most top pages cover that your text covers"),
                 ("Structure", 15, struct_ok, "words, H2, H3, lists, tables inside the top pages' ranges"),
                 ("Keyword placement", 20, kw_ok, "keyword in H1, first 100 words and an H2; halved when density is too high"),
                 ("Internal links", 10, (1.0 if not site_pages else min(1.0, len(linked) / 3)), "up to 3 internal links (only when your site was crawled)")]
    ai_parts = [("Answer first", 25, 1.0 if first_para and len(first_para) <= 70 and _covers(set(first_para), keyword) else 0.0,
                 "the first paragraph answers the query in 70 words or fewer and names the topic"),
                ("Questions answered", 25, q_cov, "share of real searcher questions (People Also Ask, autocomplete, competitor FAQs) the text covers"),
                ("Lists or tables", 15, min(1.0, (parts["lists"] > 0) * 0.5 + (parts["tables"] > 0) * 0.5), "at least one list and one table"),
                ("FAQ section", 10, 1.0 if has_faq else 0.0, "a heading for frequently asked questions"),
                ("Entities", 15, ent_cov, "share of recurring named entities from top pages that the text mentions"),
                ("Cited facts", 10, min(1.0, numbers_with_source / 3), "figures with a source link nearby (up to 3)")]

    def score(ps):
        usable = [(w, v) for _, w, v, _ in ps if v is not None]
        tot = sum(w for w, _ in usable)
        return round(100 * sum(w * v for w, v in usable) / tot) if tot else None

    seo, ai = score(seo_parts), score(ai_parts)
    content = round(0.6 * seo + 0.4 * ai) if seo is not None and ai is not None else seo if ai is None else ai
    avg = pre.get("average")
    return {
        "scores": {"content": content, "seo": seo, "ai_search": ai, "competitor_average": avg,
                   "target": min(95, avg + 5) if avg is not None else None,
                   "seo_parts": [{"name": n, "weight": w, "value": None if v is None else round(v * 100), "how": h} for n, w, v, h in seo_parts],
                   "ai_parts": [{"name": n, "weight": w, "value": None if v is None else round(v * 100), "how": h} for n, w, v, h in ai_parts],
                   "note": "Project-defined score: 60% SEO part + 40% AI-search part, each a weighted share of the checks "
                           "listed. It compares your draft with the pages that rank now; it is not an industry metric "
                           "and does not predict rankings. Aim slightly above the competitor average, not 100."},
        "keyword": {"keyword": keyword, "count": kw_count, "density_pct": kw_density, "density_limit": density_limit,
                    "placement": placement},
        "terms": terms, "terms_method": tr.get("method") or tr.get("note"), "terms_pages": tr["pages"],
        "entities": ent_rows, "structure": struct_rows, "questions": questions, "topics": topics,
        "internal_links": links[:15], "alerts": alerts, "readability": read,
        "competitors": pre.get("competitors", []), "all_competitors": pre.get("all_competitors", []),
        "excluded": sorted(excluded_set), "target_words": pre["target"],
    }


# ------------------------------------------------------------------ auto-optimise
OPTIMIZE_SYSTEM = """You improve an existing article so it covers what the top-ranking pages cover. You write SHORT
additions (1-3 sentences each) that are inserted under existing headings. Rules:
- Use ONLY facts found in <research_excerpts> or already in the article. Never invent prices, numbers, dates, names,
  statistics or claims. If a fact is not in the sources, write a general, non-factual sentence or skip the item.
- Use each missing term naturally, once. No keyword stuffing, no filler phrases.
- Match the article's tone. Plain Markdown text only (no headings).
- after_heading must be copied exactly from <headings>.
Return JSON: {"additions": [{"after_heading": "...", "text": "...", "covers": "the term or question"}]}"""


def section_headings(md: str) -> list[str]:
    return [l.lstrip("#").strip() for l in (md or "").splitlines() if re.match(r"^#{2,3} ", l)]


def insert_additions(md: str, additions: list[dict]) -> tuple[str, list[dict]]:
    """Put each addition at the end of the section under its heading. Unknown headings are skipped (and reported)."""
    lines = (md or "").splitlines()
    applied = []
    for add in additions:
        head, text = str(add.get("after_heading", "")).strip(), str(add.get("text", "")).strip()
        if not head or not text or text.startswith("#"):
            continue
        idx = next((n for n, l in enumerate(lines) if re.match(r"^#{2,3} ", l) and l.lstrip("#").strip() == head), None)
        if idx is None:
            continue
        end = next((n for n in range(idx + 1, len(lines)) if re.match(r"^#{1,3} ", lines[n])), len(lines))
        while end > idx + 1 and not lines[end - 1].strip():
            end -= 1
        lines[end:end] = ["", text]
        applied.append({"after_heading": head, "text": text, "covers": add.get("covers", "")})
    return "\n".join(lines), applied


def optimize(md: str, analysis: dict, texts: dict[str, str], llm_mod, max_items: int = 10) -> dict:
    missing_terms = [t["term"] for t in analysis.get("terms", []) if t["status"] == "missing"][:max_items]
    missing_q = [q["question"] for q in analysis.get("questions", []) if not q["covered"]][:5]
    missing_e = [e["name"] for e in analysis.get("entities", []) if not e["present"]][:5]
    if not (missing_terms or missing_q or missing_e):
        return {"markdown": md, "applied": [], "note": "Nothing to add: every term, question and entity is covered."}
    heads = section_headings(md)
    if not heads:
        return {"markdown": md, "applied": [], "note": "Add at least one H2 heading first, so additions have a place."}
    wanted = missing_terms + missing_q + missing_e
    excerpts = []
    for u, t in texts.items():
        for sent in re.split(r"(?<=[.!?])\s+", t or ""):
            if any(w.lower() in sent.lower() for w in wanted[:15]) and 30 < len(sent) < 400:
                excerpts.append({"url": u, "text": sent})
            if len(excerpts) >= 40:
                break
    out = llm_mod.complete_json_system(OPTIMIZE_SYSTEM, "<headings>\n" + llm_mod.wrap_untrusted(heads) + "\n</headings>\n"
                                       "<missing>\n" + llm_mod.wrap_untrusted({"terms": missing_terms, "questions": missing_q,
                                                                               "entities": missing_e}) + "\n</missing>\n"
                                       "<research_excerpts>\n" + llm_mod.wrap_untrusted(excerpts) + "\n</research_excerpts>",
                                       required={"additions": list}, max_tokens=2500)
    new_md, applied = insert_additions(md, [a for a in out["additions"] if isinstance(a, dict)][:max_items + 5])
    return {"markdown": new_md, "applied": applied, "model": llm_mod.model_name(),
            "note": f"{len(applied)} additions written by {llm_mod.model_name()} from the research excerpts. "
                    "Check every sentence before you approve."}
