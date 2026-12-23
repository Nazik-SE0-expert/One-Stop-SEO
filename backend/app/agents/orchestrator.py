"""Main Orchestrator (report Sections 4.3-4.7).

A workflow is an ordered list of agent steps. The orchestrator:
  1. creates a parent task (queued -> running),
  2. creates one child task per agent step and runs it with only the context it needs,
  3. records each step's success / skip / failure without stopping the remaining steps,
  4. pauses the workflow in 'awaiting_approval' if any step proposed changes that need a human decision,
  5. marks the workflow completed or failed.
Workflows run in a background thread pool so the API stays responsive.
"""
import re
import time
import traceback
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone

from sqlalchemy import select

from ..config import settings
from ..db import SessionLocal
from ..models import Approval, Project, Task
from ..services import llm
from .backlinks import BacklinkResearchAgent
from .base import LIVE_PROGRESS, RUN_OVERRIDES, AgentContext, AgentSkipped, ProjectView
from .content_pipeline import ContentAnalystAgent, ContentResearchAgent, ContentWriterAgent
from . import page_optimizer
from .geo import GEOAgent
from .wordpress_fix import WordPressFixAgent
from .design_suggest import DesignSuggesterAgent
from .leads import LeadDiscoveryAgent
from .insights import CompetitorGapAgent, KeywordExplorerAgent, LocalKeywordAgent, RankGridAgent
from .marketing import MarketingAgent
from .monitoring import MonitoringAgent
from .research import CompetitorAnalysisAgent, KeywordResearchAgent, WebsiteAuditAgent
from .strategy import LocalSEOAgent, SEOStrategyAgent
from .validation import ValidationAgent
from .website import ContentGenerationAgent, OnPageSEOAgent, WebsiteDesignAgent

WORKFLOWS = {
    "site_audit": {"label": "Website audit (66 checks)", "steps": lambda i: [WebsiteAuditAgent()]},
    "keyword_research": {"label": "Keyword research", "steps": lambda i: [KeywordResearchAgent()]},
    "competitor_analysis": {"label": "Competitor analysis", "steps": lambda i: [CompetitorAnalysisAgent()]},
    "roadmap": {"label": "Full SEO strategy (30/60/90-day roadmap)", "steps": lambda i: [SEOStrategyAgent()]},
    "existing_site_seo": {  # report Section 4.5.2
        "label": "Complete SEO analysis of an existing website",
        "steps": lambda i: [WebsiteAuditAgent(), KeywordResearchAgent(), CompetitorAnalysisAgent(), LocalSEOAgent(),
                            GEOAgent(), BacklinkResearchAgent(), SEOStrategyAgent()],
    },
    "new_website": {  # report Section 4.5.1
        "label": "Design and build a new website",
        "steps": lambda i: [KeywordResearchAgent(), WebsiteDesignAgent(), ContentGenerationAgent(), ValidationAgent()],
    },
    "content_brief": {"label": "Human-written content brief and draft",
                      "steps": lambda i: [ContentGenerationAgent(), ValidationAgent()], "inputs": {"mode": "brief"}},
    "content_research_write": {"label": "Research, analyse and write an article (multi-source)",
                               "steps": lambda i: [ContentResearchAgent(), ContentAnalystAgent(), ContentWriterAgent(),
                                                   ValidationAgent()]},
    "page_optimization": {"label": "Page Optimizer: research, rewrite and independently validate one existing page",
                          "steps": lambda i: page_optimizer.steps(i), "inputs": {"content_type": "rewrite"}},
    "onpage_optimization": {"label": "On-page optimisation proposals",
                            "steps": lambda i: [OnPageSEOAgent(), ValidationAgent()]},
    "backlink_research": {"label": "Backlink check and suggestions", "steps": lambda i: [BacklinkResearchAgent()]},
    "local_seo": {"label": "Local SEO analysis", "steps": lambda i: [LocalSEOAgent()]},
    "wordpress_fixes": {"label": "WordPress: propose fixes for approval", "steps": lambda i: [WordPressFixAgent()]},
    "design_suggestions": {"label": "Design Suggester: original design concepts", "steps": lambda i: [DesignSuggesterAgent()]},
    "lead_discovery": {"label": "Leads: find and audit local businesses", "steps": lambda i: [LeadDiscoveryAgent()]},
    "keyword_explorer": {"label": "Keyword explorer (volume, difficulty, intent, clusters, topical map)",
                         "steps": lambda i: [KeywordExplorerAgent()]},
    "competitor_gap": {"label": "Competitor gap analysis (rankings, gaps, top pages, recommendations)",
                       "steps": lambda i: [CompetitorGapAgent()]},
    "local_keyword_research": {"label": "Local keyword research (local, near-me and AI-search keywords, competitor gaps, NLP, score, report)",
                               "steps": lambda i: [LocalKeywordAgent()]},
    "rank_grid": {"label": "Local rank grid (Google Maps rankings across an area)", "steps": lambda i: [RankGridAgent()]},
    "geo_analysis": {"label": "GEO: AI-search readiness and visibility", "steps": lambda i: [GEOAgent()]},
    "monitoring": {"label": "Monitoring check (what changed)", "steps": lambda i: [MonitoringAgent()]},
    "email_campaign": {"label": "Email campaign draft", "steps": lambda i: [MarketingAgent("email"), ValidationAgent()]},
    "whatsapp_campaign": {"label": "WhatsApp campaign draft",
                          "steps": lambda i: [MarketingAgent("whatsapp"), ValidationAgent()]},
}

