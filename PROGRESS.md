# PROGRESS

Read [PLAN.md](PLAN.md) first. This file records what is done, what is next and known issues, and is updated after every milestone.

## Current state (2026-12-15)
- **Runs locally:** backend `http://127.0.0.1:8000` (start with `start.ps1`, or uvicorn); frontend `http://localhost:3000`.
  - On this low-RAM PC use `npx next build` then `npx next start -p 3000`. Dev mode runs out of memory once Chrome is open.
- **Tests:** `backend/.venv/Scripts/python -m pytest` in `backend/` (122 passing after M10).
- **Git:** the project folder tracks `origin/main` (GitHub Nazik-SE0-expert/One-Stop-SEO). Commits are local; push after the owner's OK.

## Milestones
- [x] **M0 (2026-12-14):** workspaces, roles, tenant isolation, versioned migrations, Team page, platform plan docs.
- [x] **M1 Setup (2026-12-15):** environment checked (Windows 11, i5-8365U 4C/8T, 7.8 GB RAM, 7.3 GB disk free, Python 3.15, Node 24, no Docker). Written: PLAN.md, DECISIONS.md, PROGRESS.md and docs/FREE_SERVICES.md. Git set up in the project folder.
- [x] **M2 Site Audit advanced (2026-12-15):** `services/site_analysis.py` adds keyword cannibalisation (title/H1 overlap + body TF-IDF + same intent + no distinct modifier; groups only when every pair competes; home page excluded), near-duplicates (5-word shingles with differing title words masked, which catches doorway city pages), keyword stuffing (own-topic aware), internal-link suggestions (source → target + anchor + reason + priority; max 3 per source and 5 per target), weak-inlink pages, link graph data, AI-crawler access (11 bots) and the llms.txt check. Boilerplate (nav/header/footer and site-wide blocks) is removed before the analysis. `services/issue_guide.py` gives why + how-to-fix for all 74 issue types. CSV export. UI: Site analysis card, why/fix toggles, CSV button. Verified on a real 39-page site: 6 plausible cannibalisation groups, 1 stuffing page, 0 false city-page groups. 83 tests pass.
- [x] **M3 Content Writer polish (2026-12-15):**
  - Any word count: the free number input accepts any value, and the outline grows up to 40 H2 sections (about 20k words).
  - Score breakdown adds Readability, Internal links, E-E-A-T signals and Originality. Originality is now measured: CRC32 fingerprints of competitor 5-word phrases are stored with the research, replacing the old "manual" check, and it blocks approval at 25% or more overlap.
  - Exports: HTML (with meta, OG/Twitter tags and JSON-LD), Markdown and Word (python-docx).
  - Social posts: Facebook, X thread, LinkedIn and YouTube (title, description, tags, script outline, Shorts ideas), written by the AI from the article's facts only. OG/Twitter tags are built from the draft.
  - Verified with Groq on a real 6.8k-word article (social posts in 3.1 s; DOCX with 68 headings).
  - 87 tests pass.
- [x] **M4 Keyword Research (2026-12-15):** `services/keyword_free.py`.
  - Google Autocomplete fan-out: 54 queries covering A–Z, question words, prepositions and comparisons, in parallel, with failures recorded.
  - Estimated difficulty from the live DuckDuckGo SERP (D13).
  - Google Trends monthly relative interest via the public endpoints (D12).
  - Explorer free mode now uses these, so without a paid key there are real suggestions instead of only AI ideas. UI: free-sources banner, "est." KD badge with evidence tooltip, trend source label.
  - Verified live: "desert safari dubai" (UAE) gave 347 keywords from 54 queries (0 failed) and 8 KD estimates in 39 s. Trends works but is sometimes rate-limited (429).
  - 92 tests pass.
- [x] **M5 AI Visibility Checker (2026-12-15):** `services/ai_visibility.py`, GEO tab.
  - Each question is asked N times (1–5) per engine and reported as rates: visibility (named or cited), mention and citation rates, average position, and per-question consistency (always / sometimes / never).
  - Also shown: share of voice vs competitors (hyphen/spacing variants matched), most-cited domains, and "why not visible" reasons built from measured data only (robots.txt AI bots, DuckDuckGo top-10 presence, readiness checks, competitor share).
  - History endpoint `GET /projects/{id}/ai-visibility`.
  - Engines:
    - Free: model knowledge, and AI + DuckDuckGo results (both labelled simulated).
    - Live, only with their own key: Gemini grounded search, Perplexity, ChatGPT, Claude, Grok.
    - Google AI Overviews: only with DataForSEO; otherwise "not checked", never 0%.
  - Verified live on desertelitesafaris.com: 18 answers in 15 s, 0% visible, not in the top 10 for any of the 3 questions; competitors named in 10 answers each.
