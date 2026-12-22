"""Application settings, read from environment variables or backend/.env."""
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    app_name: str = "One-Stop SEO"
    # SQLite for local development; set to a postgresql+psycopg:// URL for PostgreSQL.
    database_url: str = "sqlite:///./onestopseo.db"
    secret_key: str = "change-me-in-production"
    # Fernet key for stored integration secrets (WordPress application passwords). Empty: derived from SECRET_KEY.
    token_encryption_key: str = ""
    # Allow integrations on localhost / private IPs (only for a local test WordPress). Off by default (SSRF guard).
    allow_private_integrations: bool = False
    # Allow crawling/fetching localhost and private IPs (local testing only). Off by default (SSRF guard).
    allow_private_crawl: bool = False
    # After a restart, continue interrupted workflows from their last completed step (once per job).
    resume_interrupted_jobs: bool = True
    # Chrome/Chromium for rendered design analysis (found automatically when installed in the usual place).
    chrome_path: str = ""
    # Google OAuth client (free, from the user's own Google Cloud project) for Search Console + Business Profile.
    google_client_id: str = ""
    google_client_secret: str = ""
    # Must be listed under "Authorised redirect URIs" of that OAuth client. The site proxies /api to the backend,
    # so the default goes through the site's own address.
    google_redirect_uri: str = "http://localhost:3000/api/connections/google/callback"
    # Where the browser returns after the Google sign-in (the site's Settings page).
    app_public_url: str = "http://localhost:3000"
    # Google Ads API (Keyword Planner). Free; needs a developer token with Basic access. Can also be set in Settings.
    google_ads_developer_token: str = ""
    google_ads_customer_id: str = ""
    google_ads_login_customer_id: str = ""
    google_ads_api_version: str = "v26"
    # Bing Webmaster Tools API key (free; Bing Webmaster Tools > Settings > API access). Can also be set in Settings.
    bing_webmaster_api_key: str = ""
    access_token_minutes: int = 60 * 24
    cors_origins: str = "http://localhost:3000"

    # LLM provider: "anthropic", "openai", "groq" / "gemini" / "openrouter" / "cerebras" (free tiers),
    # "ollama" (free, local) or "none" (AI agents disabled).
    llm_provider: str = "none"
    anthropic_api_key: str = ""
    anthropic_model: str = "claude-sonnet-5-5"
    openai_api_key: str = ""
    openai_model: str = "gpt-4o-mini"
    llm_max_retries: int = 2
    # Free local AI (https://ollama.com): LLM_PROVIDER=ollama, no key; the Ollama app must be running.
    ollama_base_url: str = "http://localhost:11434"
    ollama_model: str = "llama3.1"
    ollama_num_ctx: int = 4096  # context window; research + prompt need more than Ollama's small default
    # Free cloud AI writers (free tiers with rate limits; sign up, create a key, paste it here).
    # All use the OpenAI-compatible chat API. Model names change: if a model is gone, the client picks
    # a similar one from the provider's /models list and records which model actually wrote.
    groq_api_key: str = ""
    groq_model: str = "openai/gpt-oss-120b"
    # used for a request when the main model hits its per-minute limit (each Groq model has its own limit)
    groq_fallback_models: str = "openai/gpt-oss-20b,qwen/qwen3.8-27b"
    openrouter_api_key: str = ""
    openrouter_model: str = "meta-llama/llama-3.3-70b-instruct:free"
    cerebras_api_key: str = ""
    cerebras_model: str = "llama-3.3-70b"
    gemini_writer_model: str = ""                      # empty = gemini_model; uses gemini_api_key
    writer_parallel: int = 6                           # cloud writers: sections written at the same time
    # Free Google results (Serper.dev: 2,500 free searches once, no card). Used when DataForSEO is not set.
    serper_api_key: str = ""
    # Surfer SEO API (paid: Peace of Mind or Enterprise plan). Adds Surfer's terms/structure/questions to the brief
    # and Surfer's own content score to the draft. Each article uses one Surfer Content Editor credit.
    surfer_api_key: str = ""
    surfer_workspace_id: str = ""                      # optional; the first workspace is used when empty

    # SEO data provider (DataForSEO). Leave empty to mark provider metrics as unavailable.
    dataforseo_login: str = ""
    dataforseo_password: str = ""

    # Content research sources (all optional; a source without a key is recorded as "not configured").
    # Model names change often: they are settings, and every stored response records the model the API reported.
    research_claude_model: str = "claude-sonnet-5-5"   # uses anthropic_api_key + the web search server tool
    research_openai_model: str = "gpt-5"               # uses openai_api_key + Responses API web_search tool
    gemini_api_key: str = ""
    gemini_model: str = "gemini-3.5-flash"             # Google Search grounding
    xai_api_key: str = ""
    xai_model: str = "grok-4"                          # xAI Responses API web_search tool
    perplexity_api_key: str = ""
    perplexity_model: str = "sonar"
    google_nl_api_key: str = ""                        # Google Cloud Natural Language (entities + salience)
    research_top_pages: int = 10
    keyword_density_limit: float = 3.0                 # percent; above this the draft is flagged for stuffing

    # Google PageSpeed Insights (optional key; works without one at low volume).
    pagespeed_api_key: str = ""
    # Local SEO audit: extra competitor sources (both optional).
    # Geoapify Places: free plan 3,000 credits/day, no card (https://myprojects.geoapify.com).
    geoapify_api_key: str = ""
    # Google Places API (New): billable after Google's monthly free cap (1,000 Text Search Enterprise calls);
    # needs a Google Cloud billing account. One call per audit. Leave empty to never use it.
    google_places_api_key: str = ""

    # WhatsApp Business Platform (Cloud API, Meta). The per-project access token is stored encrypted in the database
    # (Settings in Client Hunter); these two are app-wide, for the incoming webhook:
    whatsapp_verify_token: str = ""      # any random string; the same value goes in Meta's webhook settings
    whatsapp_app_secret: str = ""        # Meta app secret: verifies the X-Hub-Signature-256 of every webhook call
    whatsapp_api_version: str = "v24.0"  # Graph API version used for /messages
    whatsapp_daily_limit: int = 50       # most Cloud API messages per project per day (own safety cap)

    # Monitoring Agent: background scheduler that re-runs monitoring for projects that enabled it.
    monitor_scheduler_enabled: bool = True
    monitor_check_interval_seconds: int = 300

    # Email sending (optional). Without SMTP, approved email campaigns are marked "manual_required".
    smtp_host: str = ""
    smtp_port: int = 587
    smtp_username: str = ""
    smtp_password: str = ""
    smtp_from: str = ""
    smtp_use_tls: bool = True

    # Crawler limits.
    crawl_max_pages: int = 50
    crawl_delay_seconds: float = 0.5
    crawl_timeout_seconds: float = 12.0
    crawl_workers: int = 4  # parallel requests to the audited site (1 when robots.txt asks for a Crawl-delay >= 1 s)
    crawl_time_budget_seconds: float = 120.0  # page crawling stops here so a full audit ends in about 3 minutes
    crawl_check_budget_seconds: float = 40.0  # link, image and site-setting checks (run in parallel)
    # "Check the whole website": every page it can reach, still polite (robots.txt, Crawl-delay, same pace)
    crawl_full_max_pages: int = 1000
    crawl_full_time_budget_seconds: float = 900.0  # 15 minutes of crawling at most
    crawl_full_check_budget_seconds: float = 150.0
    crawler_user_agent: str = "OneStopSEO-Bot/0.1 (+academic project crawler)"
    crawl_render_js: bool = True  # render pages that are empty without JavaScript (Playwright + installed Chrome)
    crawl_render_max_pages: int = 15  # at most this many pages per crawl are rendered (each takes a few seconds)
    keyword_embeddings: bool = True  # Sentence Transformers for semantic keyword clustering when installed
    crawler_engine: str = "builtin"  # "builtin" or "scrapy" (Scrapy runs in its own process with AutoThrottle)

    # AI SEO CEO (research, monitoring and advice only; it never changes the platform).
    # Its own intelligence database. Empty: a SQLite file next to the app (ceo_intel.db).
    ceo_database_url: str = ""
    # How the CEO reads the platform. Empty: DATABASE_URL, opened read-only (SQLite mode=ro; PostgreSQL read-only
    # transactions). Best: a PostgreSQL role that only has SELECT (see docs/AI_CEO.md).
    ceo_platform_read_url: str = ""
    ceo_admin_emails: str = ""  # comma-separated; these users (and is_admin users) can open the Command Center
    ceo_worker_embedded: bool = True  # run the CEO worker inside the API process (False when a separate worker runs)
    ceo_ai_review: bool = False  # also ask the configured AI model for content reviews and summaries (uses quota)
    ceo_user_agent: str = "OneStopSEO-CEO/1.0 (+research reader; respects robots.txt)"
    github_token: str = ""  # optional; raises the GitHub API limit from 60 to 5,000 requests an hour
    telegram_bot_token: str = ""  # optional Telegram alerts (create a bot with @BotFather)
    telegram_chat_id: str = ""
    ceo_alert_email: str = ""  # where CEO alert emails go (uses the SMTP settings above)

    @property
    def llm_enabled(self) -> bool:
        if self.llm_provider == "anthropic":
            return bool(self.anthropic_api_key)
        if self.llm_provider == "openai":
            return bool(self.openai_api_key)
        if self.llm_provider == "ollama":
            return bool(self.ollama_base_url)
        if self.llm_provider in ("groq", "openrouter", "cerebras", "gemini"):
            return bool(getattr(self, f"{self.llm_provider}_api_key"))
        return False

    @property
    def seo_provider_enabled(self) -> bool:
        return bool(self.dataforseo_login and self.dataforseo_password)


settings = Settings()
