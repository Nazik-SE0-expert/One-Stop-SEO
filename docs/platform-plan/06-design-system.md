# 06 · UI/UX design system

Status: draft for approval · 2026-12-14

The look is original. It borrows the *qualities* the brief admires (Linear's calm density, Stripe's clarity, the data-first dashboards of the SEO suites) but no vendor's colours, logo, illustrations or page layouts.

## 1. Brand
- **Name:** One-Stop SEO (kept, since it is the FYP name). Wordmark only, plus a simple mark: a rounded square holding a check-shaped path, meaning "found and fixed".
- **Voice:** plain and specific. We write "3 pages have no title" rather than "Optimise your metadata synergy". Every number shows its source label.

## 2. Tokens (CSS variables, light / dark)
| Token | Light | Dark | Use |
|---|---|---|---|
| `--bg` | #F7F8FA | #0E1116 | app background |
| `--surface` | #FFFFFF | #161A21 | cards, tables |
| `--surface-2` | #F1F3F6 | #1D222B | hover, sidebar |
| `--border` | #E3E6EB | #2A303A | 1px lines |
| `--text` | #121620 | #E8EBF0 | body |
| `--text-muted` | #5B6472 | #9AA3B2 | labels |
| `--primary` | #2F5BEA (indigo-blue) | #6E8BFF | actions, links, focus |
| `--accent` | #0EA5A0 (teal) | #2CC7C0 | positive trend, "fixed" |
| `--critical` | #D92D20 | #F97066 | severity critical |
| `--high` | #E8590C | #FF8A4C | severity high |
| `--medium` | #CA8A04 | #FACC15 | severity medium |
| `--low` | #64748B | #94A3B8 | severity low |
| `--demo` | striped #FDE68A | striped #713F12 | DEMO data badge |

Every text and background pair must reach WCAG AA contrast, checked in CI with axe. Severity is never shown by colour alone: each level also gets an icon and a text label.

- **Type:** Inter for UI (tabular numbers for metrics), JetBrains Mono for URLs and code. Scale 12 / 13 / 14 (body) / 16 / 20 / 24 / 32.
- **Spacing:** 4-pt grid (4, 8, 12, 16, 24, 32, 48). Radius 6 (inputs), 10 (cards). Shadows only on overlays.
- **Density:** tables have 40 px rows by default and a 32 px "compact" mode.

## 3. Layout
```
┌──────────┬────────────────────────────────────────────────────────┐
│ Org ▾    │  Breadcrumb: Client › Project › Site     [⌘K] [🔔] [☾] │
│──────────│────────────────────────────────────────────────────────│
│ Overview │  Page title                      [Primary action]      │
│ Audit    │  Filter bar (chips, search, date range)               │
│ Reports  │  ┌ KPI ┐ ┌ KPI ┐ ┌ KPI ┐ ┌ KPI ┐  (each links to table) │
│ Keywords │  ┌ chart ───────────────┐ ┌ top issues ─────────────┐  │
│ Compet.  │  └──────────────────────┘ └─────────────────────────┘  │
│ Content  │  ┌ table (server-paginated, sortable, CSV) ──────────┐ │
│ Leads    │  └───────────────────────────────────────────────────┘ │
│ ──────── │                                                        │
│ Projects │                                                        │
│ Clients  │                                                        │
│ Agents   │                                                        │
│ Integr.  │                                                        │
│ Billing  │                                                        │
│ Settings │                                                        │
│ « (collapse)                                                      │
└──────────┴────────────────────────────────────────────────────────┘
```
- The sidebar holds the 13 items from the brief. It collapses to icons (64 px) and becomes a drawer below 1024 px.
- **⌘K command palette:** jump to a site, URL or issue, or run a workflow.
- A notification bell lists finished jobs, approvals waiting and failures.

## 4. Components (shadcn/ui based, themed with the tokens)
Button (primary, secondary, ghost, destructive), Input, Select, Combobox, DateRangePicker, Tabs, Badge (severity, data label, DEMO), KPI tile (value, delta, sparkline, source label), DataTable (TanStack: server pagination, column filters, saved views, bulk actions, CSV), Drawer (issue detail with evidence), DiffViewer (content revisions, before/after of a fix), Stepper (wizard forms), Toast, EmptyState, ErrorState, Skeleton, ProgressJob (live via SSE), ApprovalCard, ScoreGauge, IntegrationCard (connected, not configured, error + "How to connect").

## 5. Required states for every screen
| State | Rule |
|---|---|
| Loading | Skeletons that match the final layout; jobs show real progress (stage + n/N) |
| Empty | One sentence on what the page does + the single action that fills it |
| Not connected | Names the integration and links to its setup; **never a sample chart** |
| Error | What failed, the request id, and a Retry button |
| Demo | A striped "DEMO" ribbon on any seeded data; demo orgs are flagged in the DB |

## 6. Charts (Recharts)
Lines for trends (clicks, impressions, position with the axis inverted), bars for comparisons, a stacked bar for issues by severity over crawls, and a donut only for a share of at most 4 parts. Every chart has a source caption ("Google Search Console · 1–30 Nov 2026") and a table fallback for screen readers.

## 7. Key screens
1. **Homepage** (marketing): hero ("Find, fix and report SEO problems — with proof"), 4 module cards, how it works (Connect → Audit → Fix/Write → Report → Grow), comparison against "5 separate tools", pricing table, FAQ, footer with legal links.
2. **Overview:** health score, open issues by severity, GSC clicks trend (if connected), content in review, leads by stage, recent jobs.
3. **Audit:** crawl settings wizard → live progress → issue groups → URL table → issue drawer with evidence + fix + "Apply via WordPress".
4. **Content workspace:** a three-pane layout with the brief on the left, the editor in the middle and live checks on the right; revision history and diff.
5. **Reports:** date range + compare, KPI tiles, charts, AI insights (each sentence links to its numbers), PDF preview, schedule.
6. **Leads:** search wizard → results table with score → lead drawer (audit, score breakdown, email draft) → pipeline board.
7. **Integrations:** a card per integration with its status and setup steps.
8. **Agents:** each agent's purpose, schemas, prompt version, its last runs and their validation results.
