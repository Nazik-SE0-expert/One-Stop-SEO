# Project status (repair round)

Live status of every module during the repair round. History of earlier milestones: [PROGRESS.md](PROGRESS.md). Audit: [PROJECT_AUDIT.md](PROJECT_AUDIT.md). Plan: [IMPLEMENTATION_ROADMAP.md](IMPLEMENTATION_ROADMAP.md).

A module is marked **verified** only after it was run with a real input in the browser and real output appeared.

| Step | Status | Verified how |
|---|---|---|
| Audit (PROJECT_AUDIT.md) | done | Code read, 126 tests, browser sweep of 19 pages as two users |
| R1 Foundations | **done** | Browser: a brand-new user opens Keyword Research, Content Writer, Website Audit and Design with no project form. The Library shows 62 real past runs; the Open view shows a run's saved document; no page errors. 4 new backend tests. |
| R2 Content Writer | **done** | Browser, real draft ("group desert safari dubai", 5 readable top pages): live score 73 vs competitor average 45; excluding a competitor recalculates terms and target, re-including restores them; cutting the text drops the score to 33. Outline review shows the real 9-section outline. No page errors, desktop and mobile. 134 backend tests (5 new). |
| R3 Keyword Research | **done** (Search Console moves to R7) | Browser, owner's real results (347 keywords): saved a keyword, mapped it to one of the 39 crawled site pages, reloaded (list and mapping came back from the server), opened "Write content" (Content Writer prefilled). Test keywords removed afterwards. 136 backend tests (2 new). |
| R4 Website Audit + WordPress | **done** (live WordPress site not available to test) | Browser, as a brand-new user with no project: typed desertelitesafaris.com, started the audit, watched real progress (robots/sitemap → 2…19 of 20 pages → link checks) with the graph growing, then results: 20 pages, 287 links, 59 issues, 6 quick wins, Options A/B. 140 backend tests (6 new). |
| R4b Audit on any site + all sections re-tested | **done** | Crawler run on 22 real sites, 9 sections run through the live API on 6 sites (before and after the fixes), real audits in the browser on 4 sites, every page opened for errors. Details below. 149 backend tests (9 new). |
| R5 Design Suggester | to do | |
| R6 AI Visibility | to do | |
| R7 Local SEO + GBP | **part done**: live Local SEO audit (2026-12-16), research engine v2 (2026-12-17); Google Business Profile API still to do | Live audits in the browser of 2 real businesses (Dubai tour operator, Lahore hospital): 120-130 s each, PDF downloaded (48 KB, 57 KB), mobile without horizontal scroll, no page errors. 173 backend tests (5 new). Details below. |
| Client Hunter (new, 2026-12-17) | **done**: Maps lead hunting + WhatsApp outreach with approval | Live: 4 commands run through the real API and browser (Chicago movers, Dubai restaurants with poor-SEO sites: 272 examined / 31 websites checked, Lahore electricians, Karachi dentists); plan -> approve -> pause -> resume -> finished; every tab, lead drawer, outreach approval and "Open in WhatsApp" link, Excel/CSV export, mobile without scroll, no page errors. 9 new backend tests. Details below. |
| R8 Visual polish | to do | |
| R9 E2E tests + docs | to do | |

## R1 details (2026-12-15)
- **No project form in modules.** Modules open on the active site/client (sidebar "Working on"). A user with none gets "My research" created automatically (`POST /api/projects/default`). A run's own inputs (website, country, keyword...) override the project's for that run only (`ProjectView`); the project itself is untouched.
- **Sidebar:** the 10 modules with the brief's names; all other working tools under "More tools" (nothing removed).
- **Research Library** (`/library`, `routers/library.py`):
  - every workflow run, grouped by module, with search;
  - Open (the saved document plus inputs and agent steps), Rename, PDF / HTML / JSON downloads built from the run's stored results, Continue in module, Run again (as a new record), Keep, Remove (with confirmation; only that run).
  - A run whose approved change was applied to a website can't be removed, because rollback needs its history.