# Inputs each workflow accepts (used to validate the orchestrator's plan).
WORKFLOW_INPUTS = {
    "site_audit": {"max_pages": int, "full_site": bool, "pagespeed": bool, "url": str, "include": list, "exclude": list, "sitemap_url": str},
    "keyword_research": {"seed_keyword": str, "country": str},
    "competitor_analysis": {"competitors": list},
    "roadmap": {"goals": str},
    "existing_site_seo": {"competitors": list, "prospects": list, "goals": str},
    "new_website": {},
    "content_brief": {"topic": str, "instructions": str},
    "content_research_write": {"keyword": str, "country": str, "language": str, "page_type": str, "tone": str,
                               "min_words": int, "max_words": int, "audience": str, "business_facts": str,
                               "urls": list, "sources": list, "content_type": str, "brand_voice": str,
                               "rewrite_text": str, "rewrite_url": str, "brief_only": bool, "city": str,
                               "author": str, "author_credentials": str, "experience_notes": str,
                               "address": str, "phone": str, "intent": str, "website": str, "writer": str,
                               "use_surfer": bool, "reuse_research_from": int, "outline": "outline"},
    "onpage_optimization": {"target": str},
    "page_optimization": {"rewrite_url": str, "keyword": str, "secondary_keywords": list, "country": str,
                          "language": str, "audience": str, "business_facts": str, "urls": list, "intent": str,
                          "website": str, "writer": str, "tone": str, "pagespeed": bool, "min_words": int,
                          "max_words": int, "experience_notes": str, "city": str},
    "backlink_research": {"prospects": list, "backlink_urls": list, "task": str},
    "local_seo": {"location": str, "category": str, "areas": list, "radius_km": float, "lat": float, "lng": float,
                  "gbp": dict, "find_competitors": bool},
    "keyword_explorer": {"seed": str, "country": str, "language": str, "locations": list, "domain": str,
                         "search_engine": str, "device": str, "depth": str, "business_terms": list, "limit": int},
    "competitor_gap": {"competitors": list, "domain": str, "country": str, "language": str},
    "local_keyword_research": {"seed": str, "category": str, "city": str, "areas": list, "country": str,
                               "website": str, "competitors": list, "mode": str},
    "rank_grid": {"keyword": str, "business_name": str, "lat": float, "lng": float, "size": int, "radius_km": float},
    "wordpress_fixes": {"kinds": list, "max_changes": int},
    "design_suggestions": {"reference_url": str, "goal": str, "count": int},
    "lead_discovery": {"category": str, "city": str, "radius_km": float, "lat": float, "lng": float, "max_leads": int,
                       "audit": bool},
    "geo_analysis": {"prompts": list, "runs": int, "engines": list, "competitors": list},
    "monitoring": {},
    "email_campaign": {"objective": str, "audience": str},
    "whatsapp_campaign": {"objective": str, "audience": str},
}


