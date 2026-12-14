/** Every tool in the platform, shared by the header mega-menu, the SEO Tools hub and the footer. */
export type Tool = {
  name: string; desc: string; group: "Research" | "Local" | "Content" | "Technical" | "Growth";
  /** standalone page, or a project workspace tab (opened as /projects/{id}?tab=...) */
  href?: string; tab?: string; needs?: "provider" | "llm"; badge?: string;
};

export const TOOLS: Tool[] = [
  { name: "Keyword Research", desc: "Volume, KD, intent, trends, local and long-tail keywords, clusters and a topical map", group: "Research", href: "/keywords", badge: "New" },
  { name: "Competitor Analysis", desc: "Keyword gaps, ranking comparison, top pages, content structure, actions", group: "Research", href: "/competitors", needs: "provider", badge: "New" },
  { name: "Local Keyword Research", desc: "Local, near-me and AI-search keywords, competitor gaps, NLP, a transparent score and GBP post ideas", group: "Local", href: "/local-keywords", badge: "New" },
  { name: "Local Rank Grid", desc: "Google Maps rankings across your service area, with a competitor leaderboard", group: "Local", href: "/local-grid", needs: "provider", badge: "New" },
  { name: "Local SEO", desc: "Local keywords, location pages and a Business Profile checklist", group: "Local", tab: "Local SEO" },
  { name: "Content Studio", desc: "SERP + AI-engine research, analysis, writing and code checks before approval", group: "Content", href: "/content" },
  { name: "Website Builder", desc: "Site map, responsive pages, schema and sitemap export", group: "Content", tab: "Website" },
  { name: "Website Audit", desc: "66 checks: indexing, content, links, speed, security, mobile, schema", group: "Technical", tab: "Audit" },
  { name: "Backlinks", desc: "Verify live links and score new link prospects", group: "Technical", tab: "Backlinks" },
  { name: "GEO / AI Search", desc: "Readiness for AI search and an AI answer test for brand mentions", group: "Growth", tab: "GEO", needs: "llm" },
  { name: "SEO Strategy", desc: "One 30/60/90-day plan from every agent's evidence", group: "Growth", tab: "Strategy" },
  { name: "Monitoring", desc: "Scheduled re-checks, change tracking and alerts", group: "Growth", tab: "Monitoring" },
  { name: "Email & WhatsApp", desc: "Campaign drafts, sent only after your approval", group: "Growth", tab: "Marketing" },
];

export const TOOL_GROUPS = ["Research", "Local", "Content", "Technical", "Growth"] as const;

export function toolHref(t: Tool, projectId?: number | null) {
  if (t.href) return projectId ? `${t.href}?project=${projectId}` : t.href;
  return projectId ? `/projects/${projectId}?tab=${encodeURIComponent(t.tab ?? "")}` : "/dashboard";
}

/** Where to open a saved result of this type. */
export const RESULT_HOME: Record<string, { label: string; href?: string; tab?: string }> = {
  keyword_explorer: { label: "Keyword Research", href: "/keywords" },
  competitor_gap: { label: "Competitor Analysis", href: "/competitors" },
  rank_grid: { label: "Local Rank Grid", href: "/local-grid" },
  local_keyword_research: { label: "Local Keyword Research", href: "/local-keywords" },
  content_research: { label: "Content Studio", href: "/content" },
  content_research_raw: { label: "Content Studio", href: "/content" },
  research_analysis: { label: "Content Studio", href: "/content" },
  content_brief: { label: "Content", tab: "Content" },
  content_draft: { label: "Content", tab: "Content" },
  audit_summary: { label: "Audit", tab: "Audit" },
  pagespeed: { label: "Audit", tab: "Audit" },
  keyword_summary: { label: "Keywords", tab: "Keywords" },
  competitor_measurements: { label: "Competitors", tab: "Competitors" },
  competitor_opportunities: { label: "Competitors", tab: "Competitors" },
  local_seo: { label: "Local SEO", tab: "Local SEO" },
  local_seo_measured: { label: "Local SEO", tab: "Local SEO" },
  backlink_check: { label: "Backlinks", tab: "Backlinks" },
  backlink_provider: { label: "Backlinks", tab: "Backlinks" },
  backlink_summary: { label: "Backlinks", tab: "Backlinks" },
  geo_readiness: { label: "GEO", tab: "GEO" },
  geo_visibility: { label: "GEO", tab: "GEO" },
  roadmap: { label: "Strategy", tab: "Strategy" },
  monitoring_report: { label: "Monitoring", tab: "Monitoring" },
  site_plan: { label: "Website", tab: "Website" },
  site_content: { label: "Website", tab: "Website" },
  validation_report: { label: "Approvals", tab: "Approvals" },
};
