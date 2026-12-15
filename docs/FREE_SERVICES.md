# Free services register

Brief requirement (Master Prompt §1A): before using any external service, record whether it is free, its limits, whether billing is needed, its auth, any commercial-use restrictions and the fallback.

Status as of 2026-12-15. Quotas change, so **check the provider's page before relying on a number**. "Measured" means we saw the value in that provider's response headers. Everything else comes from provider documentation, as remembered at the time of writing.

| Service | Used for | Free? | Limits (approx.) | Billing info required? | Auth | Commercial-use notes | Fallback if unavailable |
|---|---|---|---|---|---|---|---|
| Groq API | Default AI writer | Free tier | Per model, measured: 8,000 tokens/min, 1,000 requests/day (gpt-oss-120b) | No | API key | Free-tier terms apply; paid tiers exist | Next provider in the chain |
| Google Gemini API (incl. Grounding with Google Search) | Writer / live AI visibility engine | Free tier | Per-model requests/min and requests/day | No | API key | Free-tier prompts may be used by Google to improve products, so don't send private data | Next provider |
| OpenRouter `:free` models | Writer / visibility runs | Free models | Low daily cap without credits | No | API key | Per model licence | Next provider |
| Cerebras API | Writer | Free tier | Per-minute and per-day token caps | No | API key | Free-tier terms | Next provider |
| Ollama (local) | Offline writer | Free, open source | Your hardware (about 4 tokens/s here) | No | None | Model licence (e.g. Llama, Qwen, Gemma) | — (last resort) |
| DuckDuckGo HTML results | SERP research | No official API | Polite rate (we wait between calls) | No | None | Unofficial; may block automated use | Serper (user key), SearXNG (self-hosted) |
| Google Autocomplete (suggest endpoint) | Keyword ideas, questions | Public endpoint, no official API | Polite rate | No | None | Unofficial | Bing suggest, DDG results |
| SearXNG (self-hosted) | SERP research | Open source | Your server | No | None | AGPL | DDG HTML |
| Serper.dev | Google SERP (optional) | 2,500 free searches, once | One-time credit | No | API key | Paid after the credit | DDG HTML |
| Google PageSpeed Insights API | Core Web Vitals (lab + field) | Free | Daily quota per key; works without a key at low volume | No | Optional API key | Google API terms | Lab checks in our crawler (response time, page size) |
| Chrome UX Report (CrUX) API | Real-user field data | Free | Per-minute quota | No | API key | Google API terms | "Field data unavailable" |
| Google Search Console API | Clicks, impressions, CTR, position, cannibalisation evidence | Free | Per-site and per-minute quotas | No | OAuth (owner's Google account) | Site owner's own data | Title/H1/content similarity only, labelled |
| Google Analytics 4 Data API | Sessions, conversions | Free | Token-based quotas per property | No | OAuth | Owner's own data | "Not connected" |
| Bing Webmaster API | Bing performance | Free | Daily quota | No | API key from Bing Webmaster Tools (verified site) | Owner's own data | "Not connected" |
| Google Trends (public web endpoints, httpx; pytrends not used, D12) | Monthly relative interest | Unofficial, free | Rate-limited (HTTP 429), can change without notice | No | None | Unofficial use of a public site | "Trends unavailable" |
| OpenStreetMap Overpass API | Local competitors, leads | Free | Fair use (about 10k requests/day and size limits on public instances) | No | None | ODbL: attribution required | Nominatim search, CSV import |
| Nominatim | Geocoding | Free | Max 1 request/s, no bulk use | No | None (send a user agent) | ODbL attribution | Manual coordinates |
| Google Places API (New) | Better local data (optional) | Free monthly usage caps per SKU | Caps per SKU | **Yes**: a Google Cloud billing account is needed | API key | Google Maps Platform terms (storage limits) | OSM Overpass |
| Google Business Profile APIs | GBP audit and updates | Free | Quotas set after approval | No | OAuth + **access application approved by Google** | Owner's own profile | Audit + suggestions mode (manual entry) |
| WordPress REST API | Auto-fix, publishing | Free (core) | The site's own limits | No | Application password (WP 5.6+), HTTPS | — | Manual instructions |
| Common Crawl | Basic backlink discovery | Free | Large files; use the index API | No | None | Common Crawl terms | "Backlink data unavailable" |
| Reddit API | Questions people ask | Free for limited, non-commercial use | Requests/min per OAuth client | No | OAuth app | Commercial use needs agreement | Autocomplete questions |
| DataForSEO | Volumes, difficulty (optional) | **Paid** (pay as you go) | — | Yes | Login + password | — | Values shown as "unavailable" |
| Surfer SEO API | Content guidelines (optional) | **Paid** (top plans only) | — | Yes | API key | — | Our own SERP-based checks |

**Never:** leaked or shared keys, scraping Google results pages directly, scraping Google Maps or LinkedIn, or auto-renewing free trials.
