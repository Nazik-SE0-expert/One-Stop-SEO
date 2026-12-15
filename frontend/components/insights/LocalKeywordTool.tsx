"use client";

import Link from "next/link";
import { ReactNode, useMemo, useState } from "react";
import { AgentResult, Project, keywordFrom } from "@/lib/api";
import { Card, DataLabel, Empty, ErrorText, Field, inputCls } from "../ui";
import { RunWorkflow, fmtDate, lines, useData } from "../tabs/common";
import { Chip, Gauge, IntentIcon, Kpi, SearchBox, downloadCsv, kdColor, oppColor, shortNum } from "./shared";

type Breakdown = Record<"demand" | "commercial_intent" | "business_relevance" | "competition" | "local_relevance" | "lead_potential", number | null>;
type LRow = {
  keyword: string; sources: string[]; autocomplete_rank: number | null; volume: number | null; difficulty: number | null; cpc: number | null;
  intent: string; intent_label: string; words: number; question: boolean; local: boolean; conversational: boolean;
  list: "traditional" | "ai_search"; score: number | null; breakdown: Breakdown; weight_used: number; cluster?: string;
};
type Post = { type: string; title: string; keyword: string; outline: string; cta: string; source: string };
type Result = {
  seed: string; category: string; city: string; areas: string[]; country: string; language: string; website: string; competitor_inputs: string[]; mode: string;
  generated_at: string; steps: Record<string, string>; errors: string[];
  summary: { keywords: number; traditional: number; ai_search: number; local: number; questions: number; with_volume: number; with_demand_signal: number; autocomplete: number; competitor_gaps: number; avg_score: number; intents: Record<string, number> };
  business: { category: string; services: string[]; terms: string[]; pages: { url: string; title: string; h1: string[]; h2: string[]; word_count: number }[] };
  rows: LRow[]; clusters: { id: number; name: string; keywords: string[]; size: number; main_intent: string | null }[];
  competitor_analysis: {
    competitors: { url: string; domain?: string; title?: string; word_count?: number; headings?: string[]; schema?: string[]; faq_questions?: number; error?: string }[];
    topic_gaps: { phrase: string; competitors: string[]; count: number }[]; keywords_they_cover: { keyword: string; competitors: string[] }[];
  };
  nlp: { entities: { name: string; mentions?: number | null; source?: string; type?: string }[]; entities_source: string; related_terms: { term: string; in_keywords: number | null; pages: number | null; source?: string }[]; questions: string[] };
  report: { primary_keyword: string | null; secondary_keywords: string[]; nlp_terms: string[]; entities: string[]; locations: string[]; gbp_posts: Post[] };
  scoring: { name: string; weights: Record<string, number>; components: Record<string, string> };
  labels: Record<string, string>;
};

const MODES = [
  ["full", "Full keyword research", "Everything below"],
  ["local", "Local keyword research", "City, area and near-me keywords"],
  ["competitor", "Competitor keyword gaps", "What competitor sites cover that yours doesn't"],
  ["nlp", "NLP & semantic analysis", "Entities, related terms, questions, clusters"],
] as const;
const COMPONENT_LABEL: Record<string, string> = {
  demand: "Search demand", commercial_intent: "Commercial intent", business_relevance: "Business relevance",
  competition: "Competition opportunity", local_relevance: "Local relevance", lead_potential: "Lead potential",
};
const SOURCE_TAG: Record<string, [string, string]> = {
  "google autocomplete": ["Google", "bg-blue-50 text-blue-700"], "local pattern": ["pattern", "bg-slate-100 text-slate-600"],
  "ai-search template": ["template", "bg-slate-100 text-slate-600"], ai: ["AI", "bg-purple-50 text-purple-700"],
  "ai (conversational)": ["AI", "bg-purple-50 text-purple-700"], "competitor gap": ["competitor", "bg-amber-50 text-amber-700"], seed: ["seed", "bg-slate-100 text-slate-600"],
};

function useSelected(projectId: number) {
  const key = `lk-selected-${projectId}`;
  const [items, setItems] = useState<{ keyword: string; score: number | null; list: string }[]>(() => {
    try { return JSON.parse(localStorage.getItem(key) ?? "[]"); } catch { return []; }
  });
  const save = (n: typeof items) => { setItems(n); localStorage.setItem(key, JSON.stringify(n)); };
  const has = (k: string) => items.some((x) => x.keyword === k);
  return {
    items, has, clear: () => save([]), remove: (k: string) => save(items.filter((x) => x.keyword !== k)),
    toggle: (r: LRow) => save(has(r.keyword) ? items.filter((x) => x.keyword !== r.keyword) : [...items, { keyword: r.keyword, score: r.score, list: r.list }]),
  };
}
type Sel = ReturnType<typeof useSelected>;

