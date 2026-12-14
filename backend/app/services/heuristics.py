"""Deterministic, documented heuristics. Outputs are labelled 'heuristic' (not measured, not AI)."""
import re
from collections import Counter

STOPWORDS = set("""a an and are as at be best by for from how i in is it near me my of on or our the
to top vs what when where which who why with your you can do does""".split())

TRANSACTIONAL = ("buy", "price", "prices", "cost", "cheap", "order", "book", "booking", "hire", "quote",
                 "discount", "deal", "coupon", "for sale", "near me", "service", "services", "shop")
COMMERCIAL = ("best", "top", "review", "reviews", "vs", "versus", "compare", "comparison", "alternative",
              "alternatives", "affordable")
INFORMATIONAL = ("how", "what", "why", "when", "where", "who", "guide", "tutorial", "tips", "ideas",
                 "meaning", "definition", "examples", "learn", "?")


def classify_intent(phrase: str, brand_terms: list[str] | None = None) -> str:
    p = f" {phrase.lower()} "
    for b in brand_terms or []:
        if b and f" {b.lower()} " in p:
            return "navigational"
    if any(f" {w} " in p for w in TRANSACTIONAL):
        return "transactional"
    if any(f" {w} " in p for w in COMMERCIAL):
        return "commercial"
    if any(f" {w} " in p or w in p.strip().split()[:1] for w in INFORMATIONAL):
        return "informational"
    return "informational"


def tokens(text: str) -> list[str]:
    return [t for t in re.findall(r"[a-z0-9]+", text.lower()) if t not in STOPWORDS and len(t) > 2]


def cluster_keywords(phrases: list[str], seed: str = "") -> dict[str, str]:
    """Group phrases by their most frequent distinctive token (excluding seed tokens)."""
    seed_tokens = set(tokens(seed))
    freq = Counter(t for p in phrases for t in set(tokens(p)) if t not in seed_tokens)
    result = {}
    for p in phrases:
        cands = [t for t in tokens(p) if t not in seed_tokens]
        if not cands:
            result[p] = seed or "core"
            continue
        best = max(cands, key=lambda t: (freq[t], t))
        result[p] = best if freq[best] > 1 else (seed or "core")
    return result


def topic_overlap(text: str, topic_terms: list[str]) -> float:
    """Share (0-100) of topic terms that appear in the text."""
    terms = {t for term in topic_terms for t in tokens(term)}
    if not terms:
        return 0.0
    words = set(tokens(text))
    return round(100 * len(terms & words) / len(terms), 1)


# Backlink opportunity score, report Section 4.6 (project-defined heuristic, not an industry standard).
BACKLINK_WEIGHTS = {"R": 0.30, "C": 0.20, "T": 0.15, "Q": 0.15, "O": 0.10, "I": 0.10}
BACKLINK_FACTOR_NAMES = {"R": "Topical relevance", "C": "Country relevance", "T": "Traffic quality",
                         "Q": "Website quality indicators", "O": "Outbound link quality", "I": "Indexability"}


def backlink_score(factors: dict[str, float | None]) -> dict:
    """Weighted score over AVAILABLE factors only. Unavailable factors are excluded and the remaining
    weights are renormalised, so missing data is never treated as a number."""
    available = {k: v for k, v in factors.items() if v is not None and k in BACKLINK_WEIGHTS}
    unavailable = [k for k in BACKLINK_WEIGHTS if k not in available]
    total_w = sum(BACKLINK_WEIGHTS[k] for k in available)
    if total_w == 0:
        return {"score": None, "unavailable": unavailable,
                "explanation": "No factors could be measured, so no score was calculated."}
    score = sum(BACKLINK_WEIGHTS[k] * v for k, v in available.items()) / total_w
    explanation = (f"Score uses {len(available)} of 6 factors; weights renormalised over available factors "
                   f"(covering {round(total_w * 100)}% of the full weight).")
    if unavailable:
        explanation += " Unavailable: " + ", ".join(BACKLINK_FACTOR_NAMES[k] for k in unavailable) + "."
    return {"score": round(score, 1), "unavailable": unavailable, "explanation": explanation,
            "coverage": round(total_w, 2)}


COUNTRY_TLDS = {"pakistan": ".pk", "united kingdom": ".uk", "uk": ".uk", "india": ".in", "canada": ".ca",
                "australia": ".au", "germany": ".de", "united arab emirates": ".ae", "uae": ".ae",
                "saudi arabia": ".sa"}
