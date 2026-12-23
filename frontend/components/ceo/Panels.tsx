"use client";

import { useCallback, useEffect, useState } from "react";
import { api } from "@/lib/api";
import { Kpi } from "@/components/insights/shared";
import { FindingCard, PriorityBadge } from "./FindingCard";
import { CATEGORY, ago, type Evaluation, type Finding, type ModuleHealth, type Overview, type Priority } from "./types";

export function useLoad<T>(path: string | null) {
  const [data, setData] = useState<T | null>(null);
  const [err, setErr] = useState("");
  const load = useCallback(() => {
    if (!path) return Promise.resolve();
    return api.get<T>(path).then((d) => { setData(d); setErr(""); }).catch((e) => setErr((e as Error).message));
  }, [path]);
  useEffect(() => { load(); }, [load]);
  return { data, err, load, setData };
}

/** Skeleton while loading; once a request has failed, the real error and a Retry button instead. */
export function Loading({ err, retry }: { err?: string; retry?: () => unknown }) {
  if (err) return (
    <div role="alert" className="flex flex-wrap items-center gap-3 rounded-lg border border-red-200 bg-red-50 p-4 text-sm text-red-800">
      <span className="min-w-0 flex-1 [overflow-wrap:anywhere]">Could not load: {err}</span>
      {retry && <button onClick={() => retry()} className="rounded-lg border border-red-300 bg-white px-3 py-1.5 text-xs font-semibold text-red-800 hover:bg-red-100">Retry</button>}
    </div>);
  return <div className="space-y-3" aria-busy="true"><div className="skeleton h-24" /><div className="skeleton h-24" /></div>;
}

export function Note({ children }: { children: React.ReactNode }) {
  return <p className="rounded-lg border border-slate-200 bg-white p-4 text-sm text-slate-600">{children}</p>;
}

/* ---------------- Overview ---------------- */
export function OverviewPanel({ o, onOpen }: { o: Overview; onOpen: (tab: string) => void }) {
  const alerts = useLoad<{ items: Finding[] }>("/api/ceo/findings?view=alerts&status=new,saved&limit=5");
  const recs = useLoad<{ items: Finding[] }>("/api/ceo/findings?view=recommendations&decision=none&priority=P2&limit=5");
  return (
    <div className="space-y-5">
      <div className={`flex flex-wrap items-center gap-3 rounded-xl border p-4 ${o.status === "running" ? "border-emerald-200 bg-emerald-50" : "border-amber-200 bg-amber-50"}`}>
        <span className={`h-2.5 w-2.5 rounded-full ${o.status === "running" ? "bg-emerald-500" : "bg-amber-500"}`} aria-hidden />
        <div className="min-w-0 flex-1 text-sm">
          <b>{o.status === "running" ? "Monitoring is running" : "The CEO worker is not running"}</b>
          <span className="text-slate-600"> · last activity {ago(o.last_activity)}
            {o.workers[0] && ` · worker: ${o.workers[0].mode}`}</span>
          {o.status !== "running" && <p className="text-slate-700">Start the backend (it runs the worker inside it) or run <code>python -m app.ceo.worker</code> on a server for 24/7 research.</p>}
        </div>
        <span className="rounded-full bg-white/70 px-2.5 py-1 text-xs font-medium text-slate-700" title="It reads the platform through a read-only connection and never changes it.">Read-only · advice only</span>
      </div>
      <div className="grid grid-cols-2 gap-3 md:grid-cols-4">
        <Kpi label="Critical & high (new)" value={o.critical} tone={o.critical ? "red" : "green"} hint={`P0 ${o.new_by_priority.P0} · P1 ${o.new_by_priority.P1}`} />
        <Kpi label="Awaiting your decision" value={o.pending_recommendations} hint="P0–P2 recommendations" tone="blue" />
        <Kpi label="Tool health" value={o.health.average !== null ? `${o.health.average}/100` : null} hint={`${o.health.modules} modules · ${ago(o.health.at)}`} />
        <Kpi label="Competitors watched" value={o.competitors.watched} hint={`${o.competitors.checked} checked at least once`} />
      </div>
      {o.dead_jobs.length > 0 && <p className="rounded-lg bg-red-50 p-3 text-sm text-red-800">Stopped after repeated failures: {o.dead_jobs.join(", ")}. Open Settings → Jobs to see the error and retry.</p>}
      <div className="grid gap-5 lg:grid-cols-2">
        <section>
          <div className="mb-2 flex items-center justify-between"><h2 className="font-semibold text-slate-900">Live alerts</h2>
            <button onClick={() => onOpen("alerts")} className="text-sm font-medium text-violet-700 hover:underline">All alerts →</button></div>
          {!alerts.data ? <Loading err={alerts.err} retry={alerts.load} /> : alerts.data.items.length ? <div className="space-y-2">{alerts.data.items.map((f) => <FindingCard key={f.id} f={f} onChange={() => alerts.load()} />)}</div>
            : <Note>No open critical or high alerts.</Note>}
        </section>
        <section>
          <div className="mb-2 flex items-center justify-between"><h2 className="font-semibold text-slate-900">Improvements to consider (P2)</h2>
            <button onClick={() => onOpen("recommendations")} className="text-sm font-medium text-violet-700 hover:underline">All →</button></div>
          {!recs.data ? <Loading err={recs.err} retry={recs.load} /> : recs.data.items.length ? <div className="space-y-2">{recs.data.items.map((f) => <FindingCard key={f.id} f={f} onChange={() => recs.load()} />)}</div>
            : <Note>No recommendations waiting for a decision.</Note>}
        </section>
      </div>
      <section className="rounded-xl border border-slate-200 bg-white p-4">
        <h2 className="font-semibold text-slate-900">Next research</h2>
        <ul className="mt-2 divide-y divide-slate-100 text-sm">{o.next.map((n) => (
          <li key={n.job} className="flex flex-wrap justify-between gap-2 py-1.5"><span className="text-slate-700">{n.what}</span><span className="text-slate-500">{ago(n.at)}</span></li>))}</ul>
        <p className="mt-2 text-xs text-slate-500">Alerts: in-app{o.channels.email ? " · email" : ""}{o.channels.telegram ? " · Telegram" : ""}.
          {!o.separate_database && " The CEO database shares the platform database; a separate one is recommended (docs/AI_CEO.md)."}</p>
      </section>
    </div>
  );
}