export default function LocalKeywordTool({ project }: { project: Project }) {
  const results = useData<AgentResult<Result>[]>(`/api/projects/${project.id}/results?result_type=local_keyword_research`);
  const [category, setCategory] = useState(project.niche || "");
  const [seed, setSeed] = useState(keywordFrom(project.main_keyword));
  const [city, setCity] = useState("");
  const [areas, setAreas] = useState("");
  const [country, setCountry] = useState(project.target_country || "");
  const [website, setWebsite] = useState(project.website_url || "");
  const [competitors, setCompetitors] = useState("");
  const [mode, setMode] = useState<string>("full");
  const [pick, setPick] = useState<number | null>(null);
  const sel = useSelected(project.id);
  const list = results.data ?? [];
  const current = list.find((r) => r.id === pick) ?? list[0];

  return (
    <div className="grid items-start gap-6 lg:grid-cols-[320px_minmax(0,1fr)]">
      <aside className="space-y-4 lg:sticky lg:top-20">
        <section className="overflow-hidden rounded-xl border border-slate-200 bg-white shadow-sm">
          <h2 className="border-b border-slate-200 bg-slate-50 px-4 py-3 text-sm font-semibold text-slate-900">Keyword research input</h2>
          <div className="space-y-3 p-4">
            <Field label="Business category"><input className={inputCls} value={category} onChange={(e) => setCategory(e.target.value)} placeholder="e.g. Carpenter" /></Field>
            <Field label="Seed keyword"><input className={inputCls} value={seed} onChange={(e) => setSeed(e.target.value)} placeholder="e.g. carpenter" /></Field>
            <div className="grid grid-cols-2 gap-2">
              <Field label="Target city"><input className={inputCls} value={city} onChange={(e) => setCity(e.target.value)} placeholder="Dubai" /></Field>
              <Field label="Country"><input className={inputCls} value={country} onChange={(e) => setCountry(e.target.value)} placeholder="UAE" /></Field>
            </div>
            <Field label="Neighbourhoods / service areas" hint="Comma-separated"><input className={inputCls} value={areas} onChange={(e) => setAreas(e.target.value)} placeholder="Dubai Marina, JLT, Jumeirah" /></Field>
            <Field label="Business website (optional)"><input className={inputCls} value={website} onChange={(e) => setWebsite(e.target.value)} placeholder="https://yoursite.com" /></Field>
            <Field label="Competitor websites (optional)" hint="One per line or comma-separated, up to 5"><textarea className={inputCls} rows={2} value={competitors} onChange={(e) => setCompetitors(e.target.value)} placeholder="https://rival1.com" /></Field>
            <fieldset>
              <legend className="mb-1 text-sm font-medium text-slate-700">Research mode</legend>
              <div className="space-y-1">
                {MODES.map(([k, l, d]) => (
                  <label key={k} className={`flex cursor-pointer items-start gap-2 rounded-md border px-2.5 py-1.5 text-sm ${mode === k ? "border-blue-600 bg-blue-50" : "border-slate-200 hover:bg-slate-50"}`}>
                    <input type="radio" name="lk-mode" className="mt-1" checked={mode === k} onChange={() => setMode(k)} />
                    <span><b className="font-medium">{l}</b><span className="block text-xs text-slate-500">{d}</span></span>
                  </label>))}
              </div>
            </fieldset>
            {mode === "competitor" && !competitors.trim() && <p className="text-xs text-amber-700">Add at least one competitor website for gap analysis.</p>}
            <RunWorkflow projectId={project.id} workflow="local_keyword_research" label="Get Keywords"
              disabled={!seed.trim() || (mode === "competitor" && !competitors.trim())}
              inputs={() => ({ seed: seed.trim(), category, city, areas: lines(areas), country, website: website.trim(), competitors: lines(competitors), mode })}
              onDone={() => { setPick(null); results.reload(); }} />
            <p className="text-[11px] text-slate-500">Free sources: Google Autocomplete and your/competitor pages. Search volume only if DataForSEO is set; AI ideas only if an AI model (free local Ollama works) is set.</p>
          </div>
        </section>
        <SelectedPanel project={project} sel={sel} />
      </aside>

      <div className="min-w-0 space-y-4">
        <ErrorText error={results.error} />
        {list.length > 1 && (
          <div className="flex flex-wrap items-center gap-2 text-sm text-slate-600">Previous research:
            <select className="max-w-full rounded-md border border-slate-300 bg-white px-2 py-1" value={current?.id} onChange={(e) => setPick(Number(e.target.value))}>
              {list.map((r) => <option key={r.id} value={r.id}>{r.output.seed} · {r.output.city || r.output.country} · {r.output.mode} · {fmtDate(r.created_at)}</option>)}
            </select>
          </div>)}
        {!current ? (results.data && <Empty>Fill in your business category, seed keyword and city, then click <b>Get Keywords</b>. You get traditional local keywords, AI-search questions, a score for each keyword and a final report.</Empty>)
          : <ResultView key={current.id} r={current} sel={sel} />}
      </div>
    </div>
  );
}

