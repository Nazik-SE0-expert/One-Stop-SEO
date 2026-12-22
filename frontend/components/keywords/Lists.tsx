"use client";

import Link from "next/link";
import { useState } from "react";
import { AgentResult, api } from "@/lib/api";
import { fmtDate } from "../tabs/common";
import { downloadCsv, fmtNum } from "../insights/shared";
import { Explorer } from "./types";
import { SavedApi } from "./useSaved";

/** Keyword lists of the project: create / rename / delete lists; per keyword: role, note, target page, remove. */
export function Lists({ projectId, saved }: { projectId: number; saved: SavedApi }) {
  const [name, setName] = useState("");
  const [urls, setUrls] = useState<{ url: string; title: string }[] | null>(null);
  const [copied, setCopied] = useState(false);
  const { items, lists, listId } = saved;
  const current = lists.find((l) => l.id === listId) ?? { id: null, name: "Saved keywords", count: items.length, created_at: null };
  const loadUrls = () => { if (urls === null) api.get<{ url: string; title: string }[]>(`/api/projects/${projectId}/site-urls`).then(setUrls).catch(() => setUrls([])); };

  async function xlsx() {
    const blob = await api.blob(`/api/projects/${projectId}/saved-keywords/export.xlsx${listId === null ? "" : `?list_id=${listId}`}`);
    const a = document.createElement("a"); a.href = URL.createObjectURL(blob); a.download = `${current.name.replace(/\W+/g, "-")}.xlsx`; a.click(); URL.revokeObjectURL(a.href);
  }
  return (
    <div className="grid grid-cols-[minmax(0,1fr)] gap-4 lg:grid-cols-[16rem_minmax(0,1fr)]">
      <aside className="space-y-2">
        <ul className="space-y-1" aria-label="Keyword lists">
          {lists.map((l) => (
            <li key={l.id ?? "default"}>
              <button onClick={() => saved.openList(l.id)} aria-current={l.id === listId}
                className={`flex w-full items-center justify-between rounded-lg px-3 py-2 text-left text-sm font-medium ${l.id === listId ? "bg-slate-900 text-white" : "bg-white text-slate-700 hover:bg-slate-100"}`}>
                <span className="truncate">{l.name}</span><span className={`rounded-full px-1.5 text-[11px] ${l.id === listId ? "bg-white/20" : "bg-slate-200"}`}>{l.count}</span></button></li>))}
        </ul>
        <form onSubmit={async (e) => { e.preventDefault(); if (!name.trim()) return; const l = await saved.createList(name.trim()); setName(""); if (l) saved.openList(l.id); }} className="flex gap-1">
          <input value={name} onChange={(e) => setName(e.target.value)} maxLength={120} placeholder="New list name" className="min-w-0 flex-1 rounded-lg border border-slate-300 px-2 py-1.5 text-sm" aria-label="New list name" />
          <button className="rounded-lg bg-violet-600 px-3 py-1.5 text-sm font-medium text-white disabled:opacity-50" disabled={!name.trim() || saved.busy}>Add</button>
        </form>
      </aside>

      <section className="rounded-xl border border-slate-200 bg-white shadow-sm">
        <div className="flex flex-wrap items-center gap-2 border-b border-slate-100 p-3">
          <h3 className="mr-auto font-semibold text-slate-900">{current.name} <span className="font-normal text-slate-500">({items.length})</span></h3>
          {listId !== null && <>
            <button onClick={() => { const n = prompt("Rename list", current.name); if (n?.trim()) saved.renameList(listId, n.trim()); }} className="rounded-lg border border-slate-300 px-2.5 py-1.5 text-xs font-medium hover:bg-slate-50">Rename</button>
            <button onClick={() => { if (confirm(`Delete the list “${current.name}” and its ${items.length} keywords?`)) saved.deleteList(listId); }} className="rounded-lg border border-red-200 px-2.5 py-1.5 text-xs font-medium text-red-700 hover:bg-red-50">Delete list</button></>}
          {items.length > 0 && <>
            <button onClick={() => downloadCsv(`${current.name.replace(/\W+/g, "-")}.csv`, items.map(({ keyword, role, volume, difficulty, cpc, intent, opportunity, target_url, note }) => ({ keyword, role, volume, difficulty, cpc, intent, opportunity, target_url, note })))} className="rounded-lg border border-slate-300 px-2.5 py-1.5 text-xs font-medium hover:bg-slate-50">CSV</button>
            <button onClick={xlsx} className="rounded-lg border border-slate-300 px-2.5 py-1.5 text-xs font-medium hover:bg-slate-50">Excel</button>
            <button onClick={() => { navigator.clipboard?.writeText(items.map((k) => k.keyword).join("\n")); setCopied(true); setTimeout(() => setCopied(false), 1500); }} className="rounded-lg border border-slate-300 px-2.5 py-1.5 text-xs font-medium hover:bg-slate-50">{copied ? "Copied ✓" : "Copy"}</button></>}
        </div>
        {saved.error && <p className="m-3 rounded-lg bg-red-50 p-2 text-sm text-red-700">{saved.error}</p>}
        {!items.length ? <p className="p-8 text-center text-sm text-slate-500">This list is empty. Select keywords in the table and choose <b>Save to list</b>, or click <b>+</b> next to a keyword.</p> : <>
          <div className="overflow-x-auto"><table className="w-full min-w-[760px] text-sm">
            <thead className="bg-slate-50 text-left text-[11px] uppercase tracking-wide text-slate-500"><tr>
              <th className="px-3 py-2">Keyword</th><th className="px-3 py-2">Role</th><th className="px-3 py-2 text-right">Volume</th><th className="px-3 py-2">Target page</th><th className="px-3 py-2">Note</th><th className="px-3 py-2" /></tr></thead>
            <tbody>{items.map((k) => (
              <tr key={k.id} className="border-t border-slate-100 align-top">
                <td className="px-3 py-2 font-medium">{k.keyword}</td>
                <td className="px-3 py-2"><select value={k.role} onChange={(e) => saved.patch(k.id, { role: e.target.value })} className="rounded-md border border-slate-300 bg-white px-1.5 py-1 text-xs" aria-label={`Role of ${k.keyword}`}>
                  <option value="">—</option><option value="primary">Primary</option><option value="secondary">Secondary</option></select></td>
                <td className="px-3 py-2 text-right tabular-nums" title={k.volume === null ? "No volume data when saved" : ""}>{fmtNum(k.volume) ?? <i className="text-xs text-slate-400">n/a</i>}</td>
                <td className="px-3 py-2"><input list="kw-site-urls" defaultValue={k.target_url} onFocus={loadUrls} placeholder="Page this keyword targets"
                  onBlur={(e) => { if (e.target.value.trim() !== k.target_url) saved.patch(k.id, { target_url: e.target.value.trim() }); }}
                  className="w-full min-w-48 rounded-md border border-slate-300 px-2 py-1 text-xs" aria-label={`Target page of ${k.keyword}`} /></td>
                <td className="px-3 py-2"><input defaultValue={k.note} maxLength={500} placeholder="Add a note"
                  onBlur={(e) => { if (e.target.value.trim() !== k.note) saved.patch(k.id, { note: e.target.value.trim() }); }}
                  className="w-full min-w-40 rounded-md border border-slate-300 px-2 py-1 text-xs" aria-label={`Note for ${k.keyword}`} /></td>
                <td className="px-3 py-2 text-right">
                  <select value="" onChange={(e) => e.target.value && saved.patch(k.id, { move: true, list_id: e.target.value === "default" ? null : Number(e.target.value) })} className="mr-1 rounded-md border border-slate-300 bg-white px-1 py-1 text-xs" aria-label={`Move ${k.keyword}`}>
                    <option value="">Move…</option>{lists.filter((l) => l.id !== listId).map((l) => <option key={l.id ?? "default"} value={l.id ?? "default"}>{l.name}</option>)}</select>
                  <button onClick={() => saved.remove(k.id)} className="text-slate-400 hover:text-red-600" aria-label={`Remove ${k.keyword}`}>✕</button></td>
              </tr>))}</tbody></table></div>
          <datalist id="kw-site-urls">{(urls ?? []).map((u) => <option key={u.url} value={u.url}>{u.title}</option>)}</datalist>
          {urls !== null && urls.length === 0 && <p className="px-3 py-2 text-xs text-slate-500">Run a Website Audit to pick from your site&apos;s pages, or type a URL.</p>}
          <div className="flex flex-wrap gap-2 border-t border-slate-100 p-3 text-xs">
            <Link className="rounded-md bg-blue-700 px-2.5 py-1.5 font-medium text-white hover:bg-blue-800" href={`/local-grid?project=${projectId}&keyword=${encodeURIComponent(items[0].keyword)}`}>Get rankings (grid)</Link>
            <Link className="rounded-md bg-violet-700 px-2.5 py-1.5 font-medium text-white hover:bg-violet-800" href={`/content?project=${projectId}&keyword=${encodeURIComponent((items.find((k) => k.role === "primary") ?? items[0]).keyword)}`}>Write content</Link>
            <Link className="rounded-md border border-slate-300 px-2.5 py-1.5 font-medium hover:bg-slate-50" href={`/geo?project=${projectId}&${items.slice(0, 10).map((k) => `question=${encodeURIComponent(k.keyword)}`).join("&")}`}>Check in AI answers</Link>
            <button className="ml-auto rounded-md border border-slate-300 px-2.5 py-1.5 font-medium text-slate-600 hover:bg-slate-50" onClick={() => { if (confirm(`Remove every keyword from “${current.name}”?`)) saved.clear(); }}>Clear list</button>
          </div></>}
      </section>
    </div>);
}

