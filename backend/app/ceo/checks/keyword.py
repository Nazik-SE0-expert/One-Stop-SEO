"""Independent check of one keyword research run (the platform's `keyword_explorer` output).

Rules, not a model. Each issue says what was counted, so the owner can check it. These rules are separate from the
platform's own filters on purpose: they look at what the user finally saw.
"""
from __future__ import annotations

import re
from collections import Counter

from ...services import relevance

# Words that show buying intent. A keyword with one of these labelled "informational" is very likely wrong.
BUY = re.compile(r"\b(price|prices|pricing|cost|costs|book|booking|buy|ticket|tickets|deal|deals|package|packages|"
                 r"rent|rental|hire|reserve|discount|coupon|cheap|near me|for sale|order|quote)\b", re.I)
INFO = re.compile(r"^(what|why|how|when|who|is|are|can|does|do)\b|\b(meaning|history|facts|guide|tips|ideas)\b", re.I)
OFF_TOPIC = re.compile(r"\b(caption|captions|quotes|status|wallpaper|lyrics|game|games|jobs?|vacancy|vacancies|salary|"
                       r"meaning in|kya|hai|ka|ki|ke|movie|song|drawing|coloring|images|pics)\b", re.I)


def _norm(k: str) -> str:
    k = re.sub(r"[^\w\s]", " ", (k or "").lower())
    words = [w[:-1] if len(w) > 3 and w.endswith("s") and not w.endswith("ss") else w for w in k.split()]
    return " ".join(sorted(words))


def _issue(code: str, severity: str, title: str, detail: str, **evidence) -> dict:
    return {"code": code, "severity": severity, "title": title, "detail": detail, "evidence": evidence}


