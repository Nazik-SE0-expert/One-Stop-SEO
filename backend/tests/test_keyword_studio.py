"""Keyword Research v2 and data connections. External APIs are mocked here (tests only); production code never
invents a value: missing sources stay unavailable."""
import httpx
import pytest

from app.db import SessionLocal
from app.models import AgentResult, Task
from app.services import connectors, keyword_explorer, keyword_studio
from app.services.connectors import google_ads, search_console

from .conftest import register


# ------------------------------------------------------------------------------------------------ connections
def test_credentials_are_encrypted_scoped_and_never_returned(client):
    owner = register(client, "conn-owner@example.com")
    put = client.put("/api/connections/bing", headers=owner, json={"values": {"api_key": "SECRET-BING-KEY"}})
    assert put.status_code == 200
    info = put.json()
    assert info["configured"] is True
    field = info["fields"][0]
    assert field["set"] is True and field["value"] is None  # secret value never comes back
    assert "SECRET-BING-KEY" not in client.get("/api/connections", headers=owner).text
    from app.models import ApiCredential
    with SessionLocal() as db:
        row = db.query(ApiCredential).filter_by(provider="bing").one()
        assert "SECRET-BING-KEY" not in row.data_enc  # stored encrypted

    other = register(client, "conn-other@example.com")
    bing = next(p for p in client.get("/api/connections", headers=other).json()["providers"] if p["provider"] == "bing")
    assert bing["configured"] is False  # another workspace does not see or use it
    assert client.put("/api/connections/bing", headers=owner, json={"values": {"nope": "x"}}).status_code == 400
    assert client.delete("/api/connections/bing", headers=owner).json()["configured"] is False


def test_google_sign_in_needs_a_client_and_state_is_signed(client):
    h = register(client, "conn-google@example.com")
    r = client.post("/api/connections/google/start", headers=h, json={})
    assert r.status_code == 400 and "client ID" in r.json()["detail"]
    client.put("/api/connections/google", headers=h, json={"values": {"client_id": "cid.apps.googleusercontent.com", "client_secret": "s"}})
    url = client.post("/api/connections/google/start", headers=h, json={}).json()["url"]
    assert url.startswith("https://accounts.google.com/") and "webmasters.readonly" in url and "adwords" in url
    assert "access_type=offline" in url
    bad = client.get("/api/connections/google/callback?code=x&state=forged", follow_redirects=False)
    assert bad.status_code in (302, 307) and "google=error" in bad.headers["location"]


def test_http_json_caches_retries_and_counts(monkeypatch):
    calls = []

    def fake(method, url, **kw):
        calls.append(url)
        if len(calls) == 1:
            return httpx.Response(503, request=httpx.Request(method, url))
        return httpx.Response(200, json={"ok": len(calls)}, request=httpx.Request(method, url))

    monkeypatch.setattr(connectors.httpx, "request", fake)
    monkeypatch.setattr(connectors.time, "sleep", lambda s: None)
    a = connectors.http_json("bing", 999, "GET", "https://x.test/a", ttl=60, cache_parts=["a"])
    b = connectors.http_json("bing", 999, "GET", "https://x.test/a", ttl=60, cache_parts=["a"])
    assert a == b == {"ok": 2} and len(calls) == 2  # one retry after 503, second call from cache
    u = [x for x in connectors.usage(999) if x["provider"] == "bing"][0]
    assert u["calls"] == 2 and u["cached"] == 1
    monkeypatch.setattr(connectors.httpx, "request", lambda m, url, **kw: httpx.Response(
        400, json={"error": {"message": "bad request"}}, request=httpx.Request(m, url)))
    with pytest.raises(connectors.ApiError, match="bad request"):
        connectors.http_json("bing", 999, "GET", "https://x.test/b")


def test_countries_and_languages_map_to_google_ids():
    assert connectors.country("United States") == ("US", 2840)
    assert connectors.country("UAE") == ("AE", 2784)
    assert connectors.country("pk") == ("PK", 2586)
    assert connectors.country("Atlantis") is None
    assert connectors.language("Urdu") == ("ur", 1041)


