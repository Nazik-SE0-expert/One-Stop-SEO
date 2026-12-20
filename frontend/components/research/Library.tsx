"use client";

import Link from "next/link";
import { useCallback, useEffect, useState } from "react";
import { onDataChange } from "@/lib/sync";
import { api, type LibraryItem } from "@/lib/api";

export const MODULE_LABEL: Record<string, string> = {
  content: "Content Writer", keywords: "Keyword Research", audit: "Website Audit", ai_visibility: "AI Visibility",
  local_seo: "Local SEO", gbp: "Business Profile", design: "Design Suggester", competitors: "Competitors",
  leads: "Leads", backlinks: "Backlinks", other: "Other",
};
export const MODULE_PAGE: Record<string, string> = {
  content: "/content", keywords: "/keywords", audit: "/audit", ai_visibility: "/geo", local_seo: "/local-seo",
  gbp: "/gbp", design: "/design", competitors: "/competitors", leads: "/leads", backlinks: "/backlinks", other: "/library",
};

export function when(iso: string | null | undefined) {
  if (!iso) return "—";
  const d = new Date(iso.endsWith("Z") || iso.includes("+") ? iso : iso + "Z");
  return d.toLocaleString(undefined, { dateStyle: "medium", timeStyle: "short" });
}

/** Download a file through the authenticated API (the browser can't send the token on a plain link). */
export async function download(path: string, filename: string) {
  const blob = await api.blob(path);
  const url = URL.createObjectURL(blob);
  const a = Object.assign(document.createElement("a"), { href: url, download: filename });
  document.body.appendChild(a);
  a.click();
  a.remove();
  setTimeout(() => URL.revokeObjectURL(url), 2000);
}

export function StatusPill({ status }: { status: string }) {
  const c: Record<string, string> = {
    completed: "bg-green-100 text-green-800", running: "bg-violet-100 text-violet-800", queued: "bg-slate-100 text-slate-700",
    failed: "bg-red-100 text-red-800", awaiting_approval: "bg-amber-100 text-amber-800",
  };
  return (
    <span className={`inline-flex items-center gap-1.5 rounded-full px-2 py-0.5 text-xs font-medium ${c[status] ?? "bg-slate-100"}`}>
      {(status === "running" || status === "queued") && <span className="running-dot h-1.5 w-1.5 rounded-full bg-violet-500" />}
      {status.replace("_", " ")}
    </span>);
}

/** Live state of a run, exactly as the backend reports it (no simulated progress). */
export function RunProgress({ item }: { item: LibraryItem }) {
  if (item.status !== "running" && item.status !== "queued") return null;
  const p = item.progress, live = item.live;
  const pct = live && live.total ? Math.round((live.done / live.total) * 100) : p && p.steps ? Math.round(((p.step - 1) / p.steps) * 100) : null;
  return (
    <div className="mt-2 rounded-lg border border-violet-100 bg-violet-50/60 p-2.5 text-xs text-violet-900">
      <div className="flex justify-between gap-2">
        <span className="truncate">{live?.stage || (p ? `Step ${p.step} of ${p.steps}: ${p.stage}` : "Waiting to start…")}</span>
        {live && live.total > 0 && <span className="shrink-0 tabular-nums">{live.done}/{live.total}</span>}
      </div>
      {pct !== null && <div className="mt-1.5 h-1.5 rounded bg-violet-100"><div className="h-1.5 rounded bg-violet-500 transition-all duration-700" style={{ width: `${pct}%` }} /></div>}
      <div className="mt-1 text-[11px] text-violet-700/80">Started {when(item.started_at)} · last update {when(live?.at || p?.updated_at)}</div>
    </div>);
}