def agent_catalog() -> list[dict]:
    """The Main Orchestrator and every specialist agent, for the UI and the report."""
    agents = [WebsiteDesignAgent(), KeywordResearchAgent(), CompetitorAnalysisAgent(), WebsiteAuditAgent(),
              ContentGenerationAgent(), ContentResearchAgent(), ContentAnalystAgent(), page_optimizer.PageContextAgent(), page_optimizer.PageValidatorAgent(), OnPageSEOAgent(), BacklinkResearchAgent(), LocalSEOAgent(), GEOAgent(), WordPressFixAgent(), DesignSuggesterAgent(), LeadDiscoveryAgent(),
              LocalKeywordAgent(), SEOStrategyAgent(), MonitoringAgent(), ValidationAgent(), MarketingAgent("whatsapp"),
              MarketingAgent("email")]
    used_in = {}
    for key, wf in WORKFLOWS.items():
        for a in wf["steps"]({}):
            used_in.setdefault(a.name, []).append(key)
    return [{"name": "Main AI Orchestrator",
             "description": "Understands your request, picks the right agents and inputs, runs them in order, "
                            "tracks every task, and pauses for your approval before anything changes.",
             "workflows": list(WORKFLOWS)}] + \
        [{"name": a.name, "description": a.description, "workflows": used_in.get(a.name, [])} for a in agents]


# ---------- understanding a request ----------
RULES = [  # (pattern, workflow) checked in order; used when no AI model is configured
    (r"\b(full|complete|everything|whole)\b.*\b(seo|analysis|audit)\b|\bseo analysis\b", "existing_site_seo"),
    (r"\b(new|build|create|make|design|develop)\b.*\b(website|site|web ?page|landing page)\b", "new_website"),
    (r"\b(audit|crawl|technical|broken links?|site health|errors?|speed|core web vitals|pagespeed)\b", "site_audit"),
    (r"\b(geo|ai search|ai overview|chatgpt|perplexity|gemini|copilot|llm|ai visibility|cited)\b", "geo_analysis"),
    (r"\b(monitor|track changes|watch|uptime|what changed|alerts?)\b", "monitoring"),
    (r"\blocal keywords?( research)?\b|\bnear me keywords?\b", "local_keyword_research"),
    (r"\b(rank grid|geo-?grid|map rank|maps? rankings?|local rank)", "rank_grid"),
    (r"\b(keyword gap|competitor gap|competitors? keywords?|outrank)", "competitor_gap"),
    (r"\b(keyword research|keyword ideas|search volume|keyword difficulty|topical map|keyword clusters?)\b", "keyword_explorer"),
    (r"\b(keywords?|search terms?)\b", "keyword_research"),
    (r"\b(competitors?|rivals?|competition)\b", "competitor_analysis"),
    (r"\b(backlinks?|link building|links? to my site|outreach)\b", "backlink_research"),
    (r"\b(local|google business|maps|near me|citations?|nap)\b", "local_seo"),
    (r"\b(research and write|content research|research (an? )?(article|blog|post)|serp research|rank(ing)? article"
     r"|landing page copy|product descriptions?|rewrite|optimi[sz]e (my |the )?(content|article|page copy))\b",
     "content_research_write"),
    (r"\b(blog|article|content|brief|copywriting|guide)\b", "content_brief"),
    (r"\b(meta|title tags?|titles?|descriptions?|h1|on-?page)\b", "onpage_optimization"),
    (r"\bwhats ?app\b", "whatsapp_campaign"),
    (r"\b(email|newsletter|mailing)\b", "email_campaign"),
    (r"\b(strategy|roadmap|plan|priorit)", "roadmap"),
]


def _clean_inputs(workflow: str, inputs: dict) -> dict:
    allowed = {**{k: str for k in RUN_OVERRIDES}, **WORKFLOW_INPUTS.get(workflow, {})}
    out = {}
    for k, typ in allowed.items():
        v = inputs.get(k)
        if v in (None, "", []):
            continue
        if typ is list:
            v = [str(x).strip()[:300] for x in (v if isinstance(v, list) else re.split(r"[\n,]", str(v))) if str(x).strip()][:20]
        elif typ is int:
            try:
                v = (max(100, min(50000, int(v))) if k.endswith("_words")  # no fixed length limit; 50k guards runaway jobs
                     else int(v) if k.endswith("_from") or k.endswith("_id") else max(1, min(500, int(v))))
            except (TypeError, ValueError):
                continue
        elif typ is bool:
            v = bool(v)
        elif typ == "outline":  # the reviewed outline: {"h1", "sections": [{"h2", "h3": [..]}], "faq": [..]}
            if not isinstance(v, dict):
                continue
            secs = [{"h2": str(x.get("h2", "")).strip()[:200],
                     "h3": [str(y).strip()[:200] for y in (x.get("h3") or []) if str(y).strip()][:6]}
                    for x in (v.get("sections") or [])[:60] if isinstance(x, dict) and str(x.get("h2", "")).strip()]
            if not secs:
                continue
            v = {"h1": str(v.get("h1") or "").strip()[:200], "sections": secs,
                 "faq": [str(q).strip()[:300] for q in (v.get("faq") or []) if str(q).strip()][:15]}
        elif typ is dict:  # flat form data (e.g. a Business Profile): short scalars and string lists only
            if not isinstance(v, dict):
                continue
            v = {str(a)[:60]: (b if isinstance(b, (bool, int, float)) else
                               [str(x)[:300] for x in b][:30] if isinstance(b, list) else str(b)[:2000])
                 for a, b in list(v.items())[:40] if b not in (None, "", [])}
        elif typ is float:
            try:
                v = float(v)
            except (TypeError, ValueError):
                continue
        else:
            v = str(v)[:20000 if k in ("business_facts", "brand_voice", "rewrite_text") else 1000]
        out[k] = v
    if workflow == "onpage_optimization" and out.get("target") not in ("generated", "external"):
        out["target"] = "external"
    return out


