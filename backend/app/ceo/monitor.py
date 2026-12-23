"""Watches platform runs (read-only): evaluates each finished run, analyses failures, scores module health."""
from __future__ import annotations

from collections import Counter, defaultdict
from datetime import datetime, timedelta, timezone

from sqlalchemy.orm import Session

from . import net, platform
from .checks import audit as audit_check
from .checks import content as content_check
from .checks import failures
from .checks import keyword as keyword_check
from .findings import CLOSED, New, record, resolve, resolve_key
from .models import Evaluation, Finding, now

SEVERITY_PRIORITY = {"high": "P1", "medium": "P2", "low": "P3"}

# issue code -> (module, recommendation, guidance, verification) for recurring keyword/content problems
ADVICE = {
    "other_locations": ("Keyword research", "Filter suggestions to the user's service area and show the rest in a "
                        "‘left out’ list with reasons.", "Resolve the area from the City field, else the website; "
                        "classify place names (GeoNames) per keyword.", "Re-run the same seed: no other-country keywords in the main table."),
    "no_area_filter": ("Keyword research", "Re-run older research so results use the service-area filter.",
                       "Runs made before the filter existed keep their old results.", "New runs carry a relevance block."),
    "off_topic": ("Keyword research", "Extend the off-topic rules (captions, games, jobs, other languages).",
                  "Add the example phrases to the platform's off-topic patterns and a test for each.", "Examples disappear on re-run."),
    "intent_buy_as_info": ("Keyword research", "Treat price/booking/ticket words as transactional before other rules.",
                           "Order intent rules so buying modifiers win; consider SERP signals (ads, shopping) when available.",
                           "The listed examples are labelled transactional on re-run."),
    "intent_one_label": ("Keyword research", "Check the intent fallback: one label for nearly everything means the "
                         "rules rarely match.", "Log which rule labelled each keyword and review the fallback share.",
                         "Intent mix varies by seed."),
    "duplicates": ("Keyword research", "Merge keywords that differ only by word order or plural.",
                   "Normalise (sort words, singularise) before de-duplicating; keep the most searched form.", "Duplicate groups drop below 5%."),
    "giant_cluster": ("Keyword clustering", "Split clusters by the words beyond the main keyword and by place.",
                      "Lower the similarity threshold or cluster on residual words; cap cluster size relative to the run.",
                      "Largest cluster under 25% of keywords."),
    "fragmented_clusters": ("Keyword clustering", "Group related keywords more aggressively; most clusters hold one keyword.",
                            "Use semantic embeddings or SERP overlap; merge singletons into the nearest cluster above a threshold.",
                            "Single-keyword clusters under 60%."),
    "pillar_off_seed": ("Keyword clustering", "Make the pillar the main keyword's cluster.",
                        "Pick the cluster that contains the seed as pillar.", "Pillar contains the seed."),
    "volume_no_source": ("Keyword research", "Every figure must carry its source; hide values without one.",
                         "Attach meta.volume.source wherever volume is set.", "No volume without a source on re-run."),
    "difficulty_marked_verified": ("Keyword research", "Mark estimated difficulty as an estimate.",
                                   "Only provider values may be verified.", "verified=false for estimates."),
    "no_volume": ("Keyword research", "Connect a free volume source (Google Ads Keyword Planner basic access) so "
                  "keywords can be ranked by demand.", "Settings → Data connections → Google Ads.",
                  "Runs show volumes with source ‘Google Ads’."),
    "claims_without_sources": ("Content writing", "Require a source link for every figure or strong claim, or remove it.",
                               "Make the writer cite research URLs; block publishing while figures lack sources.",
                               "Re-generated drafts have links next to figures."),
    "placeholders": ("Content writing", "Block drafts with unfilled placeholders.", "Add a blocking check for [insert …] / TODO.",
                     "No placeholders in new drafts."),
    "title_off_topic": ("Content writing", "Keep the target keyword's main words in the title and H1.",
                        "Validate title/H1 against the keyword before saving.", "Check passes on new drafts."),
    "repeated_sentences": ("Content writing", "Remove repeated sentences before saving.",
                           "Add a duplicate-sentence check to the writer's validation.", "No repeated sentences."),
    "stuffing": ("Content writing", "Reduce keyword repetition; write for the reader.",
                 "Add a warning when the exact keyword share is high.", "Keyword share under 3%."),
    "faq_schema_without_faq": ("Schema generation", "Only add FAQPage markup when the FAQ is visible on the page.",
                               "Generate FAQ schema from the visible FAQ only.", "Schema and page match."),
}


