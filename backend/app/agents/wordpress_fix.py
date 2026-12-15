"""WordPress Fix Agent: turns audit findings into concrete, reviewable WordPress changes (Approvals).

Nothing is written here: every proposal waits for a human. Approving one applies it through the REST API,
verifies it by reading it back, and keeps a backup for rollback (see services/wordpress.py, services/execution.py).
"""
from __future__ import annotations

import re

from sqlalchemy import select

from ..models import AgentResult, Approval, CrawledPage, Integration
from ..services import llm, wordpress
from .base import Agent, AgentContext, AgentSkipped

STOP = {"the", "a", "an", "and", "or", "of", "in", "on", "for", "to", "with", "at", "by", "from", "your", "our", "best"}


def candidate_anchors(anchor: str) -> list[str]:
    """The full anchor, then shorter phrases from it (longest first) that contain a non-stop word."""
    words = re.findall(r"[\w'’-]+", anchor)
    out = [anchor.strip()] if anchor.strip() else []
    for n in range(min(len(words) - 1, 5), 1, -1):
        for i in range(len(words) - n + 1):
            ph = words[i:i + n]
            if ph[0].lower() in STOP or ph[-1].lower() in STOP:
                continue
            out.append(" ".join(ph))
    return list(dict.fromkeys(out))


