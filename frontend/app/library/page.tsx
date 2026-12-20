"use client";

import Link from "next/link";
import { useCallback, useEffect, useState } from "react";
import { createPortal } from "react-dom";
import { api, type LibraryItem } from "@/lib/api";
import { Shell } from "@/components/ui";
import { MODULE_LABEL, MODULE_PAGE, RunProgress, StatusPill, download, when } from "@/components/research/Library";

type Mod = { key: string; label: string; count: number };
type Detail = LibraryItem & { inputs: Record<string, unknown>; steps: { agent: string; status: string; error: string }[] };

export default function LibraryPage() {
  const [items, setItems] = useState<LibraryItem[] | null>(null);
  const [mods, setMods] = useState<Mod[]>([]);
  const [module, setModule] = useState("");
  const [q, setQ] = useState("");
  const [openId, setOpenId] = useState<number | null>(null);
  const [msg, setMsg] = useState("");

  useEffect(() => {
    const sp = new URLSearchParams(window.location.search);  // browser-only: read after hydration
    Promise.resolve().then(() => {
      setModule(sp.get("module") || "");
      if (sp.get("open")) setOpenId(Number(sp.get("open")));
    });
  }, []);
  const load = useCallback(() => api.get<{ items: LibraryItem[]; modules: Mod[] }>(
    `/api/library?module=${module}&q=${encodeURIComponent(q)}&limit=300`).then((d) => { setItems(d.items); setMods(d.modules); })
    .catch((e) => setMsg(e.message)), [module, q]);
  useEffect(() => { const t = setTimeout(load, 200); return () => clearTimeout(t); }, [load]);
  const busy = items?.some((i) => i.status === "running" || i.status === "queued");
  useEffect(() => { if (!busy) return; const t = setInterval(load, 4000); return () => clearInterval(t); }, [busy, load]);

  async function rename(i: LibraryItem) {
    const t = prompt("Name this research", i.title);
    if (t === null) return;
    await api.patch(`/api/library/${i.id}`, { title: t });
    load();
  }
  async function remove(i: LibraryItem) {
    if (!confirm(`Remove "${i.title}" and its results? Only this record is removed. This can't be undone.`)) return;
    try { await api.del(`/api/library/${i.id}`); setMsg(`Removed "${i.title}".`); load(); } catch (e) { setMsg((e as Error).message); }
  }
  async function rerun(i: LibraryItem) {
    const r = await api.post<{ id: number }>(`/api/library/${i.id}/rerun`);
    setMsg(`Started again as a new record (#${r.id}). The original stays as it is.`);
    load();
  }
  async function keep(i: LibraryItem) {
    await api.patch(`/api/library/${i.id}`, { kept: !i.kept });
    load();
  }
  const total = mods.reduce((a, m) => a + m.count, 0);

  return (
    <Shell>
      <header className="mb-5 flex flex-wrap items-end justify-between gap-3 anim-in">
        <div>
          <h1 className="text-2xl font-bold tracking-tight">Research Library</h1>
          <p className="text-sm text-slate-600">Every research run, saved automatically with its real results. Nothing is removed unless you remove it.</p>
        </div>
        <NewResearch />
      </header>
      <div className="mb-4 flex flex-wrap gap-2 anim-in anim-in-1">
        <Chip on={!module} onClick={() => setModule("")}>All <b>{total}</b></Chip>
        {mods.filter((m) => m.count > 0).map((m) => <Chip key={m.key} on={module === m.key} onClick={() => setModule(m.key)}>{m.label} <b>{m.count}</b></Chip>)}
        <input value={q} onChange={(e) => setQ(e.target.value)} placeholder="Search keyword, website, city…"
          className="ml-auto w-full rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-sm sm:w-64" />
      </div>
      {msg && <p className="mb-3 rounded-lg bg-slate-900 px-3 py-2 text-sm text-white">{msg} <button className="ml-2 text-slate-300" onClick={() => setMsg("")}>×</button></p>}
      {items === null ? <div className="space-y-2">{[0, 1, 2].map((i) => <div key={i} className="skeleton h-20" />)}</div>
        : items.length === 0 ? (
          <div className="rounded-2xl border border-dashed border-slate-300 bg-white/70 p-10 text-center">
            <p className="font-semibold text-slate-800">No research here yet</p>
            <p className="mt-1 text-sm text-slate-500">Run any module. Its results appear here automatically, with PDF, HTML and JSON downloads.</p>
          </div>)
          : <div className="space-y-2">{items.map((i, n) => (
            <article key={i.id} className={`card-lift anim-in rounded-xl border border-slate-200 bg-white p-4 ${n < 3 ? `anim-in-${n + 1}` : ""}`}>
              <div className="flex flex-wrap items-start gap-3">
                <div className="min-w-0 flex-1">
                  <div className="flex flex-wrap items-center gap-2">
                    <span className="rounded-md bg-violet-50 px-2 py-0.5 text-xs font-semibold text-violet-700">{MODULE_LABEL[i.module] ?? i.module}</span>
                    <button onClick={() => setOpenId(i.id)} className="truncate text-left font-semibold text-slate-900 hover:text-violet-700">{i.title}</button>
                    {i.kept && <span className="text-xs text-green-700">✓ kept</span>}
                  </div>
                  <div className="mt-1 flex flex-wrap gap-x-4 gap-y-0.5 text-xs text-slate-500">
                    {i.target && <span>{i.target}</span>}{i.location && <span>📍 {i.location}</span>}
                    <span>Run {when(i.created_at)}</span><span>Updated {when(i.updated_at)}</span>
                    <span>{i.results} saved result{i.results === 1 ? "" : "s"}</span><span className="text-slate-400">{i.project_name}</span>
                  </div>
                  {i.error && <p className="mt-1 text-xs text-red-700">{i.error}</p>}
                  <RunProgress item={i} />
                </div>
                <StatusPill status={i.status} />
              </div>
              <div className="mt-3 flex flex-wrap gap-1.5 text-sm">
                <Act onClick={() => setOpenId(i.id)}>Open</Act>
                <Act onClick={() => rename(i)}>Rename</Act>
                {i.results > 0 && <>
                  <Act onClick={() => download(`/api/library/${i.id}/download?fmt=pdf`, `${i.module}-${i.id}.pdf`)}>PDF</Act>
                  <Act onClick={() => download(`/api/library/${i.id}/download?fmt=html`, `${i.module}-${i.id}.html`)}>HTML</Act>
                  <Act onClick={() => download(`/api/library/${i.id}/download?fmt=json`, `${i.module}-${i.id}.json`)}>JSON</Act></>}
                <Link href={`${MODULE_PAGE[i.module] ?? "/library"}?project=${i.project_id}`} className="rounded-md px-2 py-1 text-slate-700 hover:bg-slate-100">Continue in module</Link>
                <Act onClick={() => rerun(i)} disabled={i.status === "running" || i.status === "queued"}>Run again</Act>
                <Act onClick={() => keep(i)}>{i.kept ? "Unkeep" : "Keep"}</Act>
                <Act onClick={() => remove(i)} danger>Remove</Act>
              </div>
            </article>))}</div>}
      {openId !== null && <RunModal id={openId} onClose={() => { setOpenId(null); history.replaceState(null, "", "/library"); }} />}
    </Shell>
  );
}