# ------------------------------------------------------------------------------------- Google Ads + engine
ADS_IDEAS = {"results": [
    {"text": "desert safari dubai", "keywordIdeaMetrics": {
        "competition": "HIGH", "competitionIndex": "88", "avgMonthlySearches": "40500",
        "lowTopOfPageBidMicros": "450000", "highTopOfPageBidMicros": "2100000",
        "monthlySearchVolumes": [{"month": m, "year": "2026", "monthlySearches": str(30000 + i * 1000)}
                                 for i, m in enumerate(["JANUARY", "FEBRUARY", "MARCH", "APRIL", "MAY", "JUNE", "JULY",
                                                        "AUGUST", "SEPTEMBER", "OCTOBER", "NOVEMBER", "DECEMBER"])]}},
    {"text": "evening desert safari", "keywordIdeaMetrics": {"competition": "LOW", "competitionIndex": "12",
                                                               "avgMonthlySearches": "1900"}},
]}


@pytest.fixture
def ads(monkeypatch):
    monkeypatch.setattr(connectors, "configured", lambda org, p: p in ("google_ads",))
    monkeypatch.setattr(google_ads, "_account", lambda org: ({"customer_id": "1234567890"}, {}))
    sent = []

    def fake_http(provider, org, method, url, **kw):
        sent.append((url, kw.get("json")))
        if url.endswith(":generateKeywordIdeas"):
            return ADS_IDEAS
        if url.endswith(":generateKeywordHistoricalMetrics"):
            return {"results": [{"text": "desert safari dubai price", "keywordMetrics": {"avgMonthlySearches": "880", "competition": "MEDIUM"}}]}
        raise AssertionError(url)

    monkeypatch.setattr(google_ads, "http_json", fake_http)
    monkeypatch.setattr(keyword_explorer.keyword_free, "expand", lambda s, c, l, suggest=None, extra=None: {
        "rows": [{"keyword": "desert safari dubai price", "source": "Google Autocomplete (autocomplete)"},
                 {"keyword": "how much is a desert safari in dubai", "source": "Google Autocomplete (question)"}],
        "queries": 3, "failed": 0, "errors": [], "fetched_at": "now"})
    monkeypatch.setattr(keyword_explorer, "_free_metrics", lambda rows, seed, country, info, n_kd=8: None)
    return sent


def test_google_ads_data_is_verified_and_never_used_as_difficulty(ads):
    out = keyword_explorer.explore("desert safari dubai", "United Arab Emirates", "English", [], org_id=1)
    rows = {r["keyword"]: r for r in out["rows"]}
    main = rows["desert safari dubai"]
    assert main["volume"] == 40500 and main["meta"]["volume"]["verified"] is True
    assert main["meta"]["volume"]["source"] == "Google Ads Keyword Planner" and main["meta"]["volume"]["country"] == "United Arab Emirates"
    assert main["competition"] == "HIGH" and main["ad_competition_index"] == 88
    assert main["difficulty"] is None  # advertising competition is NOT keyword difficulty
    assert (main["cpc_low"], main["cpc_high"]) == (0.45, 2.1) and main["cpc"] is None
    assert len(main["trend"]) == 12 and main["trend_months"][0] == "2026-01"
    assert rows["desert safari dubai price"]["volume"] == 880  # Autocomplete phrase filled by historical metrics
    assert rows["how much is a desert safari in dubai"]["volume"] is None  # not returned by Ads: stays unavailable
    assert out["overview"]["total_volume"] == 40500 + 1900 + 880
    assert out["overview"]["trend"]["keywords"] == 1 and out["overview"]["trend"]["values"][-1] == 41000
    body = next(b for u, b in ads if u.endswith(":generateKeywordIdeas"))
    assert body["geoTargetConstants"] == ["geoTargetConstants/2784"] and body["language"] == "languageConstants/1000"
    assert any(s["name"] == "Google Ads Keyword Planner" and s["status"] == "ok" for s in out["sources_used"])


