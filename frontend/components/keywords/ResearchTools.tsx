"use client";

import Link from "next/link";
import { useEffect, useMemo, useState } from "react";
import { api } from "@/lib/api";
import { DataLabel } from "../ui";
import { IntentTag, KdBadge, downloadCsv, fmtNum } from "../insights/shared";
import { SimpleTable } from "./legacy";
import { Sources } from "./SearchForm";
import { Explorer, KwRow, csvRow, kdOf } from "./types";
import { SavedApi } from "./useSaved";

export type Serp = {
  keyword: string; source: string; status: string; error: string; fetched_at: string; is_google: boolean; cached: boolean;
  organic: { rank: number; url: string; domain: string; title: string; description?: string }[]; serp_features: string[] | null;
  people_also_ask: { question: string; answer: string | null; url: string | null }[]; related_searches: string[];
  ai_overview: { status: string; cited_domains?: string[] } | null;
  pages: { url: string; title: string; word_count: number | null; content_type: string; h2: string[]; error: string }[];
  summary: { pages_read: number; median_words: number | null; content_types: Record<string, number>; schema_types: Record<string, number> };
};

const TOOLS = [
  ["questions", "Questions"], ["longtail", "Long-tail"], ["local", "Local"], ["competitors", "Competitors"], ["gap", "Keyword gap"],
  ["serp", "SERP analysis"], ["cannibal", "Cannibalization"], ["mapping", "Keyword → URL"], ["topics", "Topics & entities"],
] as const;
export type Tool = typeof TOOLS[number][0];

export default function ResearchTools({ o, projectId, saved, sources, tool, setTool, serpKeyword, onSerpData }: {
  o: Explorer; projectId: number; saved: SavedApi; sources: Sources | null; tool: Tool; setTool: (t: Tool) => void;
  serpKeyword: string; onSerpData: (k: string, features: string[] | null) => void;
}) {
  const count: Partial<Record<Tool, number>> = {
    questions: o.rows.filter((r) => r.question).length, longtail: o.rows.filter((r) => r.long_tail).length, local: o.rows.filter((r) => r.local).length,
    gap: o.content_gaps.length, cannibal: o.cannibalization?.length ?? 0, topics: o.ai_search?.related_topics_found?.length ?? 0,
  };
  return (
    <div className="grid grid-cols-[minmax(0,1fr)] gap-4 lg:grid-cols-[13rem_minmax(0,1fr)]">
      <nav className="flex gap-1 overflow-x-auto lg:flex-col" aria-label="Research tools">
        {TOOLS.map(([k, l]) => (
          <button key={k} onClick={() => setTool(k)} aria-current={tool === k}
            className={`flex shrink-0 items-center justify-between gap-2 rounded-lg px-3 py-2 text-left text-sm font-medium ${tool === k ? "bg-slate-900 text-white" : "text-slate-700 hover:bg-white"}`}>
            {l}{count[k] !== undefined && <span className={`rounded-full px-1.5 text-[11px] ${tool === k ? "bg-white/20" : "bg-slate-200 text-slate-600"}`}>{count[k]}</span>}</button>))}
      </nav>
      <div className="min-w-0">
        {tool === "questions" && <RowList o={o} rows={o.rows.filter((r) => r.question)} saved={saved} title="Question keywords" desc="Questions people search for. Good for FAQ sections, guides and AI answers." empty="No question keywords were found." />}
        {tool === "longtail" && <RowList o={o} rows={o.rows.filter((r) => r.long_tail)} saved={saved} title="Long-tail keywords" desc="Four words or more: usually lower competition and clearer intent." empty="No long-tail keywords were found." />}
        {tool === "local" && <RowList o={o} rows={o.rows.filter((r) => r.local)} saved={saved} title="Local keywords" desc="Keywords with a city or 'near me'." empty={o.locations.length ? "No local keywords were found." : "Add a city in the search configuration to find local keywords."} />}
        {tool === "competitors" && <Competitors o={o} projectId={projectId} sources={sources} />}
        {tool === "gap" && (o.domain ? (o.content_gaps.length
          ? <SimpleTable rows={o.content_gaps} file={`keyword-gap-${o.seed}.csv`} empty="" note="Keywords with search volume where your site does not rank (from your rankings data), best opportunity first." />
          : <Unavailable title="Keyword gap" why={o.summary.ranking ? "You already rank for every keyword with search volume, or no volumes were returned." : "Needs your rankings: connect Search Console (free) or a rankings provider, then run again with your website."} link={!o.summary.ranking} />)
          : <Unavailable title="Keyword gap" why="Enter your website URL in the search configuration and run again." />)}
        {tool === "serp" && <SerpAnalysis o={o} projectId={projectId} initial={serpKeyword} onData={onSerpData} />}
        {tool === "cannibal" && <Cannibal o={o} sources={sources} />}
        {tool === "mapping" && <Mapping o={o} projectId={projectId} saved={saved} sources={sources} />}
        {tool === "topics" && <Topics o={o} />}
        {o.striking_distance.length > 0 && tool === "gap" && <div className="mt-4"><SimpleTable rows={o.striking_distance} file={`striking-${o.seed}.csv`} empty="" note="Striking distance: you rank 4–20. Small improvements can move these to the top 3." /></div>}
      </div>
    </div>
  );
}

