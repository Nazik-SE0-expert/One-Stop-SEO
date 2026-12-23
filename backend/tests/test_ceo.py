"""AI SEO CEO: quality checks, research parsing, findings, scheduler, notifications, reports, chat, competitors."""
from datetime import timedelta

import pytest

from app.ceo import chat, jobs, notify, reports
from app.ceo.checks import content, failures, keyword
from app.ceo.collect import competitors, feeds, github
from app.ceo.db import CeoSession
from app.ceo.findings import New, record
from app.ceo.models import Competitor, Finding, Job, Snapshot, now
from app.config import settings


@pytest.fixture
def db():
    s = CeoSession()
    yield s
    s.close()


def _kw_run(rows, **kw):
    base = {"seed": "desert safari", "locations": ["Dubai"], "rows": rows, "clusters": [], "relevance": {},
            "topical_map": {"pillar": "desert safari"}}
    base.update(kw)
    return base


def test_keyword_check_flags_the_problems_seen_in_bad_runs():
    rows = ([{"keyword": f"desert safari dubai {i}", "intent": "commercial"} for i in range(40)]
            + [{"keyword": k, "intent": "informational"} for k in
               ["desert safari jaisalmer", "desert safari egypt", "desert safari qatar", "desert safari tickets price",
                "desert safari booking dubai", "desert safari deals", "desert safari package price",
                "desert safari dubai tickets", "desert safari captions", "desert safari jobs"]]
            + [{"keyword": "desert safari doha", "intent": "commercial", "volume": 900}])
    clusters = [{"size": 45, "keywords": []}, {"size": 6, "keywords": []}]
    ev = keyword.evaluate(_kw_run(rows, clusters=clusters, relevance={"area": {"countries": ["AE"]}}))
    codes = {i["code"]: i for i in ev["issues"]}
    assert "jaisalmer" in " ".join(codes["other_locations"]["evidence"]["examples"])
    assert len(codes["intent_buy_as_info"]["evidence"]["examples"]) >= 5
    assert codes["giant_cluster"]["severity"] == "high"
    assert "desert safari doha" in codes["volume_no_source"]["evidence"]["examples"]
    assert "off_topic" in codes and ev["score"] < 60


def test_keyword_check_passes_a_clean_run():
    rows = [{"keyword": k, "intent": i, "volume": 100, "meta": {"volume": {"source": "Google Ads"}}} for k, i in
            [("desert safari dubai", "commercial"), ("desert safari dubai price", "transactional"),
             ("how long is a desert safari", "informational"), ("evening desert safari dubai", "commercial")]]
    ev = keyword.evaluate(_kw_run(rows, relevance={"area": {"countries": ["AE"]}},
                                  clusters=[{"size": 2}, {"size": 2}]))
    assert ev["issues"] == [] and ev["score"] == 100


def test_content_check_reports_trust_problems_without_inventing_anything():
    out = {"draft": {"title_tag": "Our services", "meta_description": "short", "h1": "Welcome",
                     "body_markdown": "## Intro\nWe are [insert company name]. 95% of customers love us and studies show "
                                      "we are the best. 3,000 customers served.\n## More\nText.",
                     "claims_to_verify": ["95% of customers"]}, "checks": {}}
    ev = content.evaluate(out, "desert safari dubai")
    codes = {i["code"] for i in ev["issues"]}
    assert {"title_off_topic", "placeholders", "claims_without_sources", "unverified_claims", "no_author"} <= codes
    assert all("word count" not in i["detail"].lower() for i in ev["issues"])  # no word-count requirement


def test_failure_classes():
    assert failures.classify("RuntimeError: the site refused the crawler (a bot check by Cloudflare)")[0] == "blocked_by_site"
    assert failures.classify("Keyword ideas need either an SEO data provider. Neither is configured")[0] == "missing_credentials"
    assert failures.classify("Interrupted: the server restarted while this was running")[0] == "interrupted"
    assert failures.classify("OperationalError: database is locked")[0] == "database"
    c, bug, _ = failures.classify("KeyError: 'rows'")
    assert c == "code_error" and bug


RSS = """<?xml version="1.0"?><rss version="2.0"><channel><title>t</title>
<item><title>Updated structured data guidance for events</title><link>https://developers.google.com/x</link>
<guid>g1</guid><pubDate>Mon, 21 Dec 2026 10:00:00 GMT</pubDate><description>&lt;p&gt;Event markup&lt;/p&gt;</description></item>
<item><title>A March core update</title><link>https://developers.google.com/y</link><guid>g2</guid>
<pubDate>Tue, 22 Dec 2026 10:00:00 GMT</pubDate></item></channel></rss>"""


