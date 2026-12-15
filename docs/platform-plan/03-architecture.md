# 03 · System architecture

Status: draft for approval · 2026-12-14

## 1. Decision: evolve the existing codebase, don't restart
The current app already has these parts working and covered by 72 tests: auth, projects, the crawler (robots, sitemaps, 66 checks, SSRF guard), PSI, keyword, competitor and local tools, the agent orchestrator with approvals and rollback, the long-form content pipeline and the LLM provider layer. Rewriting them would cost weeks and gain nothing. The plan **refactors them into modules** and adds what is missing.

## 2. Target stack

| Layer | Choice | Why / note |
|---|---|---|
| Frontend | Next.js 16 (App Router) + React + TypeScript + Tailwind | Already in use |
| UI kit | **shadcn/ui** (Radix primitives, code copied into the repo) + **Recharts** + **TanStack Table** | Accessible, themeable, no vendor lock-in; tables with server pagination |
| Backend | Python 3.12, FastAPI, Pydantic v2, SQLAlchemy 2 | Already in use |
| Migrations | **Alembic** (new) | Today tables are created at startup; a SaaS needs versioned migrations |
| Database | **PostgreSQL 16** in production; SQLite stays for local dev and tests | This PC cannot run Postgres or Docker (see the memory note), so the code stays portable: no SQLite-only SQL |
| Cache / queue broker | **Redis 7** | Rate limits, job queue, progress, short-lived caches |
| Background jobs | **Celery** workers (queues: `crawl`, `ai`, `reports`, `leads`, `default`) + Celery beat for schedules | Replaces the in-process ThreadPool in production. A `JobRunner` interface keeps the thread runner for dev |
| JS rendering | Optional **Playwright** worker (Chromium) on its own queue | Only for pages that need it; expensive |
| AI | Existing `llm.py` layer: OpenAI, Anthropic, Groq, Gemini, OpenRouter, Cerebras, Ollama; JSON-schema structured outputs; tool calling where the provider supports it | The brief prefers OpenAI. We keep it **provider-agnostic** so a free tier still works and no single vendor can block us |
| PDF | **WeasyPrint** (HTML → PDF) | Charts as server-rendered SVG |
| Email | ESP adapter: Postmark, SendGrid or Amazon SES for system mail; user's own SMTP or Gmail OAuth for outreach | Outreach comes from the user's own identity |
| Billing | **Stripe** Checkout + Customer Portal + webhooks | |
| Automation | **n8n**, optional: outgoing webhooks (`audit.completed`, `report.ready`, `lead.created`) | We don't depend on it |
| Infra | Docker Compose (api, worker, beat, web, postgres, redis, playwright, caddy), GitHub Actions CI, Sentry, Prometheus/Grafana, nightly `pg_dump` to object storage | |

## 3. Component diagram

```
 Browser (Next.js)
   │  HTTPS, JWT in httpOnly cookie + CSRF token
   ▼
 FastAPI API ──────────────┐
   │ tenant dependency     │ enqueue
   │ (org_id from token)   ▼
   │                   Redis (broker, rate limits, progress)
   ▼                       │
 PostgreSQL ◄──────── Celery workers
   ▲                   ├─ crawl  (httpx, robots, sitemaps, SSRF guard)
   │                   ├─ render (Playwright, optional)
   │                   ├─ ai     (agents → llm.py → providers)
   │                   ├─ reports(GSC, GA4, PSI → WeasyPrint → email)
   │                   └─ leads  (Places/OSM → prospect audit → score)
   │
   └── Integrations vault (encrypted OAuth tokens and API keys per org)
          Google OAuth (GSC, GA4) · WordPress app passwords · Stripe · ESP · DataForSEO/Serper/Surfer
```

## 4. Agent system

All agents share one contract (it extends the current `agents/base.py`):

```python
class Agent:
    name: str
    input_model: type[BaseModel]      # validated before run
    output_model: type[BaseModel]     # JSON schema sent to the LLM as structured output
    prompt_version: str               # stored with every result
    def gather(ctx) -> Evidence       # deterministic: crawl / API data, no AI
    def reason(ctx, evidence) -> Output   # AI or rules; may only reference evidence ids
    def validate(output, evidence) -> list[Problem]  # code, not AI
```

**Validation rules shared by all agents**
- Every number in the output must appear in the evidence, otherwise the output is rejected.
- Every issue must point to an `evidence_id`.
- Schema validation must pass.
- On failure: retry once with the list of errors; after that the step is marked `needs_review`.

