# One-Stop SEO: SaaS platform plan

Status: **approved 2026-12-14**. Phase 0 in progress.

Decisions taken by the owner (2026-12-14):
- Keep the **current dashboard design**; the design-system doc only guides new screens.
- Prefer **free APIs** everywhere. Groq is the default writer, OpenStreetMap is the first lead source, and paid providers stay optional (bring your own key).
- Keep SQLite on the dev PC; the code stays Postgres-ready.

**Phase 0 done so far:**
- workspaces (organisations) with roles owner / admin / member / client-viewer
- tenant isolation enforced in one place and tested on every route
- versioned migrations
- Team & Workspaces page

| # | Document | Contents |
|---|---|---|
| 01 | [Competitor research](01-competitor-research.md) | 8 products, feature matrix, patterns, positioning, pricing idea |
| 02 | [Product requirements](02-product-requirements.md) | Personas, rules, functional requirements for the 4 modules, NFRs |
| 03 | [Architecture](03-architecture.md) | Stack, components, agent contract, tenancy, security, integrations |
| 04 | [Database schema](04-database-schema.md) | All tables (existing + new), migration plan |
| 05 | [API specification](05-api-spec.md) | v1 routes per module, auth, errors, async jobs |
| 06 | [Design system](06-design-system.md) | Tokens, layout, components, states, key screens |
| 07 | [Milestones & testing](07-milestones-and-testing.md) | Phases 0–7 with exit criteria; test strategy |

## Starting point
This plan extends the existing app rather than replacing it. Already built and tested: the crawler with 66 checks, PageSpeed, keyword, competitor and local tools, the agent orchestrator with approvals and rollback, the long-form content writer and the multi-provider LLM layer.

The big gaps are:
- organisations, roles and billing
- Postgres, Redis and Celery for production
- Google Search Console / GA4 reporting and PDF reports
- the lead-generation module
- WordPress fixes
- the new app shell and design system

## Decisions needed before Phase 0
1. **Scope vs FYP deadline.** The full plan is about 14–17 weeks. If the FYP has an earlier deadline, which phases count for the submission?
2. **Production stack.** Postgres + Redis + Celery need Docker or a server, and this PC can't run them. Options: a cheap VPS, free hosted tiers (for example Neon Postgres and Upstash Redis), or keep SQLite + threads for the FYP and use Docker only at deployment.
3. **Default AI provider.** Keep Groq (free) as the default with OpenAI/Claude as options, or make OpenAI the default as the brief prefers (paid per token)?
4. **Lead data source.** OSM Overpass (free; patchy coverage of emails and phones) and/or Google Places API (better data; free monthly usage, then billed).
5. **Brand.** Keep the name "One-Stop SEO", or choose a new product name for the commercial version.
6. **Pricing** in 01 §5 is only a starting idea; confirm it or change it.
