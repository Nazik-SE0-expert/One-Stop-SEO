# PROGRESS

Read [PLAN.md](PLAN.md) first. This file records what is done, what is next and known issues, and is updated after every milestone.

## Current state (2026-12-15)
- **Runs locally:** backend `http://127.0.0.1:8000` (start with `start.ps1`, or uvicorn); frontend `http://localhost:3000`.
  - On this low-RAM PC use `npx next build` then `npx next start -p 3000`. Dev mode runs out of memory once Chrome is open.
- **Tests:** `backend/.venv/Scripts/python -m pytest` in `backend/` (76 passing at the start of M1).
- **Git:** the project folder tracks `origin/main` (GitHub Nazik-SE0-expert/One-Stop-SEO). Commits are local; push after the owner's OK.

## Milestones
- [x] **M0 (2026-12-14):** workspaces, roles, tenant isolation, versioned migrations, Team page, platform plan docs.
- [x] **M1 Setup (2026-12-15):** environment checked (Windows 11, i5-8365U 4C/8T, 7.8 GB RAM, 7.3 GB disk free, Python 3.15, Node 24, no Docker). Written: PLAN.md, DECISIONS.md, PROGRESS.md and docs/FREE_SERVICES.md. Git set up in the project folder.
- [ ] M2 Site Audit advanced
- [ ] M3 Content Writer polish
- [ ] M4 Keyword Research
- [ ] M5 AI Visibility Checker
- [ ] M6 Local SEO + GBP
- [ ] M7 WordPress auto-fix
- [ ] M8 Design Suggester
- [ ] M9 Leads + CRM
- [ ] M10 Reports + extras
- [ ] M11 Deployment (Docker Compose, CI)
- [ ] M12 Finish (testing report, user guide, demo, report outline)

## Known issues
- Low free RAM: the Next dev server crashes; use the production build (see above).
- The Groq key was pasted in chat on 2026-12-11. The owner should rotate it.
- Disk is nearly full (7.3 GB free), so no large ML models.
