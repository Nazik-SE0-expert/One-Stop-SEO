# One-Stop SEO

<p align="center"><picture>
  <source media="(prefers-color-scheme: dark)" srcset="frontend/public/brand/logo-full-dark.svg">
  <img src="frontend/public/brand/logo-full.svg" alt="One-Stop SEO: Research, Optimise, Rank" width="460">
</picture></p>

Integrated website creation and SEO optimisation using human-supervised multi-agent AI.
Final Year Project, BS-IT.

> Repository layout: `backend/` (FastAPI) and `frontend/` (Next.js) are the current platform. The earlier zero-dependency Node prototype is kept in [`prototype-node/`](prototype-node/). API keys go in `backend/.env` (copy `backend/.env.example`); `.env` and the SQLite database are never committed.

## Run it

Double-click `start.ps1` (or run it in PowerShell). It starts both servers:

- Frontend: http://localhost:3000
- API docs (Swagger): http://localhost:8000/docs

### Share it with other people

Run `share.ps1` (right-click → Run with PowerShell). It starts the app if needed and prints:

- **Same Wi-Fi:** `http://<this-pc-ip>:3000` for phones and laptops on your network.
- **Any network:** a public `https://….trycloudflare.com` link (free Cloudflare quick tunnel; install it once with `winget install --id Cloudflare.cloudflared -e`). The link is copied to the clipboard, works while the PC is on and the window is open, and changes each time.

Only the website is shared: the browser calls `/api` on the site and Next.js passes it to the backend on the same PC (`frontend/next.config.ts`), so the backend is never exposed. Anyone with the link can create an account, so share it only with people you trust.

To start them by hand:

```powershell
# terminal 1
cd backend
.venv\Scripts\python.exe -m uvicorn app.main:app --port 8000

# terminal 2
cd frontend
npm run dev
```

### First-time setup on a new machine

```powershell
cd backend
python -m venv .venv
$env:DISABLE_SQLALCHEMY_CEXT = "1"   # see note below
.venv\Scripts\python.exe -m pip install --no-binary sqlalchemy -r requirements.txt
copy .env.example .env               # then edit SECRET_KEY and any API keys
cd ..\frontend
npm install
```

**Windows note:** Smart App Control / Application Control on this machine blocks SQLAlchemy's
compiled Cython modules. Installing SQLAlchemy with `DISABLE_SQLALCHEMY_CEXT=1` and
`--no-binary sqlalchemy` uses the pure-Python version, which works the same.

**Low-memory PCs:** `npm run dev` can run out of memory on 8 GB machines. Use a production build instead:
`$env:NODE_OPTIONS="--max-old-space-size=1200"; npx next build; npx next start -p 3000`.

### PostgreSQL without Docker (Windows)

1. Download the official "Windows x86-64" binaries zip from https://www.enterprisedb.com/download-postgresql-binaries
   (check it against the `.sha256` file next to it) and extract `pgsql\bin`, `pgsql\lib` and `pgsql\share` to
   `%USERPROFILE%\pgsql`.
2. `%USERPROFILE%\pgsql\bin\initdb.exe -D %USERPROFILE%\pgdata -U onestop -W -A scram-sha-256 -E UTF8 --locale=C`
   (choose a password), add `listen_addresses = 'localhost'` to `pgdata\postgresql.conf`, start it with
   `pg_ctl -D %USERPROFILE%\pgdata -l %USERPROFILE%\pgdata\server.log start` and create the database:
   `psql -U onestop -h localhost -d postgres -c "CREATE DATABASE onestopseo"`.
3. Copy the existing data (stop the backend first; the SQLite file is left unchanged as the backup):
   `.venv\Scripts\python scripts\sqlite_to_postgres.py sqlite:///./onestopseo.db postgresql+pg8000://onestop:PASSWORD@localhost:5432/onestopseo`
4. Set `DATABASE_URL=postgresql+pg8000://onestop:PASSWORD@localhost:5432/onestopseo` in `backend/.env`.
   `start.ps1` starts PostgreSQL before the backend and waits until it is ready. To start PostgreSQL automatically when
   you sign in to Windows (no administrator rights needed), run `deploy\windows\install-autostart.ps1` once. The test suite can run on PostgreSQL too:
   `$env:TEST_DATABASE_URL="postgresql+pg8000://...:5432/onestopseo_test"` (that database is emptied first).