function SelectedPanel({ project, sel }: { project: Project; sel: Sel }) {
  const [copied, setCopied] = useState(false);
  return (
    <section className="overflow-hidden rounded-xl border border-slate-200 bg-white shadow-sm">
      <h2 className="flex items-center justify-between border-b border-slate-200 bg-slate-50 px-4 py-3 text-sm font-semibold text-slate-900">
        Selected keywords {sel.items.length > 0 && <span className="rounded-full bg-blue-600 px-2 text-xs text-white">{sel.items.length}</span>}</h2>
      {!sel.items.length ? <p className="p-4 text-center text-sm text-slate-500">No keywords selected. Click <b>+</b> to add.</p> : (
        <div className="p-3">
          <ul className="max-h-64 space-y-1 overflow-y-auto">{sel.items.map((k) => (
            <li key={k.keyword} className="flex items-center justify-between gap-2 rounded-md px-2 py-1 text-sm hover:bg-slate-50">
              <span className="min-w-0 truncate" title={k.keyword}>{k.keyword}</span>
              <span className="flex shrink-0 items-center gap-2 text-xs text-slate-500">{k.score ?? "n/a"}
                <button onClick={() => sel.remove(k.keyword)} className="text-slate-400 hover:text-red-600" aria-label={`Remove ${k.keyword}`}>✕</button></span>
            </li>))}</ul>
          <div className="mt-3 grid grid-cols-2 gap-2 text-xs">
            <button className="rounded-md border border-slate-300 px-2 py-1.5 font-medium hover:bg-slate-50" onClick={() => downloadCsv(`local-keywords-selected-${project.id}.csv`, sel.items)}>Export CSV</button>
            <button className="rounded-md border border-slate-300 px-2 py-1.5 font-medium hover:bg-slate-50" onClick={() => { navigator.clipboard?.writeText(sel.items.map((k) => k.keyword).join("\n")); setCopied(true); setTimeout(() => setCopied(false), 1500); }}>{copied ? "Copied ✓" : "Copy list"}</button>
            <Link className="rounded-md bg-blue-700 px-2 py-1.5 text-center font-medium text-white hover:bg-blue-800" href={`/local-grid?project=${project.id}&keyword=${encodeURIComponent(sel.items[0].keyword)}`}>Get rankings (grid)</Link>
            <button className="rounded-md border border-slate-300 px-2 py-1.5 font-medium text-slate-600 hover:bg-slate-50" onClick={sel.clear}>Clear</button>
          </div>
        </div>)}
    </section>
  );
}