def _utc(d: datetime | None) -> datetime | None:
    return d if d is None or d.tzinfo else d.replace(tzinfo=timezone.utc)


def evaluate_new_runs(db: Session, cursor: dict, budget_seconds: float = 40.0) -> dict:
    """Evaluate runs finished since the last cursor (in batches, within a time budget). Returns the new cursor."""
    import time
    last = int(cursor.get("task_id", 0))
    stats = Counter()
    t0 = time.monotonic()
    while time.monotonic() - t0 < budget_seconds:
        runs = platform.runs_after(last, limit=150)
        if not runs:
            break
        last = _evaluate_batch(db, runs, last, stats)
    return {"task_id": last, **stats}


def _evaluate_batch(db: Session, runs: list[dict], last: int, stats: Counter) -> int:
    for run in runs:
        last = max(last, run["id"])
        if run["status"] == "failed":
            continue  # analysed by analyse_failures (grouped)
        try:
            results = platform.results_for(run["id"])
        except Exception:  # noqa: BLE001 - one bad record must not stop monitoring
            continue
        for res in results:
            kind = subject = None
            ev = None
            if res["result_type"] == "keyword_explorer":
                kind, subject = "keyword", res["output"].get("seed", "")
                ev = keyword_check.evaluate(res["output"])
                method = keyword_check.METHOD
            elif res["result_type"] == "content_draft":
                kind = "content"
                subject = (res["output"].get("draft") or {}).get("title_tag") or ""
                kw = (run["input"] or {}).get("keyword") or (run["input"] or {}).get("main_keyword") or ""
                ev = content_check.evaluate(res["output"], kw)
                method = content_check.METHOD
                ai = content_check.ai_review(res["output"], kw)
                if ai:
                    ev["metrics"]["ai_review"] = ai
                    method += " Plus an AI opinion (labelled ai)."
                ev["metrics"]["keyword"] = kw
            elif res["result_type"] == "audit_summary":
                kind, subject = "audit", res["output"].get("start_url", "")
                ev = audit_check.evaluate_summary(res["output"])
                method = "Rules on the audit summary: pages measured, completeness, unfinished checks, sample size."
            if not ev:
                continue
            if db.query(Evaluation.id).filter(Evaluation.result_id == res["id"], Evaluation.kind == kind).first():
                continue
            db.add(Evaluation(kind=kind, task_id=run["id"], result_id=res["id"], project_id=res["project_id"],
                              subject=str(subject)[:300], score=ev["score"], issues=ev["issues"], metrics=ev["metrics"],
                              method=method, run_at=run["finished_at"] or run["created_at"]))
            stats[kind] += 1
            if kind == "content":
                high = [i for i in ev["issues"] if i["severity"] == "high"]
                if high or ev["score"] < 60:
                    record(db, New(
                        key=f"content-run|{res['id']}", category="content", module="Content writing",
                        title=f"Content quality warning: “{subject or 'untitled draft'}”",
                        finding=f"Score {ev['score']}/100 for keyword “{ev['metrics'].get('keyword', '')}”. Problems: "
                                + "; ".join(i["title"] for i in ev["issues"][:6]),
                        evidence={"run_id": run["id"], "result_id": res["id"], "issues": ev["issues"][:10]},
                        problem="Publishing it as is risks an unhelpful or untrustworthy page.",
                        recommendation="Do not publish until the high-priority issues are reviewed: "
                                       + "; ".join(ADVICE.get(i["code"], ("", i["detail"]))[1] for i in high[:4]),
                        verification="Re-check the revised draft here; the high issues should be gone.",
                        priority="P1" if high else "P2", confidence=75, basis="rule",
                        confidence_note="Rule checks on the draft text; they cannot judge factual accuracy."))
        db.commit()
    return last


RECENT = 5  # this many clean latest runs = a recurring problem has stopped