The driver is `pg8000` (pure Python), because application control on this PC blocks compiled database drivers.

### Open-source tools

| Tool | Used for | Setup |
|---|---|---|
| all-MiniLM-L6-v2 (the Sentence Transformers model) | Semantic keyword clustering | Download `config.json`, `tokenizer.json` and `model.safetensors` from https://huggingface.co/sentence-transformers/all-MiniLM-L6-v2 into `backend/models/all-MiniLM-L6-v2/`. It runs in numpy (`app/services/minilm.py`); the `sentence-transformers` package is used instead if it can be loaded. Without the files, clustering uses character-trigram similarity |
| Scrapy | Optional crawl engine (`CRAWLER_ENGINE=scrapy`): robots.txt, AutoThrottle, retries; same page measurements as the built-in crawler | In requirements |
| Playwright | Pages that are empty without JavaScript are measured after rendering (`CRAWL_RENDER_JS`, at most `CRAWL_RENDER_MAX_PAGES` per crawl) | In requirements; drives the installed Chrome, no browser download |
| Lighthouse | Local lab scores when PageSpeed Insights is unavailable | `cd tools\lighthouse; npm install` |
| spaCy (`en_core_web_sm`) | Named entities in top-ranking pages (`app/services/nlp.py`) | Optional. **Blocked on this PC** by application control (its compiled modules cannot load), as is PyTorch; the rule-based entity method is used here |
| BeautifulSoup + lxml | HTML parsing | In requirements |

### Run with Docker (PostgreSQL)

```powershell
copy .env.example .env                  # set POSTGRES_PASSWORD
copy backend\.env.example backend\.env   # set SECRET_KEY and any API keys
docker compose up --build               # http://localhost:3000
```

### Demo project

With the backend running, create a demo project from a real public website. The script registers an account, creates the project, runs the audit and the AI-readiness check, and waits for them to finish:

```powershell
cd backend
.venv\Scripts\python.exe scripts\create_demo.py --url https://your-site.com --keyword "your main keyword" --country "Pakistan" --email you@example.com
```

### Documentation

- [User guide](docs/USER_GUIDE.md)
- [Testing report](docs/TESTING_REPORT.md)
- [Report outline](docs/REPORT_OUTLINE.md)
- [Decisions](DECISIONS.md)
- [Progress](PROGRESS.md)
- [Free services](docs/FREE_SERVICES.md)
- [AI SEO CEO (read-only research and monitoring agent)](docs/AI_CEO.md)
- [Database maintenance log](docs/DATABASE_MAINTENANCE.md)
- [Page Optimizer (research, rewrite and validate one existing page)](docs/PAGE_OPTIMIZER.md)

### Run the tests

```powershell
cd backend
.venv\Scripts\python.exe -m pytest -v -s
```

## Integrations (backend/.env)

