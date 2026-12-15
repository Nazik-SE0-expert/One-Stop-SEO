"use client";

import Link from "next/link";
import { Fragment, useEffect, useMemo, useState } from "react";
import { AgentResult, Project, api, keywordFrom } from "@/lib/api";
import { Button, Card, DataLabel, Empty, ErrorText, Field, inputCls } from "../ui";
import { RunWorkflow, fmtDate, lines, useData } from "../tabs/common";
import {
  Bar, Chip, Gauge, INTENT_BAR, IntentIcon, IntentTag, KdBadge, Kpi, NoProviderNote, SearchBox, Sparkline, downloadCsv, fmtNum,
  kdColor, oppColor, shortNum, useSorted,
} from "./shared";

export type KwRow = {
  keyword: string; volume: number | null; cpc: number | null; competition: string | number | null;
  difficulty: number | null; intent: string | null; intent_label: string | null; trend: (number | null)[];
  sources: string[]; position: number | null; ranking_url: string | null; words: number; long_tail: boolean;
  low_competition: boolean; local: boolean; question: boolean; trend_change: number | null;
  opportunity: number | null; cluster_id: number; cluster: string; role: "primary" | "secondary" | "other";
  difficulty_est?: { value: number | null; label: string; method?: string; reason?: string;
    evidence?: { results: number; strong_sites: string[]; exact_match_titles: number; home_pages: number; source: string } };
  trend_label?: string;
};
type Cluster = { id: number; name: string; keywords: string[]; size: number; total_volume: number | null; avg_difficulty: number | null; main_intent: string | null };
type MapPage = { cluster_id: number; role: string; primary_keyword: string; secondary_keywords: string[]; page_type: string; total_volume: number | null; avg_difficulty: number | null; already_ranking: string[] };
export type Explorer = {
  seed: string; country: string; language: string; locations: string[]; domain: string; generated_at: string;
  mode: "provider" | "ai_ideas" | "no_provider" | "free_sources"; provider: string | null; errors: string[];
  free_sources?: { autocomplete?: { queries: number; failed: number; errors: string[]; fetched_at: string };
    difficulty_estimates?: { keywords: Record<string, number | null>; label: string; source: string };
    trends?: { status: string; error?: string; source?: string; note?: string; fetched_at?: string } };
  summary: { keywords: number; with_metrics: number; total_volume: number | null; avg_difficulty: number | null; intents: Record<string, number>; long_tail: number; low_competition: number; local: number; questions: number; ranking: number; clusters: number };
  rows: KwRow[]; clusters: Cluster[]; topical_map: { pillar: string | null; pages: MapPage[] };
  content_gaps: { keyword: string; volume: number | null; difficulty: number | null; intent: string; opportunity: number | null }[];
  striking_distance: { keyword: string; position: number; url: string | null; volume: number | null; difficulty: number | null }[];
  labels: Record<string, string>;
};

const FLAGS = [
  ["long_tail", "Long-tail (4+ words)"], ["low_competition", "Low competition"], ["local", "Local / city"],
  ["question", "Questions"], ["ranking", "I rank"], ["primary", "Primary + secondary"],
] as const;
type Flag = typeof FLAGS[number][0];

type Saved = { id: number; keyword: string; volume: number | null; difficulty: number | null; intent: string; opportunity: number | null; target_url: string; note: string };

/** The project's saved keyword list (server-side). Keywords collected earlier in this browser are moved up once. */
function useSelected(projectId: number) {
  const url = `/api/projects/${projectId}/saved-keywords`;
  const [items, setItems] = useState<Saved[]>([]);
  const [error, setError] = useState("");
  useEffect(() => {
    let live = true;
    (async () => {
      try {
        const legacyKey = `kw-selected-${projectId}`;
        const legacy = JSON.parse(localStorage.getItem(legacyKey) ?? "[]") as { keyword: string }[];
        const list = legacy.length ? await api.post<Saved[]>(url, legacy) : await api.get<Saved[]>(url);
        if (legacy.length) localStorage.removeItem(legacyKey);
        if (live) setItems(list);
      } catch (e) { if (live) setError(e instanceof Error ? e.message : "Could not load the saved list"); }
    })();
    return () => { live = false; };
  }, [url, projectId]);
  const run = async (f: () => Promise<Saved[]>) => { setError(""); try { setItems(await f()); } catch (e) { setError(e instanceof Error ? e.message : "Failed"); } };
  const find = (k: string) => items.find((x) => x.keyword.toLowerCase() === k.toLowerCase());
  return {
    items, error, has: (k: string) => Boolean(find(k)),
    toggle: (r: KwRow) => {
      const hit = find(r.keyword);
      return run(async () => {
        if (hit) { await api.del(`${url}/${hit.id}`); return items.filter((x) => x.id !== hit.id); }
        return api.post<Saved[]>(url, [{ keyword: r.keyword, volume: r.volume, difficulty: r.difficulty ?? r.difficulty_est?.value ?? null, intent: r.intent, opportunity: r.opportunity }]);
      });
    },
    remove: (k: string) => { const hit = find(k); if (hit) run(async () => { await api.del(`${url}/${hit.id}`); return items.filter((x) => x.id !== hit.id); }); },
    mapTo: (id: number, target_url: string) => run(async () => { const k = await api.patch<Saved>(`${url}/${id}`, { target_url }); return items.map((x) => (x.id === id ? k : x)); }),
    clear: () => run(async () => { await api.del(url); return []; }),
  };
}
type Selected = ReturnType<typeof useSelected>;

