"""Design Suggester Agent: reference style (measured) -> 2-3 original concepts (AI choices, rendered safely here)."""
from __future__ import annotations

from urllib.parse import urljoin, urlparse

import httpx

from ..services import design, llm
from ..services.crawler import Crawler, detect_block, normalize_url
from .base import Agent, AgentContext, AgentSkipped


class DesignSuggesterAgent(Agent):
    name = "Design Suggester Agent"
    description = ("Reads a reference website's colours, fonts and layout, then proposes 2-3 original page designs "
                   "(HTML + Tailwind) with a style guide and WCAG contrast checks.")

    def run(self, ctx: AgentContext) -> dict:
        p, i = ctx.project, ctx.inputs
        ref = (i.get("reference_url") or p.website_url or "").strip()
        count = max(2, min(3, int(i.get("count") or 3)))
        if not llm.enabled():
            raise AgentSkipped("An AI model is needed to propose designs. Configure one in backend/.env.")
        reference = None
        if ref:
            reference = self._reference(normalize_url(ref))
            if reference and reference.get("error"):  # never design from a reference that was not actually read
                raise RuntimeError(f"Could not read the reference site: {reference['error']}. No design was made. "
                                   "Try another reference site, or leave the reference empty.")
        ref_colors = (reference or {}).get("brand_colors") or []
        out = llm.complete_json(
            role="Web designer",
            task=(f"Propose {count} clearly different, ORIGINAL home-page design concepts for this business. Take "
                  "inspiration from the reference style summary (layout rhythm, mood) but do not copy its colours, "
                  "wording or brand (pick primary colours clearly different from its brand_colors). For each concept give: name, idea (one sentence), why_it_fits, palette (hex "
                  "primary, secondary, accent, background, text), heading_font and body_font (choose from: "
                  f"{', '.join(design.SAFE_FONTS)}), nav (4-6 labels), header_cta, and 5-8 sections. Section type is one of "
                  f"{', '.join(design.SECTION_TYPES)}; give heading, text, optional cta and optional items "
                  "[{title, text}]. Write real, specific copy from the business facts only; no invented prices, awards, "
                  "years, statistics or reviews. For 'stats' or 'testimonials' sections without supplied facts, use "
                  "placeholder text in square brackets like [Add a real customer quote]."),
            inputs=llm.wrap_untrusted({"business": ctx.project_facts(), "goal": i.get("goal", ""),
                                       "reference_style": {k: v for k, v in (reference or {}).items() if k != "h1"}}),
            schema_hint='{"concepts": [{"name": "...", "idea": "...", "why_it_fits": "...", "palette": {"primary": "#..."}, '
                        '"heading_font": "...", "body_font": "...", "nav": ["..."], "header_cta": "...", '
                        '"sections": [{"type": "hero", "heading": "...", "text": "...", "cta": "...", "items": []}]}]}',
            required={"concepts": list}, max_tokens=7000)
        concepts = []
        for c in [c for c in out["concepts"] if isinstance(c, dict)][:count]:
            pal, notes = design.clean_palette(c.get("palette") or {}, ref_colors)
            fonts = {"heading": design._font(c.get("heading_font", "")), "body": design._font(c.get("body_font", ""))}
            concepts.append({"name": str(c.get("name", "Concept"))[:60], "idea": str(c.get("idea", ""))[:300],
                             "why_it_fits": str(c.get("why_it_fits", ""))[:500], "palette": pal, "palette_notes": notes,
                             "fonts": fonts, "sections": [s.get("type") for s in c.get("sections") or [] if isinstance(s, dict)],
                             "style_guide": design.style_guide(pal, fonts),
                             "html": design.render_concept(c, pal, p.business_name or p.project_name)})
        if not concepts:
            raise RuntimeError("The AI model returned no usable design concepts.")
        result = {"reference_url": ref, "reference_style": reference, "concepts": concepts,
                  "note": ("Concepts are AI-proposed and rendered from a fixed, escaped template. Reference style is measured "
                           "from its HTML/CSS. Check placeholder text in [brackets] before using a design.")}
        ctx.save_result("design_suggestions", "ai", result, source=llm.model_name())
        return {"concepts": len(concepts), "reference_read": bool(reference and not reference.get("error"))}

    @staticmethod
    def _reference(url: str) -> dict | None:
        crawler = Crawler(max_pages=1, check_links=False)
        try:
            parsed = urlparse(url)
            robots, _, _ = crawler._load_robots_text(f"{parsed.scheme}://{parsed.netloc}")
            if not robots.can_fetch(crawler.client.headers["User-Agent"], url):
                return {"error": "robots.txt does not allow reading this page"}
            r = crawler.client.get(url)
            block = detect_block(r.status_code, r.headers, r.text)
            if block:
                return {"error": block}
            if r.status_code >= 400 or "html" not in r.headers.get("content-type", ""):
                return {"error": f"HTTP {r.status_code}"}
            css = []
            for href in design.stylesheet_urls(r.text, str(r.url)):
                try:
                    c = crawler.client.get(urljoin(str(r.url), href))
                    if c.status_code == 200:
                        css.append(c.text[:300_000])
                except httpx.HTTPError:
                    continue
            return design.extract_style(r.text, css)
        except httpx.HTTPError as e:
            return {"error": str(e)[:200]}
        finally:
            crawler.close()