def test_feed_parsing_and_module_mapping():
    items = feeds.parse_rss(RSS)
    assert [i["key"] for i in items] == ["g1", "g2"] and items[0]["summary"] == "Event markup"
    assert "Schema generation" in feeds.modules_for(items[0]["title"])
    assert feeds.parse_rss('<!DOCTYPE x [<!ENTITY a "b">]><rss/>') == []  # entity tricks refused
    inc = feeds.parse_incidents([{"id": "i1", "external_desc": "December core update", "begin": "2026-12-16T18:00:00+00:00",
                                  "uri": "incidents/i1", "service_name": "Ranking", "most_recent_update": {"text": "Rolling out"}}])
    assert inc[0]["url"].endswith("incidents/i1") and inc[0]["published"].year == 2026


def test_feed_collection_creates_official_findings_once(db, monkeypatch):
    class R:
        text = RSS
    monkeypatch.setattr(feeds.net, "get", lambda url, api, **k: R())
    s = feeds.collect(db, {"Google Search Central Blog"})
    assert s["new"] == 2
    f = db.query(Finding).filter(Finding.title == "A March core update").one()
    assert f.priority == "P1" and f.basis == "official" and f.sources[0]["url"].endswith("/y")
    assert feeds.collect(db, {"Google Search Central Blog"})["new"] == 0  # nothing duplicated


def test_findings_are_deduplicated_and_escalate(db):
    a, new1 = record(db, New(key="x-dedup", category="product", title="T", finding="f", recommendation="r", priority="P3"))
    b, new2 = record(db, New(key="x-dedup", category="product", title="T", finding="f", recommendation="r", priority="P1"))
    db.commit()
    assert new1 and not new2 and a.id == b.id and b.occurrences == 2 and b.priority == "P1"


def test_job_lease_backoff_and_dead_letter(db, monkeypatch):
    calls = []

    def boom(_db, _job):
        calls.append(1)
        raise RuntimeError("source down")
    monkeypatch.setitem(jobs.JOBS, "test_boom", (boom, 60, "test"))
    db.add(Job(name="test_boom", interval_minutes=60, next_run_at=now()))
    db.commit()
    for i in range(jobs.MAX_FAILURES):
        r = jobs.run_job("test_boom")
        assert r["status"] == "failed"
        db.expire_all()
        j = db.get(Job, "test_boom")
        assert j.lease_until is None
        if i == 0:
            assert j.next_run_at - now() <= timedelta(minutes=2, seconds=5)  # 2^1 minutes back-off
    j = db.get(Job, "test_boom")
    assert j.last_status == "dead" and not j.enabled
    assert jobs.run_job("test_boom")["status"] == "busy"  # dead jobs need a manual retry
    # a held lease blocks a second worker
    j.enabled, j.lease_until = True, now() + timedelta(minutes=5)
    db.commit()
    assert jobs.run_job("test_boom")["status"] == "busy"
    assert len(calls) == jobs.MAX_FAILURES


def test_notifications_go_once_per_channel(db, monkeypatch):
    sent = []
    monkeypatch.setattr(settings, "telegram_bot_token", "t")
    monkeypatch.setattr(settings, "telegram_chat_id", "c")
    monkeypatch.setattr(notify, "_send_telegram", lambda text: sent.append(text) or "sent")
    notify.save_settings(db, {"telegram_min_priority": "P1", "mode": "immediate", "paused": False})
    record(db, New(key="n1", category="bug", title="Critical thing", finding="f", recommendation="fix", priority="P0"))
    record(db, New(key="n2", category="github", title="Low thing", finding="f", recommendation="r", priority="P3"))
    db.commit()
    notify.dispatch(db)
    notify.dispatch(db)
    assert len(sent) == 1 and "Critical thing" in sent[0] and "Low thing" not in sent[0]


def test_reports_have_all_sections_and_admit_quiet_periods(db):
    r = reports.build(db, "daily", end=now() - timedelta(days=400))  # a period with no records
    assert len(r.sections) == 13
    assert "No significant update" in r.sections[0]["text"]
    assert r.markdown.startswith("# AI SEO CEO – Daily Intelligence Report")


def test_chat_answers_from_records_only(db, monkeypatch):
    monkeypatch.setattr(settings, "llm_provider", "none")
    record(db, New(key="chat1", category="keyword", title="Keyword research: buying keywords labelled informational",
                   finding="6 of 13 runs", recommendation="Treat price words as transactional", priority="P2"))
    db.commit()
    a = chat.answer(db, "Is our keyword tool producing accurate results?")
    assert a["basis"] == "records" and "buying keywords" in a["answer"] and any(c.startswith("F") for c in a["cited"])
    empty = chat.answer(db, "zzqx unrelated words")
    assert "no stored research" in empty["answer"].lower() or empty["cited"]


