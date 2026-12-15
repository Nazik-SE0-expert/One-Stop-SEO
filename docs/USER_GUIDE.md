# One-Stop SEO: user guide

One-Stop SEO audits a website, finds keywords and competitors, writes content, checks visibility in AI answers, improves local search presence and finds new clients.

You stay in control: **nothing on your website, your Business Profile or your outgoing messages changes until you approve it**, and approved website changes can be rolled back.

## How to read the numbers

Every figure carries a label saying where it came from:

| Label | Meaning |
|---|---|
| **measured** | Read from your site or a live page by our crawler |
| **provider** | From a data service (e.g. DataForSEO, OpenStreetMap) |
| **ai** | Written or judged by an AI model. Check it before use. |
| **heuristic** | Our own rule-based estimate, explained next to it (e.g. "est." keyword difficulty) |

When a source isn't connected or didn't answer, you see **"unavailable"** or **"not checked"**, never a made-up number.

## Getting started

1. Open http://localhost:3000 and choose **Register**.
2. Click **+ New project**. Enter your business name, website, main keyword and country.
3. Open the project on the **Dashboard** and run the **Website audit** first. Most other tools use its crawl.

The app never asks for your Google password. Connections use app passwords or API keys that you create and can revoke.

## The tools (left sidebar)

| Tool | What you do there |
|---|---|
| **Dashboard** | Your projects, recent jobs and pending approvals. Start any workflow, or type a request ("audit my site") and the orchestrator plans it. |
| **Website Audit** | Crawls up to the page limit you set, respecting robots.txt. Lists issues by severity with how to fix each. Optional PageSpeed check. |
| **On-page SEO** | Title, meta description and heading proposals per page. Each becomes an approval. |
| **Keyword Research** | Keyword ideas, clusters and intent from free sources (Google Autocomplete, DuckDuckGo, Trends). Volume and difficulty appear only with a DataForSEO key; free difficulty estimates are marked "est.". |
| **Local Keyword Research** | Keywords for your city and service. |
| **Local SEO & Business Profile** | Checks that your name, address and phone match across your site and your Business Profile, plus your LocalBusiness schema and missing location pages. Lists nearby competitors from OpenStreetMap. Gives AI drafts for your profile description, posts and review replies, to copy into Google yourself. |
| **Competitors Analysis / Gap Checker** | Who ranks for your keywords, and the keywords they have that you don't (needs DataForSEO). |
| **GEO / AI Research** | Whether AI crawlers can read your site, and whether AI answers mention you. Questions are asked several times per engine, so you see a rate, plus "why not visible" reasons. Also generates **llms.txt** and **robots.txt** for you to upload. |
| **Content Writing** | Researches a keyword, builds a brief and writes a long article. Download as DOCX or HTML. **Bulk mode** queues up to 20 keywords, written one at a time. **Content calendar** suggests topics your site doesn't cover yet (CSV or calendar file). |
| **WordPress Auto-fix** | Connect WordPress with an **Application Password** (WordPress → Users → Profile → Application Passwords). The tool proposes missing alt text, internal links and meta descriptions. Each change waits in Approvals, is checked after it is applied, and can be rolled back. |
| **Design Suggester** | Give a reference site you like. Get 3 original page concepts that keep readable colour contrast. Preview them on mobile or desktop and download the HTML. |
| **Leads & CRM** | Find businesses in a category and city, audit their websites, and track them through stages. Outreach emails are drafts and need your approval; sending needs SMTP settings. People marked "do not contact" are never emailed. |
| **Backlinks Suggestion / Backlink Checker** | Link opportunities, and a check that your existing links are live. |
| **Reports** | The full project report as HTML, or **Download PDF**. |
| **Team & Workspaces** | Invite colleagues as owner, admin, member or client viewer. Client viewers can only read. |

## Approvals and rollback

Anything that would change a website, a Business Profile or send a message appears under **Approvals**. Each one shows:
- the current value,
- the proposed value,
- the reason.

You can edit a proposal, then approve or reject it. Approved WordPress changes are verified by reading the page back afterwards. **Rollback** restores the previous value, as long as nobody has edited the page since.

## Long jobs

Audits and articles run in the background. You can leave the page.

If the server restarts in the middle of a job, the job continues once from where it stopped. If it is interrupted again, it shows **failed**, and **Retry** runs it again.

## Settings and keys

API keys go in `backend/.env`; start from `backend/.env.example`. Every key is optional. Without a key, its features show "not configured".

Free options are listed in `docs/FREE_SERVICES.md`:
- Groq, Gemini or OpenRouter for AI;
- DuckDuckGo and Autocomplete for search data;
- OpenStreetMap for local data.
