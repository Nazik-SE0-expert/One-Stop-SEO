# LocalFalcon as a reference platform: analysis and what One-Stop SEO does better

Researched December 2026 from LocalFalcon's public pages and independent reviews (sources at the end).
We had no paid LocalFalcon account, so anything behind the login is described from their documentation.
This document guided the Keyword Research, Competitor Analysis, Local Rank Grid, Reports and Dashboard pages and the new header.

## 1. Feature breakdown (LocalFalcon)

| Area | What LocalFalcon offers |
|---|---|
| Core product | Geo-grid rank tracking for Google Maps / local results. Grids from 3×3 to 21×21 points, radius 0.1–100 miles. Each point is a search "from" that location. |
| Metrics | **SoLV** (share of local voice: % of points in the top 3), **ARP** (average rank over points where the business is in the top 20), **ATRP** (average rank over all points, not-found counted as 21+), SoLV Distance, OSoLV. |
| Reports | Scan Report (green-to-red heatmap and a "Falcon AI" text analysis), Competitor Report (up to 99 competitors ordered by ATRP, with SoLV/ARP/ATRP, rating and reviews; click a point to see that point's results), Trend Report, Campaign Report, Reviews Analysis. |
| AI visibility | Scans of ChatGPT, Gemini, Google AI Overviews / AI Mode and Grok, with their own visibility metrics (SAIV, BPS). |
| Other | Falcon Guard (watches 20 Google Business Profile fields for changes), Falcon Agent (AI assistant), review analysis scores, a free Local Keyword Research tool (WYN score 1–100, volume, difficulty, intent; two lists: local terms and AI-style phrases). |
| Pricing model | Credits: 1 credit per grid point. Plans from $24.99/month; pay-as-you-go about $0.05 per credit. |
| Navigation | Logo, "Discover" (Features, Report Types, Use Cases, MCP), "Learn", Pricing, Login, CTA "Try it Now". |

## 2. Competitor analysis

**Strengths**
- The grid heatmap is the clearest way to show that local rank depends on where the searcher stands.
- Good competitor depth: every business seen in the grid, with the same metrics as yours.
- A wide set of report types for agencies (campaigns, trends, white-label).
- Early mover on AI-search visibility.

**Weaknesses (from G2, Capterra and comparison reviews)**
- Moving between reports is tedious, and the data is heavy without enough explanation of what to do next.
- Credits run out quickly: a 13×13 grid costs 169 credits per keyword, and credits do not roll over.
- The more expensive plans gate useful features.
- No review management; Google-centric.
- The free keyword tool does not say where its volume and difficulty come from, and the WYN score has no published formula.

**Missing features (relative to a full SEO platform)**
- No organic keyword research with clusters, topical maps or content gaps.
- No organic competitor keyword-gap analysis (keywords they rank for and you don't), top pages or content-structure comparison.
- No site audit, content creation, backlink checking or on-site changes.
- No human approval workflow for changes.

## 3. Recommended improvements (and what we built)

| Improvement | Status in One-Stop SEO |
|---|---|
| One platform: local grid + organic keywords + competitor gaps + audit + content + backlinks | Built (`/local-grid`, `/keywords`, `/competitors`, plus the existing agents) |
| Show the cost before a scan ("25 grid points = 25 live searches") and preview the grid on the map for free | Built |
| Explain every metric in place, with its source and formula ("How each figure is produced") | Built on every new page |
| Turn data into actions: rule-based recommendations that show their rule | Built (competitor analysis) |
| Every figure labelled Provider / Measured / Rule-based / AI; nothing estimated without a source | Built: missing values show "unavailable" |
| Comparison with the previous scan on the same keyword | Built (Kpi deltas on the grid) |
| Fast filtering: chips, ranges, search, sortable columns, pagination, CSV of exactly what is filtered | Built (keywords, gaps, leaderboard, reports) |
| Recurring scheduled grid scans, review analysis, AI-visibility tracking over time | Not built yet (future work) |

## 4. Website structure and navigation

```
Header: Logo | Keyword Research | Competitor Analysis | SEO Tools ▾ | Reports | Dashboard | Log in · Sign up · [CTA]
SEO Tools ▾ (mega menu)
  Research:  Keyword Research, Competitor Analysis
  Local:     Local Rank Grid, Local SEO
  Content:   Content Studio, Website Builder
  Technical: Website Audit, Backlinks
  Growth:    GEO / AI Search, SEO Strategy, Monitoring, Email & WhatsApp
Pages
  /dashboard    totals, quick actions, project cards with headline numbers
  /keywords     keyword research
  /competitors  competitor analysis
  /local-grid   local rank grid
  /content      content studio
  /tools        every tool, opened on the selected project
  /reports      every saved result, open / JSON / CSV, printable report
  /projects/:id project workspace (tabs; ?tab= deep links)
```

All tool pages share one project picker, which is kept in the URL (`?project=3`) so links can be shared and bookmarked.

## 5. Header design

- **Desktop (≥1024 px):** logo; five main links with an active underline; "SEO Tools" opens a mega menu grouped by job, with a side panel about the agents. Signed in: an avatar menu (Dashboard, New project, Reports, Sign out) and the CTA **New analysis**. Signed out: Log in, Sign up and the CTA **Start free**.
- **Tablet (768–1023 px):** logo, account/Log in, CTA and a menu button. The links move into a drawer.
- **Mobile (<768 px):** logo and menu button. A full-height drawer holds the links, a collapsible SEO Tools list, and the CTA and sign-in buttons pinned to the bottom.
- **Behaviour:** the menus close on Escape or an outside click; page scroll is locked while the drawer is open; the header shadow deepens on scroll.
- **Differences from LocalFalcon:** the navigation names tasks ("Keyword Research") instead of marketing groups ("Discover", "Learn"), and the CTA changes with the sign-in state.

## 6. Dashboard

- **KPI row:** projects, approvals waiting, keyword research runs and grid scans.
- **Quick actions:** the four main tools.
- **Project cards:** searchable and sortable. Each card shows site health, keywords, keyword gaps and map-pack share. Each figure links to its tool, a hover shows its date, and a figure not run yet shows **Run →**.
- **Data sources panel:** shows which integrations are connected and what is unavailable without them, plus a short guide to reading the numbers.

## 7. Keyword research interface

- **Form:** seed, country, language, cities, and an optional "check where my site ranks" with your domain.
- **KPIs:** keywords, total volume, average KD, low competition / long-tail, local / questions, already ranking.
- **Search intent:** a bar with the split of intents.
- **Tabs:**
  - **All keywords:** search, volume range, maximum KD, cluster, and chips for intent, long-tail, low competition, local, question, "I rank" and primary/secondary. Columns sort; 50 rows per page; CSV of the filtered rows. Rows show a 12-month sparkline, the 3-month change, your position (linked to the URL) and an opportunity bar.
  - **Clusters:** cards with size, volume and KD; click a card to expand it.
  - **Topical map:** a pillar page and supporting pages, each with its primary and secondary keywords and page type; plan exportable as CSV.
  - **Content gaps** and **Striking distance** (positions 4–20).
- **Data rule:** without DataForSEO, the page still lists AI ideas and local patterns, clearly marked as having no metrics. It does not estimate anything.

## 8. Competitor analysis interface

- **Form:** your domain, competitors (optional; empty means discover them), country, and how many to compare.
- **You vs competitors table:** ranked keywords (bar), top 3, top 10, traffic estimate (labelled a provider estimate), keywords you're missing and keywords where they outrank you.
- **Gap tiles** for Missing, Weak, Shared, Strength and Unique. They double as filters, plus a tile for missing search volume.
- **Tabs:**
  - **Recommendations:** priority, type, detail, keywords and the rule behind it.
  - **Keyword gaps:** a sortable, filterable table with one position column per competitor (linked to the ranking URL), plus CSV.
  - **Top pages:** per domain.
  - **Content structure:** words, H2/H3, FAQ, lists/tables, author, date and schema. Expand a row to see its H2 outline.

## Honesty notes

- The rank grid, competitor gaps and keyword metrics need DataForSEO. Each grid point is one paid live Maps search (cost shown before scanning).
- Our metric names differ from LocalFalcon's on purpose. Top-3 share ≈ SoLV, avg rank (found) ≈ ARP, avg rank (all) ≈ ATRP. They are computed from the provider's ranks and the formulas are shown in the UI.
- Traffic figures are DataForSEO estimates (ETV), not real visits.
- No LocalFalcon code, artwork, branding or layout was copied. The comparison is based only on their public descriptions.

## Sources

- LocalFalcon: [llms.txt](https://www.localfalcon.com/llms.txt), [Competitor Report](https://www.localfalcon.com/report-types/competitor-report), [How to read a Scan Report](https://www.localfalcon.com/knowledge-base/kb72-how-to-read-a-scan-report), [Local Keyword Research Tool](https://www.localfalcon.com/features/local-keyword-research-tool)
- Reviews and comparisons: G2 and Capterra LocalFalcon reviews; BrightLocal and Birdeye comparison pages
- DataForSEO API docs: [Labs keyword ideas](https://docs.dataforseo.com/v3/dataforseo_labs/google/keyword_ideas/live/), [ranked keywords](https://docs.dataforseo.com/v3/dataforseo_labs/google/ranked_keywords/live/), [competitors domain](https://docs.dataforseo.com/v3/dataforseo_labs/google/competitors_domain/live/), [relevant pages](https://docs.dataforseo.com/v3/dataforseo_labs/google/relevant_pages/live/), [Google Maps SERP](https://docs.dataforseo.com/v3/serp/google/maps/live/advanced/)
- [OpenStreetMap Nominatim usage policy](https://operations.osmfoundation.org/policies/nominatim/) (address lookup, only on the user's "Find" click)