function Chip({ on, onClick, children }: { on: boolean; onClick: () => void; children: React.ReactNode }) {
  return <button onClick={onClick} className={`rounded-full border px-3 py-1 text-sm transition ${on ? "border-violet-600 bg-violet-600 text-white" : "border-slate-300 bg-white text-slate-700 hover:border-violet-300"}`}>{children}</button>;
}

function Act({ children, onClick, danger, disabled }: { children: React.ReactNode; onClick: () => void; danger?: boolean; disabled?: boolean }) {
  return <button onClick={onClick} disabled={disabled} className={`rounded-md px-2 py-1 disabled:opacity-40 ${danger ? "text-red-700 hover:bg-red-50" : "text-slate-700 hover:bg-slate-100"}`}>{children}</button>;
}

function NewResearch() {
  const [open, setOpen] = useState(false);
  return (
    <div className="relative">
      <button onClick={() => setOpen(!open)} className="rounded-lg bg-violet-600 px-4 py-2 text-sm font-semibold text-white shadow hover:bg-violet-700">+ New research</button>
      {open && <div className="absolute right-0 z-20 mt-2 w-60 rounded-xl border border-slate-200 bg-white p-1 shadow-xl anim-in">
        {Object.entries(MODULE_PAGE).filter(([k]) => k !== "other").map(([k, href]) =>
          <Link key={k} href={href} className="block rounded-lg px-3 py-2 text-sm hover:bg-violet-50">{MODULE_LABEL[k]}</Link>)}
      </div>}
    </div>);
}