/** Keep · Remove · Export PDF · New research, under a module's result. */
export function ActionBar({ taskId, kept, onRemoved, onNew, onKept }: {
  taskId: number; kept?: boolean; onRemoved?: () => void; onNew?: () => void; onKept?: (k: boolean) => void;
}) {
  const [isKept, setKept] = useState(!!kept);
  const [msg, setMsg] = useState("");
  const [seen, setSeen] = useState({ kept, taskId });  // follow a new result or a change from outside
  if (seen.kept !== kept || seen.taskId !== taskId) { setSeen({ kept, taskId }); setKept(!!kept); }
  async function keep() {
    await api.patch(`/api/library/${taskId}`, { kept: true });
    setKept(true); onKept?.(true); setMsg("Kept in the Research Library.");
  }
  async function remove() {
    if (!confirm("Remove this research and its results from the Research Library? This can't be undone.")) return;
    try { await api.del(`/api/library/${taskId}`); onRemoved?.(); } catch (e) { setMsg((e as Error).message); }
  }
  const b = "rounded-lg border px-3 py-1.5 text-sm font-medium transition hover:-translate-y-px";
  return (
    <div className="flex flex-wrap items-center gap-2 rounded-xl border border-slate-200 bg-white/80 p-3 backdrop-blur">
      <button onClick={keep} disabled={isKept} className={`${b} ${isKept ? "border-green-200 bg-green-50 text-green-800" : "border-slate-300 hover:bg-slate-50"}`}>
        {isKept ? "✓ Kept in Library" : "Keep (save to Library)"}</button>
      <button onClick={remove} className={`${b} border-slate-300 text-red-700 hover:bg-red-50`}>Remove</button>
      <button onClick={() => download(`/api/library/${taskId}/download?fmt=pdf`, `research-${taskId}.pdf`).catch((e) => setMsg(e.message))}
        className={`${b} border-slate-300 hover:bg-slate-50`}>Export PDF</button>
      <button onClick={() => download(`/api/library/${taskId}/download?fmt=json`, `research-${taskId}.json`).catch((e) => setMsg(e.message))}
        className={`${b} border-slate-300 hover:bg-slate-50`}>JSON</button>
      {onNew && <button onClick={onNew} className={`${b} ml-auto border-violet-600 bg-violet-600 text-white hover:bg-violet-700`}>+ New research</button>}
      {msg && <span className="w-full text-xs text-slate-600">{msg}</span>}
    </div>);
}

/** "Recent in this module": the last 5 runs, with live progress while they run. */
export function RecentRuns({ module, refreshKey = 0 }: { module: string; refreshKey?: number }) {
  const [items, setItems] = useState<LibraryItem[] | null>(null);
  const load = useCallback(() => api.get<{ items: LibraryItem[] }>(`/api/library?module=${module}&limit=5`)
    .then((d) => setItems(d.items)).catch(() => setItems([])), [module]);
  useEffect(() => { load(); }, [load, refreshKey]);
  useEffect(() => onDataChange(load), [load]); // a run started or finished here or in the background
  const busy = items?.some((i) => i.status === "running" || i.status === "queued");
  useEffect(() => {
    if (!busy) return;
    const t = setInterval(load, 4000);
    return () => clearInterval(t);
  }, [busy, load]);
  return (
    <section className="mt-8 anim-in">
      <div className="mb-2 flex items-center justify-between">
        <h2 className="text-sm font-semibold uppercase tracking-wide text-slate-500">Recent in this module</h2>
        <Link href={`/library?module=${module}`} className="text-sm font-medium text-violet-700 hover:underline">Research Library →</Link>
      </div>
      {items === null ? <div className="grid gap-2 sm:grid-cols-2">{[0, 1].map((i) => <div key={i} className="skeleton h-16" />)}</div>
        : items.length === 0 ? <p className="rounded-xl border border-dashed border-slate-300 bg-white/70 p-4 text-sm text-slate-500">
            No research yet. Everything you run here is saved automatically and stays until you remove it.</p>
          : <div className="grid gap-2 sm:grid-cols-2">{items.map((i) => (
              <div key={i.id} className="card-lift rounded-xl border border-slate-200 bg-white p-3">
                <div className="flex items-start justify-between gap-2">
                  <div className="min-w-0">
                    <div className="truncate text-sm font-semibold text-slate-900" title={i.title}>{i.title}</div>
                    <div className="truncate text-xs text-slate-500">{[i.location, when(i.created_at)].filter(Boolean).join(" · ")}</div>
                  </div>
                  <StatusPill status={i.status} />
                </div>
                <RunProgress item={i} />
                <div className="mt-2 flex gap-3 text-xs">
                  <Link href={`/library?open=${i.id}`} className="font-medium text-violet-700 hover:underline">Open</Link>
                  {i.results > 0 && <button onClick={() => download(`/api/library/${i.id}/download?fmt=pdf`, `research-${i.id}.pdf`)} className="text-slate-600 hover:underline">PDF</button>}
                  {i.kept && <span className="text-green-700">✓ kept</span>}
                  {i.error && <span className="truncate text-red-700" title={i.error}>{i.error}</span>}
                </div>
              </div>))}</div>}
    </section>);
}
