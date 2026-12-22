"use client";

import { useEffect, useMemo, useState } from "react";
import { api } from "@/lib/api";
import { DataLabel } from "../ui";
import { IntentTag, KdBadge, downloadCsv, fmtNum } from "../insights/shared";
import { TopicalMap } from "./legacy";
import { Cluster, Explorer, PAGE_TYPES } from "./types";

type Resp = { clusters: Cluster[]; edited: boolean; updated_at: string | null };

/** Clusters of one run. Edits (merge, split, rename, move, page type, URL) are saved on the server; totals are
 * recomputed there from the run's own keyword data. */
export default function ClusterBoard({ o, resultId, projectId, onBrief }: { o: Explorer; resultId: number; projectId: number; onBrief: (clusterId: number) => void }) {
  const url = `/api/projects/${projectId}/keyword-research/${resultId}/clusters`;
  const [data, setData] = useState<Resp | null>(null);
  const [draft, setDraft] = useState<Cluster[] | null>(null);
  const [picked, setPicked] = useState<Set<number>>(new Set());
  const [openId, setOpenId] = useState<number | null>(null);
  const [view, setView] = useState<"cards" | "map">("cards");
  const [q, setQ] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  useEffect(() => { api.get<Resp>(url).then(setData).catch((e) => setError((e as Error).message)); }, [url]);

  const list = useMemo(() => draft ?? data?.clusters ?? [], [draft, data]);
  const rowsBy = useMemo(() => new Map(o.rows.map((r) => [r.keyword, r])), [o.rows]);
  const shown = list.filter((c) => !q || c.name.includes(q.toLowerCase()) || c.keywords.some((k) => k.includes(q.toLowerCase())));
  const dirty = draft !== null;
  const edit = (f: (cs: Cluster[]) => Cluster[]) => setDraft(f(list.map((c) => ({ ...c, keywords: [...c.keywords] }))));

  const merge = () => edit((cs) => {
    const ids = [...picked];
    const target = cs.find((c) => c.id === ids[0])!;
    for (const c of cs) if (ids.includes(c.id) && c !== target) target.keywords.push(...c.keywords);
    target.size = target.keywords.length;
    setPicked(new Set()); setOpenId(target.id);
    return cs.filter((c) => c === target || !ids.includes(c.id));
  });
  const nextId = () => Math.max(0, ...list.map((c) => c.id)) + 1;
  const split = (c: Cluster, kws: string[]) => edit((cs) => {
    const src = cs.find((x) => x.id === c.id)!;
    src.keywords = src.keywords.filter((k) => !kws.includes(k));
    const id = nextId();
    return [...cs, { ...src, id, name: kws[0], primary_keyword: kws[0], keywords: kws, size: kws.length, suggested_url: "", total_volume: null, avg_difficulty: null }];
  });
  const move = (kw: string, from: number, to: number) => edit((cs) => {
    cs.find((x) => x.id === from)!.keywords = cs.find((x) => x.id === from)!.keywords.filter((k) => k !== kw);
    cs.find((x) => x.id === to)!.keywords.push(kw);
    return cs.filter((x) => x.keywords.length);
  });
  const patch = (id: number, p: Partial<Cluster>) => edit((cs) => cs.map((c) => (c.id === id ? { ...c, ...p } : c)));

  async function save() {
    setBusy(true); setError("");
    try {
      const r = await api.put<Resp>(url, { clusters: list.map((c) => ({ name: c.name, keywords: c.keywords, primary_keyword: c.primary_keyword ?? "", page_type: c.page_type ?? "", suggested_url: c.suggested_url ?? "", note: c.note ?? "" })) });
      setData(r); setDraft(null);
    } catch (e) { setError((e as Error).message); } finally { setBusy(false); }
  }
  async function reset() {
    if (!confirm("Discard your cluster edits and go back to the automatic clusters?")) return;
    setBusy(true);
    try { await api.del(url); setData(await api.get<Resp>(url)); setDraft(null); } catch (e) { setError((e as Error).message); } finally { setBusy(false); }
  }

  if (!data) return error ? <p className="rounded-lg bg-red-50 p-3 text-sm text-red-700">{error}</p> : <div className="space-y-2">{[0, 1, 2].map((i) => <div key={i} className="skeleton h-20" />)}</div>;
  return (
    <div className="space-y-3">
      <div className="flex flex-wrap items-center gap-2">
        <div className="mr-auto inline-flex rounded-lg border border-slate-300 p-0.5 text-sm">
          {(["cards", "map"] as const).map((v) => <button key={v} onClick={() => setView(v)} className={`rounded-md px-3 py-1 font-medium ${view === v ? "bg-slate-900 text-white" : "text-slate-600"}`}>{v === "cards" ? "Clusters" : "Topical map"}</button>)}
        </div>
        {view === "cards" && <>
          <input value={q} onChange={(e) => setQ(e.target.value)} placeholder="Find a cluster or keyword…" className="w-56 rounded-lg border border-slate-300 px-3 py-1.5 text-sm" />
          <button onClick={merge} disabled={picked.size < 2} className="rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-sm font-medium hover:bg-slate-50 disabled:opacity-40" title="Tick 2 or more clusters">Merge {picked.size > 1 ? picked.size : ""}</button>
          {dirty && <button onClick={save} disabled={busy} className="rounded-lg bg-violet-600 px-3 py-1.5 text-sm font-medium text-white hover:bg-violet-700 disabled:opacity-50">{busy ? "Saving…" : "Save changes"}</button>}
          {dirty && <button onClick={() => setDraft(null)} className="rounded-lg border border-slate-300 px-3 py-1.5 text-sm">Undo</button>}
          {data.edited && !dirty && <button onClick={reset} className="rounded-lg border border-slate-300 px-3 py-1.5 text-sm">Reset to automatic</button>}
          <button onClick={() => downloadCsv(`clusters-${o.seed}.csv`, list.map((c) => ({ cluster: c.name, primary: c.primary_keyword ?? c.name, keywords: c.keywords.join(" | "), size: c.keywords.length, total_volume: c.total_volume, avg_difficulty: c.avg_difficulty, intent: c.main_intent, page_type: c.page_type, url: c.suggested_url, opportunity: c.content_opportunity })))}
            className="rounded-lg border border-slate-300 px-3 py-1.5 text-sm font-medium hover:bg-slate-50">CSV</button></>}
      </div>
      {error && <p className="rounded-lg bg-red-50 p-3 text-sm text-red-700">{error}</p>}
      {view === "map" ? <TopicalMap o={o} /> : <>
        <p className="text-xs text-slate-500">{list.length} clusters{data.edited ? " · edited by you" : ""} · <span className="tech">{o.cluster_method ?? "grouped by shared words"}</span>{" "}<DataLabel label="heuristic" />
          {dirty && <b className="ml-2 text-amber-700">Unsaved changes</b>}</p>
        <div className="grid gap-3 md:grid-cols-2 xl:grid-cols-3">
          {shown.map((c) => {
            const isOpen = openId === c.id;
            return (
              <article key={c.id} className={`rounded-xl border bg-white shadow-sm transition ${picked.has(c.id) ? "border-violet-500 ring-2 ring-violet-200" : "border-slate-200"} ${isOpen ? "md:col-span-2 xl:col-span-3" : ""}`}>
                <div className="flex items-start gap-2 p-4">
                  <input type="checkbox" className="mt-1" checked={picked.has(c.id)} aria-label={`Select cluster ${c.name}`}
                    onChange={() => setPicked((p) => { const n = new Set(p); if (n.has(c.id)) n.delete(c.id); else n.add(c.id); return n; })} />
                  <div className="min-w-0 flex-1">
                    <div className="flex items-start justify-between gap-2">
                      <h3 className="font-semibold text-slate-900">{c.name}</h3><IntentTag intent={c.main_intent} /></div>
                    <div className="mt-1 flex flex-wrap gap-x-3 text-xs text-slate-600"><span>{c.keywords.length} keywords</span>
                      <span>{fmtNum(c.total_volume) ?? "n/a"} searches/mo</span><span className="inline-flex items-center gap-1">KD <KdBadge kd={c.avg_difficulty} />{c.difficulty_kind === "estimate" && <span className="text-[10px] text-slate-400">est.</span>}</span></div>
                    <p className="mt-2 text-xs text-slate-500"><b className="text-slate-700">{c.page_type ?? "—"}</b> · <code>{c.suggested_url}</code></p>
                    {c.content_opportunity && <p className="mt-1 text-xs text-slate-600">{c.content_opportunity}</p>}
                    {!isOpen && <p className="mt-2 line-clamp-2 text-xs text-slate-500">{c.keywords.slice(0, 6).join(" · ")}{c.keywords.length > 6 && ` +${c.keywords.length - 6}`}</p>}
                    <div className="mt-3 flex flex-wrap gap-2 text-xs">
                      <button onClick={() => setOpenId(isOpen ? null : c.id)} className="rounded-md border border-slate-300 px-2 py-1 font-medium hover:bg-slate-50">{isOpen ? "Close" : "Open & edit"}</button>
                      <button onClick={() => onBrief(c.id)} disabled={dirty} title={dirty ? "Save your changes first" : ""} className="rounded-md bg-slate-900 px-2 py-1 font-medium text-white hover:bg-slate-700 disabled:opacity-40">Content brief</button>
                    </div>
                  </div>
                </div>
                {isOpen && <ClusterEditor c={c} all={list} rowsBy={rowsBy} onPatch={(p) => patch(c.id, p)} onSplit={(k) => split(c, k)} onMove={(k, to) => move(k, c.id, to)} />}
              </article>);
          })}
        </div>
        {shown.length === 0 && <p className="py-8 text-center text-sm text-slate-500">No cluster matches.</p>}
      </>}
    </div>
  );
}