- **Recent in this module** (last 5, with live progress) under every module, and an action bar component (Keep / Remove / Export PDF / JSON / New research).
- **Settings & Integrations** (`/settings`) with a live System Status:
  - free sources are called on the spot; paid ones are never called;
  - each row shows working / failing / not set up, the reason and what it is used for.
- **Checkpoints:** every workflow stores its current step (`tasks.progress`, migration 3). Any agent can report live progress (`ctx.progress`).
- **Bugs fixed:**
  - Keyword Research pre-filled the seed with a URL slug ("group-desert-safari-dubai"), which is now turned into words.
  - The library pop-up was off-screen: the page animation used a transform, now opacity only, and the pop-up renders in a portal.
- **Google Business Profile** has its own page (the existing checklist audit for now; Google sign-in comes in R7).

## R2 details (2026-12-15)
- **Competitor NLP (measured, free):**
  - Every content run reads the top pages' text and finds 1-3-word phrases that at least 30% of them use (minimum 2 pages).
  - Phrases never cross punctuation.
  - Each phrase gets a usage range: the 25th-75th percentile of uses per page, scaled to the target length.
  - Also measured: structure benchmarks (words, H2, H3, lists, tables) and recurring names (heuristic).
  - Recurring names are linked to Wikidata where they match.
  - Pages with under 150 words of extracted text are not used and are shown as such with the reason.
- **Optimisation editor** (`/content/editor?approval=ID`, opened from every draft card):
  - **Editing:** a Markdown editor with a toolbar, title tag and meta fields.
  - **Live scoring:** a score panel re-scored 0.7 s after typing stops (about 70 ms per check).
  - **Content Score** = 60% SEO part + 40% AI-search part. Every check shows its weight, value and how it is measured.
  - **Competitor comparison:** the same score is computed for each competitor page, giving a competitor average and a target of average + 5.
  - **Tabs:**
    - Terms: colour legend; click a term to find it in the text.
    - Entities.
    - Structure against the top pages' ranges.
    - Questions: real searcher questions, insertable as H3.
    - Topics.
    - Competitors: untick to exclude; the choice is saved.
    - Internal links: insert at the cursor.
    - Alerts: over-use, keyword stuffing, repeated sentences and openings.
  - **Saving:** Save keeps the previous text as a version (last 20); versions can be restored.
  - **Export:** PDF, Word, HTML or Markdown.
  - **Auto-Optimize** (needs a free AI key) writes short additions for missing terms, questions and entities, using only facts in the crawled pages. It inserts them under existing headings and saves a version first.
- **Brief → outline review → write:**
  - Under "Research and outline review" the researched outline can be edited: H1, H2/H3 add, rename, reorder and remove, and FAQ questions, with unused searcher questions offered as one-click additions.
  - "Write the article from this outline" starts a new run with the same settings. It reuses the reviewed research (no new search or crawl), and the writer follows the outline exactly (`POST /api/content/write-from-outline`).
- **Draft cards:** PDF download added; link to the optimisation editor.
- **Bugs fixed:**
  - A competitor exclusion was saved only on a cache miss, so returning to an earlier set was lost.
  - The AI plan catalogue crashed on the new structured input type.
- **Not verified live:** Auto-Optimize and "write from outline" ran only in automated tests (with a stubbed model / no model), not with a live AI run in the browser, so no extra drafts were created in the project.
- **Limits:**
  - The score is this project's own measure, not Google's.
  - No spaCy: entities are heuristic (capitalised names on 2+ pages), not a trained NER model (D4).
  - Pages that block fetching or render with JavaScript cannot be read.

## R3 details (2026-12-15)
- **Saved keyword list per site:**
  - Stored on the server (`saved_keywords` table, `/api/projects/{id}/saved-keywords`), not just in one browser.
  - Keywords saved earlier in a browser are moved up once.
  - Duplicates are skipped; missing figures stay missing.
