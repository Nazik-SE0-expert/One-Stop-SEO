"use client";

import { useEffect, useState } from "react";
import { AgentResult, Project, api } from "@/lib/api";
import { DataLabel, Empty, ErrorText } from "../ui";
import { fmtDate, useData } from "../tabs/common";
import AiSearch from "../keywords/AiSearch";
import BriefPanel from "../keywords/BriefPanel";
import ClusterBoard from "../keywords/ClusterBoard";
import KeywordTable from "../keywords/KeywordTable";
import { History, Lists } from "../keywords/Lists";
import Opportunity from "../keywords/Opportunity";
import Overview from "../keywords/Overview";
import ResearchTools, { Tool } from "../keywords/ResearchTools";
import SearchForm, { Sources } from "../keywords/SearchForm";
import { KeywordList } from "../keywords/legacy";
import RelevancePanel from "../keywords/Relevance";
import { DEFAULT_WEIGHTS, Explorer, Weights } from "../keywords/types";
import { SavedApi, useSaved } from "../keywords/useSaved";

export type { Explorer, KwRow } from "../keywords/types";

const TABS = [["overview", "Overview"], ["keywords", "Keywords"], ["ai", "AI Search"], ["clusters", "Clusters"], ["opportunity", "Opportunities"],
  ["tools", "Research tools"], ["lists", "Lists"], ["history", "History"]] as const;
type Tab = typeof TABS[number][0];

/** Keyword Research: search configuration, then the research in tabs. Every figure carries its source; anything
 * without a source is shown as unavailable. */
export default function KeywordExplorer({ project }: { project: Project; variant?: "full" | "local" }) {
  const results = useData<AgentResult<Explorer>[]>(`/api/projects/${project.id}/results?result_type=keyword_explorer`);
  const [pick, setPick] = useState<number | null>(null);
  const [sources, setSources] = useState<Sources | null>(null);
  const saved = useSaved(project.id);
  useEffect(() => { api.get<Sources>(`/api/projects/${project.id}/keyword-research/data-sources`).then(setSources).catch(() => setSources(null)); }, [project.id]);

  const list = results.data ?? [];
  const current = list.find((r) => r.id === pick) ?? list[0];
  return (
    <div className="space-y-5">
      <SearchForm project={project} sources={sources} compact={Boolean(current)} onDone={() => { setPick(null); results.reload(); }} />
      <ErrorText error={results.error} />
      {!results.data ? <div className="space-y-3"><div className="skeleton h-24" /><div className="skeleton h-64" /></div>
        : !current ? <Empty>Enter a keyword and a country, then click <b>Research keywords</b>. You get an overview, a filterable keyword table, AI search ideas,
          clusters with content briefs, opportunity scores and research tools. Every number shows where it came from.</Empty>
          : <Studio key={current.id} r={current} list={list} onOpen={setPick} saved={saved} project={project} sources={sources} />}
    </div>
  );
}