function Unavailable({ title, why, link }: { title: string; why: string; link?: boolean }) {
  return (
    <div className="rounded-xl border border-dashed border-slate-300 bg-white p-8 text-center">
      <h3 className="font-semibold text-slate-900">{title}</h3><p className="mx-auto mt-1 max-w-lg text-sm text-slate-600">{why}</p>
      {link && <Link href="/settings#connections" className="mt-3 inline-block rounded-lg bg-violet-600 px-3 py-1.5 text-sm font-medium text-white">Connect free data sources</Link>}
    </div>);
}

function RowList({ o, rows, saved, title, desc, empty }: { o: Explorer; rows: KwRow[]; saved: SavedApi; title: string; desc: string; empty: string }) {
  const [n, setN] = useState(30);
  const sorted = [...rows].sort((a, b) => (b.volume ?? -1) - (a.volume ?? -1) || (b.opportunity ?? -1) - (a.opportunity ?? -1));
  return (
    <section className="rounded-xl border border-slate-200 bg-white shadow-sm">
      <div className="flex flex-wrap items-start justify-between gap-2 border-b border-slate-100 p-4">
        <div><h3 className="font-semibold text-slate-900">{title} <span className="font-normal text-slate-500">({rows.length})</span></h3><p className="text-sm text-slate-600">{desc}</p></div>
        {rows.length > 0 && <div className="flex gap-2">
          <button onClick={() => saved.save(rows)} disabled={saved.busy} className="rounded-lg border border-slate-300 px-3 py-1.5 text-sm font-medium hover:bg-slate-50 disabled:opacity-50">Save all</button>
          <button onClick={() => downloadCsv(`${title.toLowerCase().replace(/\W+/g, "-")}-${o.seed}.csv`, sorted.map(csvRow))} className="rounded-lg border border-slate-300 px-3 py-1.5 text-sm font-medium hover:bg-slate-50">CSV</button></div>}
      </div>
      {!rows.length ? <p className="p-6 text-center text-sm text-slate-500">{empty}</p> : <>
        <ul className="divide-y divide-slate-100">{sorted.slice(0, n).map((r) => {
          const kd = kdOf(r);
          return (
            <li key={r.keyword} className="flex items-center gap-3 px-4 py-2 text-sm">
              <span className="min-w-0 flex-1">{r.keyword}</span><IntentTag intent={r.intent} label={r.intent_label} />
              <span className="w-16 text-right tabular-nums text-slate-600">{fmtNum(r.volume) ?? <i className="text-xs text-slate-400">n/a</i>}</span>
              <span className="w-12"><KdBadge kd={kd.value} /></span>
              <button onClick={() => saved.toggle(r)} className={`grid h-7 w-7 place-items-center rounded-md text-sm font-semibold text-white ${saved.has(r.keyword) ? "bg-green-600" : "bg-slate-800 hover:bg-violet-700"}`} aria-label={saved.has(r.keyword) ? `Remove ${r.keyword}` : `Save ${r.keyword}`}>{saved.has(r.keyword) ? "✓" : "+"}</button>
            </li>);
        })}</ul>
        {rows.length > n && <button onClick={() => setN(n + 30)} className="w-full border-t border-slate-100 py-2.5 text-sm font-medium text-violet-700 hover:bg-slate-50">Show more ({rows.length - n} left)</button>}
      </>}
    </section>);
}