def aggregate_issues(db: Session, days: int = 14, min_runs: int = 2) -> int:
    """Problems that repeat across runs become one recommendation each (single runs are not enough evidence)."""
    since = now() - timedelta(days=days)
    by_code: dict[tuple[str, str], list[Evaluation]] = defaultdict(list)
    totals = Counter()
    evs_all = db.query(Evaluation).filter(Evaluation.kind.in_(["keyword", "content"]),
                                          (Evaluation.run_at >= since) | (Evaluation.run_at.is_(None) & (Evaluation.created_at >= since)))
    ordered: dict[str, list[Evaluation]] = defaultdict(list)
    for e in sorted(evs_all, key=lambda e: (e.run_at or e.created_at, e.id)):
        totals[e.kind] += 1
        ordered[e.kind].append(e)
        for i in e.issues or []:
            by_code[(e.kind, i["code"])].append(e)
    made = 0
    # Problems that stopped: the latest RECENT runs no longer have it (e.g. the module was fixed) -> resolved,
    # with the run ids as evidence. If a later run shows it again, record() re-opens the same finding.
    for kind in ("keyword", "content"):
        recent = ordered[kind][-RECENT:]
        for code in ADVICE:
            evs = by_code.get((kind, code), [])
            if any(code in {i["code"] for i in (e.issues or [])} for e in recent):
                continue
            if evs and len(recent) < RECENT:
                continue  # too few newer runs to say it is gone
            note = (f"the latest {len(recent)} {kind} runs (ids {', '.join(str(e.task_id) for e in recent)}) no longer have "
                    "this problem." if evs else f"no {kind} run in the last {days} days has this problem.")
            resolve_key(db, "content" if kind == "content" else "keyword", f"recurring|{kind}|{code}", note)
    for (kind, code), evs in by_code.items():
        if len(evs) < min_runs or code not in ADVICE:
            continue
        if not any(code in {i["code"] for i in (e.issues or [])} for e in ordered[kind][-RECENT:]):
            continue  # stopped (resolved above)
        module, rec, guidance, verify = ADVICE[code]
        sample = evs[-1]
        issue = next(i for i in sample.issues if i["code"] == code)
        sev = Counter(i["severity"] for e in evs for i in e.issues if i["code"] == code).most_common(1)[0][0]
        share = round(len(evs) * 100 / max(1, totals[kind]))
        _, is_new = record(db, New(
            key=f"recurring|{kind}|{code}", category=kind if kind == "content" else "keyword", module=module,
            title=f"{module}: {issue['title'].lower()} in {len(evs)} of {totals[kind]} recent runs",
            finding=f"In the last {days} days, {len(evs)} of {totals[kind]} {kind} runs ({share}%) had this problem. "
                    f"Latest: “{sample.subject}” — {issue['detail']}",
            evidence={"runs": [{"task_id": e.task_id, "subject": e.subject, "score": e.score} for e in evs[-10:]],
                      "example": issue.get("evidence")},
            problem=issue["detail"], impact="Users get less relevant or less trustworthy results from this module.",
            recommendation=rec, guidance=guidance, verification=verify,
            expected_benefit=f"Fewer runs with this problem (now {share}% of runs).",
            difficulty="medium", priority=SEVERITY_PRIORITY[sev], confidence=min(95, 55 + 5 * len(evs)),
            confidence_note=f"Measured on {len(evs)} runs with rule checks (method stored with each evaluation).",
            basis="measured"))
        made += int(is_new)
    db.commit()
    return made


def resync_run_times(db: Session) -> int:
    """Keep the CEO's copy of each run's time (Evaluation.run_at) equal to the platform's, e.g. after the owner
    corrected platform timestamps. Changes CEO records only. Returns how many were updated."""
    real = {r["id"]: r["finished_at"] or r["created_at"] for r in platform.runs_since(400)}
    n = 0
    for e in db.query(Evaluation).filter(Evaluation.task_id.in_(list(real) or [0])):
        t = _utc(real[e.task_id]) if real[e.task_id] else None
        if t and e.run_at != t:
            e.run_at = t
            n += 1
    if n:
        db.commit()
    return n


