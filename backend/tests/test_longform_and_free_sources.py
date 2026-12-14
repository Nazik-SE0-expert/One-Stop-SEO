"""Long articles (6,000-7,000 words), free cloud writers, Serper Google results and the Surfer SEO API.
All network calls are faked: no keys, no cost."""
import json
import re

import httpx

from app.agents import content_pipeline as cp
from app.services import llm, research_sources as rs, surfer

KW = "group desert safari dubai"
RESEARCH = {
    "keyword": KW, "country": "United Arab Emirates", "language": "English",
    "search_intent": {"primary": "transactional"},
    "faqs": [{"question": q} for q in ("is desert safari safe for kids", "what to wear on a desert safari",
                                         "how long is a desert safari", "can we book a private car",
                                         "is dinner included", "best time for desert safari",
                                         "what is dune bashing", "is quad biking included")],
    "related_terms": [{"term": t, "source": "Surfer SEO"} for t in ("dune bashing", "camel ride", "bbq dinner",
                                                                    "hotel pickup", "sandboarding")],
    "common_headings": [{"topic": "Evening desert safari", "pages": 5}, {"topic": "Safety tips", "pages": 4}],
}
ANALYSIS = {"recommended_outline": {"h2": ["What the group safari includes", "Safety tips"], "faq": [
    "is desert safari safe for kids", "what to wear on a desert safari"]},
    "content_gaps": ["sandboarding for beginners", "camp facilities"], "related_terms": []}