- **Map to pages:** each saved keyword can be given the page it targets. The pages offered are the HTML pages from the latest Website Audit crawl (`/site-urls`), or you can type a URL. The mapping is included in the CSV.
- **Hand-off actions:**
  - Per keyword and for the list: Write content (Content Writer opens with the keyword), Check in AI answers (AI Visibility opens with the keywords as questions), Local rankings grid, Copy.
  - Nothing runs until the user starts it.
- **Honest gaps:**
  - Missing volume reads "Data unavailable" with the reason (no free volume source).
  - The list view now shows the free difficulty estimate as "29*" with its evidence, instead of n/a. It is labelled as an estimate, not a vendor KD.
- **Already there before R3:** filters (intent, long-tail, low competition, local, questions, volume, KD, cluster), clusters, topical map, content gaps and striking distance (with a domain), CSV everywhere.
- **Not done:** Search Console data. It needs the same Google OAuth client as the Business Profile, so it is built with R7.

## R4 details (2026-12-15)
- **Any site, no project form:**
  - The audit card takes the website, max pages, "only crawl URLs containing", "skip URLs containing" (`*` wildcards), an extra sitemap URL, and an optional PageSpeed run.
  - Before this, a user without a project URL could not audit at all.
- **Live crawl:**
  - The crawler reports every fetched page. The card shows the real stage, pages crawled of the limit, links waiting, and a site graph growing from the actual pages and links (`/audit/live`, polled every 1.5 s).
  - No estimated progress.
- **Site structure graph** (`/audit/graph`): every crawled page and the internal links between them.
  - Green = 200, amber = redirect, red = error, red ring = orphan (no crawled page links to it).
  - Hover shows the path, status, click depth, links in and issues.
  - Canvas force layout, no library. With reduced motion it is laid out once.
- **Quick wins** (`/audit/quick-wins`):
  - Low-effort fixes (a CMS edit or setting) ranked by severity × √pages.
  - Labelled rule-based, not a ranking forecast.
  - Optional or business-choice items (llms.txt, AI-training bots) are never pushed as wins.
- **Option A, fix it yourself:** a priority-ordered fix checklist PDF (tick box per page), checklist CSV with a Done column, and a full audit report PDF (summary, quick wins, every issue with why/how to fix and the URLs).
- **Option B, WordPress with approval:** links to the existing propose → approve → verify → rollback flow.
  - **New: login diagnosis.** When the server strips the Authorization header, WordPress answers `rest_not_logged_in`. The app now says so and gives the .htaccess line, instead of "wrong password".
  - **New: troubleshooting list** on the connect card.
  - **New: optional One-Stop SEO Helper plugin** (one readable PHP file, `backend/app/static`). It lets approved meta descriptions be saved for Yoast/Rank Math, only by users who may edit that page, and adds a status route. The connection shows whether it is installed.
- **Bug fixed:** two sibling components used the same React key (both counters started at 0), which left stale copies of the results on screen.
- **Real finding on the demo site:** 18 pages link to `?page_id=27`, which returns 404, so one deleted page is linked from the menu or footer.
- **Not verified live:** WordPress connect, apply and rollback ran against a fake WordPress in tests only. No real WordPress site with an application password was available.

## R4b details: the audit on any site, and every section re-tested (2026-12-15)
User report: the audit worked for one site only, and should give results within 3 to 4 minutes; other sections also failing.

**What was wrong (measured on 22 real sites before the fix):**