/* ---------------- Findings list (alerts, updates, recommendations) ---------------- */
const FILTERS: [string, string][] = [["", "All updates"], ["google", "Google"], ["competitor", "Competitors"], ["technical", "Technical SEO"],
  ["keyword", "Keyword intelligence"], ["content", "Content"], ["local", "Local SEO"], ["github", "GitHub"],
  ["product", "Product improvements"], ["bug,api", "Bugs & errors"], ["industry", "Industry"]];

export function FindingsPanel({ view, intro }: { view: "alerts" | "updates" | "recommendations"; intro: string }) {
  const [cat, setCat] = useState("");
  const [pri, setPri] = useState("");
  const [status, setStatus] = useState(view === "recommendations" ? "" : "new,saved,reviewed");
  const [decision, setDecision] = useState(view === "recommendations" ? "none" : "");
  const [q, setQ] = useState("");
  const [page, setPage] = useState(0);
  const qs = new URLSearchParams({ view: view === "updates" ? "" : view, category: cat, priority: pri, status, decision, q,
    limit: "25", offset: String(page * 25) }).toString();
  const { data, err, load } = useLoad<{ total: number; items: Finding[] }>(`/api/ceo/findings?${qs}`);
  const sel = "rounded-md border border-slate-300 bg-white px-2 py-1.5 text-sm";
  return (
    <div className="space-y-3">
      <p className="text-sm text-slate-600">{intro}</p>
      {view === "updates" && (
        <div className="-mx-1 flex gap-1 overflow-x-auto pb-1" role="tablist" aria-label="Update categories">
          {FILTERS.map(([v, l]) => (
            <button key={l} onClick={() => { setCat(v); setPage(0); }} role="tab" aria-selected={cat === v}
              className={`shrink-0 rounded-full px-3 py-1 text-sm ${cat === v ? "bg-slate-900 text-white" : "bg-white text-slate-700 ring-1 ring-slate-200 hover:bg-slate-50"}`}>{l}</button>))}
        </div>)}
      <div className="flex flex-wrap gap-2">
        <input value={q} onChange={(e) => { setQ(e.target.value); setPage(0); }} placeholder="Search findings" className={`${sel} min-w-0 flex-1`} aria-label="Search findings" />
        <select value={pri} onChange={(e) => { setPri(e.target.value); setPage(0); }} className={sel} aria-label="Priority">
          <option value="">All priorities</option>{(["P0", "P1", "P2", "P3"] as Priority[]).map((p) => <option key={p} value={p}>{p}</option>)}</select>
        <select value={status} onChange={(e) => { setStatus(e.target.value); setPage(0); }} className={sel} aria-label="Status">
          <option value="new,saved,reviewed">Open</option><option value="new">New</option><option value="saved">Saved</option>
          <option value="reviewed">Reviewed</option><option value="resolved">Resolved</option><option value="dismissed">Dismissed</option><option value="">Any status</option></select>
        {view === "recommendations" && <select value={decision} onChange={(e) => { setDecision(e.target.value); setPage(0); }} className={sel} aria-label="Decision">
          <option value="none">Awaiting decision</option><option value="accepted">Accepted</option><option value="deferred">Deferred</option>
          <option value="rejected">Rejected</option><option value="">Any decision</option></select>}
      </div>
      {err && <Note>Could not load: {err}</Note>}
      {!data ? (err ? null : <Loading />) : data.items.length === 0 ? <Note>Nothing here yet. The CEO adds findings as its jobs run.</Note> : (
        <>
          <div className="space-y-2">{data.items.map((f) => <FindingCard key={f.id} f={f} onChange={() => load()} />)}</div>
          <div className="flex items-center justify-between text-sm text-slate-600">
            <span>{data.total} findings</span>
            <span className="flex gap-2">
              <button disabled={page === 0} onClick={() => setPage(page - 1)} className="rounded border border-slate-300 bg-white px-2 py-1 disabled:opacity-40">‹ Prev</button>
              <button disabled={(page + 1) * 25 >= data.total} onClick={() => setPage(page + 1)} className="rounded border border-slate-300 bg-white px-2 py-1 disabled:opacity-40">Next ›</button>
            </span>
          </div>
        </>)}
    </div>
  );
}