function ResultView({ r, sel }: { r: AgentResult<Result>; sel: Sel }) {
  const o = r.output;
  const s = o.summary;
  const [tab, setTab] = useState<"keywords" | "report" | "competitors" | "nlp" | "score">(o.mode === "competitor" ? "competitors" : o.mode === "nlp" ? "nlp" : "keywords");
  const exportJson = () => {
    const a = document.createElement("a");
    a.href = URL.createObjectURL(new Blob([JSON.stringify(o, null, 2)], { type: "application/json" }));
    a.download = `local-keyword-research-${o.seed.replace(/\W+/g, "-")}.json`;
    a.click();
  };
  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex flex-wrap items-center gap-2 text-sm text-slate-600">
          <b className="text-slate-900">“{o.seed}”</b> · {o.category && <>{o.category} · </>}{[o.city, ...o.areas].filter(Boolean).join(", ") || o.country} · {MODES.find((m) => m[0] === o.mode)?.[1]} · {fmtDate(o.generated_at)} <DataLabel label={r.data_label} />
        </div>
        <div className="flex gap-2">
          <button className="rounded-md border border-slate-300 bg-white px-2.5 py-1.5 text-xs font-medium hover:bg-slate-50" onClick={() => downloadCsv(`local-keywords-${o.seed}.csv`, o.rows.map(csvRow))}>Export CSV</button>
          <button className="rounded-md border border-slate-300 bg-white px-2.5 py-1.5 text-xs font-medium hover:bg-slate-50" onClick={exportJson}>Export JSON</button>
        </div>
      </div>
      <div className="flex flex-wrap gap-1.5 text-xs">
        {Object.entries(o.steps).map(([k, v]) => {
          const bad = /fail|not configured|no provider|no website/.test(v);
          return <span key={k} className={`rounded-full border px-2.5 py-1 ${bad ? "border-slate-200 bg-slate-50 text-slate-500" : "border-green-200 bg-green-50 text-green-800"}`} title={v}>{bad ? "○" : "✓"} {k.replace(/_/g, " ")}: {v}</span>;
        })}
      </div>
      {o.errors.length > 0 && <details className="rounded-md bg-amber-50 p-3 text-sm text-amber-900"><summary>{o.errors.length} source warning(s)</summary><ul className="mt-1 list-disc pl-5">{o.errors.map((e, i) => <li key={i}>{e}</li>)}</ul></details>}

      <div className="grid grid-cols-2 gap-3 md:grid-cols-3 xl:grid-cols-6">
        <Kpi label="Keywords" value={s.keywords} hint={`${s.autocomplete} from Google`} />
        <Kpi label="Traditional" value={s.traditional} />
        <Kpi label="AI search" value={s.ai_search} hint={`${s.questions} questions`} />
        <Kpi label="Local" value={s.local} tone="green" />
        <Kpi label="Avg score" value={s.avg_score} tone="blue" hint={s.with_volume ? `${s.with_volume} with volume` : "no volume data"} />
        <Kpi label="Competitor gaps" value={o.competitor_inputs?.length ? s.competitor_gaps : null} hint={o.competitor_inputs?.length ? "topics they cover" : "add competitors"} />
      </div>

      <div className="flex flex-wrap gap-1 border-b border-slate-200">
        {([["keywords", "Keywords"], ["report", "Final report"], ["competitors", `Competitor gaps (${s.competitor_gaps})`], ["nlp", "NLP & clusters"], ["score", "How the score works"]] as const).map(([k, l]) => (
          <button key={k} onClick={() => setTab(k)} className={`-mb-px border-b-2 px-3 py-2 text-sm font-medium ${tab === k ? "border-blue-600 text-blue-700" : "border-transparent text-slate-600 hover:text-slate-900"}`}>{l}</button>))}
      </div>
      {tab === "keywords" && <Keywords o={o} sel={sel} />}
      {tab === "report" && <Report o={o} />}
      {tab === "competitors" && <Competitors o={o} />}
      {tab === "nlp" && <Nlp o={o} />}
      {tab === "score" && <ScoreHelp o={o} />}
    </div>
  );
}

function csvRow(r: LRow) {
  return { keyword: r.keyword, list: r.list, score: r.score, intent: r.intent, intent_source: r.intent_label, local: r.local, question: r.question,
    volume: r.volume, difficulty: r.difficulty, cpc: r.cpc, google_autocomplete_position: r.autocomplete_rank === null ? null : r.autocomplete_rank + 1,
    ...Object.fromEntries(Object.entries(r.breakdown).map(([k, v]) => [`score_${k}`, v])), weight_used_pct: r.weight_used, sources: r.sources.join(" "), cluster: r.cluster ?? "" };
}

