"""Open-source language tools used when installed: spaCy named-entity recognition (en_core_web_sm).

Entities are what the model recognises in real page text (organisations, products, places, people, events, laws,
works); counts are real occurrences across the pages. Other languages fall back to the rule-based method."""
from __future__ import annotations

from collections import Counter, defaultdict

_nlp = None
KEEP = {"ORG", "PRODUCT", "GPE", "LOC", "PERSON", "EVENT", "LAW", "WORK_OF_ART", "FAC", "NORP"}


def spacy_model():
    global _nlp
    if _nlp is False:
        return None
    if _nlp is None:
        try:
            import spacy  # type: ignore
            _nlp = spacy.load("en_core_web_sm", disable=["lemmatizer"])
        except Exception:  # noqa: BLE001 - not installed or model missing
            _nlp = False
            return None
    return _nlp


def entities(texts: list[str], language: str = "English", min_pages: int = 2, limit: int = 40) -> list[dict] | None:
    """[{name, type, pages, mentions}] seen on at least `min_pages` texts, or None when spaCy can't be used."""
    if (language or "English").lower() not in ("english", "en"):
        return None
    nlp = spacy_model()
    if nlp is None:
        return None
    mentions: Counter = Counter()
    pages: dict[str, set] = defaultdict(set)
    label: dict[str, Counter] = defaultdict(Counter)
    shown: dict[str, str] = {}
    for i, doc in enumerate(nlp.pipe([(t or "")[:100_000] for t in texts], batch_size=4)):
        for ent in doc.ents:
            if ent.label_ not in KEEP:
                continue
            name = " ".join(ent.text.split()).strip(" .,:;'\"")
            if len(name) < 3 or name.isdigit():
                continue
            key = name.lower()
            shown.setdefault(key, name)
            mentions[key] += 1
            pages[key].add(i)
            label[key][ent.label_] += 1
    need = min(min_pages, max(1, len(texts)))
    out = [{"name": shown[k], "type": label[k].most_common(1)[0][0], "pages": len(pages[k]), "mentions": n}
           for k, n in mentions.items() if len(pages[k]) >= need]
    out.sort(key=lambda e: (-e["pages"], -e["mentions"]))
    return out[:limit]
