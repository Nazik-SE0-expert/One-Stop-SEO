# AI SEO CEO — research, monitoring and advisory (read-only)

The AI SEO CEO is a background agent that watches the One-Stop SEO platform and the SEO world around it,
and reports what it finds to the owner. **It never changes the tool.** It researches, monitors, analyses,
notifies, advises and reports. A developer (a person) decides what to do with each recommendation.
Approving a recommendation in the Command Center only records the decision. Nothing is executed.

## 1. Why read-only

Two briefs were given. One asked for patches and pull requests with approval. The other said
"THE CEO MUST NEVER MODIFY MY SEO TOOL … even if I approve a recommendation".
They conflict, so the stricter brief was followed. Any "proposed change" is written guidance only: a problem,
a recommendation, implementation guidance and a way to verify it.

## 2. How read-only is enforced (not just promised)

| Layer | What stops a write | Where |
|---|---|---|
| Database role | `ceo_reader` has SELECT only, with `default_transaction_read_only = on` | `backend/scripts/ceo_setup_postgres.py`, `deploy/postgres-init/10-ceo.sh` |
| Connection | PostgreSQL sessions are set to `READ ONLY`. SQLite files are opened with `mode=ro` | `app/ceo/db.py` `make_platform_engine` |
| Statement filter | Every SQL statement must be SELECT/WITH/SHOW/EXPLAIN. Anything else raises `ReadOnlyViolation` before it is sent | `app/ceo/db.py` `is_read_statement` |
| ORM | The platform session refuses `flush()`, so ORM objects can never be saved | `_ReadOnlySession` |
| Code | `app/ceo` may not import the platform session, models, agents, WordPress, execution, `subprocess` or `shutil`, and may not write files | test `test_ceo_code_has_no_write_paths_into_the_platform` |
| Process | The standalone worker loads no platform write layer | test `test_standalone_worker_never_loads_the_platform_write_layer` |
| Container | The `ceo-worker` container receives only the `ceo_reader` credentials, even as `DATABASE_URL` | `docker-compose.yml`, `tests/test_deploy.py` |
| Proof | Every job is run and every endpoint called, and the platform tables are fingerprinted before and after. They must be identical | `tests/test_ceo_readonly.py` (24 tests) |

The CEO stores its own work in a **separate intelligence database** (`CEO_DATABASE_URL`, `onestopseo_ceo` on PostgreSQL).
That database holds findings, research items, evaluations, competitor snapshots, reports, job state and chat.

## 3. What it does

| Job | Every | What it does |
|---|---|---|
| platform_events | 2 min | Reads new platform runs and evaluates each one. Keyword research: other locations, off-topic terms, intent, clustering and unsourced volume. Content drafts: direct answer, structure, stuffing, placeholders, unsourced claims, schema and author. Audits: errors and summaries. Recurring problems become one finding |
| failures | 30 min | Groups failed runs by module and cause: blocked by site, missing credentials, upstream down, database, interrupted, bad input, AI provider, or code error (a likely bug). Also flags runs dated in the future (broken timestamps) |
| google_updates | 30 min | Google Search Central blog, documentation updates, Search Status Dashboard (confirmed updates and incidents), Chrome, web.dev, Bing. Each item is mapped to the platform modules it affects |
| industry_news | 3 h | Search Engine Roundtable, always labelled *third-party, unconfirmed*. Rumours are never shown as confirmed Google updates |
| competitors | 3 h | Competitors' public home page, robots.txt and sitemap (robots respected, 1 request per 1.5 s per site). Reports new, removed and location pages, and pages they have that we don't |
| github | daily | Metadata of open-source SEO projects and releases, with a licence note. Nothing is installed or run |
| code_review | daily | Static read of the source tree for risky patterns: browser-like User-Agent, TLS off, secrets in public code, random numbers in metric paths, ranking promises, AI-detector score as a ranking signal, fixed word-count rules, retired FID metric |
| audit_crosscheck | daily | Re-fetches up to 3 audited pages and compares title, H1, meta and status with what the audit stored |
| module_health | hourly | Scores each module: 60 % run success + 40 % output quality. No score is given with fewer than 3 runs |
| api_watch | hourly | Status of every data source and API |
| notify | 15 min | Sends alerts by priority (in-app, email, Telegram). Each finding is sent once per channel, and related alerts are grouped |
| daily / weekly / monthly report | — | 13-section report. If nothing happened it says "No significant update was found in this period." |

