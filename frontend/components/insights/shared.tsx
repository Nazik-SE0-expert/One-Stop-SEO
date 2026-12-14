"use client";

import Link from "next/link";
import { ReactNode, useEffect, useMemo, useState } from "react";
import { api, Project } from "@/lib/api";
import { Empty, Shell, inputCls } from "../ui";

/** Page frame for a project tool: title, project picker (remembered in the URL), then the tool. */
export function ToolPage({ title, subtitle, icon, children }: {
  title: string; subtitle: string; icon?: ReactNode; children: (p: Project) => ReactNode;
}) {
  const [projects, setProjects] = useState<Project[] | null>(null);
  const [id, setId] = useState<number | null>(null);
  useEffect(() => {
    api.get<Project[]>("/api/projects").then((ps) => {
      setProjects(ps);
      const wanted = Number(new URLSearchParams(window.location.search).get("project"));
      setId(ps.find((p) => p.id === wanted)?.id ?? ps[0]?.id ?? null);
    }).catch(() => setProjects([]));
  }, []);
  const project = projects?.find((p) => p.id === id) ?? null;
  return (
    <Shell>
      <div className="mb-5 flex flex-wrap items-end justify-between gap-3">
        <div className="flex items-center gap-3">
          {icon && <div className="grid h-11 w-11 place-items-center rounded-xl bg-gradient-to-br from-violet-600 to-sky-500 text-white shadow">{icon}</div>}
          <div>
            <h1 className="text-2xl font-bold tracking-tight">{title}</h1>
            <p className="text-sm text-slate-600">{subtitle}</p>
          </div>
        </div>
        {projects && projects.length > 0 && (
          <label className="flex items-center gap-2 text-sm text-slate-600">Project
            <select className="rounded-md border border-slate-300 bg-white px-3 py-2 text-sm" value={id ?? ""} onChange={(e) => {
              setId(Number(e.target.value));
              history.replaceState(null, "", `${window.location.pathname}?project=${e.target.value}`);
            }}>{projects.map((p) => <option key={p.id} value={p.id}>{p.project_name}</option>)}</select>
          </label>
        )}
      </div>
      {projects === null ? <p className="text-sm text-slate-500">Loading...</p>
        : projects.length === 0 ? <Empty>Create a project first: tools use its website, country and business details. <Link className="font-medium text-blue-700" href="/projects/new">New project →</Link></Empty>
        : project && <div key={project.id}>{children(project)}</div>}
    </Shell>
  );
}

export function Kpi({ label, value, hint, tone = "slate" }: { label: string; value: ReactNode; hint?: ReactNode; tone?: "slate" | "green" | "amber" | "red" | "blue" }) {
  const tones = { slate: "text-slate-900", green: "text-green-700", amber: "text-amber-600", red: "text-red-700", blue: "text-blue-700" };
  return (
    <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
      <div className="text-xs font-medium uppercase tracking-wide text-slate-500">{label}</div>
      <div className={`mt-1 text-2xl font-bold ${tones[tone]}`}>{value ?? <span className="text-base font-normal italic text-slate-400">unavailable</span>}</div>
      {hint && <div className="mt-0.5 text-xs text-slate-500">{hint}</div>}
    </div>
  );
}

export function Sparkline({ values, width = 80, height = 22 }: { values: (number | null)[]; width?: number; height?: number }) {
  const v = values.filter((x): x is number => typeof x === "number");
  if (v.length < 2) return <span className="text-xs text-slate-300">—</span>;
  const max = Math.max(...v), min = Math.min(...v), span = max - min || 1;
  const pts = v.map((x, i) => `${(i / (v.length - 1)) * width},${height - 2 - ((x - min) / span) * (height - 4)}`).join(" ");
  const up = v[v.length - 1] >= v[0];
  return <svg width={width} height={height} aria-label="12-month trend"><polyline points={pts} fill="none" strokeWidth="1.6" className={up ? "stroke-green-600" : "stroke-red-500"} /></svg>;
}

export function Bar({ value, max, color = "bg-blue-500" }: { value: number; max: number; color?: string }) {
  return <div className="h-2 w-full rounded bg-slate-100"><div className={`h-2 rounded ${color}`} style={{ width: `${max ? Math.min(100, (value / max) * 100) : 0}%` }} /></div>;
}

export function KdBadge({ kd }: { kd: number | null }) {
  if (kd === null || kd === undefined) return <span className="text-xs italic text-slate-400">n/a</span>;
  const c = kd < 30 ? "bg-green-100 text-green-800" : kd < 50 ? "bg-lime-100 text-lime-800" : kd < 70 ? "bg-amber-100 text-amber-800" : "bg-red-100 text-red-800";
  return <span className={`inline-block min-w-8 rounded px-1.5 py-0.5 text-center text-xs font-semibold ${c}`}>{Math.round(kd)}</span>;
}