export default function KeywordExplorer({ project, variant = "full" }: { project: Project; variant?: "full" | "local" }) {
  const results = useData<AgentResult<Explorer>[]>(`/api/projects/${project.id}/results?result_type=keyword_explorer`);
  const [pick, setPick] = useState<number | null>(null);
  const [seed, setSeed] = useState(keywordFrom(project.main_keyword));
  const [country, setCountry] = useState(project.target_country || "");
  const [language, setLanguage] = useState("English");
  const [cities, setCities] = useState("");
  const [domain, setDomain] = useState(project.website_url || "");
  const [useDomain, setUseDomain] = useState(Boolean(project.website_url));
  const selected = useSelected(project.id);

  const list = results.data ?? [];
  const current = list.find((r) => r.id === pick) ?? list[0];

  return (
    <div className="grid items-start gap-6 lg:grid-cols-[300px_minmax(0,1fr)]">
      <aside className="space-y-4 lg:sticky lg:top-20">
        <section className="overflow-hidden rounded-xl border border-slate-200 bg-white shadow-sm">
          <h2 className="border-b border-slate-200 bg-slate-50 px-4 py-3 text-sm font-semibold text-slate-900">Search parameters</h2>
          <div className="space-y-3 p-4">
            <Field label="Country"><input className={inputCls} value={country} onChange={(e) => setCountry(e.target.value)} placeholder="United Arab Emirates" list="kw-countries" /></Field>
            <datalist id="kw-countries">{["United States", "United Kingdom", "Canada", "Australia", "United Arab Emirates", "Pakistan", "India", "Saudi Arabia", "Germany"].map((c) => <option key={c} value={c} />)}</datalist>
            <Field label={variant === "local" ? "City / area" : "City / area (optional)"} hint="Adds local and 'near me' keywords. Comma-separate several.">
              <input className={inputCls} value={cities} onChange={(e) => setCities(e.target.value)} placeholder="Dubai, Abu Dhabi" /></Field>
            <Field label="Seed keyword"><input className={inputCls} value={seed} onChange={(e) => setSeed(e.target.value)} placeholder="desert safari dubai" /></Field>
            <details className="text-sm">
              <summary className="cursor-pointer text-slate-600">More options</summary>
              <div className="mt-2 space-y-2">
                <Field label="Language"><input className={inputCls} value={language} onChange={(e) => setLanguage(e.target.value)} /></Field>
                <label className="flex items-center gap-2"><input type="checkbox" checked={useDomain} onChange={(e) => setUseDomain(e.target.checked)} />Get my rankings</label>
                {useDomain && <input className={inputCls} value={domain} onChange={(e) => setDomain(e.target.value)} placeholder="example.com" />}
              </div>
            </details>
            <RunWorkflow projectId={project.id} workflow="keyword_explorer" label="Get Keywords" disabled={!seed.trim()}
              inputs={() => ({ seed: seed.trim(), country, language, locations: lines(cities), domain: useDomain ? domain.trim() : "" })}
              onDone={() => { setPick(null); results.reload(); }} />
          </div>
        </section>
        <SelectedPanel project={project} selected={selected} />
      </aside>

      <div className="min-w-0 space-y-4">
        <ErrorText error={results.error} />
        {list.length > 1 && (
          <div className="flex flex-wrap items-center gap-2 text-sm text-slate-600">Previous searches:
            <select className="max-w-full rounded-md border border-slate-300 bg-white px-2 py-1" value={current?.id} onChange={(e) => setPick(Number(e.target.value))}>
              {list.map((r) => <option key={r.id} value={r.id}>{r.output.seed} · {r.output.locations.join(", ") || r.output.country} · {fmtDate(r.created_at)}</option>)}
            </select>
          </div>
        )}
        {!current ? (results.data && <Empty>Enter a seed keyword and location, then click <b>Get Keywords</b>. You get two lists: keywords for traditional search (Google, Bing) and conversational keywords people use in AI search.</Empty>)
          : <ExplorerView key={current.id} r={current} selected={selected} projectId={project.id} />}
      </div>
    </div>
  );
}

