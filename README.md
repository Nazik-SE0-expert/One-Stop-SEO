# One-Stop SEO

A local-first final-year project prototype for integrated website creation and human-supervised SEO workflows.

## Implemented modules

- `index.html` — responsive product homepage.
- `website-starter.html` — browser-based website draft builder.
- `seo-audit.html` — crawl-limit controls, live progress, page reports, severity/category filters, issue search and pagination, robots/sitemap details, JSON/CSV export, print-to-PDF, optional PageSpeed/Gemini, and human-approved WordPress fixes.
- `server.js` — zero-dependency Node backend. It serves the pages and provides SSRF-protected crawl jobs, sitemap discovery, issue reports, AI, PageSpeed, and WordPress REST endpoints.

## Run locally

1. Install Node.js 20 or newer.
2. In this folder run `npm start`.
3. Open `http://127.0.0.1:8765/` for the homepage or `http://127.0.0.1:8765/seo-audit.html` for the audit module.
4. Run `npm test` for the backend safety and HTML-inspection unit tests.

No npm packages are required. Audit results and encrypted WordPress rollback backups are written to `data/`, which is ignored by Git. If no backup key is configured, the server generates a local 32-byte key file in that ignored folder.

## SEO audit behavior

The server crawls up to the selected limit (25, 50, 100, or 250 public URLs, or Entire site up to a 5,000-page safety cap) starting at the submitted URL and following internal links and URLs from sitemap indexes/child sitemaps. The selected maximum is a safety cap. “Entire site” follows public links and sitemap URLs up to 5,000 pages; pages hidden from both may remain undiscovered. The report shows discovered, successful, failed, redirected, blocked, remaining, and coverage counts, and labels partial results. It reads the robots.txt content and applies Allow/Disallow patterns with a sequential request delay. It checks up to twenty links and twenty image URLs. It validates DNS results and pins requests to resolved public addresses; private, reserved, loopback, link-local, local-domain, non-HTTP(S), and custom-port targets are blocked. It does not bypass login or access controls. The score is a transparent prototype issue-weight score, not a Google ranking metric.

The audit checks title/description presence, length and duplicates; heading text/count/duplicates/hierarchy; image alt attributes, decorative blank alt, duplicate alt, and broken image URLs; canonical/noindex/robots headers, HTTPS, redirects, URL shape, JSON-LD parsing, Open Graph, hreflang, language/form/link accessibility, sitemap URL errors/redirects/canonical/noindex mismatches, and sampled link statuses. Link and image issues include source and destination evidence; timeouts/access blocks are not labeled confirmed broken. Semantic header, navigation, footer, and their sampled link signals are summarized separately. HTML parsing is a lightweight built-in parser, so malformed markup and JavaScript-rendered pages may not be interpreted like a full browser crawler. JavaScript rendering, contact-detail correctness, mobile menu usability, and Google Search Console indexing data remain unavailable.

Google PageSpeed Insights runs only when a user selects the option. It makes one request for mobile or desktop, or two for both. An API key is optional for occasional experiments; configure `PAGESPEED_API_KEY` when using a Google Cloud project/quota. Lab scores/metrics and affected-resource opportunities are separate from field data, and unavailable field data remains blank.

Gemini recommendations run only when the user explicitly requests a fix plan and `GEMINI_API_KEY` is set. The backend sends a bounded list of collected issue evidence, requests stateless processing (`store: false`), and validates returned issue IDs. AI suggestions are never applied by the model. The user can edit or reject every proposal.

## WordPress fixes

1. In WordPress, create a revocable **Application Password** for a user who can edit pages or posts.
2. In SEO Audit, connect the HTTPS site using the username and generated Application Password. Do not enter a normal administrator password.
3. Run an audit, review a supported missing title, meta description, or image-alt finding, then edit and approve it individually.
4. The server saves an encrypted backup before submitting a change, verifies the returned value, and offers restore while the connection and backup are available.

WordPress REST metadata fixes only work when the site exposes one of the supported SEO metadata fields for editing (`_yoast_wpseo_title`, `_yoast_wpseo_metadesc`, `rank_math_title`, `rank_math_description`, `_aioseo_title`, `_aioseo_description`). Missing image alt text is applied by changing only the selected image tag in the page/post content. If a field is unavailable or a page cannot be matched, no change is made. Normal admin passwords are never accepted or stored. WordPress credentials are held only in server memory and are cleared when disconnected or when the local server stops.

## Environment configuration

Copy `.env.example` as a reference. Set variables in the terminal or hosting secret manager before starting Node; this project intentionally has no environment-file parser dependency.

- `PAGESPEED_API_KEY` — optional Google PageSpeed Insights API key.
- `GEMINI_API_KEY` — optional Google AI Studio Gemini API key.
- `GEMINI_MODEL` — optional Gemini model ID; defaults to `gemini-3.8-flash`.
- `BACKUP_ENCRYPTION_KEY` — optional 64-character hex key. If omitted, a local key is generated in ignored `data/local.key`.
- `HOST` / `PORT` — default to `127.0.0.1:8765`.

## Hosting and security boundary

The pages remain static HTML/CSS/JavaScript, and the backend uses Node's built-in HTTP, HTTPS, DNS, and crypto modules. This keeps the project easy to transfer to a Node-capable host without a framework migration. The audit service deliberately refuses non-loopback binding: it has no account system or per-user authorization yet. Do not expose it publicly or point a public domain at this development server. A hosted release needs real authentication/authorization, HTTPS termination, CSRF defenses, managed secret storage, per-user encrypted credentials, durable database migrations, background jobs, and an abuse/rate-limit policy. Keep provider-specific connections behind separate adapters as the project grows.

Search Console OAuth, authenticated/private-site crawling, Playwright rendering, true background queue persistence, competitor comparisons, scheduled audits, a white-label/standalone PDF renderer, schema.org semantic validation, full contact-data validation, and production account/database support are not implemented yet. Print-to-PDF uses the browser print dialog. The current workflow is an honest local FYP prototype rather than a production multi-tenant service.