def test_free_mode_scores_only_with_data_and_labels_missing_factors(monkeypatch):
    monkeypatch.setattr(keyword_explorer.settings, "dataforseo_login", "")
    monkeypatch.setattr(keyword_explorer.keyword_free, "expand", lambda s, c, l, suggest=None, extra=None: {
        "rows": [{"keyword": "zoo tour price", "source": "Google Autocomplete (autocomplete)"}],
        "queries": 1, "failed": 0, "errors": [], "fetched_at": "now"})

    def est(rows, seed, country, info, n_kd=8):
        for r in rows:
            if r["keyword"] == "zoo tour":
                r["difficulty_est"] = {"value": 40, "label": "estimated", "top": [{"url": "https://a.com/1", "domain": "a.com", "title": "Zoo"}]}
    monkeypatch.setattr(keyword_explorer, "_free_metrics", est)
    out = keyword_explorer.explore("zoo tour", "United Kingdom", "English", [], depth="quick")
    rows = {r["keyword"]: r for r in out["rows"]}
    assert all(r["volume"] is None for r in out["rows"])
    assert rows["zoo tour"]["opportunity"] is not None and "volume" in rows["zoo tour"]["opportunity_missing"]
    assert rows["zoo tour price"]["opportunity"] is None  # no volume and no difficulty: no score at all
    assert out["overview"]["total_volume"] is None and out["overview"]["difficulty_kind"] == "estimate"
    assert out["depth"] == "quick" and rows["zoo tour price"]["type"]


def test_opportunity_formula_and_keyword_types():
    f = {"volume": 1.0, "difficulty": 0.5, "difficulty_kind": "vendor", "intent": 1.0, "relevance": 1.0, "competition": None}
    s, missing = keyword_studio.score(f)
    assert missing == ["competition"] and s == round((30 * 1 + 25 * .5 + 15 + 20) / 90 * 100, 1)
    assert keyword_studio.score({**f, "volume": None, "difficulty": None})[0] is None
    assert keyword_studio.band(65) == "high" and keyword_studio.band(45) == "medium" and keyword_studio.band(10) == "low"
    t = lambda k: keyword_studio.keyword_type({"keyword": k}, ["dubai"], {"acme"})  # noqa: E731
    assert t("how to book a safari") == "Question" and t("safari dubai") == "Local" and t("acme safari") == "Branded"
    assert t("safari vs dune bashing") == "Comparison" and t("cheap desert safari with dinner") == "Long-tail"


def test_clusters_respect_intent_and_serp_overlap():
    rows = [{"keyword": k, "volume": v, "intent": i, "difficulty": None} for k, v, i in [
        ("buy running shoes", 900, "transactional"), ("running shoes price", 500, "transactional"),
        ("how to clean running shoes", 300, "informational"), ("trail sneakers", 100, "transactional")]]
    serp = {"buy running shoes": ["u1", "u2", "u3", "u4"], "trail sneakers": ["u1", "u2", "u3", "u9"]}
    clusters, method = keyword_studio.cluster(rows, "running shoes", serp)
    by = {r["keyword"]: r["cluster_id"] for r in rows}
    assert by["trail sneakers"] == by["buy running shoes"]  # 3 shared ranking pages
    assert by["how to clean running shoes"] != by["buy running shoes"]  # different intent group
    assert "SERP overlap" in method
    c = next(c for c in clusters if c["primary_keyword"] == "buy running shoes")
    assert c["suggested_url"] == "/buy-running-shoes/" and c["page_type"].startswith("Service")


