"use client";

import Link from "next/link";
import { useMemo, useState } from "react";
import { IntentTag, KdBadge, Sparkline, downloadCsv, fmtNum } from "../insights/shared";
import { Explorer, KwRow, Weights, band, csvRow, kdOf, metaLine, oppScore } from "./types";
import { SavedApi } from "./useSaved";

const COLS = [
  ["volume", "Search volume"], ["kd", "Keyword difficulty"], ["cpc", "CPC"], ["competition", "Competition"], ["intent", "Search intent"],
  ["trend", "12-month trend"], ["serp", "SERP features"], ["type", "Keyword type"], ["opportunity", "Opportunity"], ["position", "Your position"],
] as const;
type Col = typeof COLS[number][0];
type SortKey = "keyword" | "volume" | "kd" | "cpc" | "competition" | "intent" | "type" | "opportunity" | "position" | "trend";
const INTENTS = ["informational", "commercial", "transactional", "navigational"];
const COMP_RANK: Record<string, number> = { LOW: 1, MEDIUM: 2, HIGH: 3 };

type Filters = { include: string; exclude: string; volMin: string; volMax: string; kdMin: string; kdMax: string; intents: string[];
  wordsMin: string; wordsMax: string; questions: boolean; band: string; type: string; cluster: string; ranking: boolean };
const EMPTY: Filters = { include: "", exclude: "", volMin: "", volMax: "", kdMin: "", kdMax: "", intents: [], wordsMin: "", wordsMax: "", questions: false, band: "", type: "", cluster: "", ranking: false };

const terms = (s: string) => s.split(",").map((x) => x.trim().toLowerCase()).filter(Boolean);
const num = (s: string) => (s.trim() === "" ? null : Number(s));