function Keywords({ o, sel }: { o: Result; sel: Sel }) {
  const [q, setQ] = useState("");
  const [intents, setIntents] = useState<string[]>([]);
  const [localOnly, setLocalOnly] = useState(false);
  const [googleOnly, setGoogleOnly] = useState(false);
  const [onTopic, setOnTopic] = useState(true);
  const [sort, setSort] = useState<"score" | "demand" | "az">("score");
  const rows = useMemo(() => {
    const f = o.rows.filter((r) => (!q || r.keyword.includes(q.toLowerCase())) && (!intents.length || intents.includes(r.intent))
      && (!localOnly || r.local) && (!googleOnly || r.sources.includes("google autocomplete"))
      && (!onTopic || r.breakdown.business_relevance === null || r.breakdown.business_relevance >= 50));
    return f.sort((a, b) => sort === "az" ? a.keyword.localeCompare(b.keyword)
      : sort === "demand" ? (b.breakdown.demand ?? -1) - (a.breakdown.demand ?? -1) : (b.score ?? -1) - (a.score ?? -1));
  }, [o.rows, q, intents, localOnly, googleOnly, onTopic, sort]);
  const hidden = onTopic ? o.rows.filter((r) => r.breakdown.business_relevance !== null && r.breakdown.business_relevance < 50).length : 0;
  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center gap-2">
        <SearchBox value={q} onChange={setQ} placeholder="Filter keywords..." />
        <select className="rounded-md border border-slate-300 bg-white px-2 py-2 text-sm" value={sort} onChange={(e) => setSort(e.target.value as typeof sort)}>
          <option value="score">Sort: score</option><option value="demand">Sort: demand</option><option value="az">Sort: A-Z</option>
        </select>
        {["transactional", "commercial", "informational", "navigational"].map((i) => <Chip key={i} active={intents.includes(i)} onClick={() => setIntents(intents.includes(i) ? intents.filter((x) => x !== i) : [...intents, i])}>{i}</Chip>)}
        <Chip active={localOnly} onClick={() => setLocalOnly(!localOnly)}>Local only</Chip>
        <Chip active={googleOnly} onClick={() => setGoogleOnly(!googleOnly)}>Suggested by Google only</Chip>
        <Chip active={onTopic} onClick={() => setOnTopic(!onTopic)}>On-topic only{hidden ? ` (${hidden} hidden)` : ""}</Chip>
      </div>
      <KwList title="Traditional Search Keywords" desc="Local keywords for Google, Bing and Google Maps: services with your city, areas and near me."
        rows={rows.filter((r) => r.list === "traditional")} sel={sel} />
      <KwList title="AI Search Keywords" desc="Longer, conversational questions people ask ChatGPT, Gemini or Google AI Overviews."
        rows={rows.filter((r) => r.list === "ai_search")} sel={sel} />
    </div>
  );
}

function KwList({ title, desc, rows, sel }: { title: string; desc: string; rows: LRow[]; sel: Sel }) {
  const [limit, setLimit] = useState(25);
  const [open, setOpen] = useState<string | null>(null);
  const cols = "grid grid-cols-[2.25rem_minmax(0,1fr)_auto] items-center gap-3 sm:grid-cols-[2.25rem_minmax(0,1fr)_3.5rem_3.5rem_3.5rem_2.5rem]";
  return (
    <section className="rounded-xl border border-slate-200 bg-white shadow-sm">
      <div className="p-4 pb-2"><h2 className="text-lg font-semibold text-slate-900">{title} <span className="text-sm font-normal text-slate-500">({rows.length})</span></h2><p className="text-sm text-slate-600">{desc}</p></div>
      {!rows.length ? <p className="px-4 pb-4 text-sm text-slate-500">No keywords match.</p> : <>
        <div className={`${cols} border-y border-slate-200 bg-slate-50 px-4 py-2 text-[11px] font-semibold uppercase tracking-wide text-slate-500`}>
          <span>Intent</span><span>Keyword</span>
          <span className="hidden text-center sm:block" title="Search volume, or Google Autocomplete position when there is no volume">Demand</span>
          <span className="hidden text-center sm:block" title="Keyword difficulty (provider only)">Difficulty</span>
          <span className="hidden text-center sm:block">Score</span><span className="sm:hidden" /><span className="hidden sm:block" />
        </div>
        <ul>{rows.slice(0, limit).map((k) => {
          const on = sel.has(k.keyword);
          const dem = k.breakdown.demand;
          const gauges = <>
            <Gauge fill={k.volume !== null ? Math.log10(k.volume + 1) / 4 : dem !== null ? dem / 100 : null}
              text={k.volume !== null ? shortNum(k.volume) : k.autocomplete_rank !== null ? `G#${k.autocomplete_rank + 1}` : ""} color="#16a34a"
              title={k.volume !== null ? `${k.volume.toLocaleString()} searches/month (provider)` : k.autocomplete_rank !== null ? `Google Autocomplete suggestion #${k.autocomplete_rank + 1}: relative demand signal, not a search volume` : "No demand data"} />
            <Gauge fill={k.difficulty === null ? null : k.difficulty / 100} text={k.difficulty === null ? "" : String(Math.round(k.difficulty))} color={kdColor(k.difficulty ?? 0)} title="Keyword difficulty (provider)" />
            <Gauge fill={k.score === null ? null : k.score / 100} text={k.score === null ? "" : String(Math.round(k.score))} color={oppColor(k.score ?? 0)} title={`Local Keyword Score (rule-based, uses ${k.weight_used}% of the weights)`} />
          </>;
          return (
            <li key={k.keyword} className={`border-b border-slate-100 last:border-0 ${on ? "bg-blue-50/50" : ""}`}>
              <div className={`${cols} px-4 py-2.5`}>
                <IntentIcon intent={k.intent} label={k.intent_label} />
                <div className="min-w-0">
                  <button onClick={() => setOpen(open === k.keyword ? null : k.keyword)} className="text-left font-medium text-slate-900 underline decoration-slate-400 decoration-dotted underline-offset-4 hover:text-blue-700">{k.keyword}</button>
                  <div className="mt-0.5 flex flex-wrap gap-1">
                    {k.sources.map((src) => { const t = SOURCE_TAG[src] ?? [src, "bg-slate-100 text-slate-600"]; return <span key={src} className={`rounded px-1 text-[10px] ${t[1]}`}>{t[0]}</span>; })}
                    {k.local && <span className="rounded bg-emerald-50 px-1 text-[10px] text-emerald-700">local</span>}
                  </div>
                  <div className="mt-1.5 flex gap-2 sm:hidden">{gauges}</div>
                </div>
                <span className="hidden sm:contents">{gauges}</span>
                <button onClick={() => sel.toggle(k)} aria-label={on ? `Remove ${k.keyword}` : `Add ${k.keyword}`} title={on ? "Remove from selected" : "Add to selected keywords"}
                  className={`grid h-9 w-9 place-items-center rounded-md text-lg font-semibold text-white ${on ? "bg-green-600 hover:bg-red-600" : "bg-slate-800 hover:bg-blue-700"}`}>{on ? "✓" : "+"}</button>
              </div>
              {open === k.keyword && <ScoreBreakdown k={k} />}
            </li>);
        })}</ul>
        {rows.length > limit && <button className="w-full border-t border-slate-200 py-2.5 text-sm font-medium text-blue-700 hover:bg-slate-50" onClick={() => setLimit(limit + 25)}>Show more ({rows.length - limit} left)</button>}
      </>}
    </section>
  );
}