function Competitors({ o, projectId, sources }: { o: Explorer; projectId: number; sources: Sources | null }) {
  const domains = useMemo(() => {
    const c = new Map<string, number>();
    for (const r of o.rows) for (const t of r.difficulty_est?.top ?? []) if (t.domain !== o.domain) c.set(t.domain, (c.get(t.domain) ?? 0) + 1);
    return [...c.entries()].sort((a, b) => b[1] - a[1]).slice(0, 15);
  }, [o]);
  const checked = o.rows.filter((r) => r.difficulty_est?.top?.length).length;
  return (
    <section className="space-y-3">
      <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
        <h3 className="font-semibold text-slate-900">Sites that rank for these keywords {domains.length > 0 && <DataLabel label="measured" />}</h3>
        {domains.length ? <>
          <p className="text-sm text-slate-600">How often each site appeared in the top results of the {checked} keywords checked live{o.free_sources?.difficulty_estimates?.source ? ` (${o.free_sources.difficulty_estimates.source})` : ""}.</p>
          <ul className="mt-3 grid gap-1.5 sm:grid-cols-2">{domains.map(([d, n]) => (
            <li key={d} className="flex items-center justify-between gap-2 rounded-lg bg-slate-50 px-3 py-2 text-sm"><span className="truncate">{d}</span>
              <span className="shrink-0 text-xs text-slate-500">{n} of {checked} keywords</span></li>))}</ul>
        </> : <p className="mt-1 text-sm text-slate-500">No search results were collected in this run{sources?.google_ads || sources?.dataforseo ? " (difficulty came from a data provider)" : ""}. Use SERP analysis for a keyword, or the full competitor tool below.</p>}
      </div>
      <div className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-slate-200 bg-white p-4 text-sm shadow-sm">
        <p className="text-slate-600">Competitor keyword research (keywords your competitors rank for and you don&apos;t, their top pages) needs a rankings data source; it is in the Competitor Analysis tool.</p>
        <Link href={`/competitors?project=${projectId}`} className="rounded-lg bg-slate-900 px-3 py-1.5 font-medium text-white hover:bg-slate-700">Open Competitor Analysis</Link>
      </div>
    </section>);
}

