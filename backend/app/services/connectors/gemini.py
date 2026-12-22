"""Gemini API (Google AI Studio key). Used only for AI-written material: keyword suggestions, intent help, cluster
names, related questions, entities and content briefs. Everything it returns is labelled "ai" and never mixed with
measured search data. It is never asked for search volumes."""
import json
import re

from ...config import settings
from . import ApiError, NotConnected, creds, http_json

BASE = "https://generativelanguage.googleapis.com/v1beta"


def _key(org_id: int | None) -> tuple[str, str]:
    c = creds(org_id, "gemini")
    if not c.get("api_key"):
        raise NotConnected("Add a Gemini API key in Settings > Data connections.")
    return c["api_key"], (c.get("model") or settings.gemini_model or "gemini-3.5-flash").removeprefix("models/")


def available(org_id: int | None) -> bool:
    return bool(creds(org_id, "gemini").get("api_key"))


def models(org_id: int | None) -> list[str]:
    key, _ = _key(org_id)
    data = http_json("gemini", org_id, "GET", f"{BASE}/models", params={"key": key, "pageSize": 200}, ttl=86400,
                     cache_parts=["models"])
    return [m["name"].removeprefix("models/") for m in data.get("models") or []
            if "generateContent" in (m.get("supportedGenerationMethods") or [])]


def generate_json(org_id: int | None, prompt: str, *, temperature: float = 0.4, ttl: int = 86400) -> dict:
    """JSON answer from Gemini (cached by prompt). Falls back to a listed flash model if the configured one is gone."""
    key, model = _key(org_id)
    body = {"contents": [{"role": "user", "parts": [{"text": prompt}]}],
            "generationConfig": {"temperature": temperature, "responseMimeType": "application/json"}}
    try:
        data = http_json("gemini", org_id, "POST", f"{BASE}/models/{model}:generateContent", params={"key": key},
                         json=body, ttl=ttl, cache_parts=[model, body], timeout=120)
    except ApiError as e:
        if "404" not in str(e):
            raise
        alt = next((m for m in models(org_id) if "flash" in m and "image" not in m and "tts" not in m), None)
        if not alt:
            raise
        model = alt
        data = http_json("gemini", org_id, "POST", f"{BASE}/models/{model}:generateContent", params={"key": key},
                         json=body, ttl=ttl, cache_parts=[model, body], timeout=120)
    try:
        text = "".join(p.get("text", "") for p in data["candidates"][0]["content"]["parts"])
    except (KeyError, IndexError) as e:
        raise ApiError(f"Gemini returned no text ({data.get('promptFeedback') or e})") from e
    text = re.sub(r"^```(?:json)?|```$", "", text.strip()).strip()
    try:
        out = json.loads(text)
    except ValueError as e:
        raise ApiError("Gemini did not return valid JSON") from e
    if isinstance(out, dict):
        out["_model"] = model
    return out


def test(org_id: int | None) -> str:
    _, model = _key(org_id)
    names = models(org_id)
    ok = model in names
    return f"Connected: {len(names)} models available" + ("" if ok else f"; '{model}' is not one of them, a flash model will be used") + "."
