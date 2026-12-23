# Page Optimizer (`/page-optimizer`, workflow `page_optimization`)

The Page Optimizer improves **one existing page**. It runs in a fixed order and nothing is rewritten first:

| Step | Agent | Phases of the brief | What it does |
|---|---|---|---|
| 1 | Page Context Agent (new) | 1, 2, 9, 10, 11, 13 | Reads robots.txt, the sitemap, the homepage and up to 40 pages of the site (or the last audit crawl). Records the target page's title, description, headings, images, links, calls to action, prices, claims and technical state. Finds other pages that target the same keyword. **Saves the original page (HTML, text, metadata, SHA-256) before anything else.** |
| 2 | Content Research Agent | 3 | Search results and the top competitor pages, plus competitor URLs you supply. robots.txt is respected. |
| 3 | Content Analyst Agent | 4, 5 | Intent, gaps and an outline. |
| 4 | Human-Written Content Agent, rewrite mode | 6, 7 | Rewrites the page and keeps its correct facts. The length comes from the original page and the competitor pages, not a fixed word count. Prices, phone and WhatsApp details from the page count as verified facts; anything else missing becomes `[FACT NEEDED]`. |
| 5 | Independent Page Validator (new) | 3, 4, 8, 12, 14 | Builds the gap table, keyword map, link check, checks A–J, an optional AI second opinion and the 14-part report. |

Steps 2–4 do not run if the page could not be read.

## Statuses

Every section of the final report has exactly one status:

- **COMPLETED**: verified and done.
- **PENDING**: needs your input or approval.
- **FAILED**: attempted but unsuccessful.
- **NOT AVAILABLE**: the data or capability is missing. The reason is always given.
- **NOT REQUIRED**: no action is needed.

## Independent validation (checks A–J)

These checks are computed from the data. They do not reuse the writer's own score.

- **A. Search intent:** the answer comes in the first 2–3 sentences; a commercial page has a call to action.
- **B. Originality:** the share of 5-word phrases shared with any competitor page.
- **C. Factual accuracy:** covers four things.
  - `[FACT NEEDED]` markers.
  - Numbers found in no source (the original page, your facts or the research).
  - Details from the original page that the draft dropped: prices, phone numbers, emails and repeated names.
  - New claims such as "best", "guaranteed" or "certified".
- **D. Keyword naturalness:** a stuffing check.
- **E. Topical coverage:** topics that 3 or more competitor pages cover.
- **F. User experience:** paragraph length and reading ease.
- **G. Trust:** stock filler phrases, and whether the page's real contact details were kept.
- **H. Links:** every link is opened. External links must come from the research or the page itself.
- **I. Conversion:** a call to action is present.
- **J. AI search readability:** question headings or an FAQ, plus lists or tables.

The AI second opinion keeps an issue only if the sentence it quotes really appears in the draft. It is labelled as a second opinion, because the same provider may have written the draft.

After you edit the draft in the editor, **Re-validate after editing** runs the checks again. It lists the problems that are now verified as fixed and any new ones. Every check is kept as a new version.

## Safety

- The workflow never publishes. The draft waits in Approvals and the live page is unchanged.
- The original page is stored as the first step of every run.
- When WordPress is connected, small fixes (alt text, links, meta description) are applied through WordPress Auto-fix only after approval, with a stored backup and rollback. A full body replacement is not applied automatically, because page builders store content in their own formats.
- Only public pages are fetched, robots.txt is respected, and the crawler identifies itself (no browser disguise).

## What is NOT AVAILABLE without configuration

| Item | Why | How to enable |
|---|---|---|
| Live Google competitors (sections 3 and 6, checks B and E) | DuckDuckGo's free endpoint answers automated readers with a bot check, which is not bypassed | Set `SERPER_API_KEY` (2,500 free searches), use DataForSEO, or enter competitor URLs in the form |
| PageSpeed / Core Web Vitals | The shared Google quota is often used up (HTTP 429) | A free `PAGESPEED_API_KEY` |
| Google index status | Needs Search Console | Not implemented |
| AI-search citations | Paid model APIs | Optional keys (see FREE_SERVICES.md) |

## Heuristics (labelled as such in the report)

- **Page type:** URL, schema and calls to action. Commercial schema such as Service, Offer or TouristTrip, or prices together with a contact link, means a service page, even if WordPress adds a date.
- **Intent without search results:** the keyword's wording first, then the page's purpose.
- **"Call to action near the top":** within the first 150 words.
- **Claims:** a pattern match. "Best for families" and "the best time to go" are not claims; "we are the best company" is.

## Tested

- `backend/tests/test_page_optimizer.py`, 9 tests, covering:
  - page analysis;
  - the problem list;
  - cannibalisation and length;
  - validation that passes clean drafts and flags bad ones;
  - required inputs;
  - a full workflow through the API (backup, approval, 14 sections, AI review dropping unquotable issues, re-validation, another user denied);
  - regressions for false positives found on a real page.
- `tests/test_orgs_tenancy.py`: confirms a user from another organisation gets 404 on all three new routes.
