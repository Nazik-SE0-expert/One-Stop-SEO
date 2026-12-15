# DECISIONS

Every choice made where the briefs were ambiguous or the computer couldn't do what they suggested. The newest decisions are at the bottom.

| # | Date | Decision | Why |
|---|---|---|---|
| D1 | 2026-12-15 | **Extend the existing One-Stop SEO app; don't start a new "RankForge" repo.** The product name stays One-Stop SEO and can be renamed later in one place (the README and UI strings). | About 70% of both briefs already runs, with 76 tests (audit, content writer, keywords, local grid, GEO, approvals). Rewriting it would lose tested work. |
| D2 | 2026-12-15 | **SQLite on this PC; Postgres-ready code; Docker Compose provided for a server** (milestone M11) | This PC has no Docker, 7.8 GB RAM with about 0.8 GB free, and 7.3 GB disk free. Postgres, Redis and Celery can't run here alongside Chrome. |
| D3 | 2026-12-15 | **Background jobs: thread pool + persistent `tasks` table** (status, progress, retry; interrupted jobs are marked at start-up and offered for retry). Celery is optional in production. | Works without Redis. Progress and results are in the database, so nothing is lost when the PC shuts down. |
| D4 | 2026-12-15 | **No PyTorch / sentence-transformers / spaCy models on this PC.** Similarity and clustering use pure-Python TF-IDF + cosine and word shingles. The embedding provider stays pluggable. | Python 3.15 has no stable wheels for torch, and the model downloads (about 2 GB) don't fit in 7.3 GB of free disk. TF-IDF is transparent, deterministic and testable. |
| D5 | 2026-12-15 | **Default writer: Groq free tier** (gpt-oss-120b, falling back to gpt-oss-20b and qwen). Fallback chain: Gemini → OpenRouter → Cerebras → Ollama. | Measured 6–7k words in about 1.5–2.5 min. Ollama on this CPU runs at about 4 tokens/s, which is too slow as the default but stays available offline. |
| D6 | 2026-12-15 | **SERP data: DuckDuckGo HTML + Google Autocomplete by default; SearXNG URL optional (`SEARXNG_URL`); Serper/DataForSEO optional with the user's own key.** | Free, no key needed. SearXNG needs a server, which isn't possible on this PC. |
| D7 | 2026-12-15 | **Keep the current dashboard design** (owner's instruction 2026-12-14). New modules reuse the existing sidebar, cards and tables. | The owner asked for the same dashboard. |
| D8 | 2026-12-15 | **Google Business Profile: "audit + suggestions" mode by default.** Applying changes needs Google's API access approval plus OAuth, built as an adapter that stays off until configured. | Google grants GBP API access per project after an application. We never ask for a Google password. |
| D9 | 2026-12-15 | **Google AI Overviews: a best-effort check through an optional paid SERP adapter, otherwise "not checked".** LLM visibility uses the free LLM APIs, shown as a rate across N runs. | No free official API exists, and answers vary between runs. |
| D10 | 2026-12-15 | **Git lives in the project folder** (tracking GitHub `main`). Commits are local after each milestone; pushing waits for the owner's OK. | The brief asks for commits per milestone. Pushing is outward-facing. |
| D11 | 2026-12-15 | **PROJECT_STATUS.md (Master Prompt) and PROGRESS.md (RankForge) are one file:** PROGRESS.md. PROJECT_STATUS.md only points to it. | Avoids two status files drifting apart. |