function SelectedPanel({ project, selected }: { project: Project; selected: Selected }) {
  const [copied, setCopied] = useState(false);
  const [mapping, setMapping] = useState(false);
  const [urls, setUrls] = useState<{ url: string; title: string }[] | null>(null);
  const { items } = selected;
  async function startMapping() {
    (document.activeElement as HTMLElement | null)?.blur();  // saves a page typed into the focused field (onBlur)
    setMapping(!mapping);
    if (urls === null) setUrls(await api.get<{ url: string; title: string }[]>(`/api/projects/${project.id}/site-urls`).catch(() => []));
  }
  return (
    <section className="overflow-hidden rounded-xl border border-slate-200 bg-white shadow-sm">
      <h2 className="flex items-center justify-between border-b border-slate-200 bg-slate-50 px-4 py-3 text-sm font-semibold text-slate-900">
        Saved keywords {items.length > 0 && <span className="rounded-full bg-blue-600 px-2 text-xs text-white">{items.length}</span>}</h2>
      <ErrorText error={selected.error} />
      {!items.length ? <p className="p-4 text-center text-sm text-slate-500">No keywords saved. Click <b>+</b> next to a keyword to save it to this site&apos;s list.</p> : (
        <div className="p-3">
          <ul className="max-h-80 space-y-1 overflow-y-auto">
            {items.map((k) => (
              <li key={k.id} className="rounded-md px-2 py-1 text-sm hover:bg-slate-50">
                <div className="flex items-center justify-between gap-2">
                  <span className="min-w-0 truncate" title={k.keyword}>{k.keyword}</span>
                  <span className="flex shrink-0 items-center gap-2 text-xs text-slate-500">
                    <span title={k.volume === null ? "Search volume: data unavailable (no free source)" : "Monthly searches (provider)"}>{k.volume !== null ? shortNum(k.volume) : "n/a"}</span>
                    <button onClick={() => selected.remove(k.keyword)} className="text-slate-400 hover:text-red-600" aria-label={`Remove ${k.keyword}`}>✕</button></span>
                </div>
                {mapping ? <input list="kw-site-urls" defaultValue={k.target_url} placeholder="Page this keyword targets"
                  onBlur={(e) => { if (e.target.value.trim() !== k.target_url) selected.mapTo(k.id, e.target.value.trim()); }}
                  className="mt-1 w-full rounded border border-slate-300 px-1.5 py-1 text-xs" />
                  : k.target_url && <div className="truncate text-[11px] text-green-700" title={k.target_url}>→ {k.target_url.replace(/^https?:\/\/[^/]+/, "") || "/"}</div>}
              </li>))}
          </ul>
          {mapping && <datalist id="kw-site-urls">{(urls ?? []).map((u) => <option key={u.url} value={u.url}>{u.title}</option>)}</datalist>}
          {mapping && urls !== null && urls.length === 0 && <p className="mt-1 text-[11px] text-slate-500">Run a Website Audit to pick from your site&apos;s pages, or type a URL.</p>}
          <div className="mt-3 grid grid-cols-2 gap-2 text-xs">
            <button className="rounded-md border border-slate-300 px-2 py-1.5 font-medium hover:bg-slate-50" onClick={startMapping}>{mapping ? "Done mapping" : "Map to pages"}</button>
            <button className="rounded-md border border-slate-300 px-2 py-1.5 font-medium hover:bg-slate-50" onClick={() => downloadCsv(`saved-keywords-${project.id}.csv`,
              items.map(({ keyword, volume, difficulty, intent, opportunity, target_url }) => ({ keyword, volume, difficulty, intent, opportunity, target_url })))}>Export CSV</button>
            <button className="rounded-md border border-slate-300 px-2 py-1.5 font-medium hover:bg-slate-50" onClick={() => {
              navigator.clipboard?.writeText(items.map((k) => k.keyword).join("\n")); setCopied(true); setTimeout(() => setCopied(false), 1500);
            }}>{copied ? "Copied ✓" : "Copy list"}</button>
            <Link className="rounded-md bg-blue-700 px-2 py-1.5 text-center font-medium text-white hover:bg-blue-800" href={`/local-grid?project=${project.id}&keyword=${encodeURIComponent(items[0].keyword)}`}>Get rankings (grid)</Link>
            <Link className="rounded-md bg-violet-700 px-2 py-1.5 text-center font-medium text-white hover:bg-violet-800" href={`/content?project=${project.id}&keyword=${encodeURIComponent(items[0].keyword)}`}
              title={`Opens the Content Writer with “${items[0].keyword}”`}>Write content</Link>
            <Link className="rounded-md border border-slate-300 px-2 py-1.5 text-center font-medium hover:bg-slate-50" href={`/geo?project=${project.id}&${items.slice(0, 10).map((k) => `question=${encodeURIComponent(k.keyword)}`).join("&")}`}
              title="Ask AI assistants these keywords and see whether they mention you">Check in AI answers</Link>
            <button className="col-span-2 rounded-md border border-slate-300 px-2 py-1.5 font-medium text-slate-600 hover:bg-slate-50" onClick={() => { if (confirm("Remove every saved keyword of this site?")) selected.clear(); }}>Clear list</button>
          </div>
        </div>)}
    </section>
  );
}