# ----------------------------------------------------------------------------------- run-based routes
def _run(client, h, output):
    pid = client.post("/api/projects/default", headers=h).json()["id"]
    with SessionLocal() as db:
        t = Task(project_id=pid, task_type="keyword_explorer", agent_name="Keyword Research Agent", status="completed", input={})
        db.add(t)
        db.flush()
        r = AgentResult(task_id=t.id, project_id=pid, agent_name="Keyword Research Agent", result_type="keyword_explorer",
                        data_label="provider", output=output)
        db.add(r)
        db.commit()
        return pid, r.id


ROWS = [{"keyword": "a b", "volume": 100, "difficulty": 20, "intent": "transactional"},
        {"keyword": "a c", "volume": 50, "difficulty": None, "intent": "transactional"},
        {"keyword": "d e", "volume": None, "difficulty": None, "intent": "informational"}]


def test_cluster_edits_compare_export_and_lists(client):
    h = register(client, "kwstudio@example.com")
    pid, rid = _run(client, h, {"seed": "a", "country": "UK", "rows": ROWS, "clusters": [], "summary": {"keywords": 3}})
    base = f"/api/projects/{pid}/keyword-research"
    saved = client.put(f"{base}/{rid}/clusters", headers=h, json={"clusters": [
        {"name": "Merged", "keywords": ["a b", "a c", "invented keyword"]}, {"name": "Other", "keywords": ["d e", "a b"]}]}).json()
    c = saved["clusters"]
    assert c[0]["keywords"] == ["a b", "a c"] and c[0]["total_volume"] == 150  # unknown keyword dropped, totals recomputed
    assert c[1]["keywords"] == ["d e"] and c[1]["total_volume"] is None  # 'a b' sits in one cluster only; no volume invented
    assert client.put(f"{base}/{rid}/clusters", headers=h, json={"clusters": [{"keywords": ["a b"], "suggested_url": "javascript:x"}]}).status_code == 400
    assert client.delete(f"{base}/{rid}/clusters", headers=h).json()["edited"] is False

    _, rid2 = _run(client, h, {"seed": "a", "rows": ROWS[:2] + [{"keyword": "new one", "volume": 5}], "summary": {"keywords": 3}})
    cmp = client.get(f"{base}/compare?a={rid}&b={rid2}", headers=h).json()
    assert cmp["added"] == ["new one"] and cmp["removed"] == ["d e"]

    x = client.get(f"{base}/{rid}/export.xlsx", headers=h)
    assert x.status_code == 200 and x.content[:2] == b"PK"
    from io import BytesIO

    from openpyxl import load_workbook
    wb = load_workbook(BytesIO(x.content))
    assert wb.sheetnames == ["Overview", "Keywords", "Clusters", "AI search"]
    vals = [r[1].value for r in wb["Keywords"].iter_rows(min_row=2)]
    assert vals == [100, 50, None]  # unavailable stays empty

    lst = client.post(f"/api/projects/{pid}/keyword-lists", headers=h, json={"name": "Blog ideas"}).json()
    url = f"/api/projects/{pid}/saved-keywords"
    added = client.post(f"{url}?list_id={lst['id']}", headers=h, json=[{"keyword": "a b", "role": "primary", "note": "main page"}]).json()
    assert added[0]["list_id"] == lst["id"] and added[0]["role"] == "primary" and added[0]["note"] == "main page"
    assert client.get(url, headers=h).json() == []  # the default list is separate
    k = client.patch(f"{url}/{added[0]['id']}", headers=h, json={"role": "secondary", "move": True, "list_id": None}).json()
    assert k["role"] == "secondary" and k["list_id"] is None
    assert client.patch(f"{url}/{added[0]['id']}", headers=h, json={"role": "boss"}).status_code == 400
    lists = client.get(f"/api/projects/{pid}/keyword-lists", headers=h).json()
    assert lists[0]["count"] == 1 and lists[1]["name"] == "Blog ideas" and lists[1]["count"] == 0

    xl = client.get(f"{url}/export.xlsx", headers=h)
    assert xl.status_code == 200 and xl.content[:2] == b"PK"
    rows = list(load_workbook(BytesIO(xl.content)).active.iter_rows(values_only=True))
    assert rows[0][0] == "Keyword" and rows[1][0] == "a b" and rows[1][1] == "secondary" and rows[1][2] is None  # no volume saved: empty
    assert client.get(f"{url}/export.xlsx?list_id=999999", headers=h).status_code in (400, 404)

    other = register(client, "kwstudio-other@example.com")
    assert client.get(f"{base}/{rid}/clusters", headers=other).status_code == 404
    assert client.get(f"{url}?list_id={lst['id']}", headers=other).status_code in (403, 404)
    assert client.get(f"{url}/export.xlsx", headers=other).status_code in (403, 404)