function SerpAnalysis({ o, projectId, initial, onData }: { o: Explorer; projectId: number; initial: string; onData: (k: string, f: string[] | null) => void }) {
  const [kw, setKw] = useState(initial || o.seed);
  const [s, setS] = useState<Serp | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  async function run(k: string) {
    setBusy(true); setError(""); setS(null);
    try {
      const r = await api.post<Serp>(`/api/projects/${projectId}/keyword-research/serp`, { keyword: k, country: o.country, language: o.language });
      setS(r); onData(k, r.serp_features ?? []);
    } catch (e) { setError((e as Error).message); } finally { setBusy(false); }
  }
  useEffect(() => { if (initial) Promise.resolve().then(() => { setKw(initial); run(initial); }); }, [initial]);  // eslint-disable-line react-hooks/exhaustive-deps
  return (
    <section className="space-y-3">
      <form onSubmit={(e) => { e.preventDefault(); if (kw.trim()) run(kw.trim().toLowerCase()); }} className="flex flex-wrap gap-2">
        <input value={kw} onChange={(e) => setKw(e.target.value)} className="min-w-60 flex-1 rounded-lg border border-slate-300 px-3 py-2 text-sm" placeholder="Keyword to analyse" list="serp-kws" />
        <datalist id="serp-kws">{o.rows.slice(0, 200).map((r) => <option key={r.keyword} value={r.keyword} />)}</datalist>
        <button disabled={busy} className="rounded-lg bg-slate-900 px-4 py-2 text-sm font-semibold text-white disabled:opacity-50">{busy ? "Reading results…" : "Analyse SERP"}</button>
      </form>
      {error && <p className="rounded-lg bg-red-50 p-3 text-sm text-red-700">{error}</p>}
      {busy && <div className="space-y-2">{[0, 1, 2].map((i) => <div key={i} className="skeleton h-14" />)}</div>}
      {s && (s.status !== "ok" ? <Unavailable title="No results" why={s.error || "The results source returned nothing for this keyword."} /> : (
        <div className="grid grid-cols-[minmax(0,1fr)] gap-4 xl:grid-cols-[minmax(0,1.4fr)_minmax(0,1fr)]">
          <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
            <h3 className="font-semibold">Top results for “{s.keyword}” <DataLabel label={s.is_google ? "provider" : "measured"} /></h3>
            <p className="text-xs text-slate-500">{s.source}{s.is_google ? "" : " (not Google rankings; the free source also leans toward the location of the computer running this app, so results may not match the chosen country: connect Serper or DataForSEO for country-accurate Google results)"} · {new Date(s.fetched_at).toLocaleString()}{s.cached ? " · from cache" : ""}</p>
            <ol className="mt-3 space-y-2">{s.organic.map((r) => {
              const page = s.pages.find((p) => p.url === r.url);
              return (
                <li key={r.url} className="flex gap-3 text-sm"><span className="w-5 shrink-0 text-right font-semibold text-slate-400">{r.rank}</span>
                  <div className="min-w-0"><a href={r.url} target="_blank" rel="noreferrer" className="font-medium text-violet-700 hover:underline">{r.title || r.url}</a>
                    <div className="truncate text-xs text-slate-500">{r.domain}{page?.word_count ? ` · ${page.word_count.toLocaleString()} words · ${page.content_type}` : page?.error ? ` · not read: ${page.error}` : ""}</div></div></li>);
            })}</ol>
          </div>
          <div className="space-y-3">
            <div className="rounded-xl border border-slate-200 bg-white p-4 text-sm shadow-sm">
              <h3 className="font-semibold">SERP features</h3>
              {s.serp_features === null || s.serp_features === undefined ? <p className="text-slate-500">Not available from this source.</p>
                : s.serp_features.length ? <div className="mt-1 flex flex-wrap gap-1.5">{s.serp_features.map((f) => <span key={f} className="rounded bg-sky-50 px-2 py-0.5 text-xs text-sky-800">{f.replace(/_/g, " ")}</span>)}</div> : <p className="text-slate-500">Only regular results.</p>}
              {s.ai_overview && <p className="mt-2 text-xs text-slate-600">AI Overview: <b>{s.ai_overview.status}</b>{s.ai_overview.cited_domains?.length ? ` · cites ${s.ai_overview.cited_domains.join(", ")}` : ""}</p>}
            </div>
            <div className="rounded-xl border border-slate-200 bg-white p-4 text-sm shadow-sm">
              <h3 className="font-semibold">Ranking pages</h3>
              <p className="mt-1 text-slate-600">{s.summary.pages_read} read · median {s.summary.median_words?.toLocaleString() ?? "n/a"} words</p>
              {Object.keys(s.summary.content_types).length > 0 && <p className="text-xs text-slate-500">Types: {Object.entries(s.summary.content_types).map(([k, v]) => `${k} ${v}`).join(", ")}</p>}
              {Object.keys(s.summary.schema_types).length > 0 && <p className="text-xs text-slate-500">Schema: {Object.keys(s.summary.schema_types).join(", ")}</p>}
            </div>
            {s.people_also_ask.length > 0 && <div className="rounded-xl border border-slate-200 bg-white p-4 text-sm shadow-sm"><h3 className="font-semibold">People also ask</h3>
              <ul className="mt-1 list-disc space-y-0.5 pl-5">{s.people_also_ask.map((q) => <li key={q.question}>{q.question}</li>)}</ul></div>}
            {s.related_searches.length > 0 && <div className="rounded-xl border border-slate-200 bg-white p-4 text-sm shadow-sm"><h3 className="font-semibold">Related searches</h3>
              <div className="mt-1 flex flex-wrap gap-1.5">{s.related_searches.map((q) => <span key={q} className="rounded-full bg-slate-100 px-2 py-0.5 text-xs">{q}</span>)}</div></div>}
          </div>
        </div>))}
    </section>);
}