/** Conversational = how people ask AI assistants: questions or 6+ word phrases (rule-based split). */
const isConversational = (r: KwRow) => r.question || r.words >= 6;

function ExplorerView({ r, selected, projectId }: { r: AgentResult<Explorer>; selected: Selected; projectId: number }) {
  const o = r.output;
  const [tab, setTab] = useState<"lists" | "table" | "clusters" | "map" | "gaps" | "striking">("lists");
  const s = o.summary;
  const intentTotal = Object.values(s.intents).reduce((a, b) => a + b, 0) || 1;
  const traditional = o.rows.filter((x) => !isConversational(x));
  const conversational = o.rows.filter(isConversational);
  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center gap-2 text-sm text-slate-600">
        <b className="text-slate-900">“{o.seed}”</b> · {o.locations.length ? `${o.locations.join(", ")}, ` : ""}{o.country} · {o.language}{o.domain && <> · rankings for <b>{o.domain}</b></>} · {fmtDate(o.generated_at)} <DataLabel label={r.data_label} />
        {o.provider && <span className="text-xs">source: {o.provider}</span>}
      </div>
      {o.mode !== "provider" && <NoProviderNote what={o.mode === "free_sources" ? "Search volume, CPC and vendor keyword difficulty" : "Search volume, difficulty, CPC and trends"} />}
      {o.free_sources?.autocomplete && (
        <div className="rounded-md border border-slate-200 bg-white p-3 text-xs text-slate-600">
          <b className="text-slate-800">Free sources used:</b> Google Autocomplete, {o.free_sources.autocomplete.queries} live queries (A–Z, questions, prepositions, comparisons)
          {o.free_sources.autocomplete.failed > 0 && `, ${o.free_sources.autocomplete.failed} failed`} <DataLabel label="provider" />
          {o.free_sources.difficulty_estimates && <> · difficulty <b>estimated</b> for {Object.keys(o.free_sources.difficulty_estimates.keywords).length} keywords from the live free search results <DataLabel label="heuristic" /></>}
          {" · "}Google Trends: {o.free_sources.trends?.status === "ok" ? <>relative interest for the top keywords <DataLabel label="provider" /></> : <span className="text-amber-700">unavailable ({o.free_sources.trends?.error || o.free_sources.trends?.status || "not run"})</span>}.
          {" "}No search volumes: there is no free source for them, so they stay n/a.
        </div>)}
      {o.mode === "ai_ideas" && <p className="text-sm text-slate-600">These ideas were suggested by the AI model and have <b>no metrics</b>; intent is a rule-based guess.</p>}
      {o.errors.length > 0 && <details className="rounded-md bg-red-50 p-3 text-sm text-red-700"><summary>{o.errors.length} data source error(s)</summary><ul className="mt-1 list-disc pl-5">{o.errors.map((e, i) => <li key={i}>{e}</li>)}</ul></details>}

      <div className="grid grid-cols-2 gap-3 md:grid-cols-3 xl:grid-cols-6">
        <Kpi label="Keywords" value={s.keywords} hint={`${s.with_metrics} with metrics`} />
        <Kpi label="Total volume / mo" value={fmtNum(s.total_volume)} tone="blue" />
        <Kpi label="Avg difficulty" value={s.avg_difficulty} tone={s.avg_difficulty === null ? "slate" : s.avg_difficulty < 40 ? "green" : s.avg_difficulty < 65 ? "amber" : "red"} />
        <Kpi label="Low competition" value={s.low_competition} tone="green" hint={`${s.long_tail} long-tail`} />
        <Kpi label="Local · Questions" value={`${s.local} · ${s.questions}`} />
        <Kpi label="Already ranking" value={o.domain ? s.ranking : null} hint={o.domain ? `${o.striking_distance.length} in positions 4-20` : "add your domain"} />
      </div>
      <div>
        <div className="flex h-2 overflow-hidden rounded-full">
          {Object.entries(s.intents).map(([k, v]) => <div key={k} className={INTENT_BAR[k] ?? "bg-slate-300"} style={{ width: `${(v / intentTotal) * 100}%` }} title={`${k}: ${v}`} />)}
        </div>
        <div className="mt-1.5 flex flex-wrap gap-4 text-xs text-slate-600">
          {Object.entries(s.intents).map(([k, v]) => <span key={k} className="flex items-center gap-1"><span className={`h-2 w-2 rounded-full ${INTENT_BAR[k]}`} />{k} {Math.round((v / intentTotal) * 100)}%</span>)}
        </div>
      </div>

      <div className="flex flex-wrap gap-1 border-b border-slate-200">
        {([["lists", "Keyword ideas"], ["table", `Advanced table (${o.rows.length})`], ["clusters", `Clusters (${o.clusters.length})`], ["map", "Topical map"],
          ["gaps", `Content gaps (${o.content_gaps.length})`], ["striking", `Striking distance (${o.striking_distance.length})`]] as const).map(([k, l]) => (
          <button key={k} onClick={() => setTab(k)} className={`-mb-px border-b-2 px-3 py-2 text-sm font-medium ${tab === k ? "border-blue-600 text-blue-700" : "border-transparent text-slate-600 hover:text-slate-900"}`}>{l}</button>
        ))}
      </div>
      {tab === "lists" && <>
        <KeywordList title="Traditional Search Keywords" rows={traditional} selected={selected} domain={o.domain} projectId={projectId}
          desc="Keywords people type into traditional search engines such as Google and Bing." />
        <KeywordList title="AI Search Keywords" rows={conversational} selected={selected} domain={o.domain} projectId={projectId}
          desc="Questions and longer conversational phrases, the way people ask ChatGPT, Gemini or Google AI Overviews. (Rule-based split: questions and phrases of 6+ words. Volumes, where shown, are Google search volumes.)" />
      </>}
      {tab === "table" && <KeywordTable o={o} />}
      {tab === "clusters" && <Clusters o={o} />}
      {tab === "map" && <TopicalMap o={o} />}
      {tab === "gaps" && (o.domain
        ? <SimpleTable rows={o.content_gaps} file={`content-gaps-${o.seed}.csv`} empty="No gaps: you already rank for every keyword with volume, or no volumes were returned."
            note="Keywords with search volume that your domain does not rank for, best opportunity first." />
        : <Empty>Open “More options”, tick “Get my rankings” and search again to find content gaps for your domain.</Empty>)}
      {tab === "striking" && (o.domain
        ? <SimpleTable rows={o.striking_distance} file={`striking-${o.seed}.csv`} empty="No keywords in positions 4-20."
            note="You rank 4-20: small improvements (titles, internal links, depth) can move these to the top 3." />
        : <Empty>Add your domain under “More options” and search again to see striking-distance keywords.</Empty>)}
      <details className="text-xs text-slate-500"><summary>How each figure is produced</summary>
        <ul className="mt-1 list-disc pl-5">{Object.entries(o.labels).map(([k, v]) => <li key={k}><b>{k}</b>: {v}</li>)}</ul></details>
    </div>
  );
}