const INTENT_STYLE: Record<string, string> = {
  informational: "bg-sky-100 text-sky-800", commercial: "bg-violet-100 text-violet-800",
  transactional: "bg-green-100 text-green-800", navigational: "bg-slate-200 text-slate-700",
};
const INTENT_SHORT: Record<string, string> = { informational: "Info", commercial: "Comm", transactional: "Trans", navigational: "Nav" };
export const INTENT_BAR: Record<string, string> = {
  informational: "bg-sky-500", commercial: "bg-violet-500", transactional: "bg-green-500", navigational: "bg-slate-400",
};
export function IntentTag({ intent, label }: { intent: string | null; label?: string | null }) {
  if (!intent) return <span className="text-xs text-slate-400">—</span>;
  return <span className={`rounded px-1.5 py-0.5 text-xs font-medium ${INTENT_STYLE[intent] ?? "bg-slate-100"}`}
    title={`${intent}: ${label === "heuristic" ? "rule-based guess from keyword modifiers" : "provider-reported intent"}`}>{INTENT_SHORT[intent] ?? intent}{label === "heuristic" ? "*" : ""}</span>;
}

/** Circular score: ring filled to `fill` (0-1), `text` in the middle. null fill = no data. */
export function Gauge({ fill, text, color, title, size = 42 }: { fill: number | null; text: string; color: string; title?: string; size?: number }) {
  const r = size / 2 - 3.5, c = 2 * Math.PI * r;
  const none = fill === null;
  return (
    <span className="relative inline-grid shrink-0 place-items-center" style={{ width: size, height: size }} title={title}>
      <svg width={size} height={size} className="-rotate-90">
        <circle cx={size / 2} cy={size / 2} r={r} fill="white" stroke="#e2e8f0" strokeWidth="3.5" />
        {!none && <circle cx={size / 2} cy={size / 2} r={r} fill="none" stroke={color} strokeWidth="3.5" strokeLinecap="round"
          strokeDasharray={`${Math.max(0.02, Math.min(1, fill)) * c} ${c}`} />}
      </svg>
      <span className={`absolute text-[11px] font-bold ${none ? "font-normal italic text-slate-400" : "text-slate-800"}`}>{none ? "n/a" : text}</span>
    </span>
  );
}

export function shortNum(n: number) {
  return n >= 1e6 ? `${+(n / 1e6).toFixed(1)}M` : n >= 1e3 ? `${+(n / 1e3).toFixed(n >= 1e4 ? 0 : 1)}K` : String(n);
}
export const kdColor = (kd: number) => (kd >= 70 ? "#dc2626" : kd >= 50 ? "#ea580c" : kd >= 30 ? "#ca8a04" : "#16a34a");
export const oppColor = (o: number) => (o >= 60 ? "#16a34a" : o >= 40 ? "#ca8a04" : "#94a3b8");

const INTENT_ICON: Record<string, { bg: string; path: string }> = {
  transactional: { bg: "bg-green-600", path: "M3 4h2l2.4 10.2a1 1 0 0 0 1 .8h8.2a1 1 0 0 0 1-.8L19 8H6.2M9 19.5a1 1 0 1 0 0 .01M16 19.5a1 1 0 1 0 0 .01" },
  commercial: { bg: "bg-violet-600", path: "M12 3l2.7 5.6 6.1.9-4.4 4.3 1 6.1L12 17l-5.4 2.9 1-6.1L3.2 9.5l6.1-.9z" },
  informational: { bg: "bg-sky-600", path: "M12 8h.01M11 12h1v5h1M12 21a9 9 0 1 0 0-18 9 9 0 0 0 0 18z" },
  navigational: { bg: "bg-slate-600", path: "M12 3v18M12 5h6l2 2.5L18 10h-6M12 13H6l-2 2.5L6 18h6" },
};
export function IntentIcon({ intent, label }: { intent: string | null; label?: string | null }) {
  const i = INTENT_ICON[intent ?? ""];
  if (!i) return <span className="h-8 w-8 rounded-full bg-slate-200" />;
  return (
    <span className={`grid h-8 w-8 shrink-0 place-items-center rounded-full text-white ${i.bg}`}
      title={`${intent} intent${label === "heuristic" ? " (rule-based guess)" : " (provider)"}`}>
      <svg viewBox="0 0 24 24" className="h-4 w-4" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round"><path d={i.path} /></svg>
    </span>
  );
}

export function fmtNum(n: number | null | undefined) {
  return n === null || n === undefined ? null : n.toLocaleString();
}

