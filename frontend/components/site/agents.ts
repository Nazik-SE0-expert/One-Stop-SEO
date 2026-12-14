/** The Main AI Orchestrator and the 15 specialist agents, shared by the header, footer and home page. */
export type AgentGroup = "Orchestration" | "Build" | "Research" | "Strategy & monitoring" | "Marketing";

export type AgentInfo = {
  slug: string;
  name: string;
  short: string;
  group: AgentGroup;
  color: string; // Tailwind text colour for the neon accent
  tab: string; // project tab where the agent's results appear
};

export const AGENTS: AgentInfo[] = [
  { slug: "orchestrator", name: "Main AI Orchestrator", short: "Understands your request and coordinates every agent", group: "Orchestration", color: "text-violet-300", tab: "Overview" },
  { slug: "website", name: "Website Design & Development Agent", short: "Site map, responsive pages, schema, sitemap and export", group: "Build", color: "text-sky-300", tab: "Website" },
  { slug: "content-research", name: "Content Research Agent", short: "Google, Bing, Yahoo, AI Overview, 5 AI search engines and the top 10 pages; model, date and raw response stored", group: "Build", color: "text-sky-300", tab: "Content" },
  { slug: "content-analyst", name: "Content Analyst Agent", short: "Intent, coverage matrix, content gaps, entities and outline from the research only", group: "Build", color: "text-sky-300", tab: "Content" },
  { slug: "content", name: "Human-Written Content Agent", short: "Writes from approved facts; [FACT NEEDED] blocks approval; code checks before you review", group: "Build", color: "text-sky-300", tab: "Content" },
  { slug: "validation", name: "Validation Agent", short: "Flags invented facts, guarantees, spam and SEO limit breaks", group: "Build", color: "text-orange-300", tab: "Approvals" },
  { slug: "keywords", name: "Keyword Research Agent", short: "Ideas, intent and clusters; volumes only from a real provider", group: "Research", color: "text-emerald-300", tab: "Keywords" },
  { slug: "competitors", name: "Competitor Analysis Agent", short: "Measures rival pages and finds topic gaps", group: "Research", color: "text-emerald-300", tab: "Competitors" },
  { slug: "audit", name: "Website Audit Agent", short: "66 checks: indexing, content, links, speed, security, mobile, schema", group: "Research", color: "text-emerald-300", tab: "Audit" },
  { slug: "backlinks", name: "Backlink Checker & Suggestion Agent", short: "Verifies live links and scores new prospects", group: "Research", color: "text-yellow-200", tab: "Backlinks" },
  { slug: "local", name: "Local SEO Agent", short: "Local keywords, location pages and Business Profile checklist", group: "Research", color: "text-yellow-200", tab: "Local SEO" },
  { slug: "geo", name: "GEO Agent", short: "Readiness for AI search and an AI answer test for brand mentions", group: "Research", color: "text-violet-300", tab: "GEO" },
  { slug: "strategy", name: "Full SEO Strategy Agent", short: "One 30/60/90-day plan from every agent's evidence", group: "Strategy & monitoring", color: "text-yellow-200", tab: "Strategy" },
  { slug: "monitoring", name: "Monitoring Agent", short: "Scheduled re-checks, change tracking and alerts", group: "Strategy & monitoring", color: "text-orange-300", tab: "Monitoring" },
  { slug: "whatsapp", name: "WhatsApp Agent", short: "Consent-based template drafts with an opt-out line", group: "Marketing", color: "text-orange-300", tab: "Marketing" },
  { slug: "email", name: "Email Agent", short: "Campaigns and follow-ups, sent only after approval", group: "Marketing", color: "text-orange-300", tab: "Marketing" },
];

export const AGENT_GROUPS: AgentGroup[] = ["Orchestration", "Build", "Research", "Strategy & monitoring", "Marketing"];