def test_competitor_change_detection_finds_new_location_pages(db, monkeypatch):
    db.add(Competitor(domain="rival-safari.example", tier="primary"))
    db.add(Snapshot(domain="rival-safari.example", taken_at=now() - timedelta(days=1), home={"title": "Rival"},
                    urls=["https://rival-safari.example/", "https://rival-safari.example/about"]))
    db.commit()
    snap = {"home": {"title": "Rival – Desert Safari"}, "note": "", "base": "https://rival-safari.example",
            "urls": ["https://rival-safari.example/", "https://rival-safari.example/about",
                     "https://rival-safari.example/desert-safari-sharjah", "https://rival-safari.example/services/quad-bike"]}
    monkeypatch.setattr(competitors, "snapshot", lambda d: snap)
    monkeypatch.setattr(competitors.net, "get", lambda *a, **k: None)
    comp = db.query(Competitor).filter(Competitor.domain == "rival-safari.example").one()
    out = competitors.check(db, comp)
    assert out["new"] == 2 and out["findings"] >= 2
    titles = [f.title for f in db.query(Finding).filter(Finding.category == "competitor")]
    assert any("2 new service or location page" in t for t in titles)
    assert any("changed its home page title" in t for t in titles)


def test_github_licence_notes():
    assert github.licence_note("MIT")[0] == "permissive"
    assert github.licence_note("AGPL-3.0")[0] == "copyleft"
    assert github.licence_note(None)[0] == "none"


def test_timestamp_finding_resolves_itself_and_reopens_if_it_returns(db, monkeypatch):
    from app.ceo import monitor
    future = [{"id": 7, "created_at": now() + timedelta(hours=5), "task_type": "keyword_research"}]
    monkeypatch.setattr(monitor.platform, "runs_since", lambda days: future)
    assert monitor.check_timestamps(db) == 1
    f = db.query(Finding).filter(Finding.title.contains("dated in the future")).one()
    assert f.status == "new"
    monkeypatch.setattr(monitor.platform, "runs_since", lambda days: [{**future[0], "created_at": now()}])
    monitor.check_timestamps(db)
    db.refresh(f)
    assert f.status == "resolved" and "none is dated in the future" in f.history[-1]["note"] and f.decision_note == ""
    # resolved findings leave the alert list; a recurrence re-opens the same finding
    monkeypatch.setattr(monitor.platform, "runs_since", lambda days: future)
    monitor.check_timestamps(db)
    db.refresh(f)
    assert f.status == "new" and f.occurrences == 2 and [h["event"] for h in f.history] == ["found", "resolved", "reopened"]


def test_run_times_follow_corrections_on_the_platform(db, monkeypatch):
    from app.ceo import monitor
    from app.ceo.models import Evaluation
    real = now() - timedelta(days=1)
    db.add(Evaluation(kind="keyword", task_id=9101, result_id=9101, run_at=real + timedelta(hours=8), issues=[]))
    db.commit()
    monkeypatch.setattr(monitor.platform, "runs_since",
                        lambda days: [{"id": 9101, "created_at": real, "finished_at": real.replace(tzinfo=None)}])
    assert monitor.resync_run_times(db) == 1
    e = db.query(Evaluation).filter(Evaluation.task_id == 9101).one()
    assert e.run_at == real
    assert monitor.resync_run_times(db) == 0  # idempotent


def test_maintenance_report_is_stored_and_listed(client, db, monkeypatch):
    from app.ceo import maintenance
    from .conftest import register
    r = maintenance.record(db, "Database maintenance: test", now() - timedelta(hours=1), now(), [
        {"heading": "Values corrected", "text": "2 values", "table": [["Table", "Values"], ["tasks", 2]]},
        {"heading": "Checks", "items": [{"text": "0 still shifted"}]}])
    assert r.kind == "maintenance" and "| tasks | 2 |" in r.markdown and "- 0 still shifted" in r.markdown
    h = register(client, "ceo-maint@example.com")
    monkeypatch.setattr(settings, "ceo_admin_emails", "ceo-maint@example.com")
    assert any(x["kind"] == "maintenance" for x in client.get("/api/ceo/reports", headers=h).json())
    full = client.get(f"/api/ceo/reports/{r.id}", headers=h).json()
    assert full["sections"][0]["table"][1] == ["tasks", 2]


