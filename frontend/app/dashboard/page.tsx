"use client";

import Link from "next/link";
import FlowDiagram from "@/components/site/FlowDiagram";
import { ReactNode, useMemo, useState } from "react";
import { SystemStatus } from "@/lib/api";
import { Card, Empty, ErrorText, Pill, Shell } from "@/components/ui";
import { fmtDate, useData } from "@/components/tabs/common";
import { Icons, Kpi, SearchBox } from "@/components/insights/shared";

type ProjectCard = {
  id: number; name: string; website_url: string; main_keyword: string; country: string; pending_approvals: number;
  last_task: { type: string; status: string; at: string } | null;
  audit: { health_score: number | null; issues: number | null; at: string } | null;
  keywords: { seed: string; count: number; total_volume: number | null; mode: string; at: string } | null;
  competitors: { count: number; missing: number; missing_volume: number; at: string } | null;
  rank_grid: { keyword: string; top3_share: number; avg_rank_all: number; at: string } | null;
};
type Dash = { projects: ProjectCard[]; totals: { projects: number; pending_approvals: number; keyword_runs: number; grid_scans: number } };

const QUICK = [
  { href: "/keywords", label: "Research keywords", desc: "Volume, KD, intent, clusters", icon: Icons.search },
  { href: "/competitors", label: "Analyse competitors", desc: "Gaps, top pages, actions", icon: Icons.users },
  { href: "/local-grid", label: "Scan local rankings", desc: "Google Maps rank grid", icon: Icons.grid },
  { href: "/content", label: "Create content", desc: "Research → write → check", icon: Icons.report },
];

function Metric({ label, value, href, at }: { label: string; value: ReactNode; href: string; at?: string }) {
  return (
    <Link href={href} className="rounded-lg bg-slate-50 p-2.5 hover:bg-blue-50" title={at ? `Updated ${fmtDate(at)}` : "Not run yet"}>
      <div className="text-[11px] font-medium uppercase tracking-wide text-slate-500">{label}</div>
      <div className="text-sm font-semibold text-slate-900">{value ?? <span className="font-normal text-blue-700">Run →</span>}</div>
    </Link>
  );
}

