# 01 · Competitor research and feature matrix

Status: draft for approval · Prepared 2026-12-14

Prices were checked on 2026-12-14 using web search. They come from official pricing pages where those were indexed, and from reviews otherwise. Vendors change their plans often, so check each price before quoting it in a report.

This document studies the eight products for their **features and workflows only**. We copy no branding, layout, wording, screenshots or code. Our metric names are our own; for example, we say "Health score" rather than any vendor's trademarked score name.

---

## 1. What each product is best at

| Product | Core job | Where it is strongest | Where users struggle | Price (entry → top, per month) |
|---|---|---|---|---|
| **Semrush** | All-in-one marketing suite | Huge keyword and backlink database, position tracking, Site Audit with themed issue groups, toolkits per job | Expensive, add-on seats, overwhelming navigation; AI visibility sold as a separate "Semrush One" bundle | Pro ≈ $139.95, Guru ≈ $249.95, Business ≈ $499.95 (monthly billing); each extra user $45–100 |
| **Ahrefs** | Backlinks + keywords | Best-known link index, Site Explorer overview, Content Explorer, clean charts | Credit/usage limits, high price, weak reporting for clients | Lite $129, Standard $249, Advanced $449, Enterprise $1,499 |
| **SE Ranking** | Affordable all-in-one for agencies | Good value, rank tracking, white-label, client seats | Smaller data sets; plan names changed in 2026 (reports disagree) | ≈ $65 / $119–129 / $259–279 (Essential / Pro / Business) |
| **Screaming Frog SEO Spider** | Desktop technical crawler | Deepest crawl configuration, JS rendering, custom extraction, exports | Desktop only, no collaboration, no client reports, steep learning curve | Free ≤ 500 URLs; £199 per user per **year** |
| **Surfer SEO** | Content optimisation | Content Editor with live score, term suggestions, SERP-based guidelines, audit of an existing page | Encourages chasing term counts and word counts; API only on top plans | ≈ $79–99 entry, ≈ $175–219 mid, Enterprise custom (sources disagree) |
| **AgencyAnalytics** | Client reporting | 80+ integrations, drag-and-drop dashboards, scheduled white-label PDF reports, unlimited staff | Little native SEO analysis, so agencies still need a separate SEO tool | ≈ $20–25 **per client** |
| **BrightLocal** | Local SEO | Local rank grids, citations, GBP audit, review monitoring | Narrow focus (local only) | Priced per location; entry about $39 |
| **HubSpot** | CRM + marketing automation | Pipelines, contact records, sequences, email consent handling | Expensive at Pro tier; SEO features are basic | Free CRM; Starter ≈ $20 per seat; Pro tiers in the hundreds or more |

---

## 2. Feature matrix

Key: ● strong / native · ◐ partial or add-on · ○ none
**Our column** shows the current state of *One-Stop SEO* (this codebase, 2026-12-14). **Built** means it exists and is tested; **Partial** means part of it exists; **Plan** means it is in this plan.

| Capability | Semrush | Ahrefs | SE Ranking | Screaming Frog | Surfer | AgencyAnalytics | BrightLocal | HubSpot | **One-Stop SEO** |
|---|---|---|---|---|---|---|---|---|---|
| Site crawler (robots, sitemaps, redirects, canonicals) | ● | ● | ● | ● | ○ | ○ | ○ | ○ | **Built** (crawler.py, 66 checks); larger crawls are **Plan** |
| JavaScript rendering | ● | ● | ◐ | ● | ○ | ○ | ○ | ○ | **Plan** (optional Playwright worker) |
| Per-URL issue list with severity + fix | ● | ● | ● | ◐ | ○ | ○ | ◐ | ○ | **Partial**: issue table exists; per-URL fix status and filters are **Plan** |
| Core Web Vitals / PageSpeed | ● | ◐ | ● | ● (API) | ○ | ● (integration) | ○ | ◐ | **Partial** (PSI for the start page) → all key templates is **Plan** |
| Keyword research | ● | ● | ● | ○ | ◐ | ○ | ◐ | ◐ | **Built** (free sources + optional DataForSEO) |
| Rank tracking | ● | ● | ● | ○ | ◐ | ● (integration) | ● | ○ | **Partial** (local grid); daily tracking is **Plan** |
| Backlinks | ● | ● | ● | ○ | ○ | ◐ | ◐ | ○ | **Partial** (prospects; index via provider) |
| Competitor gap | ● | ● | ● | ○ | ◐ | ○ | ◐ | ○ | **Built** |
| Content editor with live score | ◐ | ◐ | ● | ○ | ● | ○ | ○ | ◐ | **Partial** (writer + checks); live editor is **Plan** |
| Long-form AI writing | ◐ | ◐ | ◐ | ○ | ● | ○ | ○ | ◐ | **Built** (6–7k words in about 1.5–2.5 min with Groq, measured) |
| AI search / LLM visibility | ◐ (paid bundle) | ◐ | ◐ | ○ | ◐ (add-on) | ○ | ○ | ○ | **Partial** (GEO readiness; live answer tracking is **Plan**) |
| Search Console + GA4 reporting | ◐ | ◐ | ● | ◐ (API) | ◐ | ● | ◐ | ● | **Plan** (phase 4) |
| White-label PDF reports, scheduled email | ◐ | ○ | ● | ○ | ○ | ● | ● | ◐ | **Partial** (report page); PDF + schedule is **Plan** |
| Local SEO (grid, GBP, local keywords) | ◐ | ○ | ◐ | ○ | ○ | ◐ | ● | ○ | **Built** (grid + local keyword tool) |
| Lead discovery + prospect audit | ○ | ○ | ◐ (lead gen widget) | ○ | ○ | ○ | ◐ | ◐ | **Plan** (phase 5) — this is the gap in the market |
| CRM pipeline + outreach drafts | ○ | ○ | ○ | ○ | ○ | ○ | ○ | ● | **Partial** (contacts, consent, unsubscribe); pipeline is **Plan** |
| Approve-then-apply site fixes with rollback | ○ | ○ | ○ | ○ | ○ | ○ | ○ | ○ | **Partial** (approvals + rollback for generated pages); WordPress is **Plan** |
| Multi-tenant orgs, roles, billing | ● | ● | ● | ○ | ● | ● | ● | ● | **Plan** (today: one user per account) |
| Evidence + data label on every number | ○ | ○ | ○ | ◐ | ○ | ○ | ○ | ○ | **Built** (measured / provider / AI / rule-based) |