type Cmp = { added: string[]; removed: string[]; common: number; changed: Record<string, string | number | null>[]; totals: Record<string, [number | null, number | null]>;
  a: { id: number; seed: string; created_at: string }; b: { id: number; seed: string; created_at: string } };

/** Research history and comparison of two sessions. */
export function History({ list, current, onOpen, projectId }: { list: AgentResult<Explorer>[]; current: number; onOpen: (id: number) => void; projectId: number }) {
  const [a, setA] = useState<number | null>(list[1]?.id ?? null);
  const [b, setB] = useState<number>(current);
  const [cmp, setCmp] = useState<Cmp | null>(null);
  const [error, setError] = useState("");
  const label = (r: AgentResult<Explorer>) => `${r.output.seed} · ${r.output.locations?.join(", ") || r.output.country} · ${fmtDate(r.created_at)}`;
  async function compare() {
    if (a === null) return;
    setError("");
    try { setCmp(await api.get<Cmp>(`/api/projects/${projectId}/keyword-research/compare?a=${a}&b=${b}`)); } catch (e) { setError((e as Error).message); }
  }
  return (
    <div className="space-y-4">
      <section className="rounded-xl border border-slate-200 bg-white shadow-sm">
        <h3 className="border-b border-slate-100 p-4 font-semibold">Research history ({list.length})</h3>
        <ul className="max-h-96 divide-y divide-slate-100 overflow-y-auto">{list.map((r) => (
          <li key={r.id} className="flex flex-wrap items-center gap-3 px-4 py-2.5 text-sm">
            <span className="min-w-0 flex-1"><b>{r.output.seed}</b> <span className="text-slate-500">· {r.output.locations?.join(", ") || r.output.country} · {r.output.language} · {(r.output.search_engine ?? "google")} · {r.output.summary?.keywords ?? r.output.rows?.length} keywords</span></span>
            <span className="text-xs text-slate-500">{fmtDate(r.created_at)}</span>
            {r.id === current ? <span className="rounded-full bg-violet-100 px-2 py-0.5 text-xs font-medium text-violet-800">Open</span> : <button onClick={() => onOpen(r.id)} className="text-xs font-medium text-violet-700 underline">Open</button>}
          </li>))}</ul>
      </section>
      <section className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
        <h3 className="font-semibold">Compare two research sessions</h3>
        {list.length < 2 ? <p className="mt-1 text-sm text-slate-500">Run the research at least twice to compare sessions.</p> : <>
          <div className="mt-2 flex flex-wrap items-center gap-2 text-sm">
            <select value={a ?? ""} onChange={(e) => setA(Number(e.target.value))} className="max-w-xs rounded-md border border-slate-300 bg-white px-2 py-1.5" aria-label="Earlier session">{list.map((r) => <option key={r.id} value={r.id}>{label(r)}</option>)}</select>
            <span className="text-slate-400">vs</span>
            <select value={b} onChange={(e) => setB(Number(e.target.value))} className="max-w-xs rounded-md border border-slate-300 bg-white px-2 py-1.5" aria-label="Later session">{list.map((r) => <option key={r.id} value={r.id}>{label(r)}</option>)}</select>
            <button onClick={compare} disabled={a === null || a === b} className="rounded-lg bg-slate-900 px-3 py-1.5 font-medium text-white disabled:opacity-40">Compare</button>
          </div>
          {error && <p className="mt-2 text-sm text-red-700">{error}</p>}
          {cmp && <div className="mt-4 space-y-3 text-sm">
            <div className="grid gap-2 sm:grid-cols-4">
              {[["Keywords", "keywords"], ["Total volume", "total_volume"], ["Avg difficulty", "avg_difficulty"], ["Clusters", "clusters"]].map(([l, k]) => (
                <div key={k} className="rounded-lg bg-slate-50 p-3"><div className="text-[11px] font-semibold uppercase text-slate-500">{l}</div>
                  <div className="tabular-nums">{fmtNum(cmp.totals[k]?.[0] as number) ?? "n/a"} → <b>{fmtNum(cmp.totals[k]?.[1] as number) ?? "n/a"}</b></div></div>))}
            </div>
            <div className="grid gap-3 md:grid-cols-3">
              <div><h4 className="font-medium text-green-700">New keywords ({cmp.added.length})</h4><ul className="mt-1 max-h-48 overflow-y-auto text-xs text-slate-600">{cmp.added.slice(0, 200).map((k) => <li key={k}>{k}</li>)}</ul></div>
              <div><h4 className="font-medium text-red-700">No longer found ({cmp.removed.length})</h4><ul className="mt-1 max-h-48 overflow-y-auto text-xs text-slate-600">{cmp.removed.slice(0, 200).map((k) => <li key={k}>{k}</li>)}</ul></div>
              <div><h4 className="font-medium">Changed metrics ({cmp.changed.length}) · {cmp.common} in both</h4>
                <ul className="mt-1 max-h-48 overflow-y-auto text-xs text-slate-600">{cmp.changed.slice(0, 200).map((c) => <li key={String(c.keyword)}><b>{c.keyword}</b>: {Object.keys(c).filter((k) => k.endsWith("_a")).map((k) => `${k.slice(0, -2)} ${c[k] ?? "n/a"} → ${c[k.slice(0, -2) + "_b"] ?? "n/a"}`).join(", ")}</li>)}</ul></div>
            </div>
            <button onClick={() => downloadCsv("keyword-session-comparison.csv", [...cmp.added.map((k) => ({ keyword: k, change: "new" })), ...cmp.removed.map((k) => ({ keyword: k, change: "removed" }))])} className="rounded-lg border border-slate-300 px-3 py-1.5 text-xs font-medium hover:bg-slate-50">Export comparison CSV</button>
          </div>}</>}
      </section>
    </div>);
}