def check_timestamps(db: Session) -> int:
    """Runs dated in the future mean stored times are wrong (e.g. a timezone lost when data was copied)."""
    runs = platform.runs_since(400)
    fut = [r for r in runs if r["created_at"] and r["created_at"] > now() + timedelta(minutes=5)]
    if not fut:  # nothing dated in the future (any more): close an open finding, with the evidence
        if resolve(db, "bug", "Platform data", "dated in the future",
                   f"Resolved {now():%Y-%m-%d %H:%M} UTC: the CEO re-checked {len(runs)} runs and none is dated "
                   "in the future."):
            db.commit()
        return 0
    worst = max((r["created_at"] - now()).total_seconds() / 3600 for r in fut)
    _, is_new = record(db, New(
        key="future-timestamps", category="bug", module="Platform data",
        title=f"{len(fut)} runs are dated in the future (up to {worst:.1f} h ahead)",
        finding=f"Run ids {min(r['id'] for r in fut)}–{max(r['id'] for r in fut)} have creation times later than now. Their "
                "times (and those of older runs copied the same way) are shifted, so ‘x minutes ago’, history order and "
                "date filters are wrong for them.",
        evidence={"runs": [{"id": r["id"], "created_at": r["created_at"].isoformat()} for r in fut[:10]]},
        problem="Times without a timezone were read as server local time when data was copied between databases.",
        recommendation="Correct the shifted rows once (after a backup) and make the copy script mark stored times as UTC.",
        guidance="Find the cut-off (first row created after the switch), then shift earlier rows by the server's UTC offset "
                 "in every DateTime column; verify on a copy first.",
        verification="No run is dated in the future; a known run shows the time it was really made.",
        difficulty="medium", priority="P2", confidence=85, basis="measured",
        confidence_note="Measured: creation times later than the current time cannot be right."))
    db.commit()
    return int(is_new)


def analyse_failures(db: Session, days: int = 14) -> int:
    runs = [r for r in platform.runs_since(days) if r["status"] == "failed"]
    steps = platform.step_errors([r["id"] for r in runs])
    groups: dict[tuple[str, str], list[dict]] = defaultdict(list)
    for r in runs:
        errs = [s["error"] for s in steps.get(r["id"], []) if s.get("error")] or [r["error"] or ""]
        cls, _, _ = failures.classify(" ".join(errs))
        groups[(platform.module_of(r["task_type"]), cls)].append({"id": r["id"], "error": errs[0][:240],
                                                                   "at": r["created_at"].isoformat() if r["created_at"] else None})
    made = 0
    window = platform.runs_since(days)
    all_runs = Counter(platform.module_of(r["task_type"]) for r in window)
    ok_times: dict[str, list[datetime]] = defaultdict(list)
    for r in window:
        if r["status"] in ("completed", "awaiting_approval") and r["created_at"]:
            ok_times[platform.module_of(r["task_type"])].append(_utc(r["created_at"]))
    # failure kinds that stopped: none left in the window, or 3+ successful runs of the module since the last one
    for f in db.query(Finding).filter(Finding.category.in_(["bug", "api", "product"]), Finding.status.notin_(CLOSED)):
        cls = (f.evidence or {}).get("class") if isinstance(f.evidence, dict) else None
        if cls and (f.module, cls) not in groups:
            resolve_key(db, f.category, f"failures|{f.module}|{cls}",
                        f"no {f.module} run failed this way in the last {days} days.")
    for (module, cls), items in groups.items():
        bug, advice = failures.info(cls)
        last_fail = max((_utc(datetime.fromisoformat(i["at"])) for i in items if i["at"]), default=None)
        since_ok = [t for t in ok_times[module] if last_fail and t > last_fail]
        if len(since_ok) >= 3:
            cat = "bug" if bug else "api" if cls in ("upstream_unavailable", "missing_credentials", "ai_provider") else "product"
            resolve_key(db, cat, f"failures|{module}|{cls}",
                        f"{len(since_ok)} {module} runs succeeded since the last failure of this kind "
                        f"({last_fail:%Y-%m-%d %H:%M} UTC).")
            continue
        rate = round(len(items) * 100 / max(1, all_runs[module]))
        pri = "P1" if bug and len(items) >= 2 else "P2" if len(items) >= 2 or bug else "P3"
        _, is_new = record(db, New(
            key=f"failures|{module}|{cls}", category="bug" if bug else "api" if cls in ("upstream_unavailable", "missing_credentials", "ai_provider") else "product",
            module=module, title=f"{module}: {len(items)} failed run(s) — {failures.LABELS[cls]}",
            finding=f"{len(items)} of {all_runs[module]} {module} runs in the last {days} days failed ({rate}%). "
                    f"Latest error: {items[-1]['error']}",
            evidence={"runs": items[-10:], "class": cls},
            problem="Users get no result from these runs." if bug else "Runs fail for a reason outside the code; the user "
                    "should be told before or right after starting.",
            recommendation=advice, verification="The failure class stops appearing in this report.",
            priority=pri, confidence=80 if cls != "unknown" else 45, basis="measured",
            confidence_note="Cause classified from the error text recorded by the run."))
        made += int(is_new)
    db.commit()
    return made


