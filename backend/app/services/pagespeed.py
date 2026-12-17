"""Google PageSpeed Insights (Lighthouse) client. Results are PROVIDER data from Google.

Lab data comes from a single Lighthouse run; field data (real Chrome users, CrUX) is only present
when Google has enough traffic data for the URL. Missing field data stays missing.
"""
import httpx

from ..config import settings

ENDPOINT = "https://www.googleapis.com/pagespeedonline/v5/runPagespeed"
LAB_METRICS = {
    "first-contentful-paint": "First Contentful Paint",
    "largest-contentful-paint": "Largest Contentful Paint",
    "total-blocking-time": "Total Blocking Time",
    "cumulative-layout-shift": "Cumulative Layout Shift",
    "speed-index": "Speed Index",
}
FIELD_METRICS = {
    "LARGEST_CONTENTFUL_PAINT_MS": "Largest Contentful Paint",
    "INTERACTION_TO_NEXT_PAINT": "Interaction to Next Paint",
    "CUMULATIVE_LAYOUT_SHIFT_SCORE": "Cumulative Layout Shift",
    "FIRST_CONTENTFUL_PAINT_MS": "First Contentful Paint",
}


def run(url: str, strategy: str = "mobile") -> dict:
    params = [("url", url), ("strategy", strategy)] + [
        ("category", c) for c in ("performance", "accessibility", "best-practices", "seo")]
    if settings.pagespeed_api_key:
        params.append(("key", settings.pagespeed_api_key))
    r = httpx.get(ENDPOINT, params=params, timeout=90)
    if r.status_code >= 400:
        raise RuntimeError(f"PageSpeed Insights error {r.status_code}: {r.text[:200]}")
    data = r.json()
    return parse_lighthouse(data.get("lighthouseResult", {}), data, url, strategy)


def parse_lighthouse(lh: dict, data: dict, url: str, strategy: str) -> dict:
    """Scores, lab metrics, opportunities and SEO audits from a Lighthouse result (PSI or a local run)."""
    cats = {k: round(v["score"] * 100) if v.get("score") is not None else None
            for k, v in lh.get("categories", {}).items()}
    audits = lh.get("audits", {})
    lab = {name: audits[k].get("displayValue") for k, name in LAB_METRICS.items() if k in audits}
    opportunities = sorted(
        [{"title": a.get("title"), "savings": a.get("displayValue", "")}
         for a in audits.values()
         if a.get("details", {}).get("type") == "opportunity" and (a.get("score") or 1) < 0.9],
        key=lambda o: o["title"] or "")[:10]
    seo_ids = [r.get("id") for r in (lh.get("categories", {}).get("seo", {}).get("auditRefs") or []) if r.get("weight")]
    seo_failed = [{"id": i, "title": audits[i].get("title")} for i in seo_ids
                  if i in audits and audits[i].get("score") is not None and audits[i]["score"] < 1]
    field = {}
    for k, name in FIELD_METRICS.items():
        m = (data or {}).get("loadingExperience", {}).get("metrics", {}).get(k)
        if m:
            field[name] = {"p75": m.get("percentile"), "category": m.get("category")}
    return {"url": url, "strategy": strategy, "scores": cats, "lab": lab, "field": field or None,
            "field_note": None if field else "Not enough real-user data from Google for this URL.",
            "opportunities": opportunities, "seo_failed": seo_failed, "provider": "Google PageSpeed Insights",
            "fetched_at": lh.get("fetchTime")}