def test_timestamp_fix_only_corrects_exact_shifts():
    import importlib.util
    from datetime import datetime, timezone
    from pathlib import Path
    spec = importlib.util.spec_from_file_location(
        "fix_ts", Path(__file__).resolve().parents[1] / "scripts" / "fix_migrated_timestamps.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    orig = "2026-12-22 19:50:55.744957"
    base = datetime(2026, 12, 22, 19, 50, 55, 744957, tzinfo=timezone.utc)
    assert mod.classify(orig, base) == "same"
    assert mod.classify(orig, base + timedelta(hours=8)) == "shifted"
    assert mod.classify(orig, base + timedelta(hours=8, seconds=1)) == "changed"  # edited since: leave alone
    assert mod.classify(orig, base + timedelta(minutes=39)) == "changed"
    assert mod.classify(None, None) == "null" and mod.classify(orig, None) == "changed"


def _kw_eval(db, task_id, at, codes):
    from app.ceo.models import Evaluation
    db.add(Evaluation(kind="keyword", task_id=task_id, result_id=task_id, run_at=at, subject="seed",
                      issues=[{"code": c, "severity": "high", "title": "Keywords about other places are shown",
                               "detail": "d"} for c in codes]))
    db.commit()


def test_recurring_issue_resolves_after_clean_runs_and_reopens(db):
    from app.ceo import monitor
    from app.ceo.findings import find
    base = now() + timedelta(days=1)  # newer than anything else in the test database
    for i in range(2):
        _kw_eval(db, 95000 + i, base + timedelta(minutes=i), ["other_locations"])
    monitor.aggregate_issues(db)
    f = find(db, "keyword", "recurring|keyword|other_locations")
    assert f and f.status == "new"
    for i in range(monitor.RECENT):  # the module was fixed: the latest runs are clean
        _kw_eval(db, 95100 + i, base + timedelta(hours=1, minutes=i), [])
    monitor.aggregate_issues(db)
    db.refresh(f)
    assert f.status == "resolved" and "no longer have this problem" in f.history[-1]["note"] and "95104" in f.history[-1]["note"]
    _kw_eval(db, 95200, base + timedelta(hours=2), ["other_locations"])  # it came back
    monitor.aggregate_issues(db)
    db.refresh(f)
    assert f.status == "new" and f.history[-1]["event"] == "reopened"


def test_failure_finding_resolves_after_successful_runs(db, monkeypatch):
    from app.ceo import monitor
    from app.ceo.findings import find
    t0 = now() - timedelta(days=3)
    failed = [{"id": 96000 + i, "status": "failed", "task_type": "site_audit", "created_at": t0 + timedelta(minutes=i),
               "error": "OperationalError: (sqlite3.OperationalError) database is locked"} for i in range(2)]
    monkeypatch.setattr(monitor.platform, "step_errors", lambda ids: {})
    monkeypatch.setattr(monitor.platform, "runs_since", lambda days: failed)
    monitor.analyse_failures(db)
    rows = [f for f in db.query(Finding).filter(Finding.module == "Website audit") if (f.evidence or {}).get("class")]
    assert rows and all(r.status == "new" for r in rows)
    ok = [{"id": 96100 + i, "status": "completed", "task_type": "site_audit", "created_at": t0 + timedelta(days=1, minutes=i),
           "error": ""} for i in range(3)]
    monkeypatch.setattr(monitor.platform, "runs_since", lambda days: failed + ok)
    monitor.analyse_failures(db)
    for r in rows:
        db.refresh(r)
        assert r.status == "resolved" and "3 Website audit runs succeeded since the last failure" in r.history[-1]["note"]
    assert find(db, rows[0].category, f"failures|Website audit|{rows[0].evidence['class']}").id == rows[0].id


def test_code_review_finding_has_one_stable_key_and_resolves(db, monkeypatch):
    from app.ceo.collect import code_review
    hit = lambda n: {"browser_ua": [{"file": "x.py", "line": i, "text": "User-Agent: Mozilla/5.0"} for i in range(n)]}  # noqa: E731
    monkeypatch.setattr(code_review, "scan", lambda: hit(1))
    code_review.collect(db)
    monkeypatch.setattr(code_review, "scan", lambda: hit(2))  # the count changed: same finding, not a new one
    code_review.collect(db)
    rows = db.query(Finding).filter(Finding.title == "A request pretends to be a browser").all()
    assert len(rows) == 1 and rows[0].occurrences == 2 and rows[0].finding.startswith("2 place(s)")
    monkeypatch.setattr(code_review, "scan", lambda: {})
    code_review.collect(db)
    db.refresh(rows[0])
    assert rows[0].status == "resolved"


def test_unchanged_rechecks_do_not_inflate_occurrences(db):
    ev = {"runs": [1, 2]}
    a, _ = record(db, New(key="x-occ", category="product", title="T", finding="f", recommendation="r", priority="P3", evidence=ev))
    for _ in range(5):
        record(db, New(key="x-occ", category="product", title="T", finding="f", recommendation="r", priority="P3", evidence=ev))
    assert a.occurrences == 1
    record(db, New(key="x-occ", category="product", title="T2", finding="f2", recommendation="r", priority="P3", evidence={"runs": [1, 2, 3]}))
    db.commit()
    assert a.occurrences == 2 and a.title == "T2"  # a new observation, with the current numbers


def test_free_search_is_honest_and_reports_a_bot_check(monkeypatch):
    import httpx
    from app.services import research_sources as rs
    seen = {}

    def fake_post(url, data=None, headers=None, **kw):
        seen["ua"] = headers["User-Agent"]
        return httpx.Response(202, text='<div class="anomaly-modal">bots</div>', request=httpx.Request("POST", url))
    monkeypatch.setattr(rs.httpx, "post", fake_post)
    r = rs.real_free_serp("plumber", "united states")
    assert "Mozilla" not in seen["ua"] and seen["ua"].startswith("OneStopSEO")
    assert r["status"] == "unavailable" and "SERPER_API_KEY" in r["note"] and r["data"] == {}


def test_owner_decisions_are_kept_in_history_and_ceo_notes_never_overwrite_them(client, db, monkeypatch):
    from app.ceo.findings import resolve_key
    from .conftest import register
    row, _ = record(db, New(key="x-hist", category="product", title="History test", finding="f", recommendation="r",
                            priority="P2", evidence={"a": 1}))
    db.commit()
    h = register(client, "ceo-hist@example.com")
    monkeypatch.setattr(settings, "ceo_admin_emails", "ceo-hist@example.com")
    for body in ({"decision": "accepted", "decision_note": "doing it next sprint"}, {"decision": ""}, {"decision": "deferred"},
                 {"status": "saved"}):
        assert client.patch(f"/api/ceo/findings/{row.id}", json=body, headers=h).status_code == 200
    db.expire_all()  # the API changed it in another session
    resolve_key(db, "product", "x-hist", "re-check found it gone.")
    db.commit()
    got = client.get(f"/api/ceo/findings/{row.id}", headers=h).json()
    events = [(e["by"], e["event"]) for e in got["history"]]
    assert events == [("ceo", "found"), ("owner", "decision"), ("owner", "status"), ("owner", "note"),
                      ("owner", "decision"), ("owner", "decision"), ("owner", "status"), ("ceo", "resolved")]
    assert got["history"][2]["note"] == "new -> reviewed (a decision was made)"
    assert got["history"][4]["note"] == "decision cleared (was accepted)"
    assert got["decision_note"] == "doing it next sprint" and got["decision"] == "deferred" and got["status"] == "resolved"


def test_legacy_ceo_lines_move_from_the_owner_note_to_history(db):
    from app.ceo.db import _move_ceo_notes
    row, _ = record(db, New(key="x-legacy", category="product", title="Legacy", finding="f", recommendation="r", priority="P3"))
    row.decision_note = "my own note\nResolved 2026-12-23 11:54 UTC: the CEO re-checked 285 runs."
    db.commit()
    _move_ceo_notes()
    db.refresh(row)
    assert row.decision_note == "my own note"
    assert {"at": "2026-12-23T11:54:00+00:00", "by": "ceo", "event": "resolved",
            "note": "the CEO re-checked 285 runs."} in row.history
    _move_ceo_notes()  # idempotent
    db.refresh(row)
    assert len([x for x in row.history if x["event"] == "resolved"]) == 1


def test_reports_do_not_rank_resolved_findings_as_actions(db):
    from app.ceo.findings import resolve_key
    for k, pri in (("rep-open", "P1"), ("rep-fixed", "P0")):
        record(db, New(key=k, category="product", title=f"Report test {k}", finding="f", recommendation="r", priority=pri))
    db.commit()
    resolve_key(db, "product", "rep-fixed", "gone on re-check.")
    db.commit()
    r = reports.build(db, "daily")
    summary = r.sections[0]["text"]
    actions = [i["title"] for i in r.sections[[s["heading"] for s in r.sections].index("Priority actions")]["items"]]
    assert "Report test rep-open" in actions and "Report test rep-fixed" not in actions
    assert "Report test rep-fixed" not in summary.split("Most important:")[-1]
    assert "findings were resolved" in summary
    assert "Report test rep-fixed** _(resolved)_" in r.markdown