/** The saved document of one run (built by the backend from the run's stored results), plus its inputs and steps. */
function RunModal({ id, onClose }: { id: number; onClose: () => void }) {
  const [d, setD] = useState<Detail | null>(null);
  const [doc, setDoc] = useState("");
  const [err, setErr] = useState("");
  useEffect(() => {
    api.get<Detail>(`/api/library/${id}`).then((x) => {
      setD(x);
      if (x.results > 0) api.text(`/api/library/${id}/download?fmt=html`).then(setDoc).catch(() => {});
    }).catch((e) => setErr(e.message));
    const k = (e: KeyboardEvent) => e.key === "Escape" && onClose();
    document.addEventListener("keydown", k);
    return () => document.removeEventListener("keydown", k);
  }, [id, onClose]);
  return createPortal(
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-950/50 p-3 backdrop-blur-sm" onClick={onClose}>
      <div className="anim-in flex max-h-[92vh] w-full max-w-5xl flex-col overflow-hidden rounded-2xl bg-white shadow-2xl" onClick={(e) => e.stopPropagation()}>
        <div className="flex items-start justify-between gap-3 border-b border-slate-200 p-4">
          <div className="min-w-0">
            <div className="text-xs font-semibold text-violet-700">{d ? MODULE_LABEL[d.module] : ""}</div>
            <h2 className="truncate text-lg font-bold">{d?.title ?? (err || "Loading…")}</h2>
            {d && <p className="text-xs text-slate-500">Run {when(d.created_at)} · {d.status} · {d.results} saved results</p>}
          </div>
          <button onClick={onClose} aria-label="Close" className="rounded-md p-1 text-slate-500 hover:bg-slate-100">✕</button>
        </div>
        {d && <div className="grid min-h-0 flex-1 md:grid-cols-[240px_1fr]">
          <aside className="space-y-4 overflow-y-auto border-b border-slate-200 p-4 text-xs md:border-b-0 md:border-r">
            <div><div className="mb-1 font-semibold uppercase text-slate-500">Inputs</div>
              {Object.entries(d.inputs).length === 0 ? <p className="text-slate-400">none</p> :
                Object.entries(d.inputs).map(([k, v]) => <div key={k} className="mb-1"><span className="text-slate-500">{k}:</span> <span className="break-words">{typeof v === "object" ? JSON.stringify(v) : String(v)}</span></div>)}</div>
            <div><div className="mb-1 font-semibold uppercase text-slate-500">Agent steps</div>
              {d.steps.map((s, n) => <div key={n} className="mb-1 flex items-center gap-1.5"><StatusPill status={s.status} /><span>{s.agent}</span></div>)}</div>
          </aside>
          <div className="min-h-[50vh] overflow-hidden">
            {d.results === 0 ? <p className="p-6 text-sm text-slate-500">This run saved no results{d.error ? `: ${d.error}` : "."}</p>
              : doc ? <iframe title="Saved research document" srcDoc={doc} sandbox="" className="h-full min-h-[60vh] w-full" />
                : <div className="skeleton m-4 h-64" />}
          </div>
        </div>}
      </div>
    </div>, document.body);
}