/* ---------------- Tool health ---------------- */
export function HealthPanel() {
  const { data, err } = useLoad<{ at: string | null; modules: ModuleHealth[]; method: string; recent_problems: Finding[] }>("/api/ceo/health");
  const ev = useLoad<Evaluation[]>("/api/ceo/evaluations?kind=keyword&limit=15");
  if (err) return <Note>Could not load: {err}</Note>;
  if (!data) return <Loading />;
  const tone = (s: number | null) => s === null ? "text-slate-400" : s >= 85 ? "text-emerald-700" : s >= 65 ? "text-amber-700" : "text-red-700";
  return (
    <div className="space-y-5">
      <section className="rounded-xl border border-slate-200 bg-white p-4">
        <h2 className="font-semibold text-slate-900">Product health by module</h2>
        <p className="mt-1 text-xs text-slate-500">{data.method} Updated {ago(data.at)}.</p>
        <div className="mt-3 overflow-x-auto">
          <table className="w-full min-w-[640px] text-sm">
            <thead><tr className="text-left text-xs uppercase tracking-wide text-slate-500">
              <th className="py-2">Module</th><th>Score</th><th>Runs (30 d)</th><th>Failed</th><th>Success</th><th>Quality OK</th><th>Median time</th></tr></thead>
            <tbody className="divide-y divide-slate-100">{[...data.modules].sort((a, b) => (a.score ?? 101) - (b.score ?? 101)).map((m) => (
              <tr key={m.module}>
                <td className="py-2 font-medium text-slate-800">{m.module}</td>
                <td className={`font-semibold ${tone(m.score)}`} title={m.note}>{m.score ?? "—"}</td>
                <td>{m.runs}</td><td className={m.failed ? "text-red-700" : ""}>{m.failed}</td>
                <td>{m.success_rate !== null ? `${m.success_rate}%` : "—"}</td>
                <td title={`${m.evaluated} runs checked by the CEO`}>{m.quality_ok_rate !== null ? `${m.quality_ok_rate}% of ${m.evaluated}` : "not checked"}</td>
                <td>{m.median_seconds !== null ? `${Math.round(m.median_seconds)} s` : "—"}</td>
              </tr>))}</tbody>
          </table>
        </div>
      </section>
      <section>
        <h2 className="mb-2 font-semibold text-slate-900">Latest keyword research checks</h2>
        {!ev.data ? <Loading err={ev.err} retry={ev.load} /> : <EvalList items={ev.data} />}
      </section>
      <section>
        <h2 className="mb-2 font-semibold text-slate-900">Recent failures and data-source problems</h2>
        {data.recent_problems.length ? <div className="space-y-2">{data.recent_problems.map((f) => <FindingCard key={f.id} f={f} />)}</div> : <Note>No recent failures.</Note>}
      </section>
    </div>
  );
}

