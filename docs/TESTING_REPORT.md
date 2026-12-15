# Testing report: One-Stop SEO

Date: 2026-12-15. Platform: Windows 11 Pro, Python 3.15, Node 24, SQLite.

The app was tested in three ways:

1. **Automated tests** (pytest): 126 tests.
2. **Live checks against real websites and free services**, after each milestone.
3. **Browser checks** (Puppeteer): every new page was opened in a real browser, checked for its main elements and for script errors, and screenshot-reviewed.

The rule throughout: no invented numbers. When a source can't be reached, the app shows "unavailable" or "not checked". The tests check this behaviour as well as the happy path.

## 1. Automated tests

Run with `cd backend; .venv\Scripts\python.exe -m pytest -q`. Result on 2026-12-15: **126 passed in about 28 s.**

The tests need no API keys and no internet:

- They use their own temporary SQLite database.
- They crawl a small local test website with known, seeded issues.
- They replace every outside service with a fake: LLMs, DuckDuckGo, Google Autocomplete, Trends, OpenStreetMap, geocoding and WordPress.

| Test file | Tests | What it covers |
|---|---|---|
| test_api.py | 9 | Register, login, projects, workflows, permissions |
| test_orgs_tenancy.py | 4 | Workspaces and roles; a sweep of **every** API route checking that one user can't read another's data |
| test_audit.py | 2 | Website audit on the seeded site: precision 1.00, recall 1.00 |
| test_site_analysis.py | 7 | Duplicates, cannibalisation, keyword stuffing, internal links, AI crawler rules |
| test_agents_ai.py | 7 | AI agents with a fake model: output validation, invalid output handling |
| test_new_agents.py | 8 | Orchestrator, monitoring, backlink checker |
| test_content_pipeline.py | 26 | Research, brief, writing, quality and code checks, exports |
| test_longform_and_free_sources.py | 11 | Long articles, free writers, interrupted-job handling, Retry |
| test_content_export_social.py | 4 | DOCX/HTML export, social drafts |
| test_insights.py | 9 | Keyword explorer, local keywords, competitor gap, rank grid |
| test_keyword_free.py | 5 | Free keyword sources, the KD estimate and its "est." label |
| test_ai_visibility.py | 7 | Brand/domain matching, rates by engine and question, "why not visible" |
| test_local_seo.py | 7 | Phone/NAP consistency, LocalBusiness schema, OpenStreetMap parsing, Business Profile audit |
| test_wordpress.py | 6 | WordPress changes through a fake WordPress, approval, verification by reading back, rollback, SSRF guard |
| test_design.py | 4 | Style extraction, colour contrast (WCAG), originality check |
| test_leads.py | 2 | Lead audit scoring, "not checked" on blocked sites, outreach approval, do-not-contact |
| test_extras.py | 4 | PDF report, llms.txt, robots.txt, content calendar (CSV/ICS), bulk content queue |
| test_resume.py | 2 | Interrupted jobs continue after their last completed step, only once |
| test_deploy.py | 2 | Schema compiles for PostgreSQL; compose/CI files parse; `.env` excluded from images |

### Audit accuracy

The seeded test site contains a known list of deliberate problems: missing titles, duplicate titles, broken links, missing alt text, missing canonical and others.

`test_audit.py` checks two things:
- the audit finds every seeded problem (recall 1.00);
- it reports no problem that wasn't seeded (precision 1.00).

## 2. Live checks (real data)

Each milestone was also run against real public websites and free services. The figures below are from those runs.

| Module | Live check | Result |
|---|---|---|
| Website audit | Demo project (desertelitesafaris.com), 25 pages | 25 crawled (24 OK) in 143 s; 73 checks; 77 issues. robots.txt respected. |
| AI-search readiness | Same site | Readiness score 100% (share of the weighted readiness checks passed, a project-defined measure, not a ranking metric) |
| AI visibility | 3 questions × engines, Groq model | 18 answers in 15 s. The brand was named in 0. Competitors were named in 10 answers each. Not in the DuckDuckGo top 10 for any question. |
| Keyword research | Free sources (Autocomplete, DuckDuckGo, Trends) | 347 keywords. KD estimates shown only where the live SERP allowed one (8 rows). Volume shown as "unavailable" without a provider key. |
| Local SEO | Re-crawl of 40 pages | 2 phone numbers across 39 pages; no address in the schema; Abu Dhabi and Hatta location pages missing; Business Profile checklist score 61 |
| Local competitors | OpenStreetMap Overpass | Found 2 safari operators on one run; another run got HTTP 502 and showed "unavailable" |
| WordPress | Real site, read-only | Detected as WordPress; page slug mapped to its post ID. Writes were tested only against the fake WordPress, because no credentials were given. |
| Design suggester | Reference site | 3 concepts in 15 s. Reference colours and the Barlow font were detected. Colours were shifted away from the reference, and text contrast was raised to at least 4.5:1. |
| Leads | "dentist", Dubai | 5 leads in 110 s. 3 audited. 1 site returned 403 and 1 timed out; both were marked "not checked", not scored. The outreach draft listed only measured issues. |
| Reports | PDF for the demo project | 4 pages, 49 KB; text extraction confirmed every section |
| Generators | robots.txt / llms.txt for the demo site | WordPress detected, AI training bots blocked on request, search bots allowed, sitemap linked |
| Content calendar | Demo project | 8 new topics; 34 skipped as already covered by existing pages |

## 3. Browser checks

A Puppeteer script opened each new page with a real login and checked its key elements and the browser console:

| Pages | Result |
|---|---|
| /geo, /keywords, /local-seo, /wordpress, /design, /leads, /content, /reports | All elements present, **no page errors** |

## 4. Security checks

| Check | How it is checked | Result |
|---|---|---|
| One user can't reach another user's data | Tenancy sweep over every route (test_orgs_tenancy.py) | Pass |
| Crawler can't be pointed at localhost / private IPs (SSRF) | test_wordpress.py::test_crawler_blocks_private_addresses | Pass |
| WordPress Application Passwords stored encrypted | Fernet, tested in test_wordpress.py | Pass |
| Approval before any website or message change | WordPress and outreach tests | Pass |
| Secrets never in git or Docker images | `.gitignore`, `.dockerignore`, test_deploy.py | Pass |

## 5. Not tested, and known limits

- **Docker Compose and CI have not been run.** Docker isn't available on the development PC. The PostgreSQL schema was compiled but not run against a live PostgreSQL server.
- **WordPress writes were not tested on a live site** (no credentials). The fake WordPress follows the real REST API.
- **OpenStreetMap's Overpass API is often busy** (HTTP 429/502). The app retries on mirrors, then shows "unavailable".
- **AI answers vary between runs.** This is why visibility is reported as a rate over several runs, never as a single yes or no.
- **The demo site audit reports 39 broken internal links (high severity).** This was not investigated by hand. It may be a real problem on the site or a crawler false positive.
- **Keyword volume and difficulty** need a paid provider (DataForSEO). Without one they show "unavailable", and only labelled free estimates are shown.