---

## 3. Patterns worth learning (functional, not visual)

1. **Overview → drill-down.** Every leader opens with a small set of headline numbers, a trend chart and "top issues", and each number links to a filtered table. *We adopt the pattern: one page per project, and every tile is a link.*
2. **Issues grouped by theme, then by URL.** The crawler tools group issues (Crawlability, HTTPS, Performance, Linking, Markup…) and let you open the list of affected URLs. *We add what they lack: the evidence snippet, an "Auto-fix available" badge and a fix status per URL.*
3. **Toolkits by job, not by feature.** Semrush and SE Ranking organise their navigation around jobs (SEO, Content, Local, Reports). *Our 13-item sidebar follows this.*
4. **The content editor shows the score while you type.** *Our score is built from checks people can understand (intent match, coverage of entities found in the SERP, FAQs, facts, links, readability). It never comes from "use term X 7 times", and word count is only a guide taken from the median of the SERP.*
5. **Per-client reporting with a scheduler** (AgencyAnalytics). *Reports are made from real connected data only. Any section without data is left out of the report; it is never estimated.*
6. **Local rank grid** (BrightLocal and others). *Already built with our own metric names.*
7. **CRM pipeline stages + tasks** (HubSpot). *We keep a minimal pipeline focused on SEO prospects: New → Audited → Contacted → Replied → Proposal → Won/Lost.*

## 4. Where we can win (positioning)

| Gap in the market | Our answer |
|---|---|
| Agencies pay for 3–5 tools (audit, content, reporting, CRM, local) | One workspace with shared data: an audit finding becomes a content brief, a report line and an outreach email |
| AI tools invent numbers and issues | Every figure carries a data label and a stored source. An issue the evidence does not support is never shown |
| Optimisers push keyword stuffing and word counts | Coverage of intent and entities, fact-check markers, no-stuffing checks |
| Nobody turns a prospect's real audit into an outreach email | Lead module: discover the business → audit its site → score it → draft an email that cites the real issues → a human approves it |
| Fixes are manual | WordPress connector: approve one fix → snapshot → apply → verify → roll back |
| Price | Free core (crawler, checks, free data sources, free or local LLM). Paid data (DataForSEO, Serper, Surfer) is optional, bring your own key |

## 5. Proposed pricing (to validate; not live)

| Plan | Price idea | Limits |
|---|---|---|
| Free | $0 | 1 project, 500 URLs per crawl, 5 articles per month, our free data sources |
| Freelancer | $29 | 5 projects, 5k URLs per crawl, GSC/GA4 reports, 50 leads per month |
| Agency | $79 | 25 projects, 25k URLs, white-label, 5 seats, WordPress fixes, 500 leads per month |
| Agency Plus | $199 | 100 projects, 100k URLs, 15 seats, API access |

These prices undercut the entry plans of Semrush, Ahrefs and Surfer and sit near SE Ranking. **Our running cost has to be measured before any price is published.**

## Sources (checked 2026-12-14)
- Semrush: [seo.com](https://www.seo.com/blog/semrush-pricing/), [Backlinko](https://backlinko.com/semrush-pricing)
- Ahrefs: [ahrefs.com/pricing](https://ahrefs.com/en/pricing), [TechRadar](https://www.techradar.com/reviews/ahrefs)
- SE Ranking: [TrustRadius](https://www.trustradius.com/products/se-ranking/pricing), [TechRadar](https://www.techradar.com/pro/software-services/se-ranking)
- Screaming Frog: [official licence page](https://www.screamingfrog.co.uk/seo-spider/pricing/)
- Surfer: [eesel.ai](https://eesel.ai/blog/surfer-seo-pricing), [PricingSaaS](https://pricingsaas.com/companies/surferseo)
- AgencyAnalytics: [official pricing](https://agencyanalytics.com/pricing); BrightLocal: [Capterra](https://capterra.com/p/182621/BrightLocal/pricing)
- HubSpot: from the vendor's public pricing page, not re-checked this session; check it before quoting