def test_brief_uses_research_and_labels_sources(client, monkeypatch):
    from app.services import keyword_brief
    monkeypatch.setattr(keyword_brief, "serp", lambda org, k, c, l: {
        "source": "DuckDuckGo", "is_google": False, "fetched_at": "t", "serp_features": None, "people_also_ask": [],
        "organic": [{"rank": 1, "url": "https://r.com/", "title": "R"}], "ai_overview": None,
        "pages": [{"h2": ["Prices", "What to bring"], "faq_questions": ["Is it safe?"]}, {"h2": ["Prices", "Tips"], "faq_questions": []}],
        "summary": {"median_words": 1200, "pages_read": 2}})
    h = register(client, "kwbrief@example.com")
    rows = [{**r, "cluster_id": 0, "question": False} for r in ROWS]
    pid, rid = _run(client, h, {"seed": "a", "country": "UK", "language": "English", "rows": rows,
                                "clusters": [{"id": 0, "name": "a b", "primary_keyword": "a b", "keywords": ["a b", "a c"]}]})
    b = client.post(f"/api/projects/{pid}/keyword-research/brief", headers=h, json={"result_id": rid, "cluster_id": 0}).json()
    assert b["keyword"] == "a b" and b["page_type"].startswith("Service") and b["intent"] == "transactional"
    assert [s["keyword"] for s in b["secondary_keywords"]] == ["a c"]
    assert "Is it safe?" in b["questions"] and b["serp"]["common_headings"][0]["heading"] == "Prices"
    assert b["outline_source"].startswith("rule-based") and b["target_length"] == 1200
    assert client.post(f"/api/projects/{pid}/keyword-research/brief", headers=h, json={"result_id": rid}).status_code == 400


def test_search_console_country_filter_and_rows(monkeypatch):
    monkeypatch.setattr(search_console, "_headers", lambda org: {})
    seen = {}

    def fake(provider, org, method, url, **kw):
        seen["body"] = kw["json"]
        return {"rows": [{"keys": ["desert safari"], "clicks": 3, "impressions": 120, "ctr": 0.025, "position": 7.42}]}
    monkeypatch.setattr(search_console, "http_json", fake)
    out = search_console.query(1, "sc-domain:me.com", country_name="UAE", device="mobile")
    f = seen["body"]["dimensionFilterGroups"][0]["filters"]
    assert {"dimension": "country", "operator": "equals", "expression": "are"} in f
    assert {"dimension": "device", "operator": "equals", "expression": "MOBILE"} in f
    assert out["rows"][0] == {"query": "desert safari", "clicks": 3, "impressions": 120, "ctr": 2.5, "position": 7.4}
    assert out["meta"]["verified"] is True and out["meta"]["source"] == "Google Search Console"


def test_cannibalization_from_search_console_rows():
    rows = [{"query": "safari", "page": "/a", "clicks": 1, "impressions": 50, "position": 8},
            {"query": "safari", "page": "/b", "clicks": 0, "impressions": 40, "position": 12},
            {"query": "dune", "page": "/a", "clicks": 1, "impressions": 90, "position": 3}]
    out = keyword_studio.cannibalization_gsc(rows)
    assert len(out) == 1 and out[0]["keyword"] == "safari" and [p["url"] for p in out[0]["pages"]] == ["/a", "/b"]