/** Column-sortable rows. */
export function useSorted<T>(rows: T[], initial: { key: keyof T; dir: "asc" | "desc" }) {
  const [sort, setSort] = useState(initial);
  const sorted = useMemo(() => [...rows].sort((a, b) => {
    const x = a[sort.key] as unknown, y = b[sort.key] as unknown;
    const nx = x === null || x === undefined, ny = y === null || y === undefined;
    if (nx || ny) return nx === ny ? 0 : nx ? 1 : -1;  // empty values always last
    const r = typeof x === "number" && typeof y === "number" ? x - y : String(x).localeCompare(String(y));
    return sort.dir === "asc" ? r : -r;
  }), [rows, sort]);
  const header = (key: keyof T, label: string, className = "") => (
    <th className={`cursor-pointer select-none whitespace-nowrap px-2 py-2 font-medium hover:text-slate-900 ${className}`}
      onClick={() => setSort((s) => ({ key, dir: s.key === key && s.dir === "desc" ? "asc" : "desc" }))}>
      {label}{sort.key === key ? (sort.dir === "desc" ? " ↓" : " ↑") : ""}</th>
  );
  return { sorted, header };
}

export function downloadCsv(filename: string, rows: Record<string, unknown>[]) {
  if (!rows.length) return;
  const cols = Object.keys(rows[0]);
  const esc = (v: unknown) => {
    const s = v === null || v === undefined ? "" : Array.isArray(v) ? v.join(" ") : typeof v === "object" ? JSON.stringify(v) : String(v);
    return /[",\n]/.test(s) ? `"${s.replace(/"/g, '""')}"` : s;
  };
  const csv = [cols.join(","), ...rows.map((r) => cols.map((c) => esc(r[c])).join(","))].join("\n");
  const a = document.createElement("a");
  a.href = URL.createObjectURL(new Blob([csv], { type: "text/csv" }));
  a.download = filename;
  a.click();
  URL.revokeObjectURL(a.href);
}

export function Chip({ active, onClick, children }: { active: boolean; onClick: () => void; children: ReactNode }) {
  return <button onClick={onClick} className={`rounded-full border px-3 py-1 text-xs font-medium ${active ? "border-blue-600 bg-blue-600 text-white" : "border-slate-300 bg-white text-slate-700 hover:border-slate-500"}`}>{children}</button>;
}

export function SearchBox({ value, onChange, placeholder }: { value: string; onChange: (v: string) => void; placeholder: string }) {
  return <input className={`${inputCls} max-w-xs`} value={value} onChange={(e) => onChange(e.target.value)} placeholder={placeholder} />;
}

export function NoProviderNote({ what }: { what: string }) {
  return (
    <div className="rounded-lg border border-amber-300 bg-amber-50 p-3 text-sm text-amber-900">
      <b>{what} needs DataForSEO.</b> Set <code>DATAFORSEO_LOGIN</code> and <code>DATAFORSEO_PASSWORD</code> in <code>backend/.env</code> and restart
      the backend. Until then nothing is estimated: metrics show as unavailable.
    </div>
  );
}

export const Icons = {
  search: <svg viewBox="0 0 24 24" className="h-5 w-5" fill="none" stroke="currentColor" strokeWidth="2"><circle cx="11" cy="11" r="7" /><path d="m20 20-3.5-3.5" /></svg>,
  users: <svg viewBox="0 0 24 24" className="h-5 w-5" fill="none" stroke="currentColor" strokeWidth="2"><circle cx="9" cy="8" r="3.5" /><path d="M2.5 20a6.5 6.5 0 0 1 13 0M16 4.5a3.5 3.5 0 0 1 0 7M21.5 20a6.5 6.5 0 0 0-4-6" /></svg>,
  grid: <svg viewBox="0 0 24 24" className="h-5 w-5" fill="none" stroke="currentColor" strokeWidth="2"><path d="M12 21s-7-6.2-7-11.5a7 7 0 0 1 14 0C19 14.8 12 21 12 21Z" /><circle cx="12" cy="9.5" r="2.5" /></svg>,
  report: <svg viewBox="0 0 24 24" className="h-5 w-5" fill="none" stroke="currentColor" strokeWidth="2"><path d="M7 3h7l4 4v14H7zM14 3v4h4M10 17v-3M13 17v-6M16 17v-4" /></svg>,
  tools: <svg viewBox="0 0 24 24" className="h-5 w-5" fill="none" stroke="currentColor" strokeWidth="2"><path d="M14.7 6.3a4 4 0 0 0-5.4 5.4L3 18l3 3 6.3-6.3a4 4 0 0 0 5.4-5.4l-2.6 2.6-2.4-.6-.6-2.4z" /></svg>,
  dash: <svg viewBox="0 0 24 24" className="h-5 w-5" fill="none" stroke="currentColor" strokeWidth="2"><path d="M4 4h7v9H4zM13 4h7v5h-7zM13 11h7v9h-7zM4 15h7v5H4z" /></svg>,
};