function Cannibal({ o, sources }: { o: Explorer; sources: Sources | null }) {
  const c = o.cannibalization ?? [];
  if (!o.domain) return <Unavailable title="Keyword cannibalization" why="Enter your website URL in the search configuration and run again." />;
  if (!c.length) return <Unavailable title="No cannibalization found" link={!sources?.search_console}
    why={sources?.search_console ? "None of your queries has two or more of your pages competing for it." : "Checked your crawled pages' titles and H1s. For a reliable check from real Google data, connect Search Console (free)."} />;
  return (
    <section className="rounded-xl border border-slate-200 bg-white shadow-sm">
      <div className="border-b border-slate-100 p-4"><h3 className="font-semibold">Keyword cannibalization ({c.length}) <DataLabel label={c[0].source.includes("Search Console") ? "provider" : "heuristic"} /></h3>
        <p className="text-sm text-slate-600">Two or more of your pages compete for the same search. Pick one page per keyword and link the others to it, or merge them. Source: {c[0].source}.</p></div>
      <ul className="divide-y divide-slate-100">{c.slice(0, 50).map((x) => (
        <li key={x.keyword} className="p-4 text-sm"><b>{x.keyword}</b>
          <ul className="mt-1 space-y-0.5">{x.pages.map((p) => <li key={p.url} className="flex flex-wrap justify-between gap-2"><a className="truncate text-violet-700 hover:underline" href={p.url} target="_blank" rel="noreferrer">{p.url.replace(/^https?:\/\/[^/]+/, "") || "/"}</a>
            <span className="text-xs text-slate-500">{p.impressions !== undefined ? `${p.clicks} clicks · ${p.impressions} impressions · pos ${p.position}` : p.title}</span></li>)}</ul></li>))}</ul>
    </section>);
}