def _rule_plan(project: Project, request: str) -> list[dict]:
    text = request.lower()
    steps, seen = [], set()
    for pattern, wf in RULES:
        if re.search(pattern, text) and wf not in seen:
            if wf in ("site_audit", "keyword_research", "competitor_analysis") and "existing_site_seo" in seen:
                continue  # already covered by the complete analysis
            if wf == "content_brief" and "content_research_write" in seen:
                continue  # the research pipeline already writes the article
            seen.add(wf)
            inputs: dict = {}
            domains = re.findall(r"\b(?:https?://)?((?:[a-z0-9-]+\.)+[a-z]{2,})\b", text)
            if wf in ("competitor_analysis", "existing_site_seo") and domains:
                inputs["competitors"] = domains
            if wf == "backlink_research" and domains:
                inputs["prospects"] = domains
            if wf in ("email_campaign", "whatsapp_campaign"):
                inputs["objective"] = request.strip()
            if wf == "content_research_write":
                m = re.search(r"\b(?:about|on|for)\s+(.+)$", request.strip(), re.I)
                inputs["keyword"] = (m.group(1) if m else project.main_keyword or request).strip(" .?!")[:200]
                for rx, ctype in ((r"product descriptions?", "product_description"), (r"landing page", "landing_page"),
                                  (r"service page", "service_page"), (r"rewrite|optimi[sz]e", "rewrite")):
                    if re.search(rx, text):
                        inputs["content_type"] = ctype
                        break
                urls = re.findall(r"https?://\S+", request)
                if inputs.get("content_type") == "rewrite" and urls:
                    inputs["rewrite_url"] = urls[0].rstrip(".,)")
            if wf == "content_brief":
                m = re.search(r"\b(?:about|on|for)\s+(.+)$", request.strip(), re.I)
                inputs["topic"] = (m.group(1) if m else project.main_keyword or request).strip(" .?!")[:200]
            if wf == "site_audit" and re.search(r"speed|core web vitals|pagespeed", text):
                inputs["pagespeed"] = True
            if wf == "onpage_optimization":
                inputs["target"] = "external" if project.website_url else "generated"
            steps.append({"workflow": wf, "inputs": inputs})
    return steps[:4]