function ScoreBreakdown({ k }: { k: LRow }) {
  return (
    <div className="mx-4 mb-3 grid gap-4 rounded-lg bg-slate-50 p-3 text-sm md:grid-cols-[1.4fr_1fr]">
      <div className="space-y-1.5">
        <div className="text-xs font-semibold uppercase text-slate-500">Score breakdown</div>
        {Object.entries(k.breakdown).map(([c, v]) => (
          <div key={c} className="grid grid-cols-[9.5rem_1fr_2.5rem] items-center gap-2 text-xs">
            <span className="text-slate-600">{COMPONENT_LABEL[c]}</span>
            <div className="h-2 rounded bg-slate-200">{v !== null && <div className="h-2 rounded bg-blue-500" style={{ width: `${v}%` }} />}</div>
            <span className="text-right tabular-nums">{v === null ? <i className="text-slate-400">n/a</i> : Math.round(v)}</span>
          </div>))}
        <p className="text-[11px] text-slate-500">Search demand 0 = no evidence anyone searches it (not suggested by Google, no volume data). Components marked n/a (difficulty without a data provider) are left out; the score uses {k.weight_used}% of the weights, rescaled to 100.</p>
      </div>
      <div className="space-y-1 text-xs text-slate-600">
        <div><b>Intent:</b> {k.intent} ({k.intent_label === "heuristic" ? "rule-based" : "provider"})</div>
        <div><b>Volume:</b> {k.volume?.toLocaleString() ?? "unavailable"} · <b>CPC:</b> {k.cpc !== null ? `$${k.cpc.toFixed(2)}` : "n/a"}</div>
        <div><b>Google Autocomplete:</b> {k.autocomplete_rank !== null ? `suggestion #${k.autocomplete_rank + 1}` : "not suggested"}</div>
        <div><b>Sources:</b> {k.sources.join(", ")}</div>
        {k.cluster && <div><b>Cluster:</b> {k.cluster}</div>}
      </div>
    </div>
  );
}

function Tags({ items, empty = "none" }: { items: ReactNode[]; empty?: string }) {
  return items.length ? <div className="flex flex-wrap gap-1.5">{items.map((x, i) => <span key={i} className="rounded-full bg-slate-100 px-2.5 py-1 text-sm text-slate-700">{x}</span>)}</div>
    : <p className="text-sm text-slate-400">{empty}</p>;
}