| Setting | Enables | Without it |
|---|---|---|
| `LLM_PROVIDER=anthropic` + `ANTHROPIC_API_KEY` (or `openai` + `OPENAI_API_KEY`, or `ollama` for a free local model with no key) | All AI agents: website generation, content, intent, roadmap (AI), on-page proposals, local SEO, outreach and campaign drafts | Crawl, audit, backlink measurement and the rule-based roadmap still work; AI steps fail with a clear message |
| `DATAFORSEO_LOGIN` + `DATAFORSEO_PASSWORD` | Keyword volume/CPC/difficulty/trends, competitor keyword gaps, top pages, the Google Maps local rank grid, competitor and prospect discovery | Metrics show as "unavailable"; Keyword Research falls back to AI ideas and local patterns without metrics; Competitor Analysis and the Rank Grid cannot run |
| `SMTP_*` | Sending approved email campaigns and Monitoring alert emails | Approved campaigns are marked "manual_required"; alerts show only in the app |
| `GEMINI_API_KEY`, `XAI_API_KEY`, `PERPLEXITY_API_KEY`, `GOOGLE_NL_API_KEY` (+ the Anthropic/OpenAI keys and DataForSEO) | Research sources for the content pipeline: Gemini with Google Search grounding, Grok web search, Perplexity Sonar, entity salience; Claude and ChatGPT web search use the existing keys | Each missing source is stored as "not configured"; the pipeline still crawls any URLs you supply |
| Google sign-in (`GOOGLE_CLIENT_ID`/`SECRET`, redirect `http://localhost:3000/api/connections/google/callback`) + `GOOGLE_ADS_DEVELOPER_TOKEN`/`CUSTOMER_ID`, or the same in **Settings → Data connections** | Google Ads Keyword Planner: verified monthly volume, 12-month history, advertiser competition, bid range (never shown as difficulty). Search Console: your real queries, clicks, impressions, positions, cannibalization | Volume/CPC/trend show as unavailable; Search Console columns hidden; cannibalization falls back to titles/H1 of crawled pages |
| `GEMINI_API_KEY` (free tier from Google AI Studio) | AI Search prompt ideas, entities, AI brief outlines (labelled AI-written) | Uses the main `LLM_PROVIDER`; without any AI, AI Search groups only collected phrases |
| `BING_WEBMASTER_API_KEY` | Bing query stats for your own verified site | Bing columns unavailable |
| `PAGESPEED_API_KEY` (optional) | Higher Google PageSpeed quota | PageSpeed still works at low volume when you tick it on an audit |
| `MONITOR_SCHEDULER_ENABLED` (default true), `MONITOR_CHECK_INTERVAL_SECONDS` (default 300) | Background scheduler that runs monitoring for projects that switched it on | Monitoring runs only when you click it |

## Architecture (report Chapter 4)

```
Next.js UI  ->  FastAPI  ->  Main Orchestrator  ->  specialist agents  ->  crawler / LLM / DataForSEO / DB
                                     |                                            |
                                     +-- task statuses --> Approvals (human) --> Execution service --> Validation
```

| Layer | Code |
|---|---|
| Presentation | `frontend/app`, `frontend/components` |
| Application (auth, projects, API, approvals) | `backend/app/routers`, `backend/app/security.py` |
| AI intelligence (orchestrator + agents) | `backend/app/agents/` |
| Data and execution | `backend/app/services/` (crawler, audit rules, LLM client, DataForSEO, execution, renderer, report), `backend/app/models.py` |

### Agents implemented

| Agent | File | What it does | Data label of output |
|---|---|---|---|
| Main AI Orchestrator | `agents/orchestrator.py` | Understands a plain-language request (AI, or keyword rules without a model), shows a plan, runs agents in order, tracks tasks, pauses for approval | AI or rule-based (plan) |
| Website Design & Development Agent | `agents/website.py`, `services/site_render.py` | Site map, URLs, metadata; responsive HTML with JSON-LD, sitemap.xml, robots.txt, ZIP export | AI |
| Keyword Research Agent | `agents/research.py` | Ideas, intent, clusters | Provider (metrics), AI or rule-based (intent) |
| Competitor Analysis Agent | `agents/research.py` | Crawls competitor pages, topic gaps | Measured + AI (opportunities) |
| Website Audit Agent | `agents/research.py`, `services/audit_rules.py`, `services/crawler.py`, `services/pagespeed.py` | 66 checks in 9 categories (below); optional Google PageSpeed (Core Web Vitals) | Measured (+ Provider for PageSpeed) |
| Human-Written Content Agent | `agents/website.py` | Pages, FAQs and briefs in a natural style; an editor pass rewrites sections with stock AI phrases | AI |
| On-Page SEO Agent | `agents/website.py` | Title, description and H1 proposals as approvals | AI |
| Backlink Checker & Suggestion Agent | `agents/backlinks.py` | Verifies existing backlinks (live, follow/nofollow, anchor, indexable); scores prospects with the Section 4.6 formula; outreach drafts | Measured (+ Provider list, AI drafts) |
| Local SEO Agent | `agents/strategy.py` | Local keywords, location pages, Business Profile checklist | AI + measured site signals |
| GEO Agent (FR-13) | `agents/geo.py` | AI-search readiness (AI crawler access in robots.txt, entity schema, sameAs, FAQ content, llms.txt, ...) and an AI answer test for brand mentions | Measured (readiness), rule-based (score), AI (answer test) |
| Full SEO Strategy Agent | `agents/strategy.py` | 30/60/90-day roadmap from audit, keyword, competitor, local, GEO, backlink and monitoring evidence | AI, or rule-based without a model |
| Monitoring Agent | `agents/monitoring.py` | Re-crawl and compare with the previous crawl: uptime, SSL expiry, new/fixed issues, page changes, alerts; background schedule; email alerts via SMTP | Measured |
| Validation Agent | `agents/validation.py` (+ `website.py::validate_page_change` after approval) | Flags invented phone numbers, emails, prices and history claims, ranking guarantees, SEO limit breaks, keyword stuffing, stock AI phrases, readability, spam words, missing WhatsApp opt-out | Rule-based |
| WhatsApp Agent / Email Agent | `agents/marketing.py` | Consent-filtered campaign drafts; email sends via SMTP only after approval | AI drafts |

