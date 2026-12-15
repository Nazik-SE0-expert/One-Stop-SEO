# 02 · Product Requirements Document (PRD)

Product: **One-Stop SEO**, an AI SEO automation platform for agencies, freelancers and businesses
Status: draft for approval · 2026-12-14 · Builds on the existing codebase (FastAPI + Next.js, 14 tables, 39 API routes, 18 workflows)

## 1. Problem and goal
Agencies stitch together separate tools for crawling, content, reporting, local SEO and prospecting. They copy data between them by hand, and the AI tools they use produce numbers nobody can check. **Goal:** one workspace that finds problems, explains them, fixes them (with approval), writes and optimises content, reports real performance and finds new clients. Every figure must be traceable to its source.

## 2. Users
| Persona | Needs | Main modules |
|---|---|---|
| Agency owner | Many clients, white-label reports, new client pipeline | Reports, Leads, Clients, Billing |
| SEO specialist | Deep audit, fix tracking, content briefs | Audit, Content, Keywords, Competitors |
| Freelancer | Cheap all-in-one, quick wins to show clients | Audit, Content, Reports |
| Business owner | Plain-language "what to fix", safe one-click fixes | Overview, Audit, WordPress fixes |
| Org admin | Seats, roles, usage, invoices | Settings, Billing, Admin |

## 3. Non-negotiable product rules
1. **No invented data.** A metric is shown only if it was measured, came from a provider, or the user entered it. Otherwise the UI shows "Not connected" or "Unavailable" with a "Connect" action. Demo data is visibly marked **DEMO**.
2. **Evidence for every claim.** Each issue and recommendation stores its evidence (URL, HTTP response, HTML snippet, provider payload, model plus prompt version) and a data label: `measured`, `provider`, `ai`, `heuristic` or `user`.
3. **Human approval** before any change to a live website, any published content and any message sent.
4. **Tenant isolation.** No query may return another organisation's rows. This is enforced in one place (see the architecture doc) and covered by tests.
5. **No dead controls.** A button either works or is hidden. If it needs credentials, it says which, and links to the Integrations page.
6. **Respect robots.txt, rate limits, API terms and privacy and anti-spam law** (GDPR, CAN-SPAM, PECR). No bulk unsolicited sending.

## 4. Scope by module (functional requirements)

### M1 · AI Website Auditor
- **FR1.1 Inputs:** URL, country, crawl depth, max URLs (capped by plan), JS rendering on or off, optional GSC property.
- **FR1.2 Discovery:** robots.txt (including crawl-delay), sitemap and sitemap index (recursive, gz), links found while crawling, URL normalisation, duplicate URLs skipped, redirects followed with the chain recorded, canonical recorded, pagination (`rel=next/prev`, `?page=`).
- **FR1.3 Safety:** SSRF guard (block private, loopback and link-local IPs after every DNS resolve and redirect), per-host concurrency of 2 by default, honour crawl-delay and `Retry-After`, a recognisable user-agent.
- **FR1.4 Checks:** the full list in the brief (status, chains, broken internal and external links, title, meta, H1/H2, alt, image size, canonical, noindex, schema presence and validity, orphans, thin or duplicate content using shingles and simhash, HTTPS and mixed content, viewport, CWV via PSI and CrUX, sitemap against indexability conflicts).
- **FR1.5 Issue record:** name, URL, severity (critical, high, medium, low), explanation, SEO impact, fix, `auto_fix_available`, `fix_status` (open, ignored, in progress, fixed, verified), evidence, first and last seen.
- **FR1.6 UI:** health score (formula published in-app), issue groups, a filterable table with pagination, per-URL page view, comparison with the previous crawl (new, fixed, persisting), CSV export.
- **FR1.7 Recrawl verification:** "Verify fix" re-fetches only that URL.

### M2 · Automated SEO Reporting
- **FR2.1 Integrations:** GSC (Search Analytics API), GA4 Data API, PSI and CrUX, rank provider (DataForSEO or Serper, bring your own key), backlink provider (optional).
- **FR2.2 Metrics:** clicks, impressions, CTR, position, sessions, conversions (GA4 key events), landing pages, queries, country, device. Period comparison: month over month, year over year, or a custom range.
- **FR2.3 AI narrative:** the Reporting agent receives *only* the computed deltas table. It must cite each number it uses, and the validator rejects any number that is not in that table.
- **FR2.4 PDF:** logo, client block, charts, audit progress, top issues, AI insights, next-month plan. White-label on Agency plans.
- **FR2.5 Schedule:** monthly cron → draft report → approval → email to the recipients on the list. Every send is logged.

