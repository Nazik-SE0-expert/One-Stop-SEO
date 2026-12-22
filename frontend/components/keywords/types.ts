/** Keyword Research v2: shared types and pure helpers (no React). */

export type Meta = { source: string; type: string; verified: boolean; collected_at: string; country: string; language: string; note?: string };
export type Factors = { volume: number | null; difficulty: number | null; difficulty_kind: "vendor" | "estimate" | null; intent: number; relevance: number; competition: number | null };

export type KwRow = {
  keyword: string; volume: number | null; cpc: number | null; competition: string | number | null;
  difficulty: number | null; intent: string | null; intent_label: string | null; trend: (number | null)[];
  sources: string[]; position: number | null; ranking_url: string | null; words: number; long_tail: boolean;
  low_competition: boolean; local: boolean; question: boolean; trend_change: number | null;
  opportunity: number | null; cluster_id: number; cluster: string; role: "primary" | "secondary" | "other";
  difficulty_est?: { value: number | null; label: string; method?: string; reason?: string;
    top?: { url: string; domain: string; title: string }[];
    evidence?: { results: number; strong_sites: string[]; exact_match_titles: number; home_pages: number; source: string; fetched_at?: string } };
  trend_label?: string;
  // v2
  meta?: Record<string, Meta>; type?: string; cpc_low?: number | null; cpc_high?: number | null; ad_competition_index?: number | null;
  trend_months?: string[]; factors?: Factors; opportunity_missing?: string[]; opportunity_band?: "high" | "medium" | "low" | null;
  gsc?: { clicks: number; impressions: number; ctr: number; position: number }; bing?: { clicks: number; impressions: number; position: number | null };
  location?: { status: "in_area" | "nearby" | "none" | "unknown_area"; places: string[] };
  serp_features?: string[] | null; suggested_url?: { url: string; title: string; match: number } | null;
};

export type Cluster = {
  id: number; name: string; keywords: string[]; size: number; total_volume: number | null; avg_difficulty: number | null; main_intent: string | null;
  primary_keyword?: string; secondary_keywords?: string[]; page_type?: string; suggested_url?: string; content_opportunity?: string;
  difficulty_kind?: string | null; avg_opportunity?: number | null; edited?: boolean; note?: string;
};
export type MapPage = { cluster_id: number; role: string; primary_keyword: string; secondary_keywords: string[]; page_type: string; total_volume: number | null; avg_difficulty: number | null; already_ranking: string[] };
export type Overview = {
  keywords: number; total_volume: number | null; with_volume: number; volume_source: string | null;
  avg_difficulty: number | null; difficulty_kind: "vendor" | "estimate" | null; difficulty_count: number;
  avg_cpc: number | null; cpc_kind: "cpc" | "bid_range_mid" | null;
  opportunities: { high: number; medium: number; low: number; unscored: number };
  intents: Record<string, number>; types: Record<string, number>; questions: number; long_tail: number; local: number; clusters: number;
  trend: { months: string[]; values: number[]; keywords: number; change_pct: number | null; peak_month: string | null; source: string } | null;
  sources: Record<string, number>;
};
export type AiSearch = {
  rules: Record<string, string[]>; ai: Record<string, string[]> | null; ai_source: string | null; entities: string[];
  related_topics: string[]; related_topics_found?: { topic: string; mentions: number }[]; groups: { key: string; label: string }[];
};
export type Explorer = {
  seed: string; country: string; language: string; locations: string[]; domain: string; generated_at: string;
  mode: "provider" | "ai_ideas" | "no_provider" | "free_sources"; provider: string | null; errors: string[];
  free_sources?: { autocomplete?: { queries: number; failed: number; errors: string[]; fetched_at: string; engine?: string };
    difficulty_estimates?: { keywords: Record<string, number | null>; label: string; source: string };
    trends?: { status: string; error?: string; source?: string; note?: string; fetched_at?: string } };
  summary: { keywords: number; with_metrics: number; total_volume: number | null; avg_difficulty: number | null; intents: Record<string, number>; long_tail: number; low_competition: number; local: number; questions: number; ranking: number; clusters: number };
  rows: KwRow[]; clusters: Cluster[]; topical_map: { pillar: string | null; pages: MapPage[] };
  content_gaps: { keyword: string; volume: number | null; difficulty: number | null; intent: string; opportunity: number | null }[];
  striking_distance: { keyword: string; position: number; url: string | null; volume: number | null; difficulty: number | null }[];
  labels: Record<string, string>;
  // v2 (older runs do not have these)
  search_engine?: string; device?: string; depth?: string; business_terms?: string[]; notes?: string[];
  sources_used?: { name: string; status: string; rows?: number; error?: string }[];
  gsc?: { site: string; start: string; end: string; queries: number; added: number; device: string } | null;
  bing?: { site: string; queries: number } | null;
  overview?: Overview; ai_search?: AiSearch; cluster_method?: string;
  cannibalization?: { keyword: string; pages: { url: string; clicks?: number; impressions?: number; position?: number; title?: string }[]; source: string }[];
  opportunity_weights?: Weights;
  relevance?: Relevance;
};