| Problem | Evidence |
|---|---|
| Too slow | 3 to 7 minutes per site. Links, images and site settings were checked one at a time, 2 to 4 minutes on their own |
| Blocked sites wasted minutes | medium.com answered 403 (Cloudflare bot check) to all 50 pages and still took 2.5 min; Amazon's AWS WAF page was treated as a real page |
| Rate limits counted as site errors | dawn.com rate-limited the crawler (HTTP 429); those pages and 82 links were reported as "HTTP error" and "broken link", health score 0 |
| "database is locked" | Two audits finishing together: one failed while saving. A crashed run could stay "running" for ever |
| Long write transactions | Backlinks, Competitor analysis and website content deleted old rows, then crawled or called the AI for up to 30 s while holding the database lock |
| Hidden reasons | Every other section showed only "All steps failed: <agent>"; skipped steps showed "completed" with no reason |
| Wrong results | GEO scored the Cloudflare refusal page (30/100) as if it were the site; Design said "reference read" after a 403; Monitoring reported "100 new, 100 fixed" because two crawls of a big site covered different pages |

**What changed:**
- **Crawler** (`services/crawler.py`):
  - 4 parallel requests (1 when robots.txt asks for a Crawl-delay of 1 s or more).
  - 2-minute crawl budget, then links, images and site settings checked in parallel within 40 s.
  - Fast sitemap reading (text scan, .gz supported).
  - The www / non-www / http variant is tried when the address does not connect.
- **Blocked sites:** bot checks (Cloudflare, AWS WAF, Akamai, Imperva, Sucuri, DDoS-Guard), refusals, robots.txt and unreachable sites stop the audit within seconds. The message says what happened and how the site owner can allow `OneStopSEO-Bot`. The previous results are kept.
  - The crawler always identifies itself and is never disguised as a browser.
- **Rate limits:** after HTTP 429 the crawler waits as asked, slows to one request at a time and retries once. Links on the site are checked at the crawl's pace. Pages and links it still could not check are counted as "not checked", never as site errors.
- **Database:** SQLite WAL mode and a 30 s busy timeout. Slow work now runs before the write, so each write is one short transaction. A crashed run is always marked failed, with retries.
  - A diagnostic logs any write transaction held longer than 10 s and where it was opened. The last load test logged none.
- **Every section:** shows each step's own failure reason, and why a step was skipped.
  - GEO and Design refuse to score or design from a site they could not read.
  - Monitoring compares only pages both crawls checked.
  - On-page defaults to the live site when no website was built.

**Results after the fix (real sites):**

| Test | Result |
|---|---|
| Crawler on 22 sites at once | Every site under 3 min, even with all 22 sharing one machine. Blocked, unreachable or robots-forbidden sites (medium, nytimes, facebook, a non-existent domain) stop in 2 to 5 s with the reason |
| Browser audits | dawn.com 51 s (health 67, was 0), stripe.com 73 s, w3schools.com 41 s, medium.com explained in 8 s; live progress page by page, no page errors |
| Worst case, 300-page limit | bbc.com 300 pages in 132 s; dawn.com (rate-limits) stopped by the 2-minute limit at 97 pages, 164 s in total |
| 9 sections on 6 sites, run concurrently | No database errors on the final run. Audit, On-page, GEO, Design, Backlinks, Competitors, Keyword explorer and Monitoring all completed or explained why not |
| Other sections | Keyword research, Keyword explorer, Local keywords, Local SEO, Leads, AI visibility (2 questions), Backlinks (2 prospects) and a content brief all completed with real data |
| Every page opened | 24 pages, no page errors (the bare /projects address now redirects to the dashboard) |

**Still limited, honestly:**
- Sites that block automated visitors cannot be audited until the owner allows OneStopSEO-Bot.
- Very slow or rate-limiting sites get a partial crawl inside the time limit; the summary says why it stopped.
- Rank grid and competitor keyword gaps need DataForSEO (paid), so they say so instead of running.


## R7a details: live Local SEO Research & Audit (2026-12-16)

Page: Local SEO Research → "Live audit · any business" (the project analysis is still one click away). Audits are stored per
user (table `local_audits`), not tied to a project, so any number of businesses can be audited; each keeps its own report.

