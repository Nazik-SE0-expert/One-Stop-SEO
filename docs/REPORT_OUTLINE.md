# FYP report outline: One-Stop SEO

This is a chapter plan for the final report. Each section names the material in this repository it draws on, so it can be written from what was actually built and measured.

## Chapter 1: Introduction
1.1 Background: SEO tools are spread across many paid products, and AI search (AI Overviews, ChatGPT, Perplexity) is changing how people find businesses.
1.2 Problem statement: small businesses need audit, content, local and AI-search work in one place, with trustworthy numbers and human control.
1.3 Objectives: integrated platform; multi-agent workflows; human approval with rollback; real-data-only reporting.
1.4 Scope and limitations: free data sources by default; paid providers optional (see 5.4).
1.5 Report structure.

## Chapter 2: Literature and product review
2.1 Search engine ranking fundamentals and Google's guidance (helpful content, E-E-A-T, spam policies). Source: `reports/Content ranking in Google and AI.md`.
2.2 Generative Engine Optimisation (GEO) research and AI answer citation studies. Same source.
2.3 Local SEO ranking factors (Business Profile, NAP consistency, reviews, location pages).
2.4 Existing tools compared (feature level only), and the gap this project fills. Source: `docs/LOCALFALCON_ANALYSIS.md` and `docs/platform-plan/`.
2.5 Multi-agent LLM systems and human-in-the-loop control.

## Chapter 3: Requirements and analysis
3.1 Stakeholders: business owner, SEO agency, client viewer.
3.2 Functional requirements, FR list. Source: `PLAN.md` milestones M1–M12.
3.3 Non-functional requirements: data honesty (labels: measured / provider / ai / heuristic), security, privacy, free-tier operation, robots.txt compliance.
3.4 Use cases and the approval workflow.
3.5 Design decisions and trade-offs. Source: `DECISIONS.md` D1–D17.

## Chapter 4: System design
4.1 Architecture: Next.js frontend, FastAPI backend, SQLAlchemy (SQLite / PostgreSQL), in-process job runner. Source: README "Architecture".
4.2 Agent design: Main Orchestrator, workflows and specialist agents; shared context; skipped vs failed steps; resumable jobs (D17).
4.3 Data model: users, organisations, projects, tasks, agent results, approvals, integrations, leads.
4.4 Approval, execution and rollback design (WordPress before/after hashes, verification by reading back).
4.5 Security design: JWT auth, tenant isolation, encrypted integration secrets (Fernet), SSRF guard, secrets in `.env`.
4.6 External data sources and how they fail gracefully. Source: `docs/FREE_SERVICES.md`.

## Chapter 5: Implementation
5.1 Technology stack. Source: README "Implementation facts".
5.2 Website audit and site analysis.
5.3 Keyword research with free sources and the labelled KD estimate (D13).
5.4 Content research and writing pipeline (brief, long-form writing, quality checks, bulk mode, content calendar).
5.5 AI visibility: multi-engine, multi-run rates; "why not visible".
5.6 Local SEO and Business Profile audit; OpenStreetMap competitors.
5.7 WordPress auto-fix through the REST API and Application Passwords (D14).
5.8 Design suggester: style extraction, WCAG contrast, originality check.
5.9 Leads and CRM: discovery, lead audit scoring, outreach with consent checks.
5.10 Reports (HTML/PDF) and the llms.txt / robots.txt generators.
5.11 Deployment: Docker Compose, CI, resumable jobs.

## Chapter 6: Testing and evaluation
6.1 Strategy: unit/API tests with fakes for every outside service; live checks; browser checks. Source: `docs/TESTING_REPORT.md`.
6.2 Automated test results: 126 tests, by module.
6.3 Audit accuracy on the seeded site: precision and recall 1.00.
6.4 Live results on a real business site: the demo project (`backend/scripts/create_demo.py`).
6.5 Security testing: tenancy sweep and SSRF.
6.6 Limitations found: Overpass availability, variability of AI answers, untested live WordPress writes, Docker not run locally.

## Chapter 7: Conclusion and future work
7.1 Objectives achieved, mapped to milestones. Source: `PROGRESS.md`.
7.2 Future work: Search Console / Analytics; Business Profile API write access after Google approval; JavaScript rendering in the crawler; a Redis queue for multiple backend replicas; scheduled AI-visibility tracking.

## Appendices
A. User guide (`docs/USER_GUIDE.md`)
B. Setup and run steps (README)
C. API reference (Swagger at `/docs`)
D. Decision log (`DECISIONS.md`)
