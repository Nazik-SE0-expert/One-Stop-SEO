export type Priority = "P0" | "P1" | "P2" | "P3";

export type Finding = {
  id: number; category: string; module: string; title: string; finding: string; evidence: Record<string, unknown>;
  problem: string; impact: string; recommendation: string; guidance: string; expected_benefit: string; verification: string;
  difficulty: string; priority: Priority; confidence: number; confidence_note: string;
  basis: "measured" | "official" | "third_party" | "rule" | "ai"; sources: { url: string; title: string; published?: string | null; source?: string }[];
  status: "new" | "reviewed" | "saved" | "dismissed" | "resolved"; decision: "" | "accepted" | "rejected" | "deferred"; decision_note: string;
  decided_at: string | null; occurrences: number; history: { at: string; by: "ceo" | "owner"; event: string; note: string }[]; first_seen: string; last_seen: string; published_at: string | null;
};

export type Overview = {
  status: "running" | "stopped"; workers: { worker: string; mode: string; beat_at: string; alive: boolean }[];
  last_activity: string | null; next: { job: string; at: string; what: string }[]; findings_total: number; open: number;
  new_by_priority: Record<Priority, number>; critical: number; pending_recommendations: number;
  competitors: { watched: number; checked: number }; health: { average: number | null; modules: number; at: string | null };
  unread: { total: number }; channels: { in_app: boolean; email: boolean; telegram: boolean }; dead_jobs: string[];
  separate_database: boolean; read_only: boolean;
};

export type Issue = { code: string; severity: "high" | "medium" | "low"; title: string; detail: string; evidence: Record<string, unknown> };
export type Evaluation = { id: number; kind: string; task_id: number; project_id: number; subject: string; score: number | null;
  issues: Issue[]; metrics: Record<string, unknown>; method: string; created_at: string; run_at: string | null };

export type ModuleHealth = { module: string; runs: number; finished: number; failed: number; success_rate: number | null;
  quality_ok_rate: number | null; evaluated: number; median_seconds: number | null; score: number | null; note: string };

export type CompetitorRow = { id: number; domain: string; label: string; tier: string; our_domain: string; source: string;
  enabled: boolean; last_status: string; last_checked: string | null; snapshots: number; urls: number | null;
  home: { title?: string; meta_description?: string | null; h1?: string[]; schema_types?: string[] } | null; changes: number };

export type SourceRow = { id: number; source: string; kind: string; official: boolean; title: string; url: string; summary: string;
  published_at: string | null; discovered_at: string; modules: string[]; data: Record<string, unknown> };

export type JobRow = { name: string; what: string; interval_minutes: number; enabled: boolean; status: string; summary: string;
  error: string; failures: number; runs: number; seconds: number; last_run_at: string | null; next_run_at: string | null };

export type ApiRow = { name: string; purpose: string; cost: string; quota: string; credentials: string; configured: boolean;
  calls: number; errors: number; last_ok_at: string | null; last_error: string; state: string; url?: string };

export type ReportMeta = { id: number; kind: string; title: string; period_start: string; period_end: string; created_at: string };
export type ReportSection = {
  heading: string; text?: string; table?: (string | number)[][];
  items: (Partial<Finding> & { url?: string; source?: string; official?: boolean; published?: string | null; text?: string })[];
};
export const REPORT_KIND: Record<string, string> = { daily: "Daily", weekly: "Weekly", monthly: "Monthly", maintenance: "Database maintenance" };
export type Report = ReportMeta & { sections: ReportSection[]; markdown: string };

export type ChatTurn = { id?: number; question: string; answer: string; basis: string; cited: string[]; at?: string };

export const PRIORITY: Record<Priority, { label: string; cls: string; icon: string }> = {
  P0: { label: "Critical", cls: "bg-red-100 text-red-800 ring-red-200", icon: "⛔" },
  P1: { label: "High", cls: "bg-orange-100 text-orange-800 ring-orange-200", icon: "▲" },
  P2: { label: "Medium", cls: "bg-amber-50 text-amber-800 ring-amber-200", icon: "●" },
  P3: { label: "Low", cls: "bg-slate-100 text-slate-700 ring-slate-200", icon: "○" },
};

export const BASIS: Record<string, string> = {
  measured: "Measured: counted from platform records or public pages",
  official: "Official source",
  third_party: "Third-party report, not confirmed by Google",
  rule: "Pattern rule: needs a human look",
  ai: "AI opinion",
};

export const CATEGORY: Record<string, string> = {
  google: "Google update", industry: "Industry", competitor: "Competitor", keyword: "Keyword research",
  content: "Content", technical: "Technical SEO", local: "Local SEO", github: "GitHub", product: "Product",
  bug: "Bug", api: "Data source", design: "Design",
};

export function ago(iso: string | null | undefined): string {
  if (!iso) return "never";
  const s = (Date.now() - new Date(iso).getTime()) / 1000;
  const fut = s < 0;
  const a = Math.abs(s);
  const t = a < 60 ? `${Math.round(a)} s` : a < 3600 ? `${Math.round(a / 60)} min` : a < 86400 ? `${Math.round(a / 3600)} h` : `${Math.round(a / 86400)} d`;
  return fut ? `in ${t}` : `${t} ago`;
}

export function day(iso: string | null | undefined): string {
  if (!iso) return "";
  return new Date(iso).toLocaleDateString(undefined, { year: "numeric", month: "short", day: "numeric" });
}