def evaluate(out: dict) -> dict:
    rows = out.get("rows") or []
    seed = (out.get("seed") or "").strip()
    n = len(rows)
    issues: list[dict] = []
    metrics: dict = {"keywords": n}
    if n == 0:
        issues.append(_issue("no_keywords", "high", "Research returned no keywords",
                             f"The run for “{seed}” saved no keyword rows.", seed=seed))
        return {"score": 0, "issues": issues, "metrics": metrics}

    kws = [r.get("keyword", "") for r in rows]

    # 1. Location: keywords naming a place outside the area the user asked for
    area_countries: set[str] = set()
    rel = out.get("relevance") or {}
    area = rel.get("area") or {}
    area_countries |= set(area.get("countries") or [])
    if not area_countries and relevance.available():
        for loc in out.get("locations") or []:
            for _, codes in relevance.find_places(loc):
                area_countries |= {c[0] for c in codes}
    other: list[str] = []
    if area_countries and relevance.available():
        for k in kws:
            places = relevance.find_places(k)
            if places and not any(c[0] in area_countries for _, codes in places for c in codes):
                other.append(k)
    metrics["other_location"] = len(other)
    if area_countries and len(other) / n > 0.05:
        issues.append(_issue("other_locations", "high" if len(other) / n > 0.15 else "medium",
                             "Keywords about other places are shown",
                             f"{len(other)} of {n} keywords ({len(other) * 100 // n}%) name places outside the target "
                             f"area ({', '.join(sorted(area_countries))}).", examples=other[:10]))
    if not rel:
        issues.append(_issue("no_area_filter", "low", "Run has no service-area filter",
                             "This run was made before results were filtered to the user's area, or the filter did not "
                             "run. Results may include other countries and cities.", generated_at=out.get("generated_at")))

    # 2. Off-topic phrases
    off = [k for k in kws if OFF_TOPIC.search(k) and k.lower() != seed.lower()]
    metrics["off_topic"] = len(off)
    if len(off) / n > 0.03:
        issues.append(_issue("off_topic", "medium", "Off-topic keywords are shown",
                             f"{len(off)} keywords look unrelated to a business offer (captions, games, jobs, other "
                             f"languages ...).", examples=off[:10]))

    # 3. Intent: buying words labelled informational
    wrong = [r["keyword"] for r in rows if r.get("intent") == "informational" and BUY.search(r.get("keyword", ""))
             and not INFO.search(r.get("keyword", ""))]
    metrics["intent_suspect"] = len(wrong)
    if wrong:
        issues.append(_issue("intent_buy_as_info", "high" if len(wrong) >= 5 else "medium",
                             "Buying keywords labelled informational",
                             f"{len(wrong)} keywords contain price/booking/ticket words but are labelled informational.",
                             examples=wrong[:10]))
    intents = Counter(r.get("intent") or "none" for r in rows)
    metrics["intents"] = dict(intents)
    if intents.most_common(1)[0][1] / n > 0.9 and n >= 30:
        top = intents.most_common(1)[0][0]
        issues.append(_issue("intent_one_label", "low", "Almost every keyword has the same intent",
                             f"{intents[top]} of {n} keywords are “{top}”. The classifier may be falling back to a "
                             "default.", intents=dict(intents)))

    # 4. Duplicates (same words in another order, plural forms)
    groups: dict[str, list[str]] = {}
    for k in kws:
        groups.setdefault(_norm(k), []).append(k)
    dups = [g for g in groups.values() if len(g) > 1]
    metrics["duplicate_groups"] = len(dups)
    if len(dups) / n > 0.05:
        issues.append(_issue("duplicates", "low", "Near-duplicate keywords",
                             f"{len(dups)} groups are the same words in a different order or plural form.",
                             examples=[" / ".join(g[:3]) for g in dups[:8]]))

    # 5. Clusters
    clusters = out.get("clusters") or []
    if clusters:
        sizes = [int(c.get("size") or len(c.get("keywords") or [])) for c in clusters]
        biggest = max(sizes)
        singles = sum(1 for s in sizes if s == 1)
        metrics.update({"clusters": len(clusters), "largest_cluster": biggest, "single_keyword_clusters": singles})
        if biggest / n > 0.25 and n >= 40:
            issues.append(_issue("giant_cluster", "high", "One cluster holds too many keywords",
                                 f"The largest cluster has {biggest} of {n} keywords; one page cannot serve all of them.",
                                 method=out.get("cluster_method", "")))
        if singles / len(clusters) > 0.6 and len(clusters) >= 20:
            issues.append(_issue("fragmented_clusters", "medium", "Most clusters have a single keyword",
                                 f"{singles} of {len(clusters)} clusters hold one keyword: related keywords are not "
                                 "being grouped.", method=out.get("cluster_method", "")))
        pillar = ((out.get("topical_map") or {}).get("pillar") or "")
        if seed and pillar and not set(seed.lower().split()) & set(pillar.lower().split()):
            issues.append(_issue("pillar_off_seed", "medium", "Pillar topic does not contain the main keyword",
                                 f"Pillar “{pillar}” for the main keyword “{seed}”.", pillar=pillar))

    # 6. Metrics provenance: a figure without a source is a red flag; no figures at all is a data gap
    with_vol = [r for r in rows if r.get("volume") is not None]
    unlabelled = [r["keyword"] for r in with_vol if not ((r.get("meta") or {}).get("volume") or {}).get("source")]
    metrics["with_volume"] = len(with_vol)
    if unlabelled:
        issues.append(_issue("volume_no_source", "high", "Search volumes without a source",
                             f"{len(unlabelled)} keywords show a volume with no recorded source.", examples=unlabelled[:10]))
    if not with_vol:
        issues.append(_issue("no_volume", "low", "No search volume in this run",
                          "No volume data source was connected, so keywords cannot be ranked by demand.",
                          provider=out.get("provider")))
    diff_verified = [r for r in rows if r.get("difficulty") is not None
                     and ((r.get("meta") or {}).get("difficulty") or {}).get("verified") is True]
    if diff_verified and not out.get("provider"):
        issues.append(_issue("difficulty_marked_verified", "high", "Estimated difficulty marked verified",
                             f"{len(diff_verified)} difficulty values are marked verified but no provider was used."))

    # 7. Coverage: questions and local variants
    questions = sum(1 for k in kws if INFO.search(k))
    metrics["questions"] = questions
    if n >= 50 and questions == 0:
        issues.append(_issue("no_questions", "low", "No question keywords",
                             "No “how / what / why …” keywords were found; informational content ideas are missing."))
    if out.get("errors"):
        issues.append(_issue("run_errors", "medium", "The run reported errors",
                             f"{len(out['errors'])} data source errors were recorded.",
                             errors=[str(e)[:160] for e in out["errors"][:5]]))

    weights = {"high": 20, "medium": 8, "low": 3}
    score = max(0, 100 - sum(weights[i["severity"]] for i in issues))
    return {"score": score, "issues": issues, "metrics": metrics}


METHOD = ("Rules on the saved run: place names (GeoNames) outside the target area, off-topic word list, buying words "
          "labelled informational, near-duplicates, cluster size spread, pillar vs main keyword, and whether figures "
          "carry a source. Score = 100 − 20 per high, 8 per medium, 3 per low issue.")
