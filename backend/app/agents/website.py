"""Website Design, Content Generation, On-Page SEO and Validation agents."""
import re

from sqlalchemy import delete, select

from ..models import Approval, AuditIssue, CrawledPage, GeneratedPage, Keyword
from ..services import llm
from ..services.audit_rules import DESC_MAX, DESC_MIN, TITLE_MAX
from ..services.site_render import render_page
from .base import Agent, AgentContext, AgentSkipped
from .validation import AI_CLICHES


def _slugify(text: str) -> str:
    s = re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")
    return s[:80] or "page"


def _keywords_for(ctx: AgentContext, limit: int = 40) -> list[dict]:
    kws = ctx.db.scalars(select(Keyword).where(Keyword.project_id == ctx.project.id).limit(limit)).all()
    return [{"phrase": k.phrase, "intent": k.intent, "cluster": k.cluster, "volume": k.volume} for k in kws]


HUMAN_STYLE = (
    "Write like an experienced human copywriter who knows this business and its customers: plain everyday words, "
    "short sentences of varied length, active voice, and specific details taken from the facts. Speak to the reader "
    "as 'you'. Answer the questions a real customer would ask. No filler, no hype, no generic openings such as "
    "'Welcome to our website'. Avoid stock phrases such as: " + ", ".join(f"'{c}'" for c in AI_CLICHES[:18]) + ".")


def _cliches_in(sections: list[dict], faqs: list[dict]) -> list[str]:
    text = " ".join([s.get("heading", "") + " " + s.get("body", "") for s in sections] +
                    [f.get("question", "") + " " + f.get("answer", "") for f in faqs]).lower()
    return [c for c in AI_CLICHES if re.search(r"\b" + re.escape(c) + r"\b", text)]


class WebsiteDesignAgent(Agent):
    name = "Website Design & Development Agent"
    description = ("Plans the site map, page purposes, URLs and metadata, then builds responsive HTML pages with "
                   "structured data, sitemap.xml and robots.txt for export.")

    def run(self, ctx: AgentContext) -> dict:
        out = llm.complete_json(
            role="Website Design Agent",
            task=(f"Plan a small business website (5-8 pages). Include a home page (slug 'index'), one page per "
                  f"main service where sensible, an about page, a contact page. Assign each page one target keyword "
                  f"from the keyword list when a good match exists. Titles at most {TITLE_MAX} characters; meta "
                  f"descriptions {DESC_MIN}-{DESC_MAX} characters; exactly one H1 per page. Slugs: lowercase, "
                  f"hyphenated, no file extension."),
            inputs=llm.wrap_untrusted({"business": ctx.project_facts(), "keywords": _keywords_for(ctx)}),
            schema_hint=('{"pages": [{"slug": "index", "nav_label": "Home", "purpose": "...", '
                         '"target_keyword": "...", "title": "...", "meta_description": "...", "h1": "..."}]}'),
            required={"pages": list},
        )
        pages = []
        for i, p in enumerate(out["pages"][:10]):
            if not isinstance(p, dict) or not p.get("h1"):
                continue
            slug = "index" if i == 0 or p.get("slug") in ("", "/", "home", "index") else _slugify(p.get("slug", p["h1"]))
            pages.append({**p, "slug": slug, "position": i})
        if not pages:
            raise llm.LLMOutputInvalid("Site plan contained no usable pages")
        ctx.save_result("site_plan", "ai", {"pages": pages}, source=llm.model_name())
        ctx.shared["site_plan"] = pages
        return {"pages": [p["slug"] for p in pages]}