def _fake_writer(calls: list, short_first: bool = False):
    def fake(name, system, prompt, max_tokens, json_mode=True):
        calls.append((system, prompt, json_mode))
        if "plan the structure" in system:
            n = int(re.search(r"exactly (\d+) sections", system).group(1))
            k = int(re.search(r"each has (\d+) H3", system).group(1))
            return json.dumps({"sections": [{"h2": f"Topic number {i} for groups",
                                             "h3": [f"Detail {i}.{j}" for j in range(k)]} for i in range(n)]})
        if "exactly as written: " in prompt and "Continue with" not in prompt:  # whole H2 with its H3s
            subs = prompt.split("exactly as written: ")[1].split(". Use the exact")[0].split(" | ")
            n = int(re.search(r"about (\d+) words in total", prompt).group(1))
            line = "Guests ride over red dunes with an experienced driver."
            return "Short answer first.\n\n" + "\n\n".join(
                f"### {sub}\n\n" + " ".join([line] * max(1, n // (8 * len(subs)))) for sub in subs)
        m = re.search(r"(?:about|in) (\d+)(?:-\d+)? (?:more )?words", prompt)
        n = int(m.group(1)) if m else 40
        if short_first and "Continue this section" not in prompt:
            n = max(5, n // 4)
        return " ".join(["Guests ride over red dunes with an experienced driver."] * max(1, n // 8))
    return fake


def test_long_article_reaches_target_length_with_h3_sections(monkeypatch):
    monkeypatch.setattr(llm.settings, "groq_api_key", "test")
    calls = []
    monkeypatch.setattr(llm, "_call_cloud", _fake_writer(calls))
    with llm.use_provider("groq"):
        d = cp.sectionwise_draft(RESEARCH, ANALYSIS, {"content_type": "blog_post", "min_words": 6000,
                                                      "max_words": 7000}, {"business_name": "Desert Elite"}, {})
    words = len(cp._strip(d["body_markdown"]).split())
    assert 5200 <= words <= 8000, words
    assert len(re.findall(r"^## ", d["body_markdown"], re.M)) >= 12
    assert len(re.findall(r"^### ", d["body_markdown"], re.M)) >= 24
    assert len(d["faq"]) >= 8 and "sub-sections" in d["writing_method"]
    assert any("Other sections of this article cover" in p for _, p, _ in calls)  # no repetition across sections
    assert any("dune bashing" in p for _, p, _ in calls)  # research terms are given to the writer


def test_short_sections_get_one_top_up(monkeypatch):
    monkeypatch.setattr(llm.settings, "groq_api_key", "test")
    calls = []
    monkeypatch.setattr(llm, "_call_cloud", _fake_writer(calls, short_first=True))
    with llm.use_provider("groq"):
        cp.sectionwise_draft(RESEARCH, ANALYSIS, {"content_type": "blog_post", "min_words": 1000,
                                                  "max_words": 1500}, {}, {})
    assert any("Continue this section" in p for _, p, _ in calls)


class _Resp:
    def __init__(self, status, body=None, headers=None):
        self.status_code, self._body, self.headers = status, body or {}, headers or {}
        self.text = json.dumps(self._body)

    def json(self):
        return self._body

    def raise_for_status(self):
        if self.status_code >= 400:
            raise httpx.HTTPStatusError("x", request=None, response=None)


def test_free_cloud_writer_waits_on_rate_limit_and_replaces_a_retired_model(monkeypatch):
    monkeypatch.setattr(llm.settings, "groq_api_key", "k")
    monkeypatch.setattr(llm.settings, "groq_model", "old-model")
    monkeypatch.setattr(llm.settings, "groq_fallback_models", "")
    llm._resolved_model.pop("groq", None)
    monkeypatch.setattr(llm.time, "sleep", lambda s: None)
    posts = []
    replies = [_Resp(429, {"error": "slow down"}, {"retry-after": "1"}),
               _Resp(404, {"error": {"message": "The model old-model does not exist"}}),
               _Resp(200, {"choices": [{"message": {"content": "Hello"}}]})]
    monkeypatch.setattr(llm.httpx, "post", lambda url, **kw: (posts.append(kw["json"]["model"]), replies.pop(0))[1])
    monkeypatch.setattr(llm.httpx, "get", lambda url, **kw: _Resp(200, {"data": [
        {"id": "whisper-large-v3"}, {"id": "llama-3.3-70b-versatile"}, {"id": "gemma2-9b-it"}]}))
    with llm.use_provider("groq"):
        assert llm.complete_text("s", "p") == "Hello"
        assert llm.model_name() == "groq:llama-3.3-70b-versatile"
    assert posts == ["old-model", "old-model", "llama-3.3-70b-versatile"]
    assert llm.providers()["groq"] is True
    llm._resolved_model.pop("groq", None)


def test_serper_gives_google_results_when_dataforseo_is_not_set(monkeypatch):
    monkeypatch.setattr(rs.settings, "dataforseo_login", "")
    monkeypatch.setattr(rs.settings, "serper_api_key", "k")
    sent = {}

    def fake_post(url, **kw):
        sent.update(url=url, **kw)
        return _Resp(200, {"organic": [{"position": 1, "link": "https://a.com/x", "title": "A", "snippet": "a"}],
                           "peopleAlsoAsk": [{"question": "Is it safe?", "snippet": "Yes.", "link": "https://b.com"}],
                           "relatedSearches": [{"query": "desert safari price"}]})
    monkeypatch.setattr(rs.httpx, "post", fake_post)
    r = rs.google_serp(KW, "United Arab Emirates", "English")
    assert r["status"] == "ok" and r["provider"] == "Serper (Google)"
    assert sent["json"]["gl"] == "ae" and sent["headers"]["X-API-KEY"] == "k"
    assert r["data"]["organic"][0]["url"] == "https://a.com/x"
    assert r["data"]["people_also_ask"][0]["question"] == "Is it safe?"
    assert r["data"]["ai_overview"]["status"].startswith("not available")


def test_surfer_guidelines_and_score(monkeypatch):
    monkeypatch.setattr(surfer.settings, "surfer_api_key", "k")
    monkeypatch.setattr(surfer.settings, "surfer_workspace_id", "ws1")
    monkeypatch.setattr(surfer.time, "sleep", lambda s: None)
    state = {"polls": 0}
    log = []

    def fake_request(method, url, headers=None, **kw):
        log.append((method, url.replace(surfer.BASE, ""), headers.get("API-KEY")))
        path = url.replace(surfer.BASE, "")
        if method == "POST":
            return _Resp(201, {"id": 7, "state": "scheduled"})
        if path.endswith("/content_editors/7"):
            state["polls"] += 1
            return _Resp(200, {"id": 7, "state": "completed" if state["polls"] > 1 else "scheduled",
                               "permalinks": [{"type": "edit", "url": "https://app.surferseo.com/drafts/7"}]})
        if path.endswith("/terms"):
            return _Resp(200, {"data": [{"item": "dune bashing", "heading": True, "target_range": {"min": 3, "max": 6}}]})
        if path.endswith("/structure"):
            return _Resp(200, {"word_count": 6500, "structural_guidelines": [
                {"factor": "headings_count", "target": {"avg": 0.004}}]})
        if path.endswith("/topics_and_questions"):
            return _Resp(200, {"data": [{"item": "Is desert safari safe?", "type": "people_also_ask"},
                                        {"item": "camp facilities", "type": "surfer"}]})
        if method == "PUT":
            return _Resp(204)
        if path.endswith("seo_guidelines/score"):
            return _Resp(200, {"status": "ready", "score": 81})
        if path.endswith("ai_search_guidelines/score"):
            return _Resp(200, {"status": "ready", "score": 74})
        return _Resp(404, {"error": {"reason": "not_found", "message": path}})
    monkeypatch.setattr(surfer.httpx, "request", fake_request)
    g = surfer.guidelines(KW, "Dubai", 6500)
    assert g["content_editor_id"] == 7 and g["word_count"] == 6500 and g["headings"] == 26
    assert g["terms"][0] == {"term": "dune bashing", "min": 3, "max": 6, "for_headings": True}
    assert g["questions"] == ["Is desert safari safe?"] and g["topics"] == ["camp facilities"]
    s = surfer.score("ws1", 7, "# Title\n\nText")
    assert s["seo_score"] == 81 and s["ai_search_score"] == 74
    assert all(k == "k" for _, _, k in log)


def test_surfer_plan_without_api_gives_a_clear_error(monkeypatch):
    monkeypatch.setattr(surfer.settings, "surfer_api_key", "k")
    monkeypatch.setattr(surfer.settings, "surfer_workspace_id", "ws1")
    monkeypatch.setattr(surfer.httpx, "request", lambda *a, **k: _Resp(403, {"error": {
        "reason": "permission_denied", "message": "no access"}}))
    r = cp._surfer_record(KW, "Dubai", 6500)
    assert r["status"] == "error" and "no API access" in r["error"]


def test_cloud_writer_writes_sections_in_parallel_and_keeps_the_chosen_writer(monkeypatch):
    import threading
    monkeypatch.setattr(llm.settings, "llm_provider", "none")  # only the per-run choice says "groq"
    monkeypatch.setattr(llm.settings, "groq_api_key", "test")
    calls, threads, steps = [], set(), []
    fake = _fake_writer(calls)

    def tracked(*a, **k):
        threads.add(threading.current_thread().name)
        return fake(*a, **k)
    monkeypatch.setattr(llm, "_call_cloud", tracked)
    with llm.use_provider("groq"):
        d = cp.sectionwise_draft(RESEARCH, ANALYSIS, {"content_type": "blog_post", "min_words": 3000, "max_words": 5000},
                                 {}, {}, progress=lambda done, total, msg: steps.append((done, total)))
    assert len(threads) > 1  # parallel workers, and each one still used the chosen writer
    assert steps[-1][0] == steps[-1][1] and len(steps) > 5
    assert d["body_markdown"].count("## ") >= 6


def test_content_jobs_list_shows_progress(client):
    from app.db import SessionLocal
    from app.models import Project, Task
    from .conftest import register
    h = register(client, "jobs@example.com")
    pid = client.post("/api/projects", headers=h, json={"project_name": "Jobs", "business_name": "B", "niche": "n",
                                                         "target_country": "UAE", "main_keyword": KW}).json()["id"]
    db = SessionLocal()
    t = Task(project_id=pid, task_type="content_research_write", status="running", input={"keyword": KW, "min_words": 6000})
    db.add(t)
    db.commit()
    cp.PROGRESS[t.id] = {"stage": "Writing: 3 of 40 parts done", "done": 3, "total": 40}
    db.close()
    jobs = client.get(f"/api/projects/{pid}/content-jobs", headers=h).json()
    assert jobs[0]["keyword"] == KW and jobs[0]["progress"]["done"] == 3 and jobs[0]["min_words"] == 6000


def test_rate_limited_model_hands_the_request_to_a_fallback_model(monkeypatch):
    monkeypatch.setattr(llm.settings, "groq_api_key", "k")
    monkeypatch.setattr(llm.settings, "groq_model", "openai/gpt-oss-120b")
    monkeypatch.setattr(llm.settings, "groq_fallback_models", "openai/gpt-oss-20b")
    llm._resolved_model.pop("groq", None)
    monkeypatch.setattr(llm.time, "sleep", lambda s: (_ for _ in ()).throw(AssertionError("should not wait")))
    sent = []
    replies = [_Resp(429, {"error": "tpm"}), _Resp(200, {"choices": [{"message": {"content": "ok"}}]})]
    monkeypatch.setattr(llm.httpx, "post", lambda url, **kw: (sent.append(kw["json"]), replies.pop(0))[1])
    with llm.use_provider("groq"):
        assert llm.complete_text("s", "p") == "ok"
        assert "gpt-oss-20b when the main model hit its rate limit" in llm.model_name()
    assert [b["model"] for b in sent] == ["openai/gpt-oss-120b", "openai/gpt-oss-20b"]
    assert sent[0]["reasoning_effort"] == "low"
    llm._resolved_model.pop("groq", None)


def test_interrupted_jobs_are_marked_and_can_be_retried(client, monkeypatch):
    from app.agents import orchestrator
    from app.db import SessionLocal
    from app.models import Task
    from .conftest import register
    h = register(client, "retry@example.com")
    pid = client.post("/api/projects", headers=h, json={"project_name": "R", "business_name": "B", "niche": "n",
                                                         "target_country": "UAE", "main_keyword": KW}).json()["id"]
    db = SessionLocal()
    t = Task(project_id=pid, task_type="content_research_write", status="running", input={"keyword": KW, "min_words": 3000})
    db.add(t)
    db.commit()
    tid = t.id
    db.close()
    assert orchestrator.recover_interrupted() >= 1
    db = SessionLocal()
    assert db.get(Task, tid).status == "failed" and "Interrupted" in db.get(Task, tid).error
    db.close()
    started = []
    monkeypatch.setattr(orchestrator, "submit", lambda task_id, synchronous=False: started.append(task_id))
    r = client.post(f"/api/projects/{pid}/content-jobs/{tid}/retry", headers=h)
    assert r.status_code == 202 and started == [r.json()["id"]] and r.json()["id"] != tid


def test_token_budget_is_shared_and_requests_go_to_a_model_with_room(monkeypatch):
    import time as _t
    llm._limits.clear()
    llm._note_limits("groq:a", {"x-ratelimit-remaining-tokens": "300", "x-ratelimit-reset-tokens": "40s",
                                "x-ratelimit-limit-tokens": "8000"})
    llm._note_limits("groq:b", {"x-ratelimit-remaining-tokens": "5000", "x-ratelimit-reset-tokens": "2.5s",
                                "x-ratelimit-limit-tokens": "8000"})
    assert llm._reserve(["groq:a", "groq:b"], 2000) == ("groq:b", 0.0)  # a is nearly used up this minute
    assert llm._limits["groq:b"]["left"] == 3000                        # booked for other running jobs
    key, wait = llm._reserve(["groq:a", "groq:b"], 6000)                # nobody has room: wait for the next reset
    assert key == "" and 0 < wait <= 3
    assert abs(llm._parse_wait("1m2.5s") - 62.5) < 0.01 and abs(llm._parse_wait("697ms") - 0.697) < 0.01
    llm._limits.clear()