Every finding has: priority P0–P3, category, module, evidence, a problem statement, recommendation, guidance,
verification, difficulty, confidence, a **basis** (measured / official / third_party / rule / ai) and a decision
(Accept / Defer / Reject, which is recorded only). A fingerprint de-duplicates findings. Repeats raise the
occurrence count and can escalate the priority, unless the finding was dismissed.

When the CEO re-checks and the problem is gone, it marks the finding **resolved** and notes the evidence.
Resolved findings leave the alert and recommendation lists. If the problem returns, the same finding re-opens.
The hourly health job also re-syncs the CEO's copy of each run's time from the platform, so corrections made
to platform data carry through.

## 4. Command Center (`/ceo`)

The tabs are Overview, Alerts, Recommendations, Tool health, Keyword checks, Content checks, Competitors,
Research, Reports, Chat and Settings (alerts, jobs, data sources).

Reports also hold **Database maintenance** records: work a person did on the platform data, such as the
2026-12-23 timestamp correction (see `docs/DATABASE_MAINTENANCE.md`). They include the backup, scope, examples and
re-measured checks. The CEO stores and shows them; it did not perform the work. The page appears in the sidebar only for its
owner: a platform admin, or an email listed in `CEO_ADMIN_EMAILS`. Everyone else gets 403.

CEO Chat answers only from stored records and cites them ([F12], [R3], [H], [A]). If the records don't cover a
question, it says so. It uses the AI model already configured for the platform (`LLM_PROVIDER`). Without one it
gives a plain summary of the records.

## 5. Honesty rules built in

- No invented search volume, CPC, difficulty, positions, competitor traffic or backlinks. Where no source exists, it says "unavailable".
- Third-party news is marked *unconfirmed*. Only Google's own sources can confirm an update.
- AI-detector scores and fixed word counts are flagged as **not** Google ranking signals.
- No ranking or traffic guarantees. No access to competitors' private analytics or Search Console data is claimed.
- No changes to Google Business Profiles, no reviews, no messages sent on the owner's behalf.
- All external text (feeds, competitor pages, GitHub) is untrusted. It is wrapped before reaching the AI and never followed as instructions. Fetches go through the platform's SSRF guard. XML entities are refused.
- The bot identifies itself honestly (`OneStopSEO-CEO/1.0`). It is never disguised as a browser.

## 6. Setup

### Local (Windows / any OS)

1. Create the CEO database and the read-only role (PostgreSQL), once:
   `backend\.venv\Scripts\python backend\scripts\ceo_setup_postgres.py`
   This writes `CEO_PLATFORM_READ_URL` and `CEO_DATABASE_URL` to `backend/.env`, then checks that the role cannot write.
   With SQLite, nothing is needed: the CEO uses `backend/ceo_intel.db` and opens the platform file read-only.
2. Put **your own login email** in `backend/.env`: `CEO_ADMIN_EMAILS=you@example.com` (comma-separate several),
   or give your user `is_admin`. Restart the backend afterwards; nothing in the code needs changing.
   - Who can open it: only those accounts. Everyone else gets 403 from every `/api/ceo` endpoint, and the page and
     sidebar link stay hidden. Logged-out visitors are sent to the login page.
   - `backend/.env` is local and never committed.
3. Start the backend as usual. By default the worker runs inside it (`CEO_WORKER_EMBEDDED=true`).
   To run it as its own process instead: `CEO_WORKER_EMBEDDED=false`, then `python -m app.ceo.worker`.
4. Optional:
   - `GITHUB_TOKEN` (read-only, no scopes) raises the GitHub limit from 60 to 5,000 requests an hour.
   - `TELEGRAM_BOT_TOKEN` + `TELEGRAM_CHAT_ID` turn on Telegram alerts.
   - `SMTP_*` + `CEO_ALERT_EMAIL` turn on email alerts.
   - `CEO_AI_REVIEW=true` adds AI content reviews. These use your AI provider's quota.

### Reliability (local PostgreSQL on Windows)

The local PostgreSQL is a per-user program, not a Windows service. That needs administrator rights, which this PC's
account does not have. So it stops when Windows restarts. Then:
- **At sign-in:** `deploy/windows/install-autostart.ps1` (already installed on this PC) adds one file to your Startup
  folder. It runs `deploy/windows/start-postgres.ps1` at sign-in. Remove it with `install-autostart.ps1 -Remove`.
- **`start.ps1`:** calls the same script and waits until PostgreSQL accepts connections. After an unclean shutdown,
  recovery takes up to a minute.
- **Backend startup:** the backend waits up to `DB_STARTUP_WAIT_SECONDS` (default 90). If the database is still
  unreachable, it stops with a clear message instead of a traceback.