- [x] **M6 Local SEO + Business Profile (2026-12-15):** `services/local_seo.py`, new page `/local-seo` (sidebar), also in the project's Local SEO tab.
  - The crawler now stores phones (tel: links, schema, +numbers) and LocalBusiness NAP from JSON-LD.
  - NAP consistency: phones compared by their last 9 digits, numbers glued to extra digits are folded in, addresses and names are compared, and the Business Profile is compared with the site.
  - LocalBusiness schema field check, plus a JSON-LD generator that lists missing fields instead of inventing them.
  - Location-page coverage: missing / thin / ok.
  - Nearby competitors from OpenStreetMap Overpass, with listing completeness and distance. Two servers plus a retry; errors are shown as they are.
  - GBP: "audit + suggestions" checklist over data the owner enters (not-entered items aren't scored). AI drafts a description of 750 characters or less, post ideas, review-reply templates and location-page outlines, all to copy by hand. Nothing is changed on Google.
  - Verified live on desertelitesafaris.com (40 pages): 2 phone numbers on 39 pages, no schema address, Abu Dhabi and Hatta pages missing. OSM found 2 safari operators within 15 km on a run where the server was up; public Overpass servers are often busy (502/429).
- [x] **M7 WordPress auto-fix (2026-12-15):** `services/wordpress.py`, `agents/wordpress_fix.py`, page `/wordpress`.
  - Connect with an Application Password, tested before saving and stored Fernet-encrypted (`TOKEN_ENCRYPTION_KEY`), never returned. SSRF guard: https and a public IP only.
  - The agent proposes fixes from the latest audit as Approvals. Nothing is written before approval.
    - Image alt text, from the file name or AI from the nearby text; editable before approval.
    - Internal links from the M2 suggestions: the first plain-text mention is linked, never inside headings or links.
    - Meta descriptions for Yoast / Rank Math.
  - On approval the change is re-applied to the current content, read back to verify, and a backup is kept.
  - Rollback works only if the page is unchanged since; otherwise the user is pointed to WP Revisions.
  - Meta writes that WordPress ignores are reported as manual_required, never as applied.
  - Tested end to end against an in-memory fake WordPress (connect → propose → approve → verify → rollback → refused rollback after a human edit).
  - Live read-only check: the demo site is WordPress, and URL→page mapping works (sharjah-safari → page 386). Live writes were not tested (no credentials; needs the owner's application password and OK).
- [x] **Security (2026-12-15):** SSRF guard (`services/netguard.py`) on every crawler request and redirect. Private, loopback and metadata addresses are blocked unless `ALLOW_PRIVATE_CRAWL=true`.
- [x] **M8 Design Suggester (2026-12-15):** `services/design.py`, `agents/design_suggest.py`, page `/design`.
  - Reference style is measured from its HTML and up to 3 CSS files: brand/neutral colours, fonts (icon fonts excluded), nav, sections, CTA texts. robots.txt is respected.
  - The AI returns only structured choices; HTML + Tailwind is rendered from a fixed template with all text escaped (an XSS test covers this). The preview is a sandboxed iframe.
  - Originality: the reference's body text is never sent, and a primary colour within distance 40 of the reference's top-3 brand colours gets its hue shifted.
  - Style guide with WCAG contrast computed (text, white on primary and on secondary are auto-darkened to 4.5:1), type scale, spacing and components. Download as HTML.
  - Verified live: 3 concepts in 15 s for desertelitesafaris.com; Barlow fonts and #bc4a12 detected; hue shifts applied.
- [x] **M9 Leads + CRM (2026-12-15):** `services/leads.py`, `agents/leads.py`, `routers/leads.py`, page `/leads`.
  - Discovery: OpenStreetMap category + city, geocoded with Nominatim. Dedupes by domain or name; businesses with websites come first.
  - Home-page audit with 13 fixed checks worth 100 points in total. Opportunity score = points of failed checks. Bot blocks (401/403/429) and timeouts are "not checked" (no score), never counted as failures. robots.txt and the SSRF guard apply.
  - Pipeline stages (new → contacted → replied → meeting → won/lost), notes, "do not contact", manual add, CSV export.
  - Outreach: AI writes from audit findings only (no exaggeration, includes an opt-out line). It becomes a `send_outreach` Approval; it is sent once via SMTP only if configured and the lead has an e-mail (otherwise manual_required); "do not contact" is re-checked at send time. E-mails come only from OSM or the user; no scraping.
  - Overpass now tries three public mirrors and reports their HTML error pages readably.
  - Verified live: 5 dental clinics in Dubai in 110 s. 3 audited, 1 blocked our checker (403), 1 timed out; both shown as "not checked". The draft e-mail for a clinic with no failed checks claimed no problems.
- [x] **M10 Reports + extras (2026-12-15):** `services/report.py` (refactored), `services/generators.py`, `routers/extras.py`.
  - PDF report (fpdf2) built from the same structured sections as the HTML report, so both always match. New sections: AI visibility rates, Local SEO, Business Profile, Leads. Uses a Unicode TTF when available, otherwise Latin-1 text. Verified: 4-page PDF for the demo project.
  - llms.txt generator (llmstxt.org proposal) from the crawled indexable pages, on the GEO page.
  - robots.txt generator: AI search and AI training bots chosen separately (Bingbot is never blocked). WordPress-aware. Shows current vs proposed; nothing is changed on the site.
  - Content calendar from Keyword Explorer clusters. Topics with an existing page (title/H1 has every word, plurals matched) are skipped. Order: provider volume, otherwise cluster size, with the basis shown per item. CSV + ICS export.
  - Bulk content: up to 20 keywords queued as normal research-and-write workflows, run one at a time on a dedicated single-thread executor. Each draft still needs approval.
  - Backlink opportunities and competitor analysis already existed before this brief (Backlinks Suggestion, Backlink Checker, Competitors Analysis, Gap Checker) and were left as they were.
- [ ] M11 Deployment (Docker Compose, CI)
- [ ] M12 Finish (testing report, user guide, demo, report outline)

## Known issues
- Low free RAM: the Next dev server crashes; use the production build (see above).
- The Groq key was pasted in chat on 2026-12-11. The owner should rotate it.
- Disk is nearly full (7.3 GB free), so no large ML models.