function KeywordList({ title, desc, rows, selected, domain, projectId }: { title: string; desc: string; rows: KwRow[]; selected: Selected; domain: string; projectId: number }) {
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
        {showHelp && <p className="border-b border-slate-200 bg-blue-50 px-4 py-2 text-xs text-blue-900"><b>Opportunity (0–100, rule-based):</b> search volume (log scale, 40) + ease = 100 − difficulty (35) + intent value (15) + ranking bonus (10: you rank 4–20, or don&apos;t rank yet). Needs volume and difficulty from the provider.</p>}
        <ul>
          {sorted.slice(0, limit).map((k) => {
            const on = selected.has(k.keyword);
            const gauges = <>
              {k.difficulty === null && k.difficulty_est?.value != null
                ? <Gauge fill={k.difficulty_est.value / 100} text={`${Math.round(k.difficulty_est.value)}*`} color={kdColor(k.difficulty_est.value)}
                    title={`Estimated difficulty (rule-based, from the live free search results: ${k.difficulty_est.evidence?.strong_sites.length ?? 0} very strong sites, ${k.difficulty_est.evidence?.exact_match_titles ?? 0} exact-match titles in the top ${k.difficulty_est.evidence?.results ?? 10}). Not a vendor KD.`} />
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
                    <div><div className="text-xs text-slate-500">Intent</div>{k.intent} <span className="text-xs text-slate-500">({k.intent_label === "heuristic" ? "rule-based" : "provider"})</span>
                      <div className="text-xs text-slate-500">Cluster: {k.cluster}</div></div>
                    <div><div className="text-xs text-slate-500">Your ranking</div>{k.position ? <a className="text-blue-700 hover:underline" href={k.ranking_url ?? undefined} target="_blank" rel="noreferrer">#{k.position}</a> : domain ? "not in results" : "add your domain"}
                      <div className="text-xs text-slate-500">Sources: {k.sources.join(", ")}</div></div>
                    <KeywordActions keyword={k.keyword} projectId={projectId} />
                  </div>)}
              </li>);
          })}
        </ul>
        {rows.some((k) => k.difficulty === null && k.difficulty_est?.value != null) &&
          <p className="border-t border-slate-100 px-4 py-2 text-[11px] text-slate-500">* Estimated difficulty: rule-based, from the live free search results (strong sites, exact-match titles). Hover for the evidence. Volume shows n/a: no free source has search volumes.</p>}
        {sorted.length > limit && <button className="w-full border-t border-slate-200 py-2.5 text-sm font-medium text-blue-700 hover:bg-slate-50" onClick={() => setLimit(limit + 25)}>Show more ({sorted.length - limit} left)</button>}
      </>}
    </section>
  );
}

