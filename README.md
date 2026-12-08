# One-Stop SEO

One-Stop SEO is a prototype for connecting website creation with SEO work in one workspace.

## Home page

Open `index.html` to see the local prototype dashboard. It includes navigation, project creation, and a getting-started path. Projects are stored in browser local storage only; there is no account or server sync.

## Website starter

Open `website-starter.html` to generate a responsive landing-page draft from supplied business details. Review the draft and download it as standalone HTML.

## Current scope

Implemented: home dashboard and browser-based website starter (Objective O1).

Planned: website crawling and SEO audit, keyword and competitor research, roadmap generation, agent orchestration, reporting, and authorized marketing integrations.

The prototype does not call an AI model or SEO provider, and it does not measure search volume, rankings, or competitor data. Review all generated content and add verified contact details before publishing.

## Hosting and domain portability

The current app is plain HTML, CSS, and JavaScript with no build step or hosting-provider dependency. It can be deployed to any web host that serves static files. Keep this property where practical as the project grows.

When backend features are added, keep provider-specific services behind replaceable adapters, read credentials from the hosting platform's environment settings, and never commit API keys, passwords, or hosting credentials. Document required environment variables and deployment steps without including their secret values.

A future move to a domain and hosting account will require access to the selected host and the domain's DNS settings. The exact deployment steps depend on the provider and whether the finished app includes a backend or database.
