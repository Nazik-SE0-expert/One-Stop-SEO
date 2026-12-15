# Project audit: One-Stop SEO (before the repair round)

Date: 2026-12-15. How this was audited:

- **Code:** read the backend (FastAPI, 30 services, 20 agents, 5 routers) and the frontend (Next.js, 26 pages).
- **Tests:** ran the 126 automated tests; all pass.
- **Browser sweep:** opened every page with a headless browser as two users:
  - an existing user with a demo project;
  - a brand-new user with no projects.

  The sweep recorded page errors, console errors and failed API calls, and took screenshots. The script is `shots/sweep.js` in the session scratchpad.
- **Dummy data:** searched the codebase for mock data, `Math.random`, lorem ipsum, fake fallbacks and invented marketing claims.

## Summary

| Finding | Result |
|---|---|
| Dummy / random data | **None found.** No `Math.random`, mock arrays, lorem ipsum or invented stats. Missing data already shows "unavailable". |
| Page errors, console errors, failed API calls | **None** on all 19 pages |
| Biggest usability problem | **Every module is locked behind "Create a project first".** A new user sees no input form at all, only a link to a form asking for Project name, Business name, niche… Once a project exists, a "Project" selector sits on top of every module. |
| Biggest functional problems | Design Suggester designs without research; Content Writer has no live editor and no term ranges; no Research Library; no audit A/B flow; GBP has no Google connection |

## Module by module

Legend: ✅ works · 🟡 partial · ❌ broken / missing · 🧩 UI only

| Module | State | What works | What is wrong |
|---|---|---|---|
| Dashboard | 🟡 | Real counts (projects, approvals, runs) | No visual workflow of agents; no live task view; plain look |
| Keyword Research | 🟡 | Real free research: 54 live Autocomplete queries, DuckDuckGo SERP, Trends, clustering, topical map, content gaps, CSV | **Bug:** the seed keyword is pre-filled with the *project name* ("group-desert-safari-dubai"), not the keyword. Needs a project. No intent / local / long-tail / question filter buttons, no "send to Content Writer", no "map to page". A stale saved error ("Trends: DLL blocked") is still shown from an old run; Trends itself works now (tested live). |
| Content Writer | 🟡 | Real SERP (Google/Bing/Yahoo when configured, free fallbacks), crawls competitor pages, People Also Ask, autocomplete questions, LLM answers, site pages for internal links, long sectioned writing, measured originality, exports (HTML/MD/DOCX), social posts | Related terms come from autocomplete, **not from competitor text**: no recommended usage ranges. Entities need a paid Google NL key. Competitors can't be excluded. No outline review before writing. Scores refresh only on "Save and re-check", not live. No PDF export. No version history. |
| Website Audit | 🟡 | Real crawl (robots.txt, sitemap, rate limit, SSRF guard), 70+ checks, cannibalisation, near-duplicates, stuffing, link suggestions, AI-crawler access, CSV | No PDF of the audit. No "Option A / Option B" step. No Quick Wins. No include/exclude patterns. No live site graph. Issues are listed but the next step (fix it yourself / fix it for me) isn't guided. |
| WordPress connection | 🟡 | Application Password, HTTPS check, encrypted storage, approval → apply → verify → rollback (tested against a fake WordPress) | Not tested on a live site. When a host **strips the Authorization header** (a common cause of "it doesn't log in") the user only sees a generic 401. Admin/editor capability isn't checked. No guide to create an Application Password. No helper when SEO meta fields can't be written through REST. |
| Website Design Suggester | ❌ (as the brief means it) | Extracts colours and fonts from static HTML/CSS; contrast checks | **Generates designs even when the reference site couldn't be read** (seen in the demo project: "timed out", then 3 AI concepts). Static HTML misses JavaScript-applied styles. No competitor research, no synthesis, no screenshots. Previews are single-page blocks of colour without images. No tablet view, no code view, no ZIP. |
| AI Visibility | ✅ / 🟡 | Several runs per engine, rates per engine and question, share of voice, citations, "why not visible", history | No suggested questions. No ordered action plan. No trend chart over time. |
| Local SEO | 🟡 | NAP consistency, LocalBusiness schema, location pages, OSM competitors, drafts | Combined with GBP on one page. No citation/directory list. No local keyword hand-off. |
| Google Business Profile | 🧩 / 🟡 | Checklist audit of details the user types in | **No Google connection at all.** The brief requires official OAuth + Business Profile APIs where access is granted, and a clearly labelled public mode otherwise. |
| Leads & CRM | ✅ | OSM discovery, website audit score, pipeline, outreach via approval | Not in the brief's 10 names; kept under "More tools" |
| Competitors, Backlinks, On-page, Team | ✅ | Working | Moved under "More tools" so the main menu matches the brief |
| Research history | ❌ | Results are stored per project (Reports page lists them) | No library across modules, rename, remove, re-run or per-module "recent", and no Keep / Remove / New Research actions |
| Settings & System Status | ❌ | `/api/status` exists | No page showing every source with a live green/red status and the reason |
| Background jobs | 🟡 | DB-persisted tasks, resume after a restart, Retry for content | Progress (stage, step counts) only for content jobs; Retry only for content |

## What needs what

**Backend implementation**
- A competitor term engine (n-grams, document frequency, usage ranges, structure benchmarks), free entity detection with Wikidata linking, and live draft scoring.
- Rendered-page design analysis (a real browser), competitor discovery for design, design synthesis.
- Research Library API, System Status checks, generic job progress and Retry for every workflow.
- Audit PDF / fix checklist; WordPress diagnostics, capability check and companion plugin.
- Google OAuth (Business Profile and Search Console), with a public audit mode.

**Database changes**
- `tasks.title` (rename in the library).
- `tasks.updated_at` / progress fields (stage, done, total) for every job.
- Google OAuth tokens in the existing encrypted `integrations` table (no new table).

**Redesign**
- Module layout: input card → live progress → results → action bar.
- Sidebar with the brief's 10 names.
- Workspace selection moved out of the modules.
- Design Suggester rebuilt around research.
- Dashboard with a live agent workflow diagram.