export default function Dashboard() {
  const dash = useData<Dash>("/api/dashboard");
  const status = useData<SystemStatus>("/api/status");
  const [q, setQ] = useState("");
  const [sort, setSort] = useState<"recent" | "name" | "approvals">("recent");
  const cards = useMemo(() => {
    const list = (dash.data?.projects ?? []).filter((p) => !q || `${p.name} ${p.website_url} ${p.main_keyword}`.toLowerCase().includes(q.toLowerCase()));
    return [...list].sort((a, b) => sort === "name" ? a.name.localeCompare(b.name) : sort === "approvals" ? b.pending_approvals - a.pending_approvals : b.id - a.id);
  }, [dash.data, q, sort]);
  const t = dash.data?.totals;
  const s = status.data;

  return (
    <Shell>
      <div className="mb-6 flex flex-wrap items-end justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold tracking-tight">Dashboard</h1>
          <p className="text-sm text-slate-600">Your projects, their latest results and what needs your attention.</p>
        </div>
        <Link href="/projects/new" className="rounded-lg bg-gradient-to-r from-violet-600 to-sky-500 px-4 py-2 text-sm font-semibold text-white shadow hover:brightness-110">+ New project</Link>
      </div>
      <ErrorText error={dash.error} />

      <div className="mb-6 grid grid-cols-2 gap-3 lg:grid-cols-4">
        <Kpi label="Projects" value={t?.projects ?? "…"} />
        <Kpi label="Waiting for approval" value={t?.pending_approvals ?? "…"} tone={t?.pending_approvals ? "amber" : "slate"} hint="nothing changes until you approve" />
        <Kpi label="Keyword research runs" value={t?.keyword_runs ?? "…"} tone="blue" />
        <Kpi label="Local grid scans" value={t?.grid_scans ?? "…"} tone="blue" />
      </div>

      <div className="mb-6 grid grid-cols-2 gap-3 lg:grid-cols-4">
        {QUICK.map((x) => (
          <Link key={x.href} href={x.href} className="group flex items-center gap-3 rounded-xl border border-slate-200 bg-white p-3 shadow-sm transition hover:-translate-y-0.5 hover:border-blue-400 hover:shadow-md">
            <span className="grid h-10 w-10 shrink-0 place-items-center rounded-lg bg-gradient-to-br from-violet-600 to-sky-500 text-white">{x.icon}</span>
            <span><b className="block text-sm text-slate-900 group-hover:text-blue-700">{x.label}</b><span className="text-xs text-slate-500">{x.desc}</span></span>
          </Link>
        ))}
      </div>

      <section className="mb-6 rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
        <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
          <h2 className="text-lg font-semibold">How your sections connect</h2>
          <Link href="/settings" className="text-sm font-medium text-violet-700 hover:underline">All connected flows →</Link>
        </div>
        <FlowDiagram compact />
      </section>

      <div className="grid gap-6 lg:grid-cols-3">
        <div className="space-y-3 lg:col-span-2">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <h2 className="text-lg font-semibold">Projects</h2>
            <div className="flex items-center gap-2">
              <SearchBox value={q} onChange={setQ} placeholder="Search projects..." />
              <select className="rounded-md border border-slate-300 bg-white px-2 py-2 text-sm" value={sort} onChange={(e) => setSort(e.target.value as typeof sort)}>
                <option value="recent">Newest</option><option value="name">Name</option><option value="approvals">Most approvals</option>
              </select>
            </div>
          </div>
          {!dash.data ? <p className="text-sm text-slate-500">Loading...</p>
            : dash.data.projects.length === 0 ? <Empty>No projects yet. <Link className="font-medium text-blue-700" href="/projects/new">Create one</Link> to start a new website or analyse an existing one.</Empty>
            : cards.length === 0 ? <Empty>No project matches “{q}”.</Empty>
            : cards.map((p) => (
              <div key={p.id} className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
                <div className="flex flex-wrap items-start justify-between gap-2">
                  <div>
                    <Link href={`/projects/${p.id}`} className="text-base font-semibold text-slate-900 hover:text-blue-700">{p.name}</Link>
                    <div className="text-sm text-slate-600">{[p.website_url || "new website", p.country, p.main_keyword && `“${p.main_keyword}”`].filter(Boolean).join(" · ")}</div>
                  </div>
                  <div className="flex items-center gap-2">
                    {p.pending_approvals > 0 && <Link href={`/projects/${p.id}?tab=Approvals`} className="rounded-full bg-amber-100 px-2.5 py-1 text-xs font-semibold text-amber-800 hover:bg-amber-200">{p.pending_approvals} to approve</Link>}
                    {p.last_task && <span className="text-xs text-slate-500" title={fmtDate(p.last_task.at)}>{p.last_task.type.replace(/_/g, " ")} <Pill value={p.last_task.status} /></span>}
                  </div>
                </div>
                <div className="mt-3 grid grid-cols-2 gap-2 md:grid-cols-4">
                  <Metric label="Site health" href={`/projects/${p.id}?tab=Audit`} at={p.audit?.at}
                    value={p.audit ? (p.audit.health_score !== null ? <span className={p.audit.health_score >= 80 ? "text-green-700" : p.audit.health_score >= 50 ? "text-amber-600" : "text-red-700"}>{p.audit.health_score}/100</span> : "n/a") : null} />
                  <Metric label="Keywords" href={`/keywords?project=${p.id}`} at={p.keywords?.at}
                    value={p.keywords ? `${p.keywords.count}${p.keywords.total_volume !== null ? ` · ${p.keywords.total_volume.toLocaleString()}/mo` : ""}` : null} />
                  <Metric label="Keyword gaps" href={`/competitors?project=${p.id}`} at={p.competitors?.at}
                    value={p.competitors ? <span className="text-red-700">{p.competitors.missing} missing</span> : null} />
                  <Metric label="Map pack share" href={`/local-grid?project=${p.id}`} at={p.rank_grid?.at}
                    value={p.rank_grid ? `${p.rank_grid.top3_share}% top 3` : null} />
                </div>
                <div className="mt-3 flex flex-wrap gap-3 text-xs">
                  <Link className="text-blue-700 hover:underline" href={`/projects/${p.id}`}>Open workspace</Link>
                  <Link className="text-blue-700 hover:underline" href={`/reports?project=${p.id}`}>Reports</Link>
                  <Link className="text-blue-700 hover:underline" href={`/tools?project=${p.id}`}>All tools</Link>
                </div>
              </div>
            ))}
        </div>

        <div className="space-y-4">
          <Card title="Data sources">
            {s ? (
              <ul className="space-y-2 text-sm">
                {[["AI model", s.llm.enabled, s.llm.enabled ? s.llm.model : "keyword ideas, writing and analysis are skipped"],
                  ["SEO data (DataForSEO)", s.seo_provider.enabled, s.seo_provider.enabled ? "volumes, KD, rankings, maps" : "volumes, competitor gaps and the rank grid unavailable"],
                  ["Email sending", s.email_sending.enabled, s.email_sending.enabled ? "SMTP" : "drafts only"]].map(([n, on, note]) => (
                  <li key={String(n)} className="flex items-start gap-2">
                    <span className={`mt-1.5 h-2 w-2 shrink-0 rounded-full ${on ? "bg-green-500" : "bg-slate-300"}`} />
                    <span><b className="font-medium">{n}</b>: {on ? "connected" : "not configured"}<span className="block text-xs text-slate-500">{String(note)}</span></span>
                  </li>))}
              </ul>
            ) : <p className="text-sm text-slate-500">Backend not reachable. Is the API running on port 8000?</p>}
            <p className="mt-3 text-xs text-slate-500">Keys go in backend/.env. Without a source, metrics show as unavailable: nothing is estimated.</p>
          </Card>
          <Card title="How to read the numbers">
            <ul className="space-y-1.5 text-xs text-slate-600">
              <li><b>Map pack share</b>: % of grid points where you are in the Google Maps top 3.</li>
              <li><b>Keyword gaps</b>: keywords a competitor ranks top 20 for and you don&apos;t rank for.</li>
              <li><b>Site health</b>: rule-based score, 100 minus weighted issues per page, from issues our crawler measured.</li>
              <li>Hover any figure to see when it was last updated.</li>
            </ul>
          </Card>
        </div>
      </div>
    </Shell>
  );
}