function Studio({ r, list, onOpen, saved, project, sources }: { r: AgentResult<Explorer>; list: AgentResult<Explorer>[]; onOpen: (id: number) => void; saved: SavedApi; project: Project; sources: Sources | null }) {
  const o = r.output;
  const [tab, setTab] = useState<Tab>("overview");
  const [tool, setTool] = useState<Tool>("questions");
  const [serpKw, setSerpKw] = useState("");
  const [serp, setSerp] = useState<Record<string, string[] | null>>({});
  const [brief, setBrief] = useState<{ keyword?: string; clusterId?: number } | null>(null);
  const [bandFilter, setBandFilter] = useState<string | undefined>(undefined);
  const [view, setView] = useState<"table" | "lists">("table");
  const wKey = `kw-weights-${project.id}`;
  const [weights, setWeightsState] = useState<Weights>(DEFAULT_WEIGHTS);
  useEffect(() => { Promise.resolve().then(() => { try { const w = JSON.parse(localStorage.getItem(wKey) ?? "null"); if (w) setWeightsState({ ...DEFAULT_WEIGHTS, ...w }); } catch { /* default weights */ } }); }, [wKey]);
  const setWeights = (w: Weights) => { setWeightsState(w); localStorage.setItem(wKey, JSON.stringify(w)); };
  const openSerp = (k: string) => { setSerpKw(k); setTool("serp"); setTab("tools"); };
  const conversational = o.rows.filter((x) => x.question || x.words >= 6);
  const traditional = o.rows.filter((x) => !(x.question || x.words >= 6));
  const counts: Partial<Record<Tab, number>> = { keywords: o.rows.length, clusters: o.clusters.length, lists: saved.items.length, history: list.length };

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center gap-x-3 gap-y-1 text-sm text-slate-600">
        <h2 className="text-lg font-semibold text-slate-900">“{o.seed}”</h2>
        <span className="rounded-full bg-violet-50 px-2.5 py-0.5 font-medium text-violet-800">📍 {o.locations.length ? `${o.locations.join(", ")}, ` : ""}{o.country}</span>
        <span>{o.language} · {o.search_engine === "bing" ? "Bing" : "Google"}{o.device && o.device !== "all" ? ` · ${o.device}` : ""}{o.depth ? ` · ${o.depth}` : ""}</span>
        {o.domain && <span>· site <b>{o.domain}</b></span>}
        <span className="text-slate-500">· {fmtDate(o.generated_at)}</span>
        <DataLabel label={r.data_label} />
        {list.length > 1 && <select className="ml-auto max-w-60 rounded-md border border-slate-300 bg-white px-2 py-1 text-sm" value={r.id} onChange={(e) => onOpen(Number(e.target.value))} aria-label="Open an earlier research session">
          {list.map((x) => <option key={x.id} value={x.id}>{x.output.seed} · {fmtDate(x.created_at)}</option>)}</select>}
      </div>
      {(o.errors.length > 0 || (o.notes?.length ?? 0) > 0) && (
        <details className="rounded-lg border border-amber-200 bg-amber-50 px-3 py-2 text-sm text-amber-900">
          <summary className="cursor-pointer">{o.errors.length ? `${o.errors.length} data source problem${o.errors.length > 1 ? "s" : ""}: some figures are unavailable` : "Notes about this research"}</summary>
          <ul className="mt-1 list-disc pl-5">{[...o.errors, ...(o.notes ?? [])].map((e, i) => <li key={i}>{e}</li>)}</ul></details>)}
      {o.relevance && <RelevancePanel rel={o.relevance} seed={o.seed} onChangeSearch={() => window.scrollTo({ top: 0, behavior: "smooth" })} />}
      {o.mode !== "provider" && (
        <p className="rounded-lg border border-slate-200 bg-white px-3 py-2 text-sm text-slate-600">
          <b className="text-slate-900">Search volume, CPC and competition are unavailable</b> in this run: no keyword data source was connected. Keyword ideas are real search suggestions; difficulty is our estimate from live results (marked <i>est.</i>).
          {" "}<a href="/settings#connections" className="font-medium text-violet-700 underline">Connect Google Ads (free)</a> for verified volumes.</p>)}

      <nav className="-mx-1 flex gap-1 overflow-x-auto border-b border-slate-200 px-1" aria-label="Keyword research sections">
        {TABS.map(([k, l]) => (
          <button key={k} onClick={() => setTab(k)} aria-current={tab === k}
            className={`-mb-px flex shrink-0 items-center gap-1.5 border-b-2 px-3 py-2.5 text-sm font-medium ${tab === k ? "border-violet-600 text-violet-800" : "border-transparent text-slate-600 hover:text-slate-900"}`}>
            {l}{counts[k] !== undefined && <span className={`rounded-full px-1.5 text-[11px] ${tab === k ? "bg-violet-100" : "bg-slate-100 text-slate-500"}`}>{counts[k]}</span>}</button>))}
      </nav>

      <div className="anim-page" key={tab}>
        {tab === "overview" && <Overview o={o} onOpen={(t) => setTab(t as Tab)} />}
        {tab === "keywords" && <>
          <div className="mb-3 inline-flex rounded-lg border border-slate-300 p-0.5 text-sm">
            <button onClick={() => setView("table")} className={`rounded-md px-3 py-1 font-medium ${view === "table" ? "bg-slate-900 text-white" : "text-slate-600"}`}>Table</button>
            <button onClick={() => setView("lists")} className={`rounded-md px-3 py-1 font-medium ${view === "lists" ? "bg-slate-900 text-white" : "text-slate-600"}`}>Simple lists</button>
          </div>
          {view === "table"
            ? <KeywordTable key={bandFilter ?? "all"} o={o} resultId={r.id} projectId={project.id} saved={saved} weights={weights} serp={serp} onSerp={openSerp} onBrief={(k) => setBrief({ keyword: k })} initialBand={bandFilter} />
            : <div className="space-y-4">
                <KeywordList title="Traditional Search Keywords" rows={traditional} selected={saved} domain={o.domain} projectId={project.id} desc="Keywords people type into search engines such as Google and Bing." />
                <KeywordList title="Conversational Keywords" rows={conversational} selected={saved} domain={o.domain} projectId={project.id} desc="Questions and longer phrases, the way people ask AI assistants. See the AI Search tab for more." />
              </div>}
        </>}
        {tab === "ai" && <AiSearch o={o} saved={saved} sourcesAi={Boolean(sources?.ai)} projectId={project.id} />}
        {tab === "clusters" && <ClusterBoard o={o} resultId={r.id} projectId={project.id} onBrief={(id) => setBrief({ clusterId: id })} />}
        {tab === "opportunity" && <Opportunity o={o} weights={weights} setWeights={setWeights} onOpenTable={(b) => { setBandFilter(b); setView("table"); setTab("keywords"); }} />}
        {tab === "tools" && <ResearchTools o={o} projectId={project.id} saved={saved} sources={sources} tool={tool} setTool={setTool} serpKeyword={serpKw}
          onSerpData={(k, f) => setSerp((s) => ({ ...s, [k]: f }))} />}
        {tab === "lists" && <Lists projectId={project.id} saved={saved} />}
        {tab === "history" && <History list={list} current={r.id} onOpen={onOpen} projectId={project.id} />}
      </div>
      <details className="text-xs text-slate-500"><summary className="cursor-pointer">How each figure is produced</summary>
        <ul className="mt-1 list-disc pl-5">{Object.entries(o.labels).map(([k, v]) => <li key={k}><b>{k}</b>: {v}</li>)}</ul></details>
      {brief && <BriefPanel projectId={project.id} resultId={r.id} target={brief} onClose={() => setBrief(null)} />}
    </div>
  );
}