### M3 · AI Content Optimisation
- **FR3.1 Inputs:** keyword, URL (optional, for existing pages), country, language, intent, page type, audience.
- **FR3.2 Research:** SERP top 10, crawl of the competitor pages, entities and related terms, PAA and autocomplete questions, intent classification. *(Already built; to be extended with language and page type.)*
- **FR3.3 Analysis:** missing topics, content gaps, cannibalisation (via GSC queries → several of our URLs, or by crawl title and H1 similarity when GSC is not connected), outline (H1/H2/H3), FAQs, title and meta options, internal links, alt-text suggestions.
- **FR3.4 Editor:** rich editor with a live panel showing word count (against the SERP median as a *range*), entity coverage, heading tree, completeness, readability, link suggestions and fact markers. Score breakdown is visible; no keyword-density target.
- **FR3.5 Optimise existing:** pull the page (or the WordPress post), propose edits, side-by-side diff, accept edits one by one, revision history.
- **FR3.6 Publish:** approve → WordPress REST (draft or publish) → verify the live URL → log.

### M4 · Lead Generation & CRM
- **FR4.1 Search:** country, city, niche, size (when the provider has it), has a website or not, custom criteria.
- **FR4.2 Sources (permitted only):** Google Places API (New), OpenStreetMap Overpass (free, ODbL attribution), Foursquare Places, Yelp Fusion (where its terms allow storage), plus CSV import. We do not scrape Google Maps HTML or LinkedIn.
- **FR4.3 Enrichment:** public business email from the business's *own website* contact page only; rate-limited; source recorded.
- **FR4.4 Prospect audit:** a light crawl (≤ 25 URLs) plus PSI, giving technical issues, metadata, speed, location pages, local signals and conversion signals (CTA, phone link, form).
- **FR4.5 Lead score (transparent, 0–100):** opportunity 40 (issue severity), fit 25 (niche and location match), reachability 15 (email or phone found), business signals 20 (reviews count, has website). Weights are editable and shown per lead.
- **FR4.6 Outreach:** a draft that cites ≤ 3 real issues with evidence links. Approval required. Sent one at a time via the user's own mailbox or ESP. Opt-out link, sender identity and postal address included. Suppression list enforced. Daily send cap.
- **FR4.7 CRM:** pipeline board, statuses, notes, follow-up reminders, CSV export, optional HubSpot / Pipedrive sync.

### Cross-cutting
- **Agents** (8 named in the brief): see the architecture doc §4.
- **SaaS:** organisations, members, roles (owner, admin, member, client-viewer), projects → sites, clients, plans, usage metering, Stripe billing, admin console, audit log.
- **WordPress fixes:** connect with an application password → list fixable issues → approve each → snapshot → apply → verify → roll back.

## 5. Non-functional requirements
| Area | Target |
|---|---|
| Crawl throughput | ≥ 5 URLs/s per project with polite per-host limits; a 10k-URL crawl in under 45 minutes |
| API latency | p95 < 300 ms for reads |
| Availability | 99.5% (single region at launch) |
| Security | OWASP ASVS L2; OAuth tokens encrypted at rest (AES-GCM, key from env/KMS) |
| Privacy | Data export and deletion per org; lead data retention of 12 months, configurable |
| Accessibility | WCAG 2.2 AA |
| Observability | Structured logs, request ids, Sentry, Prometheus metrics, job dashboards |

## 6. Out of scope for v1
Our own backlink index (we use a provider), a browser extension, a native mobile app, social media scheduling, and sending WhatsApp messages (drafts only, as today).

## 7. Success metrics (measured after launch, not promised)
Activation (first audit within 10 minutes of sign-up), share of issues moved to *fixed*, number of reports sent per month, lead-to-reply rate, paid conversion, churn.

## 8. Decisions needed from you
See [00-README.md](00-README.md) §"Decisions needed".
