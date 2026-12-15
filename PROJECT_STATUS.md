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
| R5 Design Suggester | to do | |
| R6 AI Visibility | to do | |
| R7 Local SEO + GBP | to do | |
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