def plan_request(project: Project, request: str) -> dict:
    """Main Orchestrator, step 1: understand a plain-language request and propose workflows to run.

    Nothing runs here. The user sees the plan, then starts it. Uses the AI model when configured,
    otherwise documented keyword rules.
    """
    request = request.strip()[:2000]
    method, explanation, steps = "rules", "", []
    if llm.settings.llm_enabled:
        try:
            catalog = {k: {"label": v["label"], "inputs": {n: getattr(t, "__name__", str(t)) for n, t in WORKFLOW_INPUTS[k].items()}}
                       for k, v in WORKFLOWS.items()}
            out = llm.complete_json(
                role="Main AI Orchestrator",
                task=("Understand the user's request and choose the workflow(s) from the catalogue that fulfil it, "
                      "in the order they should run (at most 4). Fill inputs only from the request or the project "
                      "facts; leave unknown inputs out. Explain the plan in one or two plain sentences. If nothing "
                      "in the catalogue fits, return no steps and say what is missing."),
                inputs=llm.wrap_untrusted({"request": request, "project": {
                    "business_name": project.business_name, "niche": project.niche,
                    "website_url": project.website_url, "main_keyword": project.main_keyword,
                    "target_country": project.target_country}, "catalogue": catalog}),
                schema_hint='{"steps": [{"workflow": "site_audit", "inputs": {}}], "explanation": "..."}',
                required={"steps": list, "explanation": str},
            )
            steps = [{"workflow": s["workflow"], "inputs": s.get("inputs") or {}} for s in out["steps"]
                     if isinstance(s, dict) and s.get("workflow") in WORKFLOWS][:4]
            explanation, method = out["explanation"][:600], "ai"
        except (llm.LLMOutputInvalid, RuntimeError):
            steps = []
    if method == "rules":
        steps = _rule_plan(project, request)
        explanation = ("Matched your request to workflows by keywords." if steps else
                       "I could not match this request to a workflow. Try naming the task, e.g. 'audit my site', "
                       "'find keywords', 'check my backlinks' or 'write a blog post about ...'.")
    plan = []
    for s in steps:
        wf = s["workflow"]
        agents = [a.name for a in WORKFLOWS[wf]["steps"]({})]
        warnings = []
        if wf in ("site_audit", "existing_site_seo", "geo_analysis", "monitoring") and not project.website_url:
            warnings.append("Needs a website URL on the project.")
        if wf in ("email_campaign", "whatsapp_campaign") and not s["inputs"].get("objective"):
            s["inputs"]["objective"] = request
        plan.append({"workflow": wf, "label": WORKFLOWS[wf]["label"], "agents": agents,
                     "inputs": _clean_inputs(wf, s["inputs"]), "warnings": warnings})
    return {"request": request, "method": method, "explanation": explanation, "steps": plan}

_executor = ThreadPoolExecutor(max_workers=8, thread_name_prefix="orchestrator")  # several pages at once


def _now():
    return datetime.now(timezone.utc)


def create_workflow(db, project: Project, workflow: str, inputs: dict) -> Task:
    if workflow not in WORKFLOWS:
        raise ValueError(f"Unknown workflow '{workflow}'")
    merged = {**WORKFLOWS[workflow].get("inputs", {}), **inputs}
    if workflow == "page_optimization":
        merged["content_type"] = "rewrite"  # the workflow always improves the existing page
        if not str(merged.get("rewrite_url") or "").strip().startswith(("http://", "https://")):
            raise ValueError("Enter the full address of the page to optimise (starting with http:// or https://).")
        if not str(merged.get("keyword") or "").strip():
            raise ValueError("Enter the primary keyword the page should target.")
    task = Task(project_id=project.id, task_type=workflow, agent_name="Main Orchestrator", status="queued",
                input=merged)
    db.add(task)
    db.commit()
    return task


_bulk_executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix="bulk-content")  # one article at a time
MAX_RESUMES = 1  # a job that keeps crashing the server is not restarted forever


def recover_interrupted(resume: bool | None = None, synchronous: bool = False) -> int:
    """At server start nothing can still be running: jobs left as running/queued were cut off by a restart.
    With RESUME_INTERRUPTED_JOBS on (default) each workflow is queued again once and continues after its last
    completed step (completed steps are not run twice). Otherwise, or after one resume, it is marked failed with
    a clear message (the Content Writing page offers Retry). Returns how many workflows were interrupted."""
    if resume is None:
        resume = settings.resume_interrupted_jobs
    db = SessionLocal()
    to_resume = []
    try:
        rows = db.query(Task).filter(Task.status.in_(["running", "queued"])).all()
        for t in rows:
            if t.parent_id is not None:  # an agent step cut off mid-way: it is run again if its workflow resumes
                t.status, t.error = "failed", "Interrupted by a server restart."
                t.finished_at = _now()
        workflows = [t for t in rows if t.parent_id is None]
        for t in workflows:
            resumes = int((t.input or {}).get("_resumes", 0))
            if resume and resumes < MAX_RESUMES:
                t.status, t.error = "queued", ""
                t.input = {**(t.input or {}), "_resumes": resumes + 1}
                to_resume.append((t.id, (t.input or {}).get("_queue", "default")))
            else:
                t.status = "failed"
                t.error = ("Interrupted: the server restarted while this was running"
                           + (" (already resumed once)" if resume else "") + ". Use Retry to run it again.")
                t.finished_at = _now()
        db.commit()
    finally:
        db.close()
    for tid, queue in to_resume:
        submit(tid, synchronous=synchronous, queue=queue)
    return len(workflows)