def module_health(db: Session, days: int = 30) -> list[dict]:
    """Product Health Score per module, 0-100:
    60% success rate of finished runs + 40% share of evaluated runs without a high-severity issue
    (modules the CEO does not evaluate use success rate only). Fewer than 3 runs: no score."""
    runs = platform.runs_since(days)
    by_mod: dict[str, list[dict]] = defaultdict(list)
    for r in runs:
        by_mod[platform.module_of(r["task_type"])].append(r)
    # each evaluation counts for the module of the run it checked (an audit summary can come from an audit or a monitor)
    run_mod = {r["id"]: platform.module_of(r["task_type"]) for r in runs}
    evals = db.query(Evaluation).filter(Evaluation.task_id.in_(list(run_mod) or [0])).all()
    q: dict[str, list[bool]] = defaultdict(list)
    for e in evals:
        q[run_mod[e.task_id]].append(not any(i["severity"] == "high" for i in e.issues or []))
    out = []
    for mod, rs in sorted(by_mod.items()):
        done = [r for r in rs if r["status"] in ("completed", "failed", "awaiting_approval")]
        ok = [r for r in done if r["status"] != "failed"]
        secs = sorted((_utc(r["finished_at"]) - _utc(r["started_at"])).total_seconds() for r in ok
                      if r["finished_at"] and r["started_at"])
        succ = len(ok) / len(done) if done else None
        qual = (sum(q[mod]) / len(q[mod])) if q.get(mod) else None
        score = None
        if done and len(done) >= 3:
            score = round(100 * (0.6 * succ + 0.4 * qual) if qual is not None else 100 * succ)
        out.append({"module": mod, "runs": len(rs), "finished": len(done), "failed": len(done) - len(ok),
                    "success_rate": round(succ * 100) if succ is not None else None,
                    "quality_ok_rate": round(qual * 100) if qual is not None else None, "evaluated": len(q.get(mod, [])),
                    "median_seconds": secs[len(secs) // 2] if secs else None, "score": score,
                    "note": "fewer than 3 finished runs" if score is None else
                    "success 60% + quality 40%" if qual is not None else "success rate only"})
    return out


def audit_crosscheck(db: Session, limit: int = 3) -> dict:
    """Fetch the start page of recent audits again and compare with what the audit stored (both measured)."""
    done, diffs = 0, 0
    seen = set()
    for r in platform.latest_results("audit_summary", 15):
        url = r["output"].get("start_url")
        if not url or r["project_id"] in seen or done >= limit:
            continue
        seen.add(r["project_id"])
        stored = platform.crawled_page(r["project_id"], url) or platform.crawled_page(r["project_id"], url.rstrip("/") + "/")
        if not stored:
            continue
        resp = net.get(url, "Audit cross-check", respect_robots=True)
        if resp is None:
            continue
        done += 1
        fresh = audit_check.page_facts(resp.text)
        delta = audit_check.compare(stored, fresh, resp.status_code)
        crawled = _utc(stored.get("crawled_at"))
        recent = crawled and now() - crawled < timedelta(days=2)
        if delta and recent:
            diffs += 1
            record(db, New(
                key=f"audit-x|{url}|{','.join(d['field'] for d in delta)}", category="technical", module="Website audit",
                title=f"Audit result differs from a fresh check: {url}",
                finding="; ".join(f"{d['note']} (audit: {str(d['audit'])[:60]}, now: {str(d['now'])[:60]})" for d in delta),
                evidence={"url": url, "differences": delta, "audit_crawled_at": crawled.isoformat() if crawled else None},
                problem="If the page did not change, the audit parsed it wrongly (a false positive or a missed issue).",
                recommendation="Fetch the page and compare by hand; if the audit is wrong, add this page as a parser test case.",
                verification="Re-run the audit; values match a manual check.",
                priority="P2", confidence=60, basis="measured",
                confidence_note="Both values measured, but the page may have changed between the two fetches."))
    db.commit()
    return {"checked": done, "differences": diffs}