function Report({ o }: { o: Result }) {
  const rep = o.report;
  const [copied, setCopied] = useState<number | null>(null);
  return (
    <div className="space-y-4">
      <Card title={<span>Final keyword report <DataLabel label="heuristic" /></span>}>
        <div className="grid gap-5 md:grid-cols-2">
          <div>
            <div className="text-xs font-semibold uppercase text-slate-500">Primary keyword</div>
            <div className="mt-1 text-xl font-bold text-blue-800">{rep.primary_keyword ?? "—"}</div>
            <p className="text-xs text-slate-500">Highest-scoring buying-intent keyword, local where possible.</p>
          </div>
          <div><div className="mb-1 text-xs font-semibold uppercase text-slate-500">Secondary keywords</div><Tags items={rep.secondary_keywords} /></div>
          <div><div className="mb-1 text-xs font-semibold uppercase text-slate-500">NLP / semantic terms</div><Tags items={rep.nlp_terms} /></div>
          <div><div className="mb-1 text-xs font-semibold uppercase text-slate-500">Entities</div><Tags items={rep.entities} /></div>
          <div><div className="mb-1 text-xs font-semibold uppercase text-slate-500">Locations</div><Tags items={rep.locations} empty="no city or areas given" /></div>
          <div><div className="mb-1 text-xs font-semibold uppercase text-slate-500">Business terms (from your website)</div><Tags items={o.business.terms.slice(0, 15)} empty="no website analysed" /></div>
        </div>
      </Card>
      <Card title="Recommended Google Business Profile posts">
        <div className="grid gap-3 md:grid-cols-2">
          {rep.gbp_posts.map((p, i) => (
            <div key={i} className="rounded-lg border border-slate-200 p-3">
              <div className="flex items-center justify-between gap-2"><span className="rounded bg-blue-100 px-2 py-0.5 text-xs font-semibold text-blue-800">{p.type}</span>
                <span className="text-[11px] text-slate-400">{p.source}</span></div>
              <div className="mt-1.5 font-semibold text-slate-900">{p.title}</div>
              <p className="mt-1 text-sm text-slate-600">{p.outline}</p>
              <div className="mt-2 flex items-center justify-between text-xs"><span className="text-slate-500">Keyword: <b>{p.keyword}</b> · CTA: <b>{p.cta}</b></span>
                <button className="text-blue-700 hover:underline" onClick={() => { navigator.clipboard?.writeText(`${p.title}\n\n${p.outline}\n\nCTA: ${p.cta}`); setCopied(i); setTimeout(() => setCopied(null), 1500); }}>{copied === i ? "Copied ✓" : "Copy"}</button></div>
            </div>))}
          {!rep.gbp_posts.length && <Empty>No buying-intent keywords to build posts from.</Empty>}
        </div>
        <p className="mt-2 text-xs text-slate-500">Outlines only: add your real offers, prices and dates before posting. Nothing is posted automatically.</p>
      </Card>
    </div>
  );
}

function Competitors({ o }: { o: Result }) {
  const c = o.competitor_analysis;
  if (!c.competitors.length) return <Empty>No competitor websites were given. Add them under “Competitor websites” and run <b>Full</b> or <b>Competitor keyword gaps</b> mode.</Empty>;
  return (
    <div className="space-y-4">
      <Card title={<span>Competitor websites <DataLabel label="measured" /></span>}>
        <div className="overflow-x-auto"><table className="w-full min-w-[640px] text-sm">
          <thead className="border-b text-left text-xs uppercase text-slate-500"><tr><th className="py-2">Site</th><th className="text-right">Words</th><th className="text-right">Headings</th><th className="text-right">FAQ</th><th className="pl-3">Schema</th></tr></thead>
          <tbody>{c.competitors.map((x) => (
            <tr key={x.url} className="border-b border-slate-100 align-top">
              <td className="py-2 pr-2">{x.error ? <span className="text-red-600">{x.url}: {x.error}</span> : <details><summary className="cursor-pointer"><b>{x.domain}</b> <span className="text-slate-500">{x.title}</span></summary>
                <ul className="mt-1 list-disc pl-5 text-xs text-slate-600">{(x.headings ?? []).map((h, i) => <li key={i}>{h}</li>)}</ul></details>}</td>
              <td className="py-2 text-right tabular-nums">{x.word_count ?? "—"}</td><td className="py-2 text-right">{x.headings?.length ?? "—"}</td>
              <td className="py-2 text-right">{x.faq_questions ?? "—"}</td><td className="py-2 pl-3 text-xs">{(x.schema ?? []).join(", ") || "—"}</td>
            </tr>))}</tbody></table></div>
      </Card>
      <div className="grid gap-4 lg:grid-cols-2">
        <Card title={`Topics they cover, you don't (${c.topic_gaps.length})`} actions={<button className="text-xs text-blue-700" onClick={() => downloadCsv(`competitor-topic-gaps-${o.seed}.csv`, c.topic_gaps)}>CSV</button>}>
          {!c.topic_gaps.length ? <Empty>No gaps found{o.website ? "" : " (add your website to compare against it)"}.</Empty> : (
            <ul className="space-y-1 text-sm">{c.topic_gaps.slice(0, 40).map((g) => (
              <li key={g.phrase} className="flex items-center justify-between gap-2"><span>{g.phrase}</span><span className="text-xs text-slate-500">{g.competitors.join(", ")}</span></li>))}</ul>)}
          <p className="mt-2 text-xs text-slate-500">Phrases from competitor headings and text that don&apos;t appear on your crawled page (rule-based).</p>
        </Card>
        <Card title={`Your keywords they mention, you don't (${c.keywords_they_cover.length})`}>
          {!c.keywords_they_cover.length ? <Empty>None found.</Empty> : (
            <ul className="space-y-1 text-sm">{c.keywords_they_cover.slice(0, 40).map((g) => (
              <li key={g.keyword} className="flex items-center justify-between gap-2"><span>{g.keyword}</span><span className="text-xs text-slate-500">{g.competitors.join(", ")}</span></li>))}</ul>)}
        </Card>
      </div>
    </div>
  );
}