export type Relevance = {
  area: { source: string; places: { name: string; label: string }[]; countries: string[]; audience_country: string; notes: string[] };
  site_read: { pages: number; source: string };
  counts: Record<string, number>;
  excluded: { keyword: string; reason: string; kind: "off_topic" | "other_location" | "limit"; places: string[] }[];
  excluded_total: number; method: string;
};

export type Weights = { volume: number; difficulty: number; intent: number; relevance: number; competition: number };
export const DEFAULT_WEIGHTS: Weights = { volume: 30, difficulty: 25, intent: 15, relevance: 20, competition: 10 };
export const FACTOR_LABEL: Record<keyof Weights, string> = {
  volume: "Search volume", difficulty: "Ease (100 − difficulty)", intent: "Search intent", relevance: "Business relevance", competition: "Low advertiser competition",
};

/** Same formula as the server (keyword_studio.score): weighted mean of the available factors; needs volume or difficulty. */
export function oppScore(f: Factors | undefined, w: Weights): { score: number | null; missing: string[] } {
  if (!f) return { score: null, missing: Object.keys(w) };
  const keys = Object.keys(w) as (keyof Weights)[];
  const missing = keys.filter((k) => f[k] === null || f[k] === undefined);
  if (f.volume === null && f.difficulty === null) return { score: null, missing };
  const have = keys.filter((k) => f[k] !== null && f[k] !== undefined);
  const total = have.reduce((a, k) => a + w[k], 0);
  if (!total) return { score: null, missing };
  return { score: Math.round((have.reduce((a, k) => a + w[k] * (f[k] as number), 0) / total) * 1000) / 10, missing };
}
export const band = (s: number | null) => (s === null ? null : s >= 60 ? "high" : s >= 40 ? "medium" : "low");

export const kdOf = (r: KwRow): { value: number | null; kind: "vendor" | "estimate" | null } =>
  r.difficulty !== null && r.difficulty !== undefined ? { value: r.difficulty, kind: "vendor" }
    : r.difficulty_est?.value != null ? { value: r.difficulty_est.value, kind: "estimate" } : { value: null, kind: null };

export function metaLine(m?: Meta) {
  if (!m) return "";
  const d = m.collected_at ? new Date(m.collected_at).toLocaleDateString() : "";
  return `${m.verified ? "Verified" : "Estimate"} · ${m.source}${m.country ? ` · ${m.country}` : ""}${m.language ? ` · ${m.language}` : ""}${d ? ` · ${d}` : ""}${m.note ? `\n${m.note}` : ""}`;
}

export function csvRow(r: KwRow) {
  const kd = kdOf(r);
  return {
    keyword: r.keyword, type: r.type ?? "", role: r.role, volume: r.volume, volume_source: r.meta?.volume?.source ?? "", volume_verified: r.meta?.volume ? (r.meta.volume.verified ? "yes" : "no") : "",
    difficulty: kd.value, difficulty_kind: kd.kind ?? "", cpc: r.cpc, bid_low: r.cpc_low ?? null, bid_high: r.cpc_high ?? null, ads_competition: r.competition,
    intent: r.intent, intent_source: r.intent_label, trend_3mo_change_pct: r.trend_change, position: r.position, ranking_url: r.ranking_url,
    gsc_clicks: r.gsc?.clicks ?? null, gsc_impressions: r.gsc?.impressions ?? null,
    opportunity: r.opportunity, opportunity_band: r.opportunity_band ?? "", missing_factors: (r.opportunity_missing ?? []).join(" "),
    cluster: r.cluster, long_tail: r.long_tail, local: r.local, question: r.question, sources: r.sources.join(" "),
  };
}

export const PAGE_TYPES = ["Service / product page", "Comparison or 'best of' page", "Guide / blog article", "Brand, about or contact page", "Location page", "FAQ page"];