function Mapping({ o, projectId, saved, sources }: { o: Explorer; projectId: number; saved: SavedApi; sources: Sources | null }) {
  const mapped = o.rows.filter((r) => r.suggested_url || r.ranking_url);
  if (!sources?.site_pages && !mapped.length) return <Unavailable title="Keyword-to-URL mapping" why="Run a Website Audit of your site first, so each keyword can be matched to the page that should target it." />;
  return (
    <section className="rounded-xl border border-slate-200 bg-white shadow-sm">
      <div className="flex flex-wrap items-start justify-between gap-2 border-b border-slate-100 p-4">
        <div><h3 className="font-semibold">Keyword → URL mapping <DataLabel label="heuristic" /></h3>
          <p className="text-sm text-slate-600">The page of your site that ranks (from your rankings data) or best matches each keyword&apos;s words in its URL, title and H1. Save a keyword to set its target page in the Lists tab.</p></div>
        <button onClick={() => downloadCsv(`keyword-url-map-${o.seed}.csv`, mapped.map((r) => ({ keyword: r.keyword, ranking_url: r.ranking_url, position: r.position, suggested_url: r.suggested_url?.url, match_pct: r.suggested_url?.match })))} className="rounded-lg border border-slate-300 px-3 py-1.5 text-sm font-medium hover:bg-slate-50">CSV</button>
      </div>
      {!mapped.length ? <p className="p-6 text-center text-sm text-slate-500">No keyword matched a page closely enough (50%+ of its words). These are new-page opportunities.</p> : (
        <div className="overflow-x-auto"><table className="w-full min-w-[620px] text-sm">
          <thead className="bg-slate-50 text-left text-[11px] uppercase tracking-wide text-slate-500"><tr><th className="px-3 py-2">Keyword</th><th className="px-3 py-2">Ranking page</th><th className="px-3 py-2">Best matching page</th><th className="px-3 py-2" /></tr></thead>
          <tbody>{mapped.slice(0, 200).map((r) => (
            <tr key={r.keyword} className="border-t border-slate-100">
              <td className="px-3 py-2 font-medium">{r.keyword}</td>
              <td className="px-3 py-2">{r.ranking_url ? <a className="text-violet-700 hover:underline" href={r.ranking_url} target="_blank" rel="noreferrer">{r.ranking_url.replace(/^https?:\/\/[^/]+/, "") || "/"}</a> : <span className="text-xs text-slate-400">—</span>}{r.position && <span className="ml-1 text-xs text-slate-500">#{r.position}</span>}</td>
              <td className="px-3 py-2">{r.suggested_url ? <span title={r.suggested_url.title}>{r.suggested_url.url.replace(/^https?:\/\/[^/]+/, "") || "/"} <span className="text-xs text-slate-500">{r.suggested_url.match}%</span></span> : <span className="text-xs text-slate-400">—</span>}</td>
              <td className="px-3 py-2 text-right"><button onClick={() => saved.toggle(r)} className="text-xs font-medium text-violet-700 underline">{saved.has(r.keyword) ? "Saved" : "Save"}</button></td>
            </tr>))}</tbody></table></div>)}
      <p className="border-t border-slate-100 px-4 py-2 text-xs text-slate-500">Set or change target pages in <Link className="text-violet-700 underline" href={`/keywords?project=${projectId}`}>Lists</Link> → Map to pages.</p>
    </section>);
}

function Topics({ o }: { o: Explorer }) {
  const found = o.ai_search?.related_topics_found ?? [];
  const ai = [...(o.ai_search?.entities ?? []), ...(o.ai_search?.related_topics ?? [])];
  if (!found.length && !ai.length) return <Unavailable title="Related topics and entities" why="Not enough collected data in this run. Run the research again (newer runs collect topics)." />;
  const max = Math.max(1, ...found.map((f) => f.mentions));
  return (
    <section className="grid gap-4 xl:grid-cols-2">
      <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
        <h3 className="font-semibold">Related topics found in the data <DataLabel label="measured" /></h3>
        <p className="text-xs text-slate-500">Words and phrases that recur across the collected keywords and the titles of ranking pages (the main keyword&apos;s own words excluded). Counts are real occurrences.</p>
        <ul className="mt-3 space-y-1.5">{found.slice(0, 30).map((t) => (
          <li key={t.topic} className="flex items-center gap-2 text-sm"><span className="w-40 shrink-0 truncate">{t.topic}</span>
            <span className="h-2 flex-1 rounded bg-slate-100"><span className="block h-2 rounded bg-violet-400" style={{ width: `${(t.mentions / max) * 100}%` }} /></span>
            <span className="w-8 text-right text-xs tabular-nums text-slate-500">{t.mentions}</span></li>))}</ul>
      </div>
      <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
        <h3 className="font-semibold">Entities to mention <DataLabel label="ai" /></h3>
        {ai.length ? <><p className="text-xs text-slate-500">Suggested by AI from this research. Check each one before you use it.</p>
          <div className="mt-3 flex flex-wrap gap-1.5">{ai.map((e) => <span key={e} className="rounded-full bg-purple-50 px-2.5 py-1 text-xs text-purple-900">{e}</span>)}</div></>
          : <p className="mt-1 text-sm text-slate-500">Connect an AI source (Gemini is free) to get entity suggestions.</p>}
      </div>
    </section>);
}