**Website Audit Agent check categories:** crawlability and indexing (20), titles/descriptions/content (13),
links (8), images (4), speed (4), security (6), mobile and accessibility (7), structured data and social (3),
international (1). The full list with severities is `ISSUE_TYPES` in `services/audit_rules.py`, and the API
returns it at `GET /api/projects/{id}/audit`.

**GEO answer test honesty note:** the configured AI model answers buyer questions from its own knowledge and the
platform measures whether the business is named. This is a simulation, not a live measurement of Google AI
Overviews, ChatGPT search or Perplexity, and it is labelled that way in the UI and report.

### Navigation

A fixed left sidebar (a drawer on phones; there is no top header) with: Dashboard, Login, Keyword Research
(`/keywords`), Local Keyword Research (`/local-keywords`), Competitors Analysis (`/competitor-analysis`, free page
crawl), Competitors Gap Checker (`/competitors`, keyword gaps via DataForSEO), GEO / AI Research (`/geo`), Website
Audit (`/audit`), On-page SEO (`/on-page`), Page Optimizer (`/page-optimizer`), Content Writing (`/content`), Backlinks Suggestion (`/backlinks`) and
Backlink Checker (`/backlink-checker`). Every tool page has a project picker (`?project=`). The Local Rank Grid,
Reports and the project workspace are linked from the dashboard.

### Keyword Research, Competitor Analysis and Local Rank Grid

**Keyword Research v2** (`/keywords`): search configuration (keyword, website, country, city, language, Google/Bing,
device, depth, business terms) → tabs **Overview** (totals, intent mix, keyword types, trend), **Keywords** (sortable,
filterable table with column picker, pagination, multi-select, bulk save to lists, CSV/Excel), **AI Search** (prompt
ideas per assistant, kept apart from measured data; no AI volumes are claimed), **Clusters** (intent + similarity + SERP
overlap; merge, split, move, rename, page type, URL; saved per run), **Opportunities** (adjustable weights, factor
breakdown; a relative score, not a ranking probability), **Research tools** (questions, long-tail, local, competitors,
keyword gap, striking distance, SERP analysis, cannibalization, keyword → URL, topics and entities), **Lists** (named
lists, primary/secondary roles, notes, target pages, CSV/Excel) and **History** (compare two sessions). Any keyword or
cluster opens a **content brief** (page type, intent, H1, outline, questions, entities, internal links). Every value
carries source, date, country, language and whether it is verified or an estimate. Data connections are managed in
**Settings → Data connections** (encrypted per workspace, test, usage, disconnect); API calls are cached, rate-limited
and retried.