function ClusterEditor({ c, all, rowsBy, onPatch, onSplit, onMove }: {
  c: Cluster; all: Cluster[]; rowsBy: Map<string, Explorer["rows"][number]>; onPatch: (p: Partial<Cluster>) => void; onSplit: (k: string[]) => void; onMove: (k: string, to: number) => void;
}) {
  const [sel, setSel] = useState<Set<string>>(new Set());
  const inp = "mt-1 w-full rounded-md border border-slate-300 px-2 py-1.5 text-sm";
  return (
    <div className="grid gap-4 border-t border-slate-100 bg-slate-50/60 p-4 lg:grid-cols-[18rem_minmax(0,1fr)]">
      <div className="space-y-2 text-sm">
        <label className="block">Cluster name<input className={inp} value={c.name} maxLength={120} onChange={(e) => onPatch({ name: e.target.value })} /></label>
        <label className="block">Primary keyword<select className={inp} value={c.primary_keyword ?? c.keywords[0]} onChange={(e) => onPatch({ primary_keyword: e.target.value })}>{c.keywords.map((k) => <option key={k}>{k}</option>)}</select></label>
        <label className="block">Recommended page type<select className={inp} value={c.page_type ?? ""} onChange={(e) => onPatch({ page_type: e.target.value })}>{[c.page_type ?? "", ...PAGE_TYPES].filter((v, i, a) => v && a.indexOf(v) === i).map((p) => <option key={p}>{p}</option>)}</select></label>
        <label className="block">Suggested URL<input className={inp} value={c.suggested_url ?? ""} onChange={(e) => onPatch({ suggested_url: e.target.value.toLowerCase().replace(/[^a-z0-9/-]/g, "-") })} /></label>
        <label className="block">Note<textarea className={inp} rows={2} value={c.note ?? ""} maxLength={1000} onChange={(e) => onPatch({ note: e.target.value })} /></label>
      </div>
      <div>
        <div className="mb-2 flex flex-wrap items-center gap-2 text-sm">
          <b>Keywords</b>
          <button onClick={() => { onSplit([...sel]); setSel(new Set()); }} disabled={!sel.size || sel.size === c.keywords.length} className="rounded-md border border-slate-300 bg-white px-2 py-1 text-xs font-medium disabled:opacity-40">Split {sel.size || ""} into a new cluster</button>
        </div>
        <ul className="max-h-72 divide-y divide-slate-100 overflow-y-auto rounded-lg border border-slate-200 bg-white">
          {c.keywords.map((k) => (
            <li key={k} className="flex flex-wrap items-center gap-2 px-3 py-1.5 text-sm">
              <input type="checkbox" checked={sel.has(k)} onChange={() => setSel((s) => { const n = new Set(s); if (n.has(k)) n.delete(k); else n.add(k); return n; })} aria-label={`Select ${k}`} />
              <span className="min-w-0 flex-1">{k}{k === (c.primary_keyword ?? c.name) && <span className="ml-1 rounded bg-violet-600 px-1 text-[10px] font-semibold uppercase text-white">primary</span>}</span>
              <span className="w-16 text-right text-xs tabular-nums text-slate-500">{fmtNum(rowsBy.get(k)?.volume) ?? "n/a"}</span>
              <select className="max-w-40 rounded border border-slate-300 bg-white px-1 py-0.5 text-xs" value="" onChange={(e) => e.target.value && onMove(k, Number(e.target.value))} aria-label={`Move ${k} to another cluster`}>
                <option value="">Move to…</option>{all.filter((x) => x.id !== c.id).map((x) => <option key={x.id} value={x.id}>{x.name}</option>)}</select>
            </li>))}
        </ul>
      </div>
    </div>);
}