export default function KeywordTable({ o, resultId, projectId, saved, weights, serp, onSerp, onBrief, initialBand }: {
  o: Explorer; resultId: number; projectId: number; saved: SavedApi; weights: Weights;
  serp: Record<string, string[] | null>; onSerp: (k: string) => void; onBrief: (k: string) => void; initialBand?: string;
}) {
  const [f, setF] = useState<Filters>({ ...EMPTY, band: initialBand ?? "" });
  const [showFilters, setShowFilters] = useState(false);
  const [hidden, setHidden] = useState<Col[]>(o.domain ? [] : ["position"]);
  const [sort, setSort] = useState<{ key: SortKey; dir: 1 | -1 }>({ key: "opportunity", dir: -1 });
  const [page, setPage] = useState(0);
  const [per, setPer] = useState(50);
  const [picked, setPicked] = useState<Set<string>>(new Set());
  const [target, setTarget] = useState<string>("current");
  const [note, setNote] = useState("");
  const set = (p: Partial<Filters>) => { setF({ ...f, ...p }); setPage(0); };
  const show = (c: Col) => !hidden.includes(c);

  const rows = useMemo(() => o.rows.map((r) => {
    const s = oppScore(r.factors, weights);
    return { r, kd: kdOf(r), opp: r.factors ? s.score : r.opportunity, missing: r.factors ? s.missing : (r.opportunity_missing ?? []) };
  }), [o.rows, weights]);

  const filtered = useMemo(() => {
    const inc = terms(f.include), exc = terms(f.exclude);
    const [vmin, vmax, kmin, kmax, wmin, wmax] = [num(f.volMin), num(f.volMax), num(f.kdMin), num(f.kdMax), num(f.wordsMin), num(f.wordsMax)];
    return rows.filter(({ r, kd, opp }) => {
      const k = r.keyword;
      if (inc.length && !inc.every((t) => k.includes(t))) return false;
      if (exc.some((t) => k.includes(t))) return false;
      if (vmin !== null && (r.volume ?? -1) < vmin) return false;
      if (vmax !== null && (r.volume === null || r.volume > vmax)) return false;
      if (kmin !== null && (kd.value === null || kd.value < kmin)) return false;
      if (kmax !== null && (kd.value === null || kd.value > kmax)) return false;
      if (f.intents.length && !f.intents.includes(r.intent ?? "")) return false;
      if (wmin !== null && r.words < wmin) return false;
      if (wmax !== null && r.words > wmax) return false;
      if (f.questions && !r.question) return false;
      if (f.band && band(opp) !== f.band) return false;
      if (f.type && r.type !== f.type) return false;
      if (f.cluster && String(r.cluster_id) !== f.cluster) return false;
      if (f.ranking && !r.position) return false;
      return true;
    });
  }, [rows, f]);

  const sorted = useMemo(() => {
    const val = (x: typeof rows[number]): number | string | null => {
      const r = x.r;
      switch (sort.key) {
        case "keyword": return r.keyword;
        case "volume": return r.volume;
        case "kd": return x.kd.value;
        case "cpc": return r.cpc ?? r.cpc_high ?? null;
        case "competition": return typeof r.competition === "string" ? COMP_RANK[r.competition] ?? null : r.competition;
        case "intent": return r.intent;
        case "type": return r.type ?? null;
        case "opportunity": return x.opp;
        case "position": return r.position;
        case "trend": return r.trend_change;
      }
    };
    return [...filtered].sort((a, b) => {
      const x = val(a), y = val(b);
      if (x === null || x === undefined) return y === null || y === undefined ? 0 : 1;
      if (y === null || y === undefined) return -1;
      return (typeof x === "number" && typeof y === "number" ? x - y : String(x).localeCompare(String(y))) * sort.dir;
    });
  }, [filtered, sort]);

  const pages = Math.max(1, Math.ceil(sorted.length / per));
  const pg = Math.min(page, pages - 1);
  const view = sorted.slice(pg * per, pg * per + per);
  const active = Object.entries(f).filter(([k, v]) => (Array.isArray(v) ? v.length : v) && k !== "include").length + (f.include ? 1 : 0);
  const types = [...new Set(o.rows.map((r) => r.type).filter(Boolean))] as string[];
  const selRows = o.rows.filter((r) => picked.has(r.keyword));
  const allOnPage = view.length > 0 && view.every(({ r }) => picked.has(r.keyword));
  const toggle = (k: string) => setPicked((p) => { const n = new Set(p); if (n.has(k)) n.delete(k); else n.add(k); return n; });
  const th = (key: SortKey, label: string, cls = "") => (
    <th scope="col" className={`whitespace-nowrap px-3 py-2.5 font-semibold ${cls}`}>
      <button className="inline-flex items-center gap-1 hover:text-slate-900" onClick={() => setSort((s) => ({ key, dir: s.key === key ? (s.dir === 1 ? -1 : 1) : -1 }))}>
        {label}<span className="text-[10px] text-slate-400">{sort.key === key ? (sort.dir === -1 ? "▼" : "▲") : "↕"}</span></button></th>);
  const inp = "w-full rounded-md border border-slate-300 px-2 py-1.5 text-sm";

  async function bulkSave(role: "" | "primary" | "secondary" = "") {
    const list = target === "current" ? saved.listId : target === "default" ? null : Number(target);
    await saved.save(selRows, list, role);
    setNote(`${selRows.length} keyword${selRows.length > 1 ? "s" : ""} saved to ${saved.lists.find((l) => l.id === list)?.name ?? "the list"}.`);
  }

  return (
    <section className="rounded-2xl border border-slate-200 bg-white shadow-sm">
      <div className="flex flex-wrap items-center gap-2 border-b border-slate-100 p-3">
        <input className="min-w-48 flex-1 rounded-lg border border-slate-300 px-3 py-2 text-sm" placeholder="Include words (comma-separated)…" value={f.include} onChange={(e) => set({ include: e.target.value })} aria-label="Include keywords containing" />
        <button onClick={() => setShowFilters(!showFilters)} aria-expanded={showFilters} className={`rounded-lg border px-3 py-2 text-sm font-medium ${showFilters || active ? "border-violet-400 bg-violet-50 text-violet-800" : "border-slate-300 hover:bg-slate-50"}`}>
          Filters{active ? ` (${active})` : ""}</button>
        <details className="relative">
          <summary className="cursor-pointer list-none rounded-lg border border-slate-300 px-3 py-2 text-sm font-medium hover:bg-slate-50">Columns</summary>
          <div className="absolute right-0 z-20 mt-1 w-56 rounded-lg border border-slate-200 bg-white p-2 shadow-lg">
            {COLS.map(([c, l]) => <label key={c} className="flex items-center gap-2 rounded px-2 py-1 text-sm hover:bg-slate-50">
              <input type="checkbox" checked={show(c)} onChange={() => setHidden(show(c) ? [...hidden, c] : hidden.filter((x) => x !== c))} />{l}</label>)}
          </div>
        </details>
        <button onClick={() => downloadCsv(`keywords-${o.seed}.csv`, sorted.map(({ r }) => csvRow(r)))} className="rounded-lg border border-slate-300 px-3 py-2 text-sm font-medium hover:bg-slate-50">CSV ({sorted.length})</button>
        <a href="#" onClick={(e) => { e.preventDefault(); exportXlsx(projectId, resultId, o.seed); }} className="rounded-lg border border-slate-300 px-3 py-2 text-sm font-medium hover:bg-slate-50">Excel</a>
      </div>

      {showFilters && (
        <div className="grid gap-3 border-b border-slate-100 bg-slate-50/70 p-3 text-sm sm:grid-cols-2 lg:grid-cols-4">
          <label>Exclude words<input className={inp} value={f.exclude} onChange={(e) => set({ exclude: e.target.value })} placeholder="free, jobs" /></label>
          <div>Search volume<div className="flex gap-1"><input className={inp} type="number" min={0} placeholder="min" value={f.volMin} onChange={(e) => set({ volMin: e.target.value })} /><input className={inp} type="number" min={0} placeholder="max" value={f.volMax} onChange={(e) => set({ volMax: e.target.value })} /></div></div>
          <div>Keyword difficulty<div className="flex gap-1"><input className={inp} type="number" min={0} max={100} placeholder="min" value={f.kdMin} onChange={(e) => set({ kdMin: e.target.value })} /><input className={inp} type="number" min={0} max={100} placeholder="max" value={f.kdMax} onChange={(e) => set({ kdMax: e.target.value })} /></div></div>
          <div>Word count<div className="flex gap-1"><input className={inp} type="number" min={1} placeholder="min" value={f.wordsMin} onChange={(e) => set({ wordsMin: e.target.value })} /><input className={inp} type="number" min={1} placeholder="max" value={f.wordsMax} onChange={(e) => set({ wordsMax: e.target.value })} /></div></div>
          <label>Opportunity<select className={inp} value={f.band} onChange={(e) => set({ band: e.target.value })}><option value="">Any</option><option value="high">High</option><option value="medium">Medium</option><option value="low">Low</option></select></label>
          <label>Keyword type<select className={inp} value={f.type} onChange={(e) => set({ type: e.target.value })}><option value="">Any</option>{types.map((t) => <option key={t}>{t}</option>)}</select></label>
          <label>Cluster<select className={inp} value={f.cluster} onChange={(e) => set({ cluster: e.target.value })}><option value="">Any</option>{o.clusters.map((c) => <option key={c.id} value={c.id}>{c.name} ({c.size})</option>)}</select></label>
          <div className="flex flex-col justify-end gap-1">
            <label className="flex items-center gap-2"><input type="checkbox" checked={f.questions} onChange={(e) => set({ questions: e.target.checked })} />Questions only</label>
            {o.domain && <label className="flex items-center gap-2"><input type="checkbox" checked={f.ranking} onChange={(e) => set({ ranking: e.target.checked })} />Where I rank</label>}</div>
          <div className="flex flex-wrap items-center gap-2 sm:col-span-2 lg:col-span-4">
            <span className="text-slate-600">Intent:</span>
            {INTENTS.map((i) => <button key={i} onClick={() => set({ intents: f.intents.includes(i) ? f.intents.filter((x) => x !== i) : [...f.intents, i] })}
              className={`rounded-full border px-3 py-1 text-xs font-medium capitalize ${f.intents.includes(i) ? "border-violet-600 bg-violet-600 text-white" : "border-slate-300 bg-white"}`}>{i}</button>)}
            <button onClick={() => { setF(EMPTY); setPage(0); }} className="ml-auto text-sm text-violet-700 underline">Clear filters</button>
          </div>
        </div>)}

      {picked.size > 0 && (
        <div className="flex flex-wrap items-center gap-2 border-b border-violet-100 bg-violet-50 px-3 py-2 text-sm">
          <b>{picked.size} selected</b>
          <select value={target} onChange={(e) => setTarget(e.target.value)} className="rounded-md border border-slate-300 bg-white px-2 py-1" aria-label="Save to list">
            <option value="current">Open list ({saved.lists.find((l) => l.id === saved.listId)?.name ?? "Saved keywords"})</option>
            {saved.lists.map((l) => <option key={l.id ?? "default"} value={l.id ?? "default"}>{l.name}</option>)}
          </select>
          <button onClick={() => bulkSave()} disabled={saved.busy} className="rounded-md bg-violet-600 px-2.5 py-1 font-medium text-white hover:bg-violet-700 disabled:opacity-50">Save to list</button>
          <button onClick={() => bulkSave("primary")} className="rounded-md border border-slate-300 bg-white px-2.5 py-1 font-medium hover:bg-slate-50">Save as primary</button>
          <button onClick={() => bulkSave("secondary")} className="rounded-md border border-slate-300 bg-white px-2.5 py-1 font-medium hover:bg-slate-50">Save as secondary</button>
          <button onClick={() => { navigator.clipboard?.writeText(selRows.map((r) => r.keyword).join("\n")); setNote("Copied."); }} className="rounded-md border border-slate-300 bg-white px-2.5 py-1 font-medium hover:bg-slate-50">Copy</button>
          <button onClick={() => downloadCsv(`selected-keywords-${o.seed}.csv`, selRows.map(csvRow))} className="rounded-md border border-slate-300 bg-white px-2.5 py-1 font-medium hover:bg-slate-50">Export selected</button>
          {picked.size === 1 && <button onClick={() => onBrief([...picked][0])} className="rounded-md border border-slate-300 bg-white px-2.5 py-1 font-medium hover:bg-slate-50">Content brief</button>}
          <button onClick={() => { setPicked(new Set()); setNote(""); }} className="ml-auto text-slate-600 underline">Clear selection</button>
          {note && <span className="w-full text-xs text-violet-900" role="status">{note}</span>}
        </div>)}

      <div className="overflow-x-auto">
        <table className="w-full min-w-[980px] text-sm">
          <thead className="sticky top-0 z-10 border-b border-slate-200 bg-slate-50 text-left text-[11px] uppercase tracking-wide text-slate-500">
            <tr>
              <th className="w-9 px-3"><input type="checkbox" aria-label="Select all on this page" checked={allOnPage}
                onChange={() => setPicked((p) => { const n = new Set(p); view.forEach(({ r }) => (allOnPage ? n.delete(r.keyword) : n.add(r.keyword))); return n; })} /></th>
              {th("keyword", "Keyword")}
              {show("volume") && th("volume", "Volume", "text-right")}
              {show("kd") && th("kd", "KD")}
              {show("cpc") && th("cpc", "CPC", "text-right")}
              {show("competition") && th("competition", "Competition")}
              {show("intent") && th("intent", "Intent")}
              {show("trend") && th("trend", "Trend")}
              {show("serp") && <th className="px-3 py-2.5 font-semibold">SERP features</th>}
              {show("type") && th("type", "Type")}
              {show("opportunity") && th("opportunity", "Opportunity")}
              {show("position") && th("position", "Position")}
              <th className="px-3 py-2.5 text-right font-semibold">Actions</th>
            </tr>
          </thead>
          <tbody>
            {view.map(({ r, kd, opp, missing }) => (
              <Row key={r.keyword} r={r} kd={kd} opp={opp} missing={missing} show={show} on={picked.has(r.keyword)} toggle={() => toggle(r.keyword)}
                saved={saved} serp={serp[r.keyword]} onSerp={() => onSerp(r.keyword)} onBrief={() => onBrief(r.keyword)} projectId={projectId} />))}
          </tbody>
        </table>
        {view.length === 0 && <p className="px-4 py-10 text-center text-sm text-slate-500">No keywords match these filters. <button className="text-violet-700 underline" onClick={() => setF(EMPTY)}>Clear filters</button></p>}
      </div>
      <div className="flex flex-wrap items-center justify-between gap-2 border-t border-slate-100 px-3 py-2.5 text-sm text-slate-600">
        <span>{sorted.length.toLocaleString()} of {o.rows.length.toLocaleString()} keywords{picked.size ? ` · ${picked.size} selected` : ""}</span>
        <div className="flex items-center gap-2">
          <select value={per} onChange={(e) => { setPer(Number(e.target.value)); setPage(0); }} className="rounded-md border border-slate-300 bg-white px-2 py-1" aria-label="Rows per page">{[25, 50, 100].map((n) => <option key={n} value={n}>{n} / page</option>)}</select>
          <button disabled={pg === 0} onClick={() => setPage(pg - 1)} className="rounded-md border border-slate-300 px-2.5 py-1 disabled:opacity-40">‹ Prev</button>
          <span className="tabular-nums">{pg + 1} / {pages}</span>
          <button disabled={pg >= pages - 1} onClick={() => setPage(pg + 1)} className="rounded-md border border-slate-300 px-2.5 py-1 disabled:opacity-40">Next ›</button>
        </div>
      </div>
      <p className="border-t border-slate-100 px-3 py-2 text-[11px] text-slate-500">Hover a value to see its source and date. <b>est.</b> = our estimate, not a vendor figure. Competition is advertiser competition in Google Ads, not organic difficulty.
        CPC from Google Ads is the top-of-page bid range in the account&apos;s currency.</p>
    </section>
  );
}