| Section | Source | Label | Scored when |
|---|---|---|---|
| Website SEO (technical, titles/meta, H1/H2, schema, viewport, internal links, indexability, NAP) | One-Stop SEO crawler, 60 pages / 100 s | measured | the site could be crawled |
| Speed & Core Web Vitals (mobile) | Google PageSpeed Insights | provider | not scored separately; failures shown as "unavailable" (set `PAGESPEED_API_KEY`, free) |
| Competitors | OpenStreetMap (Overpass, Nominatim fallback); secondary categories tried when the primary finds none; up to 6 competitor home pages read for 8 local signals | provider + heuristic | at least 2 competitor websites could be read |
| Business Profile | details the owner enters (Google's API is not connected) | heuristic | at least 6 of 15 checks have data; "not entered" is "not checked", never "failed" |
| Target areas | crawl: own page per area (URL/title/H1), thin < 300 words; Google suggestions for keyword ideas | measured / provider | areas entered and site crawled |

Overall score = weighted average (Business Profile 25, website 35, competitors 20, areas 20) of the sections that were scored;
the rest are listed as "left out", never guessed. Ratings/review counts of competitors are not shown: OpenStreetMap has none
and Google's data is only available through its paid API.

API: `POST /api/local-audits` (runs in the background, max 2 at once per user), `GET /api/local-audits[/{id}]`,
`DELETE /api/local-audits/{id}`, `GET /api/local-audits/{id}/report.pdf`. Tests: `backend/tests/test_local_audit.py`;
the tenancy sweep covers `audit_id`.

Still to do for R7: Google Business Profile OAuth (needs Google's API access approval), live review and post data.

## R7b: Local SEO research engine v2 (2026-12-17)

Why the Tilila Travel audit was empty, and what changed:

| Problem seen | Cause | Fix |
|---|---|---|
| 0 competitors | The typed address failed to geocode, so "Morocco" was used: the centre of the country (Atlas mountains) | Address tried whole, then part by part; country/region-level results are reported as "too broad" and never searched around; the form asks for a city |
| "Audit complete" with no data | Status was "done" whatever failed | Status Complete / Partially complete / Incomplete / Failed + data coverage %, checked / unchecked items, sections without data |
| Website "unavailable" | Cloudflare bot check (HTTP 403 "Just a moment") on every page | Not bypassed (no browser disguise, no archived copies). The report explains how the owner allows OneStopSEO-Bot in Cloudflare, and flags that AI crawlers may be blocked too |
| Speed "unavailable" | Google PSI's shared keyless quota (429) | Free fallback: local Lighthouse (tools/lighthouse, Apache-2.0) with Chrome; free PAGESPEED_API_KEY still recommended. Lighthouse is skipped on bot-checked sites (it would measure the bot page) |
| No target areas | None entered | Suggested areas from OpenStreetMap (Overpass, Nominatim reverse fallback) + "Suggest areas" button in the form |
| Map noise (estate agents for "Travel Agent") | Tag regex matched any word | Tags must match every word (stems); one combined request for all categories + map synonyms (tour operator -> travel agency, liquor -> alcohol, smoke shop -> tobacco) |

New sections: local keyword research (Google suggestions grouped by intent, landing page match, keyword gap vs competitor
home pages; volume/KD only with DataForSEO), per-area competitor counts and opportunity, AI recommendations (LLM given
only the audit's evidence; items without evidence dropped), 30/60/90-day plan, data-source list per audit, provider
catalogue (`GET /api/local-audit-providers`), area suggestions (`GET /api/local-audit-areas`), per-section retry
(`POST /api/local-audits/{id}/retry/{section}`). Optional keys: GEOAPIFY_API_KEY (free plan), GOOGLE_PLACES_API_KEY
(billable after Google's free cap). Weights: Business Profile 20, website 25, performance 10, competitors 15, keywords 15,
areas 15.

Not built (needs paid or owner-authorised access): Google Maps rank positions (DataForSEO), live GBP reviews/posts
(GBP API approval), backlinks (Search Console / Bing Webmaster for own sites, or a paid provider), Foursquare (API changed
in 2025, not verified).


## Client Hunter: Google Maps client hunting + WhatsApp outreach (2026-12-17)

New sidebar module **Client Hunter** (`/client-hunter`). The user types a command; the app reads it into a plan,
shows it with every warning, and runs **only after approval**. Pause / resume / stop at any time.

**Architecture**: `services/hunt_prompt.py` (command -> parameters: fixed rules; an optional AI reading is accepted
only where its value is written in the command) -> `services/hunter.py` (plan, discovery, filters, website check,
score, drafts, sending rules, campaign worker thread, webhook handling) -> `routers/hunter.py` (API + webhook) ->
`frontend/components/hunter/ClientHunter.tsx` (tabs: Command, Dashboard, Leads, Outreach, Inbox & follow-ups,
Activity, Settings). Tables: `hunt_campaigns`, `outreach_messages`, `chat_messages`; migration 4 adds Client
Hunter columns to `leads` (rating, reviews, Maps URL, hours, lead score, temperature, WhatsApp number/opt-in, interest).

| Requirement | How |
|---|---|
| Find businesses by niche, location, number, rating, reviews, website, GBP | Google Places Text Search (New) when `GOOGLE_PLACES_API_KEY` is set (billable after Google's free monthly cap), otherwise OpenStreetMap (Overpass with exact niche tags, falling back to Nominatim search when the map servers are down) + Geoapify. A state/country is searched city by city (largest first); a city widens once from 12 to 25 km only if more leads are needed. |
| Never change the request | Niche, location, number and filters come from the user's words. A filter the data cannot confirm (rating on OpenStreetMap) **excludes** the business and is counted; the plan warns before approval. A short result says so; nothing is relaxed. A source outage is reported as an outage, never as "no businesses". |
| Business analysis | Public home page check (robots.txt respected, no bot-protection bypass) + listing facts; short plain summary (rule-based) or AI analysis on demand from those facts only. |
| Lead score 0-100, hot/warm/cold | Website opportunity 35, Google listing gaps 20, activity (reviews) 15, contact 15, fit 15; unmeasured parts left out; < 50 measurable points = no score; hot >= 65 needs a phone or e-mail. Every part and reason shown. |
| WhatsApp | Official Cloud API only (token encrypted, verified against Meta when connecting). Drafts -> human approval -> send. API sending only with recorded opt-in (or the lead wrote first), template outside the 24-hour window, daily cap, opt-outs (STOP etc.) mark "do not contact" and cancel pending drafts. Without opt-in or connection: "Open in WhatsApp" (wa.me) link for the user to send from their own phone. Webhook verifies `X-Hub-Signature-256`, stores replies once, classifies them (interested / opt-out / question), updates delivery statuses. |
| Sender identity | Messages are only drafted after the user fills "Your outreach profile" (their business name and services), so outreach never goes out under a client project's name. |
| Dashboard, database, export, log | KPIs (hot/warm/cold, by location, category, website availability, SEO opportunity, sent, replies, interested, opted out, qualified, converted, follow-ups due); searchable/sortable/filterable lead table with selection; CSV and Excel (.xlsx) export; activity log of every command, approval, send and reply. |

**Not built / limits**: Google Maps itself is never scraped; without a Places key there are no Google ratings,
reviews or profile status. Whether a number is on WhatsApp is only known when Meta accepts a message. "Ranks for
local keywords" per lead is not checked (would need a paid SERP API per lead). No automatic sending rules (every send
is a human action). Replies to messages the user sent by hand from their phone are not visible to the app.

## Connected workspace: live sync + data flows between sections (2026-12-20)

Same UI; internal working upgraded (Sheetgo-style connections).

| Behaviour | How | Verified |
|---|---|---|
| A change anywhere refreshes every open view | `lib/sync.ts`: every successful create/edit/delete through `api` is announced in this tab and other tabs (BroadcastChannel); `useData` and Client Hunter views reload (debounced) and also on tab focus | Browser: lead marked qualified in tab B appeared in tab A's table without reload |
| Background results appear by themselves | `GET /api/sync/stamp` (cheap change fingerprint: activity log, results, running tasks, leads, replies, audits, campaigns) polled every 8 s while visible | Browser: a lead added only on the server appeared after 8 s |
| Switching sections keeps unfinished work | `components/site/LiveSync.tsx` remembers typed field values per page for the browser session (never passwords, tokens or files); after a successful save it keeps only what is still in the fields | Browser: typed command restored after visiting another section |
| Clear feedback | Footer item "Sync: saving… / live · updated hh:mm:ss / last change failed (reason)" | Browser |
| Data flows between modules | `services/flows.py`: Local SEO audit -> keyword list of the client site with that website (High-priority, max 20, no duplicates) and -> matching lead's analysis; lead won -> new client site (no duplicates); WhatsApp opt-in -> Contact with consent; opt-out / do-not-contact -> contact unsubscribed. Every run logged (`flow_*`); listed with run counts in Settings -> "Connected data flows" (`GET /api/projects/{id}/connections`) | 3 new backend tests (190 pass) |

Views that fetch with their own code (not `useData`) still refresh on their own schedule or on reload.

## Animated connections and "system working" stage (2026-12-20)

| What | Where | Checked |
|---|---|---|
| Sheetgo-style connections diagram | `components/site/FlowDiagram.tsx` on the Dashboard ("How your sections connect") and in Settings -> Connected data flows: coloured section cards, travelling data dots, lines glow when the flow really ran in the last 24 h, green light on cards that received data, a string of lights underneath | Browser |
| "System working" stage while research runs | `components/site/WorkingStage.tsx` + `WorkflowStage.tsx`: every workflow started from a run button covers the page with the run's name, its steps in order, the step being worked on, an elapsed clock and a string of lights; "Keep working in the background" shrinks it to a live badge | Browser: Keyword research run |
| Real steps, never a timer | Keyword research and Local keyword research report each stage as it starts (`progress` callback -> `ctx.progress` -> `live` on `GET /api/projects/{id}/tasks`); the plan lists only stages that run will do. Multi-agent workflows show their real agent steps | New backend test (191 pass) |
| Local SEO audit | `LocalAuditStudio.tsx`: while an audit runs only the stage is shown (the audit's own 9 server-side steps); "Show the form and history" brings the page back | Browser |

## Website Audit: whole-website check with one click (2026-12-20)

| What | Where | Checked |
|---|---|---|
| "Check the whole website" (default) | `full_site` input: crawls every page reachable from the home page and the sitemap, up to 1,000 pages / 15 min of crawling (`CRAWL_FULL_*` settings), still polite (robots.txt, Crawl-delay, same pace); larger link, image and site-setting checks; Google PageSpeed on by default (can be switched off). "Quick check" keeps the old 50-page / 2-minute audit | Browser: quotes.toscrape.com, 429 pages in about 3 min 20 s |
| Live stages | The audit agent reports its real stages (robots/sitemap, crawl, checks, analysis, save, PageSpeed) with the plan; the page shows the "system working" stage with pages crawled and links waiting, plus the live site graph; the old results are hidden while it runs | New backend test (stages in order) |
| Report at the end | "Done · your report is ready" card with the PDF report and fix checklist, scrolled into view when the audit finishes | Browser; PDF 4 s for 429 pages |
| Long results stay readable | Issues grouped by kind; site-analysis lists show 10 at a time with "Show more" (page went from 85,000 px to 5,500 px for 429 pages) | Browser |

