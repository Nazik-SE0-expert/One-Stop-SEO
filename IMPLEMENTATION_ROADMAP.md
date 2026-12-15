# Implementation roadmap: repair round

Order follows the "order of work" in the RankForge v2 brief. Each step ends with tests, a browser check, a `PROJECT_STATUS.md` update and a local commit.

| # | Step | Main changes |
|---|---|---|
| R1 | Foundations | No project form in modules: a default workspace is created automatically, and modules have their own inputs. Sidebar with the 10 module names, other tools under "More tools". Settings & Integrations page with a live System Status. Research Library: list, filter, open, rename, remove with confirmation, download, re-run, "recent in this module". Module action bar: Keep / Remove / Export / New research. Generic job progress and Retry. Keyword seed bug fixed. |
| R2 | Content Writer | Competitor term engine (1–3-word terms, how many top pages use them, recommended usage range, structure benchmarks). Free entities: recurring proper names + Wikidata links. Exclude a competitor and recalculate. Outline review before writing. Live editor: Content Score = SEO + AI Search parts, terms, structure, questions, competitors, internal links with one-click insert, over-optimisation alerts. PDF export. Versions. |
| R3 | Keyword Research | Simple input card (keyword, country, city, language, optional website). Filters: intent / local / long-tail / questions. Actions: save to list, send to Content Writer, map to a site page, CSV. Search Console data when connected. |
| R4 | Website Audit | Include/exclude patterns and a sitemap URL. Quick Wins. PDF audit report. Option A (fix checklist PDF/CSV) / Option B (WordPress). Live site graph from real crawl data. WordPress: Application Password guide, HTTPS, capability check, Authorization-header diagnosis, companion plugin download, disconnect. |
| R5 | Design Suggester | Real browser (system Chrome) for computed colours, fonts, sections and screenshots. Competitor discovery by search. Synthesis report. No design unless research succeeded. Home + inner page, desktop / tablet / mobile, code view, ZIP. Openly licensed images (Openverse) with attribution. |
| R6 | AI Visibility | Suggested questions, ordered action plan, trend chart. |
| R7 | Local SEO + GBP | Separate modules. Directory/citation list per country. GBP: Google OAuth (the user's own Google Cloud client), read the profile where API access is granted, approve → apply → verify description changes; clearly labelled Public Audit mode otherwise. |
| R8 | Visual polish | Animated network hero (canvas, no heavy library), live agent workflow diagram from real task states, page transitions, count-ups, gauges, reduced-motion support. |
| R9 | Tests and docs | Playwright E2E with real inputs, free-API verification table, README demo guide, final status "PROJECT COMPLETE" only where true. |

## Limits accepted up front
- **Docker isn't available on this PC**, so Postgres/compose stays as built in M11.
- **spaCy and sentence-transformers can't be installed here** (D4: no wheels for Python 3.15, disk nearly full). Entities and clustering use transparent pure-Python methods, plus Wikidata.
- **Google Business Profile and Search Console need the owner's own Google Cloud OAuth client**, and for GBP Google's API approval. That code can only be tested with fakes until those exist.