def submit(task_id: int, synchronous: bool = False, queue: str = "default") -> None:
    if synchronous:
        run_workflow(task_id)
    elif queue == "bulk":
        _bulk_executor.submit(run_workflow, task_id)
    else:
        _executor.submit(run_workflow, task_id)


def run_workflow(task_id: int) -> None:
    db = SessionLocal()
    try:
        wf = db.get(Task, task_id)
        project = db.get(Project, wf.project_id)
        wf.status, wf.started_at = "running", _now()
        db.commit()
        shared: dict = {}
        failures, completed = [], 0
        steps = WORKFLOWS[wf.task_type]["steps"](wf.input)
        # Resuming after a restart: steps that already completed are not run again; their summaries are restored.
        done = {s.agent_name: s for s in db.scalars(select(Task).where(Task.parent_id == wf.id,
                                                                       Task.status == "completed"))}
        for n, agent in enumerate(steps, 1):
            wf.progress = {"stage": agent.name, "step": n, "steps": len(steps), "updated_at": _now().isoformat()}
            db.commit()
            prev = done.get(agent.name)
            if prev is not None:
                if not (prev.error or "").startswith("Skipped"):
                    shared[agent.name] = (prev.input or {}).get("summary")
                    completed += 1
                continue
            step = Task(project_id=project.id, parent_id=wf.id, task_type=wf.task_type, agent_name=agent.name,
                        status="running", started_at=_now(), input={})
            db.add(step)
            db.commit()
            ctx = AgentContext(db=db, project=ProjectView(project, wf.input), workflow_task=wf, step_task=step, inputs=wf.input,
                               shared=shared)
            try:
                summary = agent.run(ctx)
                shared[agent.name] = summary
                step.status, step.input = "completed", {"summary": summary}
                completed += 1
            except AgentSkipped as e:
                db.rollback()
                step.status, step.error = "completed", f"Skipped: {e}"
            except Exception as e:  # noqa: BLE001 - record and continue with remaining agents
                db.rollback()
                step.status, step.error = "failed", f"{type(e).__name__}: {e}"
                failures.append(agent.name)
                traceback.print_exc()
            step.finished_at = _now()
            db.commit()

        pending = db.scalars(select(Approval).where(Approval.task_id == wf.id,
                                                    Approval.decision == "pending")).first()
        if failures and completed == 0:
            wf.status, wf.error = "failed", f"All steps failed: {', '.join(failures)}"
        elif pending:
            wf.status = "awaiting_approval"
            if failures:
                wf.error = f"Some steps failed: {', '.join(failures)}"
        elif failures:
            wf.status, wf.error = "failed", f"Some steps failed: {', '.join(failures)}"
        else:
            wf.status = "completed"
        wf.finished_at = _now()
        wf.progress = {"stage": "finished", "step": len(steps), "steps": len(steps), "completed": completed,
                       "failed": failures, "updated_at": _now().isoformat()}
        db.commit()
        LIVE_PROGRESS.pop(task_id, None)
    except Exception as e:  # noqa: BLE001
        traceback.print_exc()
        LIVE_PROGRESS.pop(task_id, None)
        try:
            db.rollback()
        except Exception:  # noqa: BLE001
            pass
        _mark_failed(task_id, f"Orchestrator error: {e}")
    finally:
        db.close()


def _mark_failed(task_id: int, message: str, attempts: int = 5) -> None:
    """Record a crashed workflow (and its unfinished steps) as failed, in a fresh session and with retries, so a
    task is never left showing "running" after its thread has stopped."""
    for n in range(attempts):
        db = SessionLocal()
        try:
            wf = db.get(Task, task_id)
            if wf is None:
                return
            for t in [wf, *db.scalars(select(Task).where(Task.parent_id == task_id, Task.status == "running"))]:
                t.status, t.finished_at = "failed", _now()
                t.error = t.error or message[:2000]
            db.commit()
            return
        except Exception:  # noqa: BLE001 - for example the database is busy: wait and try again
            db.rollback()
            time.sleep(2 * (n + 1))
        finally:
            db.close()


def refresh_workflow_status(db, task_id: int) -> None:
    """After an approval decision: close the workflow once nothing is pending."""
    wf = db.get(Task, task_id)
    if not wf or wf.status != "awaiting_approval":
        return
    pending = db.scalars(select(Approval).where(Approval.task_id == task_id, Approval.decision == "pending")).first()
    if not pending:
        wf.status = "failed" if wf.error else "completed"
        wf.finished_at = _now()
        db.commit()