function Nlp({ o }: { o: Result }) {
  return (
    <div className="grid gap-4 lg:grid-cols-2">
      <Card title={<span>Entities <span className="text-xs font-normal text-slate-500">({o.nlp.entities_source})</span></span>}>
        <Tags items={o.nlp.entities.map((e) => <>{e.name}{e.mentions ? <span className="ml-1 text-xs text-slate-400">×{e.mentions}</span> : null}{e.source === "ai" ? <span className="ml-1 text-[10px] text-purple-600">AI</span> : null}</>)} empty="No entities: add your website or competitors." />
      </Card>
      <Card title="Related / semantic terms">
        <Tags items={o.nlp.related_terms.map((t) => <>{t.term}{t.source === "ai" ? <span className="ml-1 text-[10px] text-purple-600">AI</span> : null}</>)} />
      </Card>
      <Card title={`Questions (${o.nlp.questions.length})`}>
        {o.nlp.questions.length ? <ul className="ml-5 list-disc space-y-1 text-sm">{o.nlp.questions.map((q) => <li key={q}>{q}</li>)}</ul> : <Empty>No questions found.</Empty>}
      </Card>
      <Card title={`Topic clusters (${o.clusters.length})`}>
        {!o.clusters.length ? <Empty>Clusters are built in Full, Local and NLP modes.</Empty> : (
          <div className="space-y-2">{o.clusters.slice(0, 15).map((c) => (
            <div key={c.id} className="rounded-md border border-slate-200 p-2 text-sm"><b>{c.name}</b> <span className="text-xs text-slate-500">· {c.size} keywords{c.main_intent ? ` · ${c.main_intent}` : ""}</span>
              <div className="text-xs text-slate-500">{c.keywords.slice(0, 6).join(" · ")}{c.size > 6 ? ` +${c.size - 6}` : ""}</div></div>))}</div>)}
      </Card>
    </div>
  );
}

function ScoreHelp({ o }: { o: Result }) {
  return (
    <Card title={`${o.scoring.name}: our own transparent formula`}>
      <table className="w-full text-sm">
        <thead className="border-b text-left text-xs uppercase text-slate-500"><tr><th className="py-2">Component</th><th>Weight</th><th>How it is measured</th></tr></thead>
        <tbody>{Object.entries(o.scoring.weights).map(([k, w]) => (
          <tr key={k} className="border-b border-slate-100 align-top"><td className="py-2 pr-3 font-medium">{COMPONENT_LABEL[k]}</td><td className="pr-3">{w}%</td><td className="text-slate-600">{o.scoring.components[k]}</td></tr>))}</tbody>
      </table>
      <p className="mt-3 text-xs text-slate-500">Score = weighted average of the components that have data. Components without data (for example difficulty when no SEO data provider is connected) are left out, and each keyword shows what share of the weights it used. This is not Local Falcon&apos;s WYN formula, which is not public.</p>
      <ul className="mt-3 list-disc pl-5 text-xs text-slate-500">{Object.entries(o.labels).map(([k, v]) => <li key={k}><b>{k}</b>: {v}</li>)}</ul>
    </Card>
  );
}