class ContentGenerationAgent(Agent):
    name = "Human-Written Content Agent"
    description = ("Writes natural, human-sounding page content, FAQs and content briefs from your facts and research, "
                   "then edits out stock AI phrases. Facts it cannot confirm are marked [CONFIRM].")

    def _humanise(self, page: dict, sections: list, faqs: list, facts: dict) -> tuple[list, list, list[str]]:
        """Editor pass: if stock AI phrases slipped in, ask for one natural rewrite (facts and headings kept)."""
        found = _cliches_in(sections, faqs)
        if not found:
            return sections, faqs, []
        try:
            out = llm.complete_json(
                role="Human-Written Content Agent (editor)",
                task=("Edit this page copy so it reads as if a skilled human wrote it. Remove these stock phrases: "
                      f"{', '.join(found)}. Keep every fact, heading and FAQ question; do not add new claims. "
                      + HUMAN_STYLE),
                inputs=llm.wrap_untrusted({"business": facts, "page": page.get("h1"), "sections": sections, "faqs": faqs}),
                schema_hint='{"sections": [{"heading": "...", "body": "..."}], "faqs": [{"question": "...", "answer": "..."}]}',
                required={"sections": list, "faqs": list},
            )
            new_s = [s for s in out["sections"] if isinstance(s, dict)] or sections
            new_f = [f for f in out["faqs"] if isinstance(f, dict)]
            return new_s, new_f if faqs and new_f else faqs, found
        except (llm.LLMOutputInvalid, RuntimeError):
            return sections, faqs, []

    def run(self, ctx: AgentContext) -> dict:
        if ctx.inputs.get("mode") == "brief":
            return self._brief(ctx)
        plan = ctx.shared.get("site_plan")
        if not plan:
            raise AgentSkipped("No site plan available to write content for.")
        facts = ctx.project_facts()
        written, edited, pages = [], {}, []
        for p in plan:
            out = llm.complete_json(
                role="Human-Written Content Agent",
                task=("Write the content for this web page. 3-5 sections, each with a heading and 1-3 short "
                      "paragraphs separated by newline characters. Add 3-5 FAQs if useful for this page. Use only "
                      "the business facts given; do not invent prices, addresses, phone numbers, awards, years in "
                      "business or testimonials; write [CONFIRM] where the business must supply a detail. Use the "
                      "target keyword naturally, never stuffed. " + HUMAN_STYLE),
                inputs=llm.wrap_untrusted({"business": facts, "page": p,
                                           "other_pages": [x["slug"] for x in plan]}),
                schema_hint='{"sections": [{"heading": "...", "body": "..."}], "faqs": [{"question": "...", "answer": "..."}]}',
                required={"sections": list, "faqs": list},
            )
            sections = [s for s in out["sections"] if isinstance(s, dict)]
            faqs = [f for f in out["faqs"] if isinstance(f, dict)]
            sections, faqs, removed = self._humanise(p, sections, faqs, facts)
            if removed:
                edited[p["slug"]] = removed
            pages.append(GeneratedPage(
                project_id=ctx.project.id, slug=p["slug"], nav_label=str(p.get("nav_label", ""))[:100],
                title=str(p.get("title", ""))[:300], meta_description=str(p.get("meta_description", ""))[:500],
                h1=str(p.get("h1", ""))[:300], target_keyword=str(p.get("target_keyword", ""))[:200],
                sections=sections, faqs=faqs, position=p["position"]))
            written.append(p["slug"])
        ctx.db.commit()  # the AI calls are done: replace the stored pages in one short write transaction
        ctx.db.execute(delete(GeneratedPage).where(GeneratedPage.project_id == ctx.project.id))
        ctx.db.add_all(pages)
        ctx.db.commit()
        ctx.save_result("site_content", "ai", {"pages_written": written, "editor_pass": edited},
                        source=llm.model_name())
        return {"pages_written": written, "pages_edited_for_style": len(edited)}

    def _brief(self, ctx: AgentContext) -> dict:
        topic = ctx.inputs.get("topic") or ctx.project.main_keyword
        if not topic:
            raise AgentSkipped("No topic or keyword given for the content brief.")
        out = llm.complete_json(
            role="Human-Written Content Agent",
            task=("Create a content brief and a first draft for a page on this topic. The brief lists search intent, "
                  "target and related keywords (only from the supplied keyword list), outline headings, questions "
                  "to answer, and internal link suggestions. The draft follows the outline. Mark any fact the "
                  "business must confirm with [CONFIRM]. " + HUMAN_STYLE),
            inputs=llm.wrap_untrusted({"business": ctx.project_facts(), "topic": topic,
                                       "instructions": ctx.inputs.get("instructions", ""),
                                       "keywords": _keywords_for(ctx)}),
            schema_hint=('{"title": "...", "meta_description": "...", "intent": "...", "target_keyword": "...", '
                         '"related_keywords": ["..."], "outline": ["..."], "questions": ["..."], '
                         '"internal_links": ["..."], "draft_markdown": "..."}'),
            required={"title": str, "outline": list, "draft_markdown": str},
            max_tokens=6000,
        )
        out["topic"] = topic
        ctx.save_result("content_brief", "ai", out, source=llm.model_name())
        return {"topic": topic, "title": out["title"]}


