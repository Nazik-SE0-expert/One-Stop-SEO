# 07 · Development milestones and testing strategy

Status: draft for approval · 2026-12-14

Each phase ends with these steps:
- The tests are green, both the existing suite (72 tests today) and the new tests.
- A manual run through the real UI, with screenshots.
- The README and the "built / not built" lists are updated.
- Every integration in the phase is checked with real credentials if you have them. Without credentials it is marked "not verified live".
- The work is pushed to GitHub, only after you approve.

Duration estimates assume one developer working with AI help. They are guesses until Phase 1 shows the real pace.

## Phase 0 · Foundations (≈ 1 week)
- Alembic baseline migration; `org_id` back-fill; organisations and memberships.
- `JobRunner` interface (thread runner for dev, Celery for production).
- Docker Compose with Postgres, Redis, workers and Caddy, plus GitHub Actions CI running against Postgres and Redis.
- shadcn/ui + tokens + app shell (sidebar, top bar, theme toggle, ⌘K).
- **Exit criteria:** the existing features work unchanged inside the new shell, and the tenant-isolation route sweep passes.

## Phase 1 · Auth, dashboard, database, crawler (≈ 2 weeks)
- Email verification, password reset, refresh tokens, roles, invitations.
- `crawls` / `crawled_pages` / `page_links` / `page_images` tables.
- Crawler on the queue: sitemap index recursion, pagination, depth, per-host politeness, cancel, progress events.
- Overview page reading real data, with empty states.
- **Exit criteria:** a 2,000-URL crawl of a real site finishes, with robots.txt and crawl-delay respected (verified in the logs).

## Phase 2 · Technical audit & issue management (≈ 2 weeks)
- `issue_types` seed for every check in the brief, each issue with its evidence.
- Duplicate detection (titles, metas, simhash), orphan candidates (sitemap URLs with no links pointing to them), and sitemap vs indexability conflicts.
- Schema validation (JSON-LD parse + required properties per type); mixed content; image sizes.
- PSI for each page template (a sample per template); CrUX field data when available.
- Issue table with filters, a drawer, fix status, verify-fix, crawl comparison, CSV export. Published health-score formula.
- **Exit criteria:** the issue counts match Screaming Frog free (≤ 500 URLs) on 3 test sites to within an agreed tolerance. Any difference is explained in a document.

## Phase 3 · AI recommendations & content workspace (≈ 2–3 weeks)
- Agent contract (gather / reason / validate) applied to the Audit, Technical and Content agents; evidence table; number-grounding validator.
- Content documents, revisions, diff, live analysis endpoint, three-pane editor, cannibalisation check (title and H1 similarity until GSC is connected).
- Optimise-existing-page flow.
- **Exit criteria:** an AI output that mentions a number not in the evidence is rejected in a test. Edits to a real page are shown as a diff and approved one by one.

## Phase 4 · Google integrations & reporting (≈ 2 weeks)
- Google OAuth (PKCE, encrypted tokens), GSC Search Analytics sync, GA4 runReport sync, metric snapshots.
- Report builder: delta table → Reporting agent → PDF (WeasyPrint) → approval → email; monthly schedules.
- **Exit criteria:** a report for a real property you own, where every figure matches the GSC and GA4 interfaces for the same range.

## Phase 5 · Lead generation & CRM (≈ 2 weeks)
- Provider adapters: OSM Overpass (free, by default), Google Places (New), CSV import.
- Contact-page email finder (own-site only), prospect mini-audit, transparent score, outreach drafts that cite real issues.
- Approval, send via the user's SMTP or ESP, suppression list, daily cap, unsubscribe link.
- Pipeline board, notes, reminders, CSV export; optional HubSpot sync.
- **Exit criteria:** 50 real leads found in one city and niche, each draft citing only issues that exist on that site (spot-checked by hand), and nothing sent without approval.

## Phase 6 · WordPress fixes, billing, white-label (≈ 2 weeks)
- WordPress connector (app password).
- Fixes for title and meta (Yoast / Rank Math / core fields where available), image alt, internal link replacement, schema block, canonical.
- Snapshot → apply → verify → rollback for each fix.
- Stripe plans, checkout, portal, webhooks, quota enforcement, usage page.
- White-label report branding; admin console.
- **Exit criteria:** on a test WordPress site (local or staging), each fix type is applied, verified and rolled back, with the before and after values stored.

## Phase 7 · Security, performance, deployment (≈ 1–2 weeks)
- OWASP ZAP baseline scan, dependency audit (pip-audit, npm audit), SSRF test suite, rate-limit tests.
- Load test: 10 concurrent crawls and 100 API users (k6).
- Backups plus a restore drill, Sentry, Prometheus dashboards, a runbook.
- Deploy to a VPS (Docker Compose) with HTTPS.
- **Exit criteria:** no high-severity findings open, p95 API time under 300 ms, and a successful restore from backup.

**Total:** about 14–17 weeks.

---

## Testing strategy

| Level | Tool | What |
|---|---|---|
| Unit | pytest | Each audit check against small HTML fixtures (positive + negative); score formulas; URL normalisation; robots parsing; token encryption |
| Agent | pytest + recorded LLM responses | Schema validation, number-grounding validator, retry on invalid output, behaviour when a provider is down |
| Integration | pytest + `respx` (HTTP mocks) | GSC, GA4, PSI, WordPress, Places, Stripe adapters: success, 401, 429, 5xx, pagination |
| Crawler | Local test site served by pytest (fixture server) | Redirect chains, loops, canonicals, sitemaps (index + gz), crawl-delay, robots disallow, JS-only links, SSRF targets (127.0.0.1, 169.254.169.254, DNS rebinding) |
| Tenancy | Automated route sweep | For every route: a foreign-org id → 404; viewer role → 403 on writes |
| API contract | schemathesis against OpenAPI | Fuzzes inputs; no 500s |
| Frontend | Vitest + Testing Library; Playwright E2E | Sign-up → crawl → issue → fix status; content create → approve; lead → draft → approve; light and dark themes; axe accessibility |
| Security | ZAP baseline, pip-audit, npm audit, secret scan (gitleaks) in CI | |
| Performance | k6 | API p95, crawl throughput |
| Data honesty | Snapshot tests | With no integrations connected, every metric widget renders "Not connected", never numbers |

**CI gate:** lint (ruff, eslint), type checks (mypy on new modules, tsc), unit, integration and tenancy tests on every push, and E2E on main.
