"""Surfer SEO API v2 (optional, paid: Surfer's Peace of Mind or Enterprise plan includes API access).

Flow used by the content pipeline:
  1. create a Content Editor for the keyword + location   POST /api/v2/workspaces/{ws}/content_editors
  2. wait until its state is "completed"                    GET  .../content_editors/{id}
  3. read its guidelines: terms (with target ranges), structure (word count, headings), topics & questions
  4. after writing, upload the draft and read Surfer's own score   PUT .../content, GET .../seo_guidelines/score

Every value from Surfer is stored with the label "provider" and the provider name "Surfer SEO".
Each Content Editor costs one Surfer credit. Built from Surfer's published v2 docs (app.surferseo.com/llms.txt);
it cannot be tested here without a Surfer API key, so errors are recorded and shown, never hidden.
"""
import time

import httpx

from ..config import settings

BASE = "https://app.surferseo.com/api/v2"


class SurferError(RuntimeError):
    pass


def enabled() -> bool:
    return bool(settings.surfer_api_key)


def _req(method: str, path: str, **kw) -> httpx.Response:
    headers = {"API-KEY": settings.surfer_api_key, **kw.pop("headers", {})}
    for attempt in range(5):
        r = httpx.request(method, f"{BASE}{path}", headers=headers, timeout=60, **kw)
        if r.status_code == 429:
            time.sleep(min(float(r.headers.get("retry-after") or 2), 30))
            continue
        if r.status_code >= 400:
            try:
                err = r.json().get("error") or {}
                msg = f"{err.get('reason', '')}: {err.get('message', '')}".strip(": ")
            except ValueError:
                msg = r.text[:200]
            hint = {401: " (API key missing or wrong)", 403: " (your Surfer plan has no API access)",
                    422: " (Surfer quota used up)"}.get(r.status_code, "")
            raise SurferError(f"Surfer API {r.status_code}{hint}: {msg}")
        return r
    raise SurferError("Surfer API kept answering 429 (rate limit).")


def workspace_id() -> str:
    if settings.surfer_workspace_id:
        return settings.surfer_workspace_id
    data = _req("GET", "/workspaces").json()
    items = data.get("data") if isinstance(data, dict) else data
    if not items:
        raise SurferError("No Surfer workspace found; set SURFER_WORKSPACE_ID in backend/.env.")
    return str(items[0].get("id"))


def _data(r: httpx.Response) -> list:
    j = r.json()
    return j.get("data", []) if isinstance(j, dict) else j


def guidelines(keyword: str, location: str, target_words: int = 0, wait_seconds: int = 600) -> dict:
    """Create a Content Editor and return Surfer's guidelines (or an error record)."""
    ws = workspace_id()
    body = {"main_keyword": keyword, "location": location or "United States", "device": "mobile"}
    if target_words:
        body["target_word_count"] = int(target_words)
    ed = _req("POST", f"/workspaces/{ws}/content_editors", json=body).json()
    ed = ed.get("data", ed)
    eid = ed["id"]
    deadline = time.time() + wait_seconds
    while ed.get("state") != "completed":
        if ed.get("state") == "failed" or ed.get("error"):
            raise SurferError(f"Surfer could not build the Content Editor: {ed.get('error') or 'failed'}")
        if time.time() > deadline:
            raise SurferError("Surfer is still preparing the Content Editor; try again later.")
        time.sleep(10)
        ed = _req("GET", f"/workspaces/{ws}/content_editors/{eid}").json()
        ed = ed.get("data", ed)
    g = f"/workspaces/{ws}/content_editors/{eid}/seo_guidelines"
    terms = [{"term": t.get("item"), "min": (t.get("target_range") or {}).get("min"),
              "max": (t.get("target_range") or {}).get("max"), "for_headings": bool(t.get("heading"))}
             for t in _data(_req("GET", f"{g}/terms")) if t.get("item")]
    structure = _req("GET", f"{g}/structure").json()
    structure = structure.get("data", structure)
    words = structure.get("word_count")
    factors = {}
    for f in structure.get("structural_guidelines") or []:
        t = f.get("target") or {}
        factors[f.get("factor")] = t.get("value_override") or (round(t["avg"] * words) if t.get("avg") and words else None)
    topics = [{"item": t.get("item"), "type": t.get("type")} for t in _data(_req("GET", f"{g}/topics_and_questions"))
              if t.get("item")]
    links = {p.get("type"): p.get("url") for p in ed.get("permalinks") or []}
    return {"workspace_id": ws, "content_editor_id": eid, "editor_url": next(iter(links.values()), ""),
            "word_count": int(words) if words else None, "headings": factors.get("headings_count"),
            "paragraphs": factors.get("paragraph_count"), "images": factors.get("img_count"),
            "terms": terms, "questions": [t["item"] for t in topics if t["type"] == "people_also_ask" or t["item"].endswith("?")],
            "topics": [t["item"] for t in topics if not t["item"].endswith("?")]}


def score(workspace: str, editor_id, markdown: str, wait_seconds: int = 180) -> dict:
    """Upload the draft to its Content Editor and read Surfer's SEO and AI-search scores."""
    base = f"/workspaces/{workspace}/content_editors/{editor_id}"
    _req("PUT", f"{base}/content", content=markdown.encode("utf-8"), headers={"Content-Type": "text/markdown"})
    deadline = time.time() + wait_seconds
    while True:
        s = _req("GET", f"{base}/seo_guidelines/score").json()
        s = s.get("data", s)
        if s.get("status") == "ready" or time.time() > deadline:
            break
        time.sleep(5)
    try:
        ai = _req("GET", f"{base}/ai_search_guidelines/score").json()
        ai = ai.get("data", ai)
    except SurferError:
        ai = {}
    return {"seo_score": s.get("score"), "seo_status": s.get("status"), "ai_search_score": ai.get("score"),
            "ai_search_status": ai.get("status"), "calculated_at": s.get("calculated_at")}