function KeywordTable({ o }: { o: Explorer }) {
  const [q, setQ] = useState("");
  const [intents, setIntents] = useState<string[]>([]);
  const [flags, setFlags] = useState<Flag[]>([]);
  const [minVol, setMinVol] = useState(""), [maxVol, setMaxVol] = useState(""), [maxKd, setMaxKd] = useState("");
  const [clusterId, setClusterId] = useState("");
  const [page, setPage] = useState(0);
  const per = 50;

  const filtered = useMemo(() => o.rows.filter((r) => {
    if (q && !r.keyword.includes(q.toLowerCase())) return false;
    if (intents.length && !intents.includes(r.intent ?? "")) return false;
    if (minVol && (r.volume ?? -1) < Number(minVol)) return false;
    if (maxVol && (r.volume === null || r.volume > Number(maxVol))) return false;
    if (maxKd && (r.difficulty === null || r.difficulty > Number(maxKd))) return false;
    if (clusterId && String(r.cluster_id) !== clusterId) return false;
    for (const f of flags) {
      if (f === "ranking" ? !r.position : f === "primary" ? r.role === "other" : !r[f]) return false;
    }
    return true;
  }), [o.rows, q, intents, flags, minVol, maxVol, maxKd, clusterId]);
  const { sorted, header } = useSorted(filtered, { key: "opportunity", dir: "desc" });
  const pages = Math.max(1, Math.ceil(sorted.length / per));
  const view = sorted.slice(page * per, page * per + per);
  const toggle = <T,>(arr: T[], v: T) => (arr.includes(v) ? arr.filter((x) => x !== v) : [...arr, v]);
  const reset = () => { setQ(""); setIntents([]); setFlags([]); setMinVol(""); setMaxVol(""); setMaxKd(""); setClusterId(""); setPage(0); };
  const maxOpp = 100;

  return (
    <Card>
      <div className="space-y-3">
        <div className="flex flex-wrap items-center gap-2">
          <SearchBox value={q} onChange={(v) => { setQ(v); setPage(0); }} placeholder="Filter keywords..." />
          <input className="w-28 rounded-md border border-slate-300 px-2 py-2 text-sm" type="number" min={0} placeholder="Min volume" value={minVol} onChange={(e) => { setMinVol(e.target.value); setPage(0); }} />
          <input className="w-28 rounded-md border border-slate-300 px-2 py-2 text-sm" type="number" min={0} placeholder="Max volume" value={maxVol} onChange={(e) => { setMaxVol(e.target.value); setPage(0); }} />
          <input className="w-24 rounded-md border border-slate-300 px-2 py-2 text-sm" type="number" min={0} max={100} placeholder="Max KD" value={maxKd} onChange={(e) => { setMaxKd(e.target.value); setPage(0); }} />
          <select className="max-w-52 rounded-md border border-slate-300 bg-white px-2 py-2 text-sm" value={clusterId} onChange={(e) => { setClusterId(e.target.value); setPage(0); }}>
            <option value="">All clusters</option>
            {o.clusters.map((c) => <option key={c.id} value={c.id}>{c.name} ({c.size})</option>)}
          </select>
          <Button variant="secondary" onClick={reset}>Reset</Button>
          <Button variant="secondary" onClick={() => downloadCsv(`keywords-${o.seed}.csv`, sorted.map(csvRow))}>Export CSV ({sorted.length})</Button>
        </div>
        <div className="flex flex-wrap gap-2">
          {["informational", "commercial", "transactional", "navigational"].map((i) => <Chip key={i} active={intents.includes(i)} onClick={() => { setIntents(toggle(intents, i)); setPage(0); }}>{i}</Chip>)}
          <span className="mx-1 border-l border-slate-200" />
          {FLAGS.map(([f, l]) => <Chip key={f} active={flags.includes(f)} onClick={() => { setFlags(toggle(flags, f)); setPage(0); }}>{l}</Chip>)}
        </div>
        <div className="overflow-x-auto">
          <table className="w-full min-w-[900px] text-sm">
            <thead className="border-b border-slate-200 text-left text-xs uppercase text-slate-500">
              <tr>
                {header("keyword", "Keyword")}{header("volume", "Volume", "text-right")}{header("difficulty", "KD")}
                {header("intent", "Intent")}{header("cpc", "CPC", "text-right")}<th className="px-2 py-2 font-medium">Trend (12 mo)</th>
                {header("trend_change", "3-mo Δ", "text-right")}{o.domain && header("position", "My pos.")}{header("opportunity", "Opportunity")}
              </tr>
            </thead>
            <tbody>
              {view.map((r) => (
                <tr key={r.keyword} className="border-b border-slate-100 hover:bg-slate-50">
                  <td className="px-2 py-1.5">
                    <div className="flex flex-wrap items-center gap-1.5">
                      <span className="font-medium text-slate-900">{r.keyword}</span>
                      {r.role !== "other" && <span className={`rounded px-1 text-[10px] font-semibold uppercase ${r.role === "primary" ? "bg-blue-600 text-white" : "bg-blue-100 text-blue-800"}`}>{r.role}</span>}
                      {r.local && <span className="rounded bg-emerald-50 px-1 text-[10px] text-emerald-700">local</span>}
                      {r.question && <span className="rounded bg-sky-50 px-1 text-[10px] text-sky-700">question</span>}
                    </div>
                    <div className="text-[11px] text-slate-400">{r.cluster} · {r.sources.join(", ")}</div>
                  </td>
                  <td className="px-2 py-1.5 text-right tabular-nums">{fmtNum(r.volume) ?? <span className="text-xs italic text-slate-400" title="No free source gives search volumes. Connect a keyword data provider in Settings to fill this.">Data unavailable</span>}</td>
                  <td className="px-2 py-1.5">{r.difficulty === null && r.difficulty_est?.value != null
                    ? <span title={`Estimated from the live free search results: ${r.difficulty_est.evidence?.strong_sites.length ?? 0} very strong sites, ${r.difficulty_est.evidence?.exact_match_titles ?? 0} exact-match titles, ${r.difficulty_est.evidence?.home_pages ?? 0} home pages in the top ${r.difficulty_est.evidence?.results ?? 10}. ${r.difficulty_est.method ?? ""}`}>
                        <KdBadge kd={r.difficulty_est.value} /><span className="ml-0.5 text-[10px] text-slate-400">est.</span></span>
                    : <KdBadge kd={r.difficulty} />}</td>
                  <td className="px-2 py-1.5"><IntentTag intent={r.intent} label={r.intent_label} /></td>
                  <td className="px-2 py-1.5 text-right tabular-nums">{r.cpc !== null ? `$${r.cpc.toFixed(2)}` : <span className="text-xs text-slate-400">—</span>}</td>
                  <td className="px-2 py-1.5" title={r.trend_label}><Sparkline values={r.trend} /></td>
                  <td className={`px-2 py-1.5 text-right tabular-nums ${r.trend_change === null ? "text-slate-300" : r.trend_change >= 0 ? "text-green-700" : "text-red-600"}`}>{r.trend_change === null ? "—" : `${r.trend_change > 0 ? "+" : ""}${r.trend_change}%`}</td>
                  {o.domain && <td className="px-2 py-1.5">{r.position ? <a className={`font-semibold ${r.position <= 3 ? "text-green-700" : r.position <= 10 ? "text-blue-700" : "text-amber-600"}`} href={r.ranking_url ?? undefined} target="_blank" rel="noreferrer" title={r.ranking_url ?? ""}>#{r.position}</a> : <span className="text-xs text-slate-400">—</span>}</td>}
                  <td className="w-36 px-2 py-1.5">{r.opportunity === null ? <span className="text-xs italic text-slate-400" title="Needs volume and difficulty">n/a</span>
                    : <div className="flex items-center gap-2"><Bar value={r.opportunity} max={maxOpp} color={r.opportunity >= 60 ? "bg-green-500" : r.opportunity >= 40 ? "bg-amber-400" : "bg-slate-400"} /><span className="w-8 text-right text-xs tabular-nums">{Math.round(r.opportunity)}</span></div>}</td>
                </tr>
              ))}
            </tbody>
          </table>
          {view.length === 0 && <Empty>No keywords match these filters.</Empty>}
        </div>
        <div className="flex items-center justify-between text-sm text-slate-600">
          <span>{sorted.length} of {o.rows.length} keywords</span>
          <div className="flex items-center gap-2">
            <Button variant="secondary" disabled={page === 0} onClick={() => setPage(page - 1)}>Prev</Button>
            <span>Page {page + 1} / {pages}</span>
            <Button variant="secondary" disabled={page >= pages - 1} onClick={() => setPage(page + 1)}>Next</Button>
          </div>
        </div>
      </div>
    </Card>
  );
}

/** Hand a keyword to the next module (prefilled there; nothing runs until you start it). */
function KeywordActions({ keyword, projectId }: { keyword: string; projectId: number }) {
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

function csvRow(r: KwRow) {
  return { keyword: r.keyword, role: r.role, volume: r.volume, difficulty: r.difficulty, cpc: r.cpc, competition: r.competition,
    intent: r.intent, intent_source: r.intent_label, trend_3mo_change_pct: r.trend_change, position: r.position, ranking_url: r.ranking_url,
    opportunity: r.opportunity, cluster: r.cluster, long_tail: r.long_tail, low_competition: r.low_competition, local: r.local,
    question: r.question, sources: r.sources.join(" ") };
}

function Clusters({ o }: { o: Explorer }) {
  const maxVol = Math.max(1, ...o.clusters.map((c) => c.total_volume ?? 0));
  const [open, setOpen] = useState<number | null>(null);
  return (
    <Card actions={<Button variant="secondary" onClick={() => downloadCsv(`clusters-${o.seed}.csv`, o.clusters.map((c) => ({ ...c, keywords: c.keywords.join(" | ") })))}>Export CSV</Button>}
      title={<span>Keyword clusters <DataLabel label="heuristic" /></span>}>
      <p className="mb-3 text-xs text-slate-500">Keywords sharing most of their meaningful words. Each cluster can usually be served by one page.</p>
      <div className="grid gap-3 md:grid-cols-2 xl:grid-cols-3">
        {o.clusters.map((c) => (
          <button key={c.id} onClick={() => setOpen(open === c.id ? null : c.id)} className="rounded-lg border border-slate-200 p-3 text-left hover:border-blue-400">
            <div className="flex items-start justify-between gap-2"><b className="text-slate-900">{c.name}</b><IntentTag intent={c.main_intent} /></div>
            <div className="mt-1 flex gap-3 text-xs text-slate-600"><span>{c.size} keywords</span><span>{fmtNum(c.total_volume) ?? "n/a"} / mo</span><span>KD {c.avg_difficulty ?? "n/a"}</span></div>
            <div className="mt-2"><Bar value={c.total_volume ?? 0} max={maxVol} /></div>
            <div className="mt-2 text-xs text-slate-500">{(open === c.id ? c.keywords : c.keywords.slice(0, 4)).join(" · ")}{open !== c.id && c.keywords.length > 4 && ` +${c.keywords.length - 4} more`}</div>
          </button>
        ))}
      </div>
    </Card>
  );
}

function TopicalMap({ o }: { o: Explorer }) {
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

function SimpleTable<T extends Record<string, unknown>>({ rows, file, empty, note }: { rows: T[]; file: string; empty: string; note: string }) {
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
