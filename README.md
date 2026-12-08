# One-Stop SEO

A portable, static prototype for the FYP: Integrated Website Creation and SEO Optimization Using Human-Supervised Multi-Agent AI.

## Pages

- `index.html` — responsive SaaS homepage describing the proposed platform, workflow, AI agent architecture, human approval model, and planned features. Dashboard figures and agent diagrams are clearly illustrative.
- `website-starter.html` — browser-based landing-page starter that accepts business details and creates a preview with on-page metadata and downloadable HTML.

## Current implementation

The website starter is the current interactive product feature. The homepage labels other features as planned and does not claim live SEO data, connected AI agents, account sign-in, or WhatsApp/email delivery. The starter and project information remain in the browser; no backend or external API is connected.

## Run locally

Open `index.html` in a browser. Select **Get Started** to open the website starter. No package installation, build step, or network connection is required.

## Hosting portability

The current app uses plain HTML, CSS, and JavaScript with no hosting-provider dependency. It can be deployed to any host that serves static files. Keep future provider-specific services behind replaceable adapters, read credentials from hosting environment settings, and never commit API keys, passwords, or hosting credentials.

A future domain launch will need access to the chosen host and the domain DNS settings. Deployment steps depend on whether future versions add a backend or database.