export async function exportXlsx(projectId: number, resultId: number, seed: string) {
  const { api } = await import("@/lib/api");
  const blob = await api.blob(`/api/projects/${projectId}/keyword-research/${resultId}/export.xlsx`);
  const a = document.createElement("a");
  a.href = URL.createObjectURL(blob);
  a.download = `keyword-research-${seed.replace(/\W+/g, "-")}.xlsx`;
  a.click();
  URL.revokeObjectURL(a.href);
}

function Row({ r, kd, opp, missing, show, on, toggle, saved, serp, onSerp, onBrief, projectId }: {
  r: KwRow; kd: { value: number | null; kind: string | null }; opp: number | null; missing: string[]; show: (c: Col) => boolean; on: boolean; toggle: () => void;
  saved: SavedApi; serp: string[] | null | undefined; onSerp: () => void; onBrief: () => void; projectId: number;
}) {
  const isSaved = saved.has(r.keyword);
  const na = (why: string) => <span className="text-xs text-slate-400" title={why}>—</span>;
  const b = band(opp);
  return (
    <tr className={`border-b border-slate-100 align-middle hover:bg-slate-50/80 ${on ? "bg-violet-50/60" : ""}`}>
      <td className="px-3"><input type="checkbox" checked={on} onChange={toggle} aria-label={`Select ${r.keyword}`} /></td>
      <td className="max-w-[22rem] px-3 py-2">
        <div className="flex flex-wrap items-center gap-1.5"><span className="font-medium text-slate-900">{r.keyword}</span>
          {r.role !== "other" && <span className={`rounded px-1 text-[10px] font-semibold uppercase ${r.role === "primary" ? "bg-violet-600 text-white" : "bg-violet-100 text-violet-800"}`}>{r.role}</span>}
          {r.location?.status === "nearby" && <span className="rounded bg-amber-50 px-1 text-[10px] text-amber-800" title="Names a place in your service area's country that is not in your service area">{r.location.places[0]?.split(",")[0]}: outside your area</span>}
          {r.gsc && <span className="rounded bg-emerald-50 px-1 text-[10px] text-emerald-700" title={`Your Search Console: ${r.gsc.clicks} clicks, ${r.gsc.impressions} impressions, CTR ${r.gsc.ctr}%`}>GSC {r.gsc.clicks}c / {r.gsc.impressions}i</span>}
        </div>
        <div className="truncate text-[11px] text-slate-400" title={r.sources.join(", ")}>{r.cluster}</div>
      </td>
      {show("volume") && <td className="px-3 py-2 text-right tabular-nums" title={metaLine(r.meta?.volume) || "No volume source connected"}>{fmtNum(r.volume) ?? <span className="text-xs italic text-slate-400">n/a</span>}</td>}
      {show("kd") && <td className="px-3 py-2" title={metaLine(r.meta?.difficulty) || (kd.value === null ? "No difficulty data" : "")}>
        {kd.value === null ? na("No difficulty data") : <span><KdBadge kd={kd.value} />{kd.kind === "estimate" && <span className="ml-0.5 text-[10px] text-slate-400">est.</span>}</span>}</td>}
      {show("cpc") && <td className="whitespace-nowrap px-3 py-2 text-right tabular-nums" title={metaLine(r.meta?.cpc)}>
        {r.cpc !== null ? r.cpc.toFixed(2) : r.cpc_low != null || r.cpc_high != null ? `${r.cpc_low?.toFixed(2) ?? "?"}–${r.cpc_high?.toFixed(2) ?? "?"}` : na("No CPC source")}</td>}
      {show("competition") && <td className="px-3 py-2" title={metaLine(r.meta?.competition)}>
        {r.competition === null || r.competition === undefined ? na("No competition data") : <span className={`rounded px-1.5 py-0.5 text-xs font-medium ${String(r.competition).toUpperCase() === "HIGH" ? "bg-red-50 text-red-700" : String(r.competition).toUpperCase() === "MEDIUM" ? "bg-amber-50 text-amber-700" : "bg-green-50 text-green-700"}`}>
          {typeof r.competition === "number" ? r.competition.toFixed(2) : String(r.competition).toLowerCase()}{r.ad_competition_index != null && ` · ${r.ad_competition_index}`}</span>}</td>}
      {show("intent") && <td className="px-3 py-2"><IntentTag intent={r.intent} label={r.intent_label} /></td>}
      {show("trend") && <td className="px-3 py-2" title={(r.trend_label ?? metaLine(r.meta?.trend)) || "No trend data"}><Sparkline values={r.trend} />
        {r.trend_change !== null && <div className={`text-[10px] ${r.trend_change >= 0 ? "text-green-700" : "text-red-600"}`}>{r.trend_change > 0 ? "+" : ""}{r.trend_change}%</div>}</td>}
      {show("serp") && <td className="px-3 py-2">{serp === undefined ? <button onClick={onSerp} className="text-xs font-medium text-violet-700 underline">Check</button>
        : serp === null || !serp.length ? <button onClick={onSerp} className="text-xs text-slate-400" title="The results source used gives no SERP features">none / n/a</button>
          : <button onClick={onSerp} className="flex max-w-40 flex-wrap gap-1">{serp.slice(0, 3).map((s) => <span key={s} className="rounded bg-sky-50 px-1 text-[10px] text-sky-800">{s.replace(/_/g, " ")}</span>)}{serp.length > 3 && <span className="text-[10px] text-slate-500">+{serp.length - 3}</span>}</button>}</td>}
      {show("type") && <td className="whitespace-nowrap px-3 py-2 text-xs text-slate-600">{r.type ?? "—"}</td>}
      {show("opportunity") && <td className="px-3 py-2" title={opp === null ? "Not scored: needs search volume or difficulty" : `Estimated opportunity ${opp}/100${missing.length ? `. Not counted (no data): ${missing.join(", ")}` : ""}. Not a ranking probability.`}>
        {opp === null ? na("Not scored") : <span className="inline-flex items-center gap-1.5"><span className={`h-2 w-2 rounded-full ${b === "high" ? "bg-green-500" : b === "medium" ? "bg-amber-400" : "bg-slate-400"}`} /><b className="tabular-nums">{Math.round(opp)}</b>{missing.includes("volume") && <span className="text-[10px] text-slate-400">partial</span>}</span>}</td>}
      {show("position") && <td className="px-3 py-2" title={metaLine(r.meta?.position)}>{r.position ? <a className="font-semibold text-blue-700 hover:underline" href={r.ranking_url ?? undefined} target="_blank" rel="noreferrer">#{r.position}</a> : na("Not ranking / no data")}</td>}
      <td className="px-3 py-2">
        <div className="flex items-center justify-end gap-1">
          <button onClick={() => saved.toggle(r)} title={isSaved ? "Remove from the open list" : "Save to the open list"} aria-label={isSaved ? `Remove ${r.keyword}` : `Save ${r.keyword}`}
            className={`grid h-8 w-8 place-items-center rounded-md text-base font-semibold text-white ${isSaved ? "bg-green-600 hover:bg-red-600" : "bg-slate-800 hover:bg-violet-700"}`}>{isSaved ? "✓" : "+"}</button>
          <details className="relative">
            <summary className="grid h-8 w-8 cursor-pointer list-none place-items-center rounded-md border border-slate-300 text-slate-600 hover:bg-slate-50" aria-label={`More actions for ${r.keyword}`}>⋯</summary>
            <div className="absolute right-0 z-20 mt-1 w-48 rounded-lg border border-slate-200 bg-white p-1 text-sm shadow-lg">
              <button onClick={onBrief} className="block w-full rounded px-2 py-1.5 text-left hover:bg-slate-50">Content brief</button>
              <button onClick={onSerp} className="block w-full rounded px-2 py-1.5 text-left hover:bg-slate-50">SERP analysis</button>
              <Link href={`/content?project=${projectId}&keyword=${encodeURIComponent(r.keyword)}`} className="block rounded px-2 py-1.5 hover:bg-slate-50">Write content</Link>
              <Link href={`/geo?project=${projectId}&question=${encodeURIComponent(r.keyword)}`} className="block rounded px-2 py-1.5 hover:bg-slate-50">Check in AI answers</Link>
              <Link href={`/local-grid?project=${projectId}&keyword=${encodeURIComponent(r.keyword)}`} className="block rounded px-2 py-1.5 hover:bg-slate-50">Local rankings grid</Link>
              <button onClick={() => navigator.clipboard?.writeText(r.keyword)} className="block w-full rounded px-2 py-1.5 text-left hover:bg-slate-50">Copy keyword</button>
            </div>
          </details>
        </div>
      </td>
    </tr>);
}