const SEV = { high: "bg-red-50 text-red-800", medium: "bg-amber-50 text-amber-800", low: "bg-slate-100 text-slate-700" };

export function EvalList({ items }: { items: Evaluation[] }) {
  if (!items.length) return <Note>No runs checked yet.</Note>;
  return (
    <div className="space-y-2">{items.map((e) => (
      <details key={e.id} className="rounded-xl border border-slate-200 bg-white p-3">
        <summary className="flex cursor-pointer flex-wrap items-center gap-2 text-sm">
          <span className={`w-12 text-lg font-bold ${e.score === null ? "" : e.score >= 85 ? "text-emerald-700" : e.score >= 65 ? "text-amber-700" : "text-red-700"}`}>{e.score ?? "—"}</span>
          <span className="min-w-0 flex-1 truncate font-medium text-slate-800">{e.subject || "(untitled)"}</span>
          <span className="text-xs text-slate-500">run #{e.task_id} · {ago(e.run_at || e.created_at)} · {e.issues.length} issue(s)</span>
        </summary>
        <ul className="mt-2 space-y-1.5">{e.issues.map((i, n) => (
          <li key={n} className="text-sm"><span className={`mr-2 rounded px-1.5 py-0.5 text-[11px] font-semibold ${SEV[i.severity]}`}>{i.severity}</span>
            <b className="text-slate-800">{i.title}.</b> <span className="text-slate-600">{i.detail}</span>
            {Array.isArray((i.evidence as { examples?: unknown[] }).examples) && (
              <span className="block pl-14 text-xs text-slate-500 [overflow-wrap:anywhere]">e.g. {((i.evidence as { examples: string[] }).examples).slice(0, 5).join(" · ")}</span>)}
          </li>))}</ul>
        <p className="mt-2 text-xs text-slate-500">Method: {e.method}</p>
      </details>))}</div>
  );
}

/* ---------------- Content quality ---------------- */
export function ContentPanel() {
  const ev = useLoad<Evaluation[]>("/api/ceo/evaluations?kind=content&limit=30");
  const warn = useLoad<{ items: Finding[] }>("/api/ceo/findings?category=content&limit=10");
  return (
    <div className="space-y-5">
      <p className="text-sm text-slate-600">Every article the Content Writer generates is checked independently: search intent, structure, repetition,
        unsupported claims, placeholders, on-page basics and trust signals. No word-count target and no AI-detector score.
        The CEO only reports; it never edits or publishes an article.</p>
      <section><h2 className="mb-2 font-semibold text-slate-900">Warnings</h2>
        {!warn.data ? <Loading err={warn.err} retry={warn.load} /> : warn.data.items.length ? <div className="space-y-2">{warn.data.items.map((f) => <FindingCard key={f.id} f={f} onChange={() => warn.load()} />)}</div>
          : <Note>No content warnings.</Note>}</section>
      <section><h2 className="mb-2 font-semibold text-slate-900">Articles checked</h2>
        {!ev.data ? <Loading err={ev.err} retry={ev.load} /> : <EvalList items={ev.data} />}</section>
    </div>
  );
}

export function CategoryCounts({ items }: { items: Finding[] }) {
  const c: Record<string, number> = {};
  items.forEach((f) => { c[f.category] = (c[f.category] || 0) + 1; });
  return <span className="text-xs text-slate-500">{Object.entries(c).map(([k, v]) => `${CATEGORY[k] ?? k} ${v}`).join(" · ")}</span>;
}

export { PriorityBadge };