class WordPressFixAgent(Agent):
    name = "WordPress Fix Agent"
    description = ("Proposes WordPress fixes from the audit (missing image alt text, internal links, meta descriptions). "
                   "Each one is applied only after you approve it, verified, and can be rolled back.")

    def run(self, ctx: AgentContext) -> dict:
        p, db = ctx.project, ctx.db
        try:
            client = wordpress.client_for(db, p.id, transport=ctx.shared.get("wp_transport"))
        except (wordpress.WPError, ValueError) as e:
            raise AgentSkipped(str(e)) from e
        kinds = set(ctx.inputs.get("kinds") or ["image_alt", "internal_link", "meta_description"])
        limit = max(1, min(int(ctx.inputs.get("max_changes") or 20), 60))
        pages = {c.url.rstrip("/"): c.data for c in db.scalars(select(CrawledPage).where(CrawledPage.project_id == p.id))}
        if not pages:
            client.close()
            raise AgentSkipped("Run the Website Audit first: fixes are proposed from its findings.")
        analysis = db.scalars(select(AgentResult).where(AgentResult.project_id == p.id,
                                                        AgentResult.result_type == "site_analysis")
                              .order_by(AgentResult.id.desc())).first()
        links = (analysis.output or {}).get("link_suggestions", []) if analysis else []
        pending = {(a.target, a.field, a.payload.get("src") or a.payload.get("anchor") or "") for a in db.scalars(
            select(Approval).where(Approval.project_id == p.id, Approval.action_type == "wordpress_update",
                                   Approval.decision == "pending"))}
        integ = db.scalars(select(Integration).where(Integration.project_id == p.id, Integration.kind == "wordpress")).first()
        seo_plugin = (integ.info or {}).get("seo_plugin") if integ else None
        created, skipped, not_wp = [], [], 0

        def propose(url, kind, cur, new, reason, payload):
            key = (url, kind, payload.get("src") or payload.get("anchor") or "")
            if key in pending or len(created) >= limit:
                return
            pending.add(key)
            a = Approval(project_id=p.id, task_id=ctx.workflow_task.id, action_type="wordpress_update", target=url,
                         field=kind, current_value=cur[:2000], proposed_value=new[:2000], reason=reason[:1000],
                         payload=payload)
            db.add(a)
            created.append(kind)

        # Order: pages with the most fixable problems first.
        urls = sorted(pages, key=lambda u: -(pages[u].get("images_missing_alt") or 0))
        link_by_source: dict[str, list] = {}
        for s in links:
            link_by_source.setdefault(s["source"].rstrip("/"), []).append(s)
        urls = list(dict.fromkeys([*urls[:40], *link_by_source]))
        try:
            for url in urls:
                if len(created) >= limit:
                    break
                d = pages.get(url, {})
                wants_alt = "image_alt" in kinds and (d.get("images_missing_alt") or 0) > 0
                wants_links = "internal_link" in kinds and link_by_source.get(url)
                md = (d.get("meta_description") or "").strip()
                wants_meta = "meta_description" in kinds and seo_plugin and (not md or len(md) > 160 or len(md) < 70)
                if not (wants_alt or wants_links or wants_meta):
                    continue
                found = client.find_by_url(d.get("final_url") or url)
                if not found:
                    not_wp += 1
                    continue
                wp_type, obj = found
                content = (obj.get("content") or {}).get("raw") or ""
                base = {"wp_type": wp_type, "wp_id": obj["id"], "link": obj.get("link"), "title": (obj.get("title") or {}).get("raw", "")}
                if wants_alt:
                    for src in wordpress.images_missing_alt(content)[:8]:
                        alt = self._alt(src, base["title"], content)
                        propose(url, "image_alt", "(no alt text)", alt,
                                f"Image {src.rsplit('/', 1)[-1]} has no alt text. Screen readers and image search need it.",
                                {**base, "kind": "image_alt", "src": src})
                if wants_links:
                    for s in link_by_source[url]:
                        anchor = next((a for a in candidate_anchors(s["anchor"])
                                       if wordpress.insert_link(content, a, s["target"])), None)
                        if not anchor:
                            skipped.append({"url": url, "target": s["target"], "why": "anchor text not found in the content"})
                            continue
                        propose(url, "internal_link", f'"{anchor}" (plain text)', s["target"],
                                f'Link "{anchor}" to {s["target"]}. {s.get("reason", "")}',
                                {**base, "kind": "internal_link", "anchor": anchor})
                if wants_meta:
                    new = self._meta(base["title"], d)
                    if new:
                        propose(url, "meta_description", md or "(none)", new,
                                f"Meta description is {'missing' if not md else f'{len(md)} characters'}; 70-160 is the usual range.",
                                {**base, "kind": "meta_description", "meta_key": wordpress.META_KEYS[seo_plugin]})
        finally:
            client.close()
        db.commit()
        out = {"proposed": len(created), "by_kind": {k: created.count(k) for k in set(created)},
               "pages_not_found_in_wordpress": not_wp, "skipped_links": skipped[:30], "seo_plugin": seo_plugin or "none"}
        ctx.save_result("wordpress_fixes", "heuristic", out, source="WordPress REST API + latest audit")
        ctx.shared["approvals_created"] = ctx.shared.get("approvals_created", 0) + len(created)
        return {"proposed": len(created)}

    @staticmethod
    def _alt(src: str, title: str, content: str):
        fallback = wordpress.alt_from_filename(src, title)
        if not llm.enabled():
            return fallback
        i = content.find(src)
        around = re.sub(r"<[^>]+>", " ", content[max(0, i - 600): i + 600]) if i >= 0 else ""
        try:
            out = llm.complete_json(
                role="Accessibility writer",
                task=("Write alt text (max 120 characters) for an image you cannot see, using only its file name, the page "
                      "title and the nearby text. Describe what the image most likely shows; do not start with 'Image of'. "
                      "If the data is not enough, return the cleaned file name."),
                inputs=llm.wrap_untrusted({"file": src.rsplit("/", 1)[-1], "page_title": title, "nearby_text": " ".join(around.split())[:800]}),
                schema_hint='{"alt": "..."}', required={"alt": str}, max_tokens=200)
            return out["alt"].strip()[:125] or fallback
        except (llm.LLMUnavailable, llm.LLMOutputInvalid, RuntimeError):
            return fallback

    @staticmethod
    def _meta(title: str, d: dict) -> str:
        if not llm.enabled():
            return ""
        try:
            out = llm.complete_json(
                role="SEO copywriter",
                task="Write one meta description of 120-155 characters for this page, using only the supplied text.",
                inputs=llm.wrap_untrusted({"title": d.get("title") or title, "h1": d.get("h1"), "text": d.get("text_sample", "")[:1200]}),
                schema_hint='{"meta_description": "..."}', required={"meta_description": str}, max_tokens=300)
            return out["meta_description"].strip()[:160]
        except (llm.LLMUnavailable, llm.LLMOutputInvalid, RuntimeError):
            return ""
