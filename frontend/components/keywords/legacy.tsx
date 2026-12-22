"use client";

/** Keyword Research views kept from v1: the two keyword-idea lists (traditional / AI search, with gauges and "+"),
 * the topical map, simple sortable tables and the "use this keyword" actions. */
import Link from "next/link";
import { Fragment, useMemo, useState } from "react";
import { Button, Card, DataLabel, Empty } from "../ui";
import { Gauge, IntentIcon, IntentTag, KdBadge, Sparkline, downloadCsv, fmtNum, kdColor, oppColor, shortNum, useSorted } from "../insights/shared";
import { Explorer, KwRow, MapPage, csvRow } from "./types";
import { SavedApi } from "./useSaved";

export function KeywordList({ title, desc, rows, selected, domain, projectId }: { title: string; desc: string; rows: KwRow[]; selected: SavedApi; domain: string; projectId: number }) {
  const [limit, setLimit] = useState(25);
  const [open, setOpen] = useState<string | null>(null);
  const [showHelp, setShowHelp] = useState(false);
  const sorted = useMemo(() => [...rows].sort((a, b) => (b.opportunity ?? -1) - (a.opportunity ?? -1) || (b.volume ?? -1) - (a.volume ?? -1)), [rows]);
  const cols = "grid grid-cols-[2.25rem_minmax(0,1fr)_auto] items-center gap-3 sm:grid-cols-[2.25rem_minmax(0,1fr)_3.5rem_3.5rem_3.5rem_2.5rem]";
  return (
    <section className="rounded-xl border border-slate-200 bg-white shadow-sm">
      <div className="flex flex-wrap items-start justify-between gap-2 p-4 pb-2">
        <div><h2 className="text-lg font-semibold text-slate-900">{title} <span className="text-sm font-normal text-slate-500">({rows.length})</span></h2>
          <p className="text-sm text-slate-600">{desc}</p></div>
        {rows.length > 0 && <button className="rounded-md border border-slate-300 px-2.5 py-1.5 text-xs font-medium hover:bg-slate-50" onClick={() => downloadCsv(`${title.toLowerCase().replace(/\W+/g, "-")}.csv`, sorted.map(csvRow))}>Export CSV</button>}
      </div>
      {!rows.length ? <p className="px-4 pb-4 text-sm text-slate-500">No keywords in this list.</p> : <>
        <div className={`${cols} border-y border-slate-200 bg-slate-50 px-4 py-2 text-[11px] font-semibold uppercase tracking-wide text-slate-500`}>
          <span>Intent</span><span>Keyword</span>
          <span className="hidden text-center sm:block">Difficulty</span><span className="hidden text-center sm:block">Volume</span>
          <button className="hidden text-center uppercase text-blue-700 underline sm:block" onClick={() => setShowHelp(!showHelp)}>Opp.</button><span className="sm:hidden" /><span className="hidden sm:block" />
        </div>
        {showHelp && <p className="border-b border-slate-200 bg-blue-50 px-4 py-2 text-xs text-blue-900"><b>Opportunity (0–100):</b> how worthwhile a keyword is, from its searches, how easy it is to rank, how likely searchers are to buy, and where you rank now.</p>}
        <ul>
          {sorted.slice(0, limit).map((k) => {
            const on = selected.has(k.keyword);
            const gauges = <>
              {k.difficulty === null && k.difficulty_est?.value != null
                ? <Gauge fill={k.difficulty_est.value / 100} text={`${Math.round(k.difficulty_est.value)}*`} color={kdColor(k.difficulty_est.value)}
                    title={`Estimated difficulty (from the current search results: ${k.difficulty_est.evidence?.strong_sites.length ?? 0} very strong sites, ${k.difficulty_est.evidence?.exact_match_titles ?? 0} exact-match titles in the top ${k.difficulty_est.evidence?.results ?? 10}). Not a vendor KD.`} />
                : <Gauge fill={k.difficulty === null ? null : k.difficulty / 100} text={k.difficulty === null ? "" : String(Math.round(k.difficulty))} color={kdColor(k.difficulty ?? 0)} title={k.difficulty === null ? "Difficulty: data unavailable" : "Keyword difficulty 0-100 (provider)"} />}
              <Gauge fill={k.volume === null ? null : Math.log10(k.volume + 1) / 5} text={k.volume === null ? "" : shortNum(k.volume)} color="#16a34a" title={k.volume === null ? "No volume data" : `${k.volume.toLocaleString()} searches/month (provider)`} />
              <Gauge fill={k.opportunity === null ? null : k.opportunity / 100} text={k.opportunity === null ? "" : String(Math.round(k.opportunity))} color={oppColor(k.opportunity ?? 0)} title="Opportunity score (rule-based)" />
            </>;
            return (
              <li key={k.keyword} className={`border-b border-slate-100 last:border-0 ${on ? "bg-blue-50/50" : ""}`}>
                <div className={`${cols} px-4 py-2.5`}>
                  <IntentIcon intent={k.intent} label={k.intent_label} />
                  <div className="min-w-0">
                    <button onClick={() => setOpen(open === k.keyword ? null : k.keyword)} className="text-left font-medium text-slate-900 underline decoration-slate-400 decoration-dotted underline-offset-4 hover:text-blue-700">{k.keyword}</button>
                    <div className="mt-0.5 flex flex-wrap gap-1">
                      {k.role !== "other" && <span className={`rounded px-1 text-[10px] font-semibold uppercase ${k.role === "primary" ? "bg-blue-600 text-white" : "bg-blue-100 text-blue-800"}`}>{k.role}</span>}
                      {k.local && <span className="rounded bg-emerald-50 px-1 text-[10px] text-emerald-700">local</span>}
                      {k.low_competition && <span className="rounded bg-green-50 px-1 text-[10px] text-green-700">low competition</span>}
                      {domain && k.position && <span className="rounded bg-slate-100 px-1 text-[10px] text-slate-700">you #{k.position}</span>}
                    </div>
                    <div className="mt-1.5 flex gap-2 sm:hidden">{gauges}</div>
                  </div>
                  <span className="hidden sm:contents">{gauges}</span>
                  <button onClick={() => selected.toggle(k)} aria-label={on ? `Remove ${k.keyword}` : `Add ${k.keyword}`} title={on ? "Remove from selected" : "Add to selected keywords"}
                    className={`grid h-9 w-9 place-items-center rounded-md text-lg font-semibold text-white transition ${on ? "bg-green-600 hover:bg-red-600" : "bg-slate-800 hover:bg-blue-700"}`}>{on ? "✓" : "+"}</button>
                </div>
                {open === k.keyword && (
                  <div className="mx-4 mb-3 grid gap-3 rounded-lg bg-slate-50 p-3 text-sm sm:grid-cols-4">
                    <div><div className="text-xs text-slate-500">12-month trend</div><Sparkline values={k.trend} width={120} height={30} />
                      {k.trend_change !== null && <div className={`text-xs ${k.trend_change >= 0 ? "text-green-700" : "text-red-600"}`}>{k.trend_change > 0 ? "+" : ""}{k.trend_change}% last 3 months</div>}</div>
                    <div><div className="text-xs text-slate-500">CPC · competition</div>{k.cpc !== null ? `$${k.cpc.toFixed(2)}` : "n/a"} · {k.competition ?? "n/a"}</div>
                    <div><div className="text-xs text-slate-500">Intent</div>{k.intent} <span className="text-xs text-slate-500">({k.intent_label === "heuristic" ? "estimated" : "from search data"})</span>
                      <div className="text-xs text-slate-500">Cluster: {k.cluster}</div></div>
                    <div><div className="text-xs text-slate-500">Your ranking</div>{k.position ? <a className="text-blue-700 hover:underline" href={k.ranking_url ?? undefined} target="_blank" rel="noreferrer">#{k.position}</a> : domain ? "not in results" : "add your domain"}
                      <div className="text-xs text-slate-500">Sources: {k.sources.join(", ")}</div></div>
                    <KeywordActions keyword={k.keyword} projectId={projectId} />
                  </div>)}
              </li>);
          })}
        </ul>
        {rows.some((k) => k.difficulty === null && k.difficulty_est?.value != null) &&
          <p className="border-t border-slate-100 px-4 py-2 text-[11px] text-slate-500">* Estimated difficulty, from who ranks for the keyword today. Hover for the details. Search volume shows n/a until search data is connected.</p>}
        {sorted.length > limit && <button className="w-full border-t border-slate-200 py-2.5 text-sm font-medium text-blue-700 hover:bg-slate-50" onClick={() => setLimit(limit + 25)}>Show more ({sorted.length - limit} left)</button>}
      </>}
    </section>
  );
}

/** Hand a keyword to the next module (prefilled there; nothing runs until you start it). */
export function KeywordActions({ keyword, projectId }: { keyword: string; projectId: number }) {
  const q = encodeURIComponent(keyword);
  const cls = "rounded-md border border-slate-300 bg-white px-2.5 py-1 text-xs font-medium text-slate-700 hover:border-violet-400 hover:text-violet-800";
  return (
    <div className="flex flex-wrap items-center gap-2 border-t border-slate-200 pt-2 sm:col-span-4">
      <span className="text-xs text-slate-500">Use this keyword:</span>
      <Link className={cls} href={`/content?project=${projectId}&keyword=${q}`}>Write content</Link>
      <Link className={cls} href={`/geo?project=${projectId}&question=${q}`}>Check in AI answers</Link>
      <Link className={cls} href={`/local-grid?project=${projectId}&keyword=${q}`}>Local rankings grid</Link>
      <button className={cls} onClick={() => navigator.clipboard?.writeText(keyword)}>Copy</button>
    </div>
  );
}

export function TopicalMap({ o }: { o: Explorer }) {
  const pillar = o.topical_map.pages.find((p) => p.role === "pillar");
  const support = o.topical_map.pages.filter((p) => p.role !== "pillar");
  if (!pillar) return <Empty>Not enough keywords to build a topical map.</Empty>;
  const node = (p: MapPage, big = false) => (
    <div className={`rounded-lg border p-3 ${big ? "border-blue-500 bg-blue-50" : "border-slate-200 bg-white"}`}>
      <div className="text-[10px] font-semibold uppercase tracking-wide text-slate-500">{big ? "Pillar page" : "Supporting page"} · {p.page_type}</div>
      <div className={`font-semibold ${big ? "text-lg text-blue-900" : "text-slate-900"}`}>{p.primary_keyword}</div>
      <div className="mt-1 text-xs text-slate-600">{fmtNum(p.total_volume) ?? "n/a"} searches/mo · KD {p.avg_difficulty ?? "n/a"}</div>
      {p.secondary_keywords.length > 0 && <div className="mt-1 text-xs text-slate-500">Also target: {p.secondary_keywords.join(", ")}</div>}
      {p.already_ranking.length > 0 && <div className="mt-1 text-xs text-green-700">Already ranking: {p.already_ranking.join(", ")}</div>}
    </div>
  );
  return (
    <Card title={<span>Topical map <DataLabel label="heuristic" /></span>}
      actions={<Button variant="secondary" onClick={() => downloadCsv(`topical-map-${o.seed}.csv`, o.topical_map.pages.map((p) => ({ ...p, secondary_keywords: p.secondary_keywords.join(" | "), already_ranking: p.already_ranking.join(" | ") })))}>Export plan (CSV)</Button>}>
      <p className="mb-3 text-xs text-slate-500">One pillar page for the main topic and one supporting page per cluster, each linking back to the pillar. Page type follows the cluster&apos;s main intent.</p>
      <div className="mx-auto max-w-xl">{node(pillar, true)}</div>
      <div className="mx-auto h-5 w-px bg-blue-300" />
      <div className="grid gap-3 border-t-2 border-blue-200 pt-4 md:grid-cols-2 xl:grid-cols-3">{support.map((p) => <div key={p.cluster_id}>{node(p)}</div>)}</div>
    </Card>
  );
}

export function SimpleTable<T extends Record<string, unknown>>({ rows, file, empty, note }: { rows: T[]; file: string; empty: string; note: string }) {
  const cols = rows[0] ? Object.keys(rows[0]) : [];
  const { sorted, header } = useSorted(rows, { key: (cols.includes("opportunity") ? "opportunity" : "volume") as keyof T, dir: "desc" });
  if (!rows.length) return <Empty>{empty}</Empty>;
  return (
    <Card actions={<Button variant="secondary" onClick={() => downloadCsv(file, sorted)}>Export CSV</Button>}>
      <p className="mb-2 text-xs text-slate-500">{note}</p>
      <div className="overflow-x-auto"><table className="w-full text-sm">
        <thead className="border-b text-left text-xs uppercase text-slate-500"><tr>{cols.map((c) => <Fragment key={c}>{header(c as keyof T, c.replace(/_/g, " "))}</Fragment>)}</tr></thead>
        <tbody>{sorted.map((r, i) => <tr key={i} className="border-b border-slate-100">{cols.map((c) => <td key={c} className="px-2 py-1.5">
          {c === "difficulty" ? <KdBadge kd={r[c] as number | null} /> : c === "intent" ? <IntentTag intent={r[c] as string} />
            : c === "url" && r[c] ? <a className="text-blue-700 hover:underline" href={String(r[c])} target="_blank" rel="noreferrer">{String(r[c]).replace(/^https?:\/\//, "").slice(0, 60)}</a>
            : typeof r[c] === "number" ? (r[c] as number).toLocaleString() : r[c] === null ? <span className="text-xs italic text-slate-400">n/a</span> : String(r[c])}</td>)}</tr>)}</tbody>
      </table></div>
    </Card>
  );
}