**Results follow your inputs** (`services/relevance.py`). Each run works out a *service area*: the **City / area** field
if filled, otherwise the places your website mentions (saved audit pages, or a short robots-respecting read of up to 6
pages). The target country is treated as the searchers' country, not the area. Suggestions are also requested as
"keyword + place" for the area's main places. Every keyword is then sorted: in your area, no place, elsewhere in the same
country (kept, flagged), another location (left out), or off-topic (captions, games, jobs, licences, news, word
meanings, other-language phrases; left out). Nothing is deleted: the **left-out list** shows each keyword with its
reason and exports to CSV. Clusters are grouped by place and by the words beyond the main keyword; the pillar is the
main keyword. These are rules, not a model, and are labelled that way. Place names come from **GeoNames**
(cities over 15,000 people, regions and countries; https://www.geonames.org, licensed CC BY 4.0), built into
`backend/app/data/places.json.gz` by `backend/scripts/build_places.py`.

Standalone pages in the header, each with a project picker, run history, filters, sorting, CSV export and a
"how each figure is produced" panel. The design follows the LocalFalcon review in `docs/LOCALFALCON_ANALYSIS.md`.

| Page | Workflow / service | What it shows |
|---|---|---|
| `/keywords` | `keyword_explorer` / `services/keyword_explorer.py` | Ideas (Labs keyword ideas + suggestions + autocomplete + city/"near me" variants), volume, KD, CPC, intent, 12-month trend and 3-month change, primary/secondary keywords, long-tail / low-competition / local / question flags, opportunity score, clusters, a topical map (pillar + supporting pages), content gaps and striking-distance keywords for your domain |
| `/local-keywords` (also the project's **Local SEO** tab) | `local_keyword_research` / `services/local_keywords.py` | Inputs: business category, seed, city, neighbourhoods, country, website, competitor sites, research mode (full / local / competitor gaps / NLP). Pipeline: business analysis (crawl your site) → free Google Autocomplete discovery → city / area / near-me expansion → conversational AI-search questions → competitor topic gaps (crawl their sites) → intent → entities, related terms, questions, clusters → **Local Keyword Score** → final report (primary, secondary, NLP terms, entities, locations, GBP post ideas). Two lists (Traditional / AI Search), `+` to collect keywords, CSV/JSON export |
| `/competitors` | `competitor_gap` / `services/competitor_gap.py` | Discovered or named competitors; you-vs-them table; every keyword classified missing / weak / shared / strength / unique; top pages per domain; measured content structure of their top pages; rule-based recommendations, each showing its rule |
| `/local-grid` | `rank_grid` / `services/rank_grid.py` | 3×3 to 9×9 grid of live Google Maps searches around a centre point (address lookup via OpenStreetMap Nominatim), Leaflet map with coloured rank pins, point details (top 3), a leaderboard of every business seen, comparison with the previous scan |
| `/tools`, `/reports`, `/dashboard` | `GET /api/dashboard` | Tool hub; every saved result with open/JSON/CSV and the printable report; project cards with the latest headline numbers |

**Local Keyword Score** (our own formula; Local Falcon's WYN formula is not public): search demand 20%, commercial
intent 25%, business relevance 20%, competition opportunity 15%, local relevance 10%, lead potential 10%. Demand is the
provider's search volume, or, without a provider, the keyword's position in Google Autocomplete (a relative signal,
never shown as a volume); generated phrases with no evidence score 0 for demand. Difficulty is left out without a
provider and each keyword shows what share of the weights it used. It runs at zero cost: Google Autocomplete and
crawling are free, DataForSEO and AI are optional, and `LLM_PROVIDER=ollama` gives free local AI ideas
(`OLLAMA_BASE_URL`, `OLLAMA_MODEL`, default `llama3.1`).

Rank grid metrics use our own names: **avg rank (found)**, **avg rank (all points, not found = 21)**,
**top-3 share** and **top-3 reach**. They are computed from the provider's ranks and labelled that way.
The opportunity score, clusters, topical map, gap classes and recommendations are heuristics and are labelled Rule-based.

### Workflows

`site_audit`, `keyword_research`, `competitor_analysis`, `roadmap`, `existing_site_seo` (Section 4.5.2: audit,
keywords, competitors, local, GEO, backlinks, strategy), `new_website` (Section 4.5.1: keywords, design,
content, validation), `content_brief`, `onpage_optimization`, `backlink_research`, `local_seo`, `geo_analysis`,
`monitoring`, `email_campaign`, `whatsapp_campaign`, `content_research_write`, `keyword_explorer`, `local_keyword_research`, `competitor_gap`, `rank_grid`, `page_optimization` (one existing page: context, research, rewrite, independent validation; see docs/PAGE_OPTIMIZER.md). Content, on-page and campaign workflows end with the
Validation Agent, whose findings appear on each approval card.

### Content research and writing pipeline (`content_research_write`)

Open it from the header (**Content Studio**, `/content`) or a project's **Content** tab.
- **Content types:** blog post, landing page, service page, product description, or rewrite/optimise existing content (pasted text or your page's URL).
- **Brand voice:** a style description or sample, used for style only and never as facts.
- **Brief only:** stops after research and analysis.
- **Simple form:** keyword, search intent (auto or chosen; a chosen intent is labelled *user*), target location, your website and word count; everything else is under "More options".
- **Internal links** (`services/internal_links.py`): your pages come from the last site-audit crawl or a fresh crawl of up to 40 pages (robots.txt respected), so every target URL is real (*measured*). Pages are ranked by topic overlap with the draft (*heuristic*); utility pages and pages about the exact same keyword are skipped, and pages whose topic contains the keyword are flagged as possible cannibalisation. Anchors are 2-5 word phrases that describe the target page, preferably already in the draft, never this page's main keyword or "click here", each target and anchor used once, about one link per 150 words. Links are inserted into AI drafts; structured drafts get them as notes in the right section. The writer model gets the page list too, and its links are kept only if the URL is one of your pages. A check flags drafts whose same-site links point to pages that were not found.
- **Writers:** pick per run (Claude, OpenAI or free local Ollama); greyed out when not set up. The default is `LLM_PROVIDER`. With Ollama (installed here with `llama3.2:3b`), the brief is rule-based and the model writes the article section by section (direct answer, each H2 at a set length, FAQ answers, key takeaways, meta description) as plain text, which small local models handle reliably. On a laptop CPU (about 4 tokens/s) a 1,200-word article takes roughly 15-20 minutes.
- **Free research sources:** when DataForSEO is not set, competitor pages come from DuckDuckGo's free HTML results (labelled DuckDuckGo, not Google), sub-questions from Google Autocomplete, and entities from a rule-based extractor (Google NL is used when `GOOGLE_NL_API_KEY` is set). AI-search answers (ChatGPT, Perplexity...) have no free source and are reported as not available.
- **Free cloud writers:** Groq, Google Gemini, OpenRouter (`:free` models) and Cerebras have free tiers with rate limits. Create a key on the provider's site, put it in `backend/.env` (`GROQ_API_KEY`, `GEMINI_API_KEY`, `OPENROUTER_API_KEY`, `CEREBRAS_API_KEY`) and choose the writer on the page. All four use the OpenAI-compatible chat API. On a rate limit (429) the client waits and retries; if a configured model has been retired it picks the closest model from the provider's `/models` list and records which model wrote.
- **Long articles (6,000-7,000 words):** from about 2,200 words the writer plans an outline of up to 16 H2 sections with 2-3 H3 sub-sections each, writes every sub-section separately with the research terms for that part and a list of what is already covered (to avoid repetition), tops up sections that come out short once, then adds 6 key takeaways and up to 10 FAQ answers. Internal links scale to about one per 200 words (up to 30, each target page once). With the local model a 6,500-word article takes roughly 70-90 minutes; with Groq or Cerebras a few minutes.
- **Free Google results:** `SERPER_API_KEY` (serper.dev, 2,500 free searches once) gives Google top 10, People Also Ask and related searches when DataForSEO is not set. Without either, DuckDuckGo results are used (labelled as such).
- **Surfer SEO (optional, paid):** with `SURFER_API_KEY` (Surfer's Peace of Mind or Enterprise plan; Surfer API v2) the research step creates a Surfer Content Editor and adds Surfer's terms (with suggested counts), structure and questions to the brief; the finished draft is uploaded to it and Surfer's content score and AI-search score are shown with the label provider. Each article uses one Surfer credit. Built from Surfer's published v2 documentation and tested with a fake server; not yet tested against a live Surfer account.
- **Several pages at once:** "Generate SEO Content" starts a background job and clears the keyword and location for the next page. The Generating list shows each job's live progress (research, outline, "Writing: 12 of 18 parts done") and an Open draft link when ready. Jobs cut off by a server restart are marked "Interrupted" at start-up and can be run again with Retry.
- **Speed with Groq (free):** default model `openai/gpt-oss-120b` (Groq retired Llama 3.3 70B). Cloud writers write one request per H2 section (with its H3s) and all FAQ answers in one request, up to 6 in parallel. Each Groq model has its own free budget (8,000 tokens per minute, 1,000 requests per day), so the client books tokens per model across all running jobs and spreads requests over `GROQ_FALLBACK_MODELS` (`openai/gpt-oss-20b`, `qwen/qwen3.8-27b`); the draft label lists every model that wrote part of it. Measured on this machine: a 6,000-7,000-word article in about 1.5-2.5 minutes, two long articles at the same time in about 1.5 minutes each. A part that is still refused is retried once at the end; if that fails it becomes a [WRITE] marker (which blocks approval) instead of losing the article.
- **Works without an AI key:** with `LLM_PROVIDER=none` the analyst becomes rule-based (label heuristic) and the writer produces a structured draft: title, H1, H2s from competitor headings and Google Autocomplete questions, FAQ, LocalBusiness/Article JSON-LD, with `[WRITE: ...]` instructions where prose is needed. `[WRITE]` markers block approval, like `[FACT NEEDED]`. For full drafts at no cost use Ollama (`LLM_PROVIDER=ollama`).
- **Author and local inputs:** author name, credentials and first-hand experience notes (Google's "who, how, why"); city/service area, address and phone for local pages and schema.
- **Research-based checks** (from `reports/Content ranking in Google and AI.md`), grouped Google / AI Overviews & LLMs / Local / Facts, each with its basis: leftover chatbot text (blocks approval), AI-style phrases, author byline, dated years, readability, answer-first self-contained sections, related sub-questions answered (Google Autocomplete as an observable stand-in for query fan-out), evidence density (statistics, cited sources, quotations; GEO paper, KDD 2024), city in title/H1/opening, and a doorway-page check (5-word shingle similarity with city names masked against your other drafts; the 35%/60% thresholds are ours, Google publishes none). Nothing here guarantees rankings or AI citations.
- **Content score:** 0–100 (heuristic) comparing the draft with the stored SERP research (SEO basics, competitor topics, entities, related terms, questions answered, length against the top pages). Parts with no research data are left out, not scored as zero.

1. **Content Research Agent** collects, per keyword/country/language:
   - Google top 10, People Also Ask, related searches and the AI Overview (DataForSEO `serp/google/organic/live/advanced`; "not triggered" when Google shows none)
   - Bing and Yahoo top 10 (DataForSEO)
   - Answers and cited sources from ChatGPT (OpenAI Responses API, `web_search` tool), Gemini (Google Search grounding), Claude (Messages API, `web_search_20260318` server tool), Grok (xAI Responses API `web_search`; the old Live Search `search_parameters` is deprecated) and Perplexity Sonar
   - The full text of the top pages through our crawler (robots.txt respected)
   - Entities and salience (Google Cloud Natural Language `analyzeEntities`)
   - Related keywords and Google autocomplete (DataForSEO, labelled provider-reported)
   - Related sub-questions from Google's free public autocomplete endpoint (`fan_out`; unofficial, failures recorded; no volumes)

   Every response is stored with its provider, the model name the API reported, the date and the raw response (`content_research_raw`), because AI answers change between runs. Cursor is not a research source and is not included.

   The research JSON (`content_research`) holds:
   - intent with evidence
   - the top pages (title, headings, word count, content type, unique angle)
   - the AI Overview text and cited domains
   - each AI answer with its sources
   - common headings, rare topics (covered by only 1–2 pages), FAQs, entities and related terms
2. **Content Analyst Agent** runs the analyst prompt over `<research_data>` only (`research_analysis`, label AI).
3. **Human-Written Content Agent** runs the writer prompt. Its sources of truth are the approved business facts, the analysis and the research data, and missing facts become `[FACT NEEDED: ...]`.
4. **Code checks** (`services/content_checks.py`, not AI) run before the draft is saved and again on every edit:
   - title ≤ 60 characters and meta description ≤ 160
   - keyword in the title, H1, first 100 words and an H2
   - direct answer within the first 60 words
   - keyword density under `KEYWORD_DENSITY_LIMIT`
   - every content gap covered
   - numbers, phones, emails and names that are not in the approved facts are flagged
   - originality = manual review
5. **Approval:** the draft is an `approve_content` item, edited and approved in the Content tab.
   - `PUT /api/approvals/{id}/content` saves edits and re-runs the checks.
   - The decision endpoint returns **409 while any [FACT NEEDED] remains**.
   - The label always stays "AI-generated by {model} on {date}".

Orchestrator endpoints: `GET /api/agents` (catalogue), `POST /api/projects/{id}/orchestrate` (plan only; nothing runs).

Task statuses: `queued`, `running`, `awaiting_approval`, `completed`, `failed` (Section 4.7).

### Human approval and changes (Section 5.5)

- Agents never change anything directly. Proposed changes become `Approval` rows that show the current value, the proposed value and the reason.
- The user can edit a proposal before approving it.
- Approved changes to **generated** pages are backed up, applied, validated (the field holds the new value, the page renders, exactly one H1) and rolled back automatically if validation fails. The user can also roll back by hand.
- Approved changes to **external** sites are marked `manual_required`, because no CMS integration exists yet.
- Campaigns are re-checked for consent and unsubscribes at send time.

### AI SEO CEO (`/ceo`)

A read-only agent runs around the clock and watches several things:
- the platform's own runs (keyword, content and audit quality, failures, module health);
- Google's official update channels and third-party SEO news;
- competitors' public sites and open-source SEO projects.

It writes prioritised findings, alerts (in-app, email, Telegram) and daily, weekly and monthly reports to its own database.

It **cannot change the tool**. Five things stop it:
1. a SELECT-only database role;
2. read-only sessions;
3. a statement filter;
4. a session that refuses to save;
5. tests that fingerprint every platform table before and after it runs.

Approving a recommendation only records the decision. Only the owner can open it: an admin or `CEO_ADMIN_EMAILS`. See [docs/AI_CEO.md](docs/AI_CEO.md).

## Not implemented yet (future iterations)

- Google Search Console and Analytics (rankings, clicks, impressions); PageSpeed is implemented
- Google Business Profile **write** access: needs Google's API approval plus OAuth. Today the app audits the profile and drafts the text, which you paste into Google yourself.
- JavaScript rendering of pages (the crawler reads server HTML only)
- Automatic plagiarism checking against the web (drafts are checked for phrase overlap with the competitor pages that were researched)
- WhatsApp Business API sending
- A Redis-backed job queue for several backend replicas (one process with resumable jobs is used; see DECISIONS.md D16)
- Scheduled (recurring) rank-grid scans and AI-visibility tracking (each check is stored, so history builds up as you run it)
- Google Ads Keyword Planner data (needs a developer token)

## Implementation facts for report Chapter 5.2

| Item | Actual value |
|---|---|
| Frontend framework | Next.js 16.5.1, React 19.3.1, Tailwind CSS 4.3.3, TypeScript 5, Leaflet 1.9 (OpenStreetMap tiles) |
| Backend framework | FastAPI 0.166.0 on Uvicorn 0.56.0 |
| Programming languages | Python 3.15.2, TypeScript |
| Database | SQLite via SQLAlchemy 2.1.10 for development; PostgreSQL 17 via psycopg 3.3.10 in Docker Compose |
| AI model / API | Configurable: Anthropic Messages API (default `claude-sonnet-5-5`) or OpenAI Chat Completions, called over HTTPS with httpx 0.29.0 |
| Agent framework | Custom orchestrator (no LangGraph), thread-pool execution, resumable after a restart |
| SEO data provider | DataForSEO (Labs `keyword_ideas`, `keyword_suggestions`, `keyword_overview`, `ranked_keywords`, `competitors_domain`, `relevant_pages`; SERP `google/organic`, `google/autocomplete`, `google/maps`; `backlinks/backlinks/live`), optional |
| Performance data | Google PageSpeed Insights API v5 (Lighthouse lab data + CrUX field data when available), optional |
| Audit evaluation | 66 checks; seeded test site: precision 1.00, recall 1.00 (`tests/test_audit.py`) |
| Automated tests | 126 pytest tests (see [docs/TESTING_REPORT.md](docs/TESTING_REPORT.md)) |
| Crawler tools | httpx 0.29.0, BeautifulSoup 4.15.0, lxml 6.2.1, `urllib.robotparser` |
| Auth | JWT (PyJWT 2.15.1), bcrypt 5.1.0 password hashing |
| Tests | pytest 9.2.0; GitHub Actions CI (`.github/workflows/ci.yml`) |
| Reports / security libraries | fpdf2 2.9.0 (PDF), cryptography 51.0.1 (Fernet encryption of stored secrets) |
| Operating system | Windows 11 Pro |

Update this table if you change the stack.