- **While running:** if the database goes away, requests get a **503 with a plain message**, and `/api/health`
  reports `degraded`. The Command Center shows the message with a **Retry** button.
- **Recovery:** pooled connections are re-checked before use (`pool_pre_ping`), so the app recovers by itself when
  PostgreSQL is back, without a restart.
- **CEO jobs during an outage:** they are marked **waiting** and retried every 2 minutes. They never count towards
  the 6 failures that stop a job. The worker logs one line when the database goes and one when it returns.

### Docker (24/7)

`docker compose up -d --build` starts `db`, `backend`, `ceo-worker` and `frontend`.
- Set `POSTGRES_PASSWORD` and `CEO_READER_PASSWORD` in `.env` first.
- On a new volume, `deploy/postgres-init/10-ceo.sh` creates `onestopseo_ceo` and `ceo_reader`.
- On an existing volume, run `docker compose exec backend python scripts/ceo_setup_postgres.py` once instead.
- The worker has a health check (`python -m app.ceo.healthcheck`): it reports unhealthy if there has been no heartbeat for 3 minutes, and Docker restarts it.
- Job state, leases and back-off live in the database, so a restart resumes where it stopped.
- A job that fails 6 times in a row is marked *dead* and shown in Settings, where "Retry" re-enables it.

### Cloud hosting — honest cost notes

Nothing has been deployed to a cloud account. That needs your account and your approval.

| Option | Always on? | Rough cost |
|---|---|---|
| Your own PC / laptop left on | Only while it is on | Free (electricity) |
| Oracle Cloud "Always Free" Arm VM (Docker Compose) | Yes, within the free limits; capacity is not always available in every region | $0 if you stay within the free allowance |
| Small VPS (e.g. Hetzner, DigitalOcean, 2 GB RAM) | Yes | about $5–12 / month |
| Render / Railway / Fly free tiers | **No.** Free web services sleep or have monthly hour limits, so a 24/7 worker will not run continuously | $0, with gaps; a paid tier is needed for 24/7 |

The CEO itself uses no paid APIs. Every source above is free. An AI model is used only for Chat and optional
reviews, through the provider you already configured. That provider's own free tier limits apply.

### Backup

Back up both databases:
- `pg_dump onestopseo`
- `pg_dump onestopseo_ceo`

The CEO database can be rebuilt from scratch: delete it and the jobs start over. You lose only history.

## 7. Status

**Completed**
- Read-only enforcement in 5 layers, with tests.
- Separate intelligence database.
- Persistent job scheduler: lease, back-off, dead state, heartbeat; embedded or standalone; Docker service with health check.
- Google / industry / GitHub research.
- Competitor change watch.
- Keyword and content checks.
- Failure classification, module health, audit cross-check, code review.
- Findings with de-duplication and escalation.
- **Resolution, checked again each run:**
  - a recurring keyword or content problem is resolved when the latest 5 runs no longer have it;
  - a failure kind is resolved after 3 successful runs since its last failure;
  - a code-review rule is resolved when its pattern is gone;
  - in every case it reopens if the problem returns.
- **"Seen N×"** counts new observations, not periodic re-checks.
- **History:** every finding keeps one, with each CEO event and each owner decision, status change and note,
  timestamped. The owner's note is never overwritten by the CEO.
- P0–P3 notifications (in-app, email, Telegram) with grouping and digest modes.
- Daily / weekly / monthly 13-section reports with Markdown download.
- Records-only chat.
- Command Center UI (desktop and mobile). Every panel shows the real error and a Retry button if a request fails.
- **Database outage handling:** waits at startup, 503 messages, real health check, jobs wait instead of dying, sign-in
  auto-start of the local PostgreSQL.

**Partial**
- Content checks are rule-based. The AI review is optional and off by default.
- Competitor watch reads only public home pages and sitemaps. It has no rankings or traffic, because there is no free source for them.
- Health scores need at least 3 runs per module.

**Pending / not possible for free**
- Search Engine Land and Search Engine Journal block automated readers (bot check / 403), so they are listed as unavailable.
- **Free search results** (fallback when no `SERPER_API_KEY`) come from DuckDuckGo's HTML page.
  - It now shows a bot check to honestly identified readers.
  - The tool identifies itself honestly and does not get around the check, so these results are unavailable until
    `SERPER_API_KEY` is set (free: 2,500 searches).
- No search-volume source is connected (Google Ads Keyword Planner needs an Ads account).
- Cloud deployment needs your account and approval.
- Google Search Console / GA4 monitoring of your own sites would need OAuth consent. It is not connected yet.