| # | Agent | Input | Output (stored) | Evidence it may use | Today → change |
|---|---|---|---|---|---|
| 1 | SEO Audit Agent | crawl id | prioritised issue summary, health explanation | crawl pages, issues | `WebsiteAuditAgent` → split |
| 2 | Technical SEO Agent | issue ids | fix plan per issue, auto-fix spec (WordPress) | issue evidence, page HTML | new (from audit_rules) |
| 3 | Keyword Research Agent | seed, country, lang | keywords + intent + clusters | provider / free-source payloads | exists |
| 4 | Competitor Analysis Agent | domain, competitors | gaps, top pages | SERP and provider payloads | exists |
| 5 | Content Optimization Agent | keyword or URL | brief, outline, edits, score | SERP crawl, entities, GSC queries | exists (content pipeline) |
| 6 | SEO Reporting Agent | metrics delta table | narrative, wins, losses, actions | the computed delta table only | new |
| 7 | Lead Research Agent | lead id | audit summary, score reasons, email draft | prospect crawl + PSI | new |
| 8 | SEO Strategy Agent | project | 30/60/90 plan | outputs of 1–7 | exists |

The **orchestrator** (`agents/orchestrator.py`) keeps the workflow registry. It moves from threads to Celery chains (`chain(gather, reason, validate, approval)`), with progress in Redis and status in `tasks`.

## 5. Multi-tenancy
- Tenant = **organisation**. Every business table carries `org_id` (NOT NULL, indexed).
- One FastAPI dependency `current_org()` resolves the org from the token plus membership. Repository helpers always add `WHERE org_id = :org`.
- Postgres **Row-Level Security** as a second guard: `SET app.org_id` per request, and a policy `org_id = current_setting('app.org_id')::int` on each table.
- Background jobs carry `org_id` and set the same setting.
- **Tests:** for every endpoint, user A of org 1 calls with an id from org 2 and must get 404 (an automated route sweep).

## 6. Security design
| Threat | Control |
|---|---|
| Auth | Argon2id passwords, short JWT (15 min) + rotating refresh token in an httpOnly SameSite=Lax cookie, email verification, password reset via a single-use hashed token (30 min), optional TOTP 2FA |
| CSRF | Double-submit token on cookie-auth mutating requests |
| XSS | React escaping; content HTML sanitised with `nh3` (allow-list) before storing and before preview; CSP header |
| SQLi | ORM / bound parameters only; lint rule against f-string SQL |
| SSRF | Existing `_is_private_host` extended: resolve DNS → check every IP → pin the IP for the connection → re-check on each redirect; block metadata IPs and non-http(s) schemes; port allow-list 80/443 |
| Secrets | Env vars only; OAuth tokens and user API keys encrypted (AES-256-GCM, key from env/KMS, key-version column) |
| Abuse | Redis rate limits per IP, user and org; plan quotas; crawl budget per org per day |
| Audit | `audit_log` for sign-ins, role changes, integrations, approvals, fixes, sends, exports |
| Backups | Nightly `pg_dump` + WAL archiving, 30-day retention, monthly restore drill |

## 7. Integrations (structure ready even without keys)
Each integration is an adapter with `status()` returning `connected`, `not_configured` or `error: …`, plus `test()`. The Integrations page shows these states and a setup guide. **No adapter ever returns sample data when it is not configured.**

| Integration | Auth | Free? | Setup the user does |
|---|---|---|---|
| Google Search Console | OAuth 2 (`webmasters.readonly`) | Free | Google Cloud project, OAuth client, consent screen |
| GA4 Data API | OAuth 2 (`analytics.readonly`) | Free (quotas) | same OAuth client |
| PageSpeed Insights / CrUX | API key | Free | API key |
| DataForSEO | Login + password | Paid, pay-as-you-go | account |
| Serper | API key | 2,500 free searches | key |
| Surfer | API key | Paid top plans only | key + workspace |
| WordPress | Application password over HTTPS | Free | create app password in WP profile |
| Google Places (New) | API key | Monthly free usage, then paid | key, billing enabled |
| OSM Overpass | none | Free (fair use, attribution) | — |
| Stripe | Secret + webhook secret | Fees only | account |
| ESP (Postmark/SES/SendGrid) | API key | Free tiers | key + verified domain |
| HubSpot / Pipedrive | OAuth / token | Free CRM tiers | app |

## 8. Local dev vs production
| | This PC (dev) | Production |
|---|---|---|
| DB | SQLite | Postgres 16 + RLS |
| Jobs | Thread runner (current) | Celery + Redis |
| JS rendering | Off | Playwright worker |
| Start | `start.ps1` | `docker compose up` |

The **same code** runs in both. The CI pipeline runs the tests against Postgres and Redis service containers, so production behaviour is still tested even though this PC can't run them.