class OnPageSEOAgent(Agent):
    name = "On-Page SEO Agent"
    description = "Proposes title, meta description and H1 changes; each change waits for human approval."

    def run(self, ctx: AgentContext) -> dict:
        target = ctx.inputs.get("target")
        if not target:  # default: the built website if there is one, otherwise the audited live site
            has_generated = ctx.db.scalars(select(GeneratedPage.id).where(GeneratedPage.project_id == ctx.project.id)).first()
            target = "generated" if has_generated else "external"
        keywords = _keywords_for(ctx, 30)
        if target == "generated":
            pages = ctx.db.scalars(select(GeneratedPage).where(GeneratedPage.project_id == ctx.project.id)).all()
            if not pages:
                raise AgentSkipped("No generated website pages to optimise.")
            items = [{"id": p.slug, "title": p.title, "meta_description": p.meta_description, "h1": p.h1,
                      "target_keyword": p.target_keyword,
                      "content_excerpt": " ".join(s.get("body", "") for s in p.sections)[:600]} for p in pages]
        else:
            crawled = ctx.db.scalars(select(CrawledPage).where(CrawledPage.project_id == ctx.project.id)).all()
            issue_urls = {i.url for i in ctx.db.scalars(select(AuditIssue).where(
                AuditIssue.project_id == ctx.project.id, AuditIssue.issue_type.in_([
                    "missing_title", "duplicate_title", "title_too_long", "title_too_short",
                    "missing_meta_description", "duplicate_meta_description", "meta_description_length",
                    "missing_h1", "multiple_h1"]))).all()}
            pages_with_issues = [c for c in crawled if c.url in issue_urls][:10]
            if not pages_with_issues:
                raise AgentSkipped("No crawled pages with title, description or H1 issues. Run an audit first.")
            items = [{"id": c.url, "title": c.data.get("title"), "meta_description": c.data.get("meta_description"),
                      "h1": (c.data.get("h1") or [None])[0], "content_excerpt": c.data.get("text_sample", "")[:600]}
                     for c in pages_with_issues]

        out = llm.complete_json(
            role="On-Page SEO Agent",
            task=(f"For each page, propose improvements ONLY where the current value is missing, too long, too short, "
                  f"duplicated, or poorly matched to the page's content/keyword. Titles <= {TITLE_MAX} chars, meta "
                  f"descriptions {DESC_MIN}-{DESC_MAX} chars, one clear H1. Give a one-sentence reason for each "
                  f"change. Do not propose a change that keeps the same value."),
            inputs=llm.wrap_untrusted({"pages": items, "keywords": keywords, "business": ctx.project_facts()}),
            schema_hint='{"changes": [{"page_id": "...", "field": "title|meta_description|h1", "proposed": "...", "reason": "..."}]}',
            required={"changes": list},
        )
        current = {i["id"]: i for i in items}
        created = 0
        for ch in out["changes"]:
            if not isinstance(ch, dict):
                continue
            pid, fld, proposed = ch.get("page_id"), ch.get("field"), str(ch.get("proposed", "")).strip()
            if pid not in current or fld not in ("title", "meta_description", "h1") or not proposed:
                continue  # validation: ignore changes for unknown pages/fields
            cur = current[pid].get(fld) or ""
            if proposed == cur:
                continue
            ctx.db.add(Approval(
                project_id=ctx.project.id, task_id=ctx.workflow_task.id,
                action_type="update_page_field" if target == "generated" else "update_external_page",
                target=pid, field=fld, current_value=cur, proposed_value=proposed,
                reason=str(ch.get("reason", ""))[:1000]))
            created += 1
        ctx.db.commit()
        ctx.shared["approvals_created"] = ctx.shared.get("approvals_created", 0) + created
        return {"changes_proposed": created, "target": target}


def validate_page_change(project, page: GeneratedPage, field: str, expected: str, pages) -> tuple[bool, str]:
    """Validation Agent: confirms an approved change was applied and the page still renders."""
    if getattr(page, field) != expected:
        return False, f"Field '{field}' does not contain the approved value."
    try:
        html_out = render_page(project, page, pages)
    except Exception as e:  # noqa: BLE001
        return False, f"Page failed to render after change: {e}"
    import html as _h
    if _h.escape(expected) not in html_out:
        return False, "Approved value not found in rendered HTML."
    if html_out.count("<h1>") != 1:
        return False, "Rendered page does not have exactly one H1."
    return True, "Change applied and page renders correctly."
