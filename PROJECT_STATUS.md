# Project status (repair round)

Live status of every module during the repair round. History of earlier milestones: [PROGRESS.md](PROGRESS.md). Audit: [PROJECT_AUDIT.md](PROJECT_AUDIT.md). Plan: [IMPLEMENTATION_ROADMAP.md](IMPLEMENTATION_ROADMAP.md).

A module is marked **verified** only after it was run with a real input in the browser and real output appeared.

| Step | Status | Verified how |
|---|---|---|
| Audit (PROJECT_AUDIT.md) | done | Code read, 126 tests, browser sweep of 19 pages as two users |
| R1 Foundations | **done** | Browser: a brand-new user opens Keyword Research, Content Writer, Website Audit and Design with no project form. The Library shows 62 real past runs; the Open view shows a run's saved document; no page errors. 4 new backend tests. |
| R2 Content Writer | to do | |
| R3 Keyword Research | to do | |
| R4 Website Audit + WordPress | to do | |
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
