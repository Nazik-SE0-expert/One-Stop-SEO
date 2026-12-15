# PLAN

This plan merges the two project briefs (the "RankForge" brief and the "Master Project Prompt", 2026-12-15) with the plan approved on 2026-12-14 ([docs/platform-plan/](docs/platform-plan/)). The app already works, so this plan **extends One-Stop SEO** instead of starting again. See [DECISIONS.md](DECISIONS.md) for why.

How to resume: read this file, then [PROGRESS.md](PROGRESS.md) (what is done, what is next, known issues), then continue with the first unchecked milestone.

## Architecture (as built)
```
frontend/  Next.js 16 + TypeScript + Tailwind (App Router). Sidebar app, one page per module.
backend/   FastAPI + SQLAlchemy 2 (SQLite on this PC, Postgres-ready). JWT auth, workspaces + roles.
  app/agents/       one agent per job; orchestrator.py registers workflows (agent chains)
  app/services/     crawler, audit_rules, llm (multi-provider + fallback), research_sources (free SERP,
                    autocomplete), internal_links, pagespeed, local_keywords, rank_grid, report, ...
  app/routers/      auth, orgs, projects (all project data goes through get_owned_project = tenant gate)
  app/migrations.py versioned schema changes
  tests/            pytest; fake LLM / fake HTTP only in tests
Background jobs: thread pool + tasks table (status, progress, retry; interrupted jobs are marked
and can be retried). Celery/Redis is the production option (milestone M11).
LLM chain: Groq → Gemini → OpenRouter → Cerebras → Ollama (local) → Anthropic/OpenAI; each optional.
```

## Modules → milestones
Status: ✅ done · 🟡 partly there (gap listed) · ⬜ to build

| # | Milestone | Brief modules | Status before this plan | Gaps to close |
|---|---|---|---|---|
| M1 | Setup: plan files, git, environment check, free-service register | RF §1, MP §1, §17, §25 | 🟡 | PLAN/PROGRESS/DECISIONS, docs/FREE_SERVICES.md, git in project folder |
| M2 | Site Audit advanced | RF C, MP 4 | 🟡 70 checks, crawler, PSI | keyword cannibalisation, near-duplicates, keyword stuffing, AI-crawler access + llms.txt in audit, internal-link suggestions (source → target + anchor + reason), CSV export |
| M3 | Content Writer polish | RF A, MP 7 | 🟡 research → write → checks, 6–7k words, links | any word count (no limits), social assets (Facebook, X thread, LinkedIn, YouTube) + OG/Twitter tags, HTML/Markdown/DOCX export, score breakdown 0–100 |
| M4 | Keyword Research | RF B, MP 6 | 🟡 explorer, clusters, local | question/preposition/comparison expansion, SERP-based difficulty estimate (labelled), Trends where reachable |
| M5 | AI Visibility Checker | RF D, MP 11 | 🟡 GEO readiness | real LLM runs × N, visibility rate, competitor mentions, history + trend, "why not visible" from audit |
| M6 | Local SEO + GBP | RF E, MP 8–9 | 🟡 local keywords, rank grid | OSM competitors, NAP check, LocalBusiness schema generator, local report; GBP audit + suggestions mode (API access needs Google approval) |
| M7 | Auto-fix (WordPress) | RF F, MP 5 | ⬜ (approvals + rollback exist for generated sites) | WP connector (application password), fixes: title, meta, alt, links; preview → approve → apply → verify → rollback |
| M8 | Design Suggester | RF G, MP 10 | ⬜ | analyse reference (colours, fonts, sections), 2–3 original designs as HTML + Tailwind, preview, style guide |
| M9 | Leads + CRM | MP 13 | ⬜ | OSM business discovery, prospect mini-audit, transparent score, outreach draft (approval), pipeline, CSV |
| M10 | Reports + extras | RF 12, MP 12, 14, 15 | 🟡 HTML report | PDF/CSV export, llms.txt + robots.txt generator, content calendar, bulk content mode |
| M11 | Deployment | RF 2, MP 16 | ⬜ | docker-compose (Postgres + Redis), CI, resumable jobs |
| M12 | Finish | RF 13, MP 24 | 🟡 | testing report, user guide, demo project, report outline, final summary |

RF = RankForge brief, MP = Master Project Prompt.

## Rules carried through every milestone
- **Real data only.** A source that isn't available shows "data unavailable". Every figure keeps its label (measured, provider, ai, heuristic, user). Mocks are used only in tests.
- **Approval** before any website, Google Business Profile or message change, with a log and rollback.
- **Free only.** Paid services are optional and need the user's own key. Never use leaked keys.
- Every milestone ends with: tests green, the app runs, PROGRESS.md updated, a **local** commit. Pushing to GitHub needs the owner's OK.
