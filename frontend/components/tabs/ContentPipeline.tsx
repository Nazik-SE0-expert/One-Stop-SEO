"use client";

import { useEffect, useRef, useState } from "react";
import { AgentResult, Approval, api, keywordFrom, Project } from "@/lib/api";
import { Button, Card, DataLabel, Empty, ErrorText, Field, inputCls, Pill } from "../ui";
import { fmtDate, lines, useData } from "./common";

type SourceStatus = { source: string; provider: string; model: string; status: string; retrieved_at: string; note: string; label: string };
type LlmAnswer = { source: string; provider: string; model: string; retrieved_at: string; status: string; note: string; error: string;
  answer: string; sources: { url: string; title: string; domain: string }[] };
type TopPage = { rank: number | null; url: string; found_via: string; status: number | null; robots_allowed: boolean | null; error: string;
  title: string | null; h1: string[] | null; h2: string[] | null; word_count: number | null; content_type: string | null;
  faq_questions: string[] | null; unique_headings: string[] };
type Coverage = { topic: string; pages: number; variants: string[] };
type Research = {
  warnings?: string[];
  keyword: string; country: string; language: string; collected_at: string; question_asked: string;
  search_intent: { primary: string; secondary: string; evidence: string[] };
  ai_overview: { status: string; text?: string; cited_domains?: string[]; note?: string } | null;
  llm_answers: LlmAnswer[]; top_pages: TopPage[]; common_headings: Coverage[]; rare_topics: Coverage[];
  faqs: { question: string; source: string; label: string }[];
  entities: { status: string; note: string; items: { name: string; type: string; pages: number; avg_salience: number }[] };
  related_terms: { term: string; source: string; label: string }[];
  sources_status: SourceStatus[];
  fan_out?: { status: string; source: string; questions: string[]; suggestions: string[]; note: string; errors: string[] };
};
type Check = { status: string; name: string; detail: string; blocking: boolean; group?: string; basis?: string };
type Checks = { status: string; checks: Check[]; flagged_facts: { kind: string; value: string; found_in: string }[];
  facts_needed: string[]; can_approve: boolean; blocking?: string[]; keyword_density: number; word_count: number; note: string;
  content_score?: { score: number | null; note: string; parts: { name: string; weight: number; value: number; detail: string; missing?: string[] }[] } };

function ScorePanel({ s }: { s: NonNullable<Checks["content_score"]> }) {
  if (s.score === null) return (
    <div className="rounded border border-amber-200 bg-amber-50 p-3 text-sm text-amber-900"><b>Content score: not yet</b>
      <div className="text-xs">{s.note}</div></div>);
  const color = s.score >= 75 ? "text-green-700" : s.score >= 50 ? "text-amber-600" : "text-red-700";
  const bar = s.score >= 75 ? "bg-green-500" : s.score >= 50 ? "bg-amber-500" : "bg-red-500";
  return (
    <div className="rounded border border-slate-200 p-3">
      <div className="flex items-center gap-3">
        <div className={`text-4xl font-bold ${color}`}>{s.score}</div>
        <div className="text-sm"><div className="font-semibold">Content score <DataLabel label="heuristic" /></div>
          <div className="text-xs text-slate-500">{s.note}</div></div>
      </div>
      <div className="mt-2 h-2 rounded bg-slate-100"><div className={`h-2 rounded ${bar}`} style={{ width: `${s.score}%` }} /></div>
      <ul className="mt-3 space-y-2 text-xs">{s.parts.map((p) => (
        <li key={p.name}>
          <div className="flex justify-between"><b>{p.name}</b><span>{p.value}% · weight {p.weight}</span></div>
          <div className="text-slate-500">{p.detail}</div>
          {p.missing && p.missing.length > 0 && <div className="text-slate-600">Add: {p.missing.join(" · ")}</div>}
        </li>))}</ul>
    </div>
  );
}
type Draft = { title_tag: string; meta_description: string; h1: string; direct_answer: string; body_markdown: string;
  faq: { q: string; a: string }[]; schema_suggestion?: string; internal_link_suggestions?: LinkSuggestion[];
  internal_links_source?: { website: string; status: string; source: string; error: string; pages_found: number };
  claims_to_verify?: string[]; entities_used?: string[]; terms_used?: string[]; schema_jsonld?: string; writing_method?: string;
  surfer_score?: { seo_score?: number | null; ai_search_score?: number | null; seo_status?: string; editor_url?: string; error?: string } };

function SurferPanel({ s }: { s: NonNullable<Draft["surfer_score"]> }) {
  return (
    <div className="rounded border border-slate-200 p-3 text-xs">
      <div className="mb-1 flex items-center gap-2 text-sm font-semibold">Surfer SEO <DataLabel label="provider" /></div>
      {s.error ? <p className="text-amber-700">{s.error}</p> : (
        <div className="flex gap-4">
          <div><div className="text-2xl font-bold text-slate-900">{s.seo_score ?? "–"}</div><div className="text-slate-500">Content score{s.seo_status && s.seo_status !== "ready" ? ` (${s.seo_status})` : ""}</div></div>
          <div><div className="text-2xl font-bold text-slate-900">{s.ai_search_score ?? "–"}</div><div className="text-slate-500">AI search score</div></div>
        </div>)}
      {s.editor_url && <a className="mt-1 block text-blue-700 underline" href={s.editor_url} target="_blank" rel="noreferrer">Open in Surfer</a>}
    </div>
  );
}
type LinkSuggestion = { anchor: string; target_page: string; target_title?: string; section?: string; relevance?: number;
  anchor_type?: string; reason?: string; label?: string; inserted?: boolean | string; warning?: string };

function LinksPanel({ d }: { d: Draft }) {
  const src = d.internal_links_source;
  const links = d.internal_link_suggestions ?? [];
  if (!src && !links.length) return null;
  return (
    <div className="rounded border border-slate-200 p-3 text-xs">
      <div className="mb-1 flex items-center gap-2 text-sm font-semibold">Internal links <DataLabel label="heuristic" /></div>
      {src && <p className="mb-2 text-slate-500">{src.website ? <>From {src.website}: {src.pages_found} page(s) ({src.source || src.status}){src.error && <span className="text-amber-700"> · {src.error}</span>}</>
        : "No website given, so no internal links. Add your website and run again."}</p>}
      {links.length === 0 && src?.pages_found ? <p className="text-slate-500">None of your pages is closely related to this topic.</p> : null}
      <ul className="space-y-2">{links.map((l) => (
        <li key={l.target_page} className="rounded bg-slate-50 p-2">
          <div><b className="text-blue-700">“{l.anchor}”</b> → <a className="break-all text-slate-700 underline" href={l.target_page} target="_blank" rel="noreferrer">{l.target_page}</a></div>
          <div className="mt-0.5 text-slate-500">
            {l.section && <>In: {l.section} · </>}{l.relevance !== undefined && <>relevance {l.relevance}% · </>}{l.anchor_type}
            {" · "}{l.inserted === true ? <span className="text-green-700">linked in the draft</span> : l.inserted ? <span>{String(l.inserted)}</span> : <span className="text-amber-700">add it by hand</span>}</div>
          {l.warning && <div className="mt-1 rounded bg-amber-50 p-1.5 text-amber-800">⚠ {l.warning}</div>}
        </li>))}</ul>
      {links.length > 0 && <button className="mt-2 text-blue-700" onClick={() => navigator.clipboard.writeText(links.map((l) => `${l.anchor}\t${l.target_page}`).join("\n"))}>Copy list</button>}
      <p className="mt-2 text-slate-400">Anchors describe the target page, never this page’s main keyword, and each page is linked once.</p>
    </div>
  );
}
type Label = { text: string; model: string; generated_at: string; edited_by_user?: boolean; data_label?: string };

const SOURCE_NAMES: Record<string, string> = {
  google_serp: "Google SERP + AI Overview", bing_serp: "Bing SERP", yahoo_serp: "Yahoo SERP",
  keywords_autocomplete: "Keywords + autocomplete", chatgpt: "ChatGPT (web search)", gemini: "Gemini (Google Search grounding)",
  claude: "Claude (web search)", grok: "Grok (web search)", perplexity: "Perplexity Sonar",
  google_nl_entities: "Google NL entities", top_pages_crawler: "Top-10 page crawler",
};

const CONTENT_TYPES = [
  { key: "blog_post", label: "Blog post / article", min: 1200, max: 1800, hint: "Long-form, SERP-researched article" },
  { key: "landing_page", label: "Landing page", min: 500, max: 900, hint: "One goal, benefits, proof, clear CTA" },
  { key: "service_page", label: "Service page", min: 700, max: 1200, hint: "Process, what's included, service area" },
  { key: "product_description", label: "Product description", min: 150, max: 400, hint: "Benefit-led, scannable features" },
  { key: "rewrite", label: "Rewrite / optimise existing", min: 600, max: 1500, hint: "Paste text or a URL; keeps your facts" },
];

function useStoredText(key: string): [string, (v: string) => void] {
  const [v, setV] = useState(() => (typeof window === "undefined" ? "" : localStorage.getItem(key) ?? ""));
  return [v, (x: string) => { setV(x); localStorage.setItem(key, x); }];
}

const INTENTS = [
  { key: "transactional", label: "Transactional", hint: "Buy / Book / Order" },
  { key: "commercial", label: "Commercial", hint: "Compare / Find the best" },
  { key: "informational", label: "Informational", hint: "Learn / Understand" },
  { key: "navigational", label: "Navigational", hint: "Find a business" },
  { key: "", label: "Auto-detect", hint: "From the search results" },
];
const LENGTHS = [
  { key: "1000-1500", min: 1000, max: 1500 }, { key: "2000-3000", min: 2000, max: 3000 },
  { key: "3000-5000", min: 3000, max: 5000 }, { key: "6000-7000", min: 6000, max: 7000 },
];
const TONES = ["Professional & Persuasive", "Friendly & Conversational", "Expert & Authoritative", "Simple & Clear", "Luxury & Premium"];
const AUDIENCES = ["Local customers", "Tourists & visitors", "Families", "Businesses (B2B)", "Beginners", "General readers"];
const WRITERS = [
  { key: "groq", label: "Groq", note: "free key · fast" }, { key: "gemini", label: "Google Gemini", note: "free key" },
  { key: "openrouter", label: "OpenRouter", note: "free models" }, { key: "cerebras", label: "Cerebras", note: "free key · fast" },
  { key: "ollama", label: "Local AI (Ollama)", note: "free · on this PC · slow" },
  { key: "anthropic", label: "Claude", note: "paid · best quality" }, { key: "openai", label: "OpenAI", note: "paid" },
];
const KEY_HELP: Record<string, string> = {
  groq: "GROQ_API_KEY (free at console.groq.com)", gemini: "GEMINI_API_KEY (free at aistudio.google.com)",
  openrouter: "OPENROUTER_API_KEY (free at openrouter.ai)", cerebras: "CEREBRAS_API_KEY (free at cloud.cerebras.ai)",
  ollama: "start Ollama (ollama serve)", anthropic: "ANTHROPIC_API_KEY", openai: "OPENAI_API_KEY",
};

// feature notes that name a data service or a method are technical details (hidden unless turned on in Settings)
const TECH_NOTE = /Autocomplete|DataForSEO|Serper|DuckDuckGo|Surfer|SURFER|JSON-LD|crawled|answer-first|Google \(/;

function minutes(writer: string, words: number) {
  if (writer === "ollama") return `about ${Math.round(words / 90)}–${Math.round(words / 70)} minutes on this computer`;
  if (["groq", "cerebras"].includes(writer)) return `about ${Math.max(2, Math.round(words / 900))}–${Math.max(4, Math.round(words / 450))} minutes (free-tier rate limits can add waits)`;
  return `about ${Math.max(3, Math.round(words / 700))}–${Math.max(6, Math.round(words / 350))} minutes`;
}

type Status = { research_sources: Record<string, boolean>; llm: { enabled: boolean; model: string; default: string;
  providers?: Record<string, boolean>; models?: Record<string, string> }; surfer?: { enabled: boolean };
  google_results?: { dataforseo: boolean; serper: boolean } };

function Step({ n, title, children }: { n: string; title: string; children: React.ReactNode }) {
  return (
    <section className="mt-6">
      <h3 className="mb-3 flex items-center gap-2 text-sm font-bold text-slate-900">
        <span className="grid h-6 w-6 place-items-center rounded-full bg-blue-100 text-[11px] font-bold text-blue-700">{n}</span>{title}</h3>
      {children}
    </section>
  );
}

function Radio({ checked, onChange, label, hint, disabled }: { checked: boolean; onChange: () => void; label: string; hint?: string; disabled?: boolean }) {
  return (
    <label className={`flex cursor-pointer items-center gap-2 rounded-md border px-3 py-2 text-sm ${checked ? "border-slate-900 bg-slate-50" : "border-slate-200"} ${disabled ? "cursor-not-allowed opacity-50" : "hover:border-slate-400"}`}>
      <input type="radio" className="accent-slate-900" checked={checked} onChange={onChange} disabled={disabled} />
      <span><b className="font-medium text-slate-800">{label}</b>{hint && <span className="text-slate-500"> – {hint}</span>}</span>
    </label>
  );
}

type Job = { id: number; status: string; keyword: string; city: string; min_words: number | null; max_words: number | null; writer: string;
  created_at: string; started_at: string | null; finished_at: string | null; error: string; approval_id: number | null;
  progress: { stage: string; done: number; total: number } | null };

function since(now: number, a: string | null, b?: string | null) {
  if (!a) return "";
  const z = (x: string) => new Date(/[zZ]|[+-]\d\d:?\d\d$/.test(x) ? x : `${x}Z`).getTime();
  const sec = Math.max(0, Math.round(((b ? z(b) : now) - z(a)) / 1000));
  return sec < 60 ? `${sec}s` : `${Math.floor(sec / 60)}m ${sec % 60}s`;
}

export function GeneratingPanel({ projectId, refreshKey, onFinished, onOpen }: { projectId: number; refreshKey: number;
  onFinished: () => void; onOpen?: (approvalId: number) => void }) {
  const [jobs, setJobs] = useState<Job[]>([]);
  const [now, setNow] = useState(0);
  const running = useRef<Set<number>>(new Set());
  const finished = useRef(onFinished);
  useEffect(() => { finished.current = onFinished; });
  useEffect(() => {
    let stop = false;
    const load = async () => {
      try {
        const list = await api.get<Job[]>(`/api/projects/${projectId}/content-jobs`);
        if (stop) return;
        const now = new Set(list.filter((j) => j.status === "queued" || j.status === "running").map((j) => j.id));
        if ([...running.current].some((id) => !now.has(id))) finished.current();  // a job just finished: show its draft
        running.current = now;
        setJobs(list);
        setNow(Date.now());
      } catch { /* keep the last list */ }
    };
    load();
    const t = setInterval(load, 3000);
    return () => { stop = true; clearInterval(t); };
  }, [projectId, refreshKey]);
  const shown = jobs.filter((j) => j.status === "queued" || j.status === "running" || (j.finished_at && now - new Date(`${j.finished_at}Z`).getTime() < 3 * 3600e3)).slice(0, 8);
  if (!shown.length) return null;
  return (
    <div className="mt-4 rounded-xl border border-slate-200 bg-white p-3">
      <div className="mb-2 flex items-center justify-between text-sm font-bold text-slate-900">Generating
        <span className="text-xs font-normal text-slate-500">{shown.filter((j) => j.status === "running" || j.status === "queued").length} running</span></div>
      <ul className="space-y-2">{shown.map((j) => {
        const live = j.status === "running" || j.status === "queued";
        const pct = j.progress?.total ? Math.round((100 * j.progress.done) / j.progress.total) : live ? 5 : 100;
        const failed = j.status === "failed";
        return (
          <li key={j.id} className="rounded-lg border border-slate-100 p-2 text-xs">
            <div className="flex items-start justify-between gap-2">
              <div className="font-semibold text-slate-800">{j.keyword || "—"}{j.city && <span className="font-normal text-slate-500"> · {j.city}</span>}</div>
              <span className="shrink-0 text-slate-500">{since(now, j.started_at || j.created_at, live ? null : j.finished_at)}</span>
            </div>
            <div className="text-slate-500">{j.min_words && j.max_words ? `${j.min_words.toLocaleString()}–${j.max_words.toLocaleString()} words` : ""}{j.writer && ` · ${j.writer}`}</div>
            {live && <>
              <div className="mt-1.5 h-1.5 rounded bg-slate-100"><div className="h-1.5 rounded bg-blue-600 transition-all" style={{ width: `${pct}%` }} /></div>
              <div className="mt-1 text-slate-600">{j.progress?.stage ?? (j.status === "queued" ? "Waiting to start" : "Starting")}</div></>}
            {!live && !failed && <div className="mt-1 flex items-center justify-between"><span className="text-green-700">✓ Ready for review</span>
              {j.approval_id && onOpen && <button className="font-semibold text-blue-700" onClick={() => onOpen(j.approval_id!)}>Open draft</button>}</div>}
            {failed && <div className="mt-1 flex items-start justify-between gap-2"><span className="text-red-700">{j.error.startsWith("Interrupted") ? "Interrupted (server restarted)" : `Failed: ${j.error.slice(0, 160)}`}</span>
              <button className="shrink-0 font-semibold text-blue-700" onClick={async () => {
                try { await api.post(`/api/projects/${projectId}/content-jobs/${j.id}/retry`, {}); setJobs((list) => list.filter((x) => x.id !== j.id)); } catch { /* shown on next refresh */ }
              }}>Retry</button></div>}
          </li>);
      })}</ul>
    </div>
  );
}

export function ResearchWriteCard({ project, onDone, onOpen }: { project: Project; onDone: () => void; onOpen?: (approvalId: number) => void }) {
  const [jobsKey, setJobsKey] = useState(0);
  const [starting, setStarting] = useState(false);
  const [notice, setNotice] = useState("");
  const [startError, setStartError] = useState("");
  const status = useData<Status>("/api/status");
  const [writer, setWriter] = useStoredText(`writer-${project.id}`);
  const [f, setF] = useState({ keyword: (typeof window !== "undefined" && new URLSearchParams(window.location.search).get("keyword")) || keywordFrom(project.main_keyword), intent: "transactional", city: "", country: project.target_country || "",
    website: project.website_url || "", length: "1000-1500", custom: 0, language: "English", content_type: "blog_post",
    tone: TONES[0], audience: AUDIENCES[0], urls: "", rewrite_text: "", rewrite_url: "",
    brief_only: false, address: "", phone: "", use_surfer: true });
  const [facts, setFacts] = useStoredText(`facts-${project.id}`);
  const [voice, setVoice] = useStoredText(`voice-${project.id}`);
  const [author, setAuthor] = useStoredText(`author-${project.id}`);
  const [credentials, setCredentials] = useStoredText(`author-cred-${project.id}`);
  const [experience, setExperience] = useStoredText(`experience-${project.id}`);
  const set = (k: keyof typeof f) => (e: { target: { value: string } }) => setF({ ...f, [k]: e.target.value });
  const rewrite = f.content_type === "rewrite";
  const len = LENGTHS.find((l) => l.key === f.length) ?? LENGTHS[0];
  const [minW, maxW] = f.custom > 0 ? [Math.round(f.custom * 0.9), Math.round(f.custom * 1.1)] : [len.min, len.max];
  const st = status.data;
  const pv = st?.llm.providers ?? {};
  const active = writer || st?.llm.default || "";
  const writerOk = writer ? !!pv[writer] : !!st?.llm.enabled;
  const ctype = CONTENT_TYPES.find((c) => c.key === f.content_type) ?? CONTENT_TYPES[0];
  const serp = st?.google_results?.dataforseo ? "Google (DataForSEO)" : st?.google_results?.serper ? "Google (Serper)" : "DuckDuckGo (free)";
  const features: [string, boolean, string][] = [
    ["Primary and secondary keyword mapping", true, ""],
    ["NLP, LSI and semantic keyword research", true, st?.surfer?.enabled ? "Surfer terms + Google Autocomplete + top pages" : "Google Autocomplete + top pages"],
    ["Competitor content gap analysis", true, "top 10 pages crawled"],
    ["Google SERP analysis", true, serp],
    ["AI Overview and LLM optimization", true, "answer-first, evidence and sub-question checks"],
    ["H1–H3 heading structure", true, ""],
    ["Internal linking (max relevant links)", !!f.website.trim(), f.website.trim() ? "about 1 per 200 words" : "add your website"],
    ["Meta title and meta description", true, ""],
    ["FAQ and schema recommendations", true, "FAQ + JSON-LD"],
    ["Local SEO and location entities", !!f.city.trim(), f.city.trim() ? f.city : "add a target location"],
    ["E-E-A-T content optimization", !!(author || experience), author || experience ? "author + experience" : "add author / experience in More options"],
    ["Conversion-focused CTA", true, ""],
    ["Surfer SEO guidelines and score", !!st?.surfer?.enabled && f.use_surfer, st?.surfer?.enabled ? "uses 1 Surfer credit" : "needs SURFER_API_KEY (paid Surfer plan)"],
  ];
  const ready = !!f.keyword.trim() && writerOk;
  return (
    <section className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
      <div className="flex items-center justify-between">
        <div>
          <div className="text-xs font-semibold uppercase tracking-wide text-slate-500">Content Writing</div>
          <h2 className="text-2xl font-bold text-slate-900">Create SEO Content</h2>
          <p className="mt-1 text-sm text-slate-600">Generate content that ranks on Google, improves AI search visibility, and attracts potential customers.</p>
        </div>
        <span className="rounded-full bg-green-100 px-3 py-1 text-xs font-semibold text-green-800">AI Writer</span>
      </div>

      <div className="grid gap-6 lg:grid-cols-[1fr_340px]">
        <div>
          <Step n="01" title="SEO Research Inputs">
            <div className="grid gap-3 md:grid-cols-2">
              <Field label="Primary Keyword *" hint="The main keyword you want to rank for."><input className={inputCls} value={f.keyword} onChange={set("keyword")} placeholder="e.g. group desert safari dubai" /></Field>
              <Field label="Target Location *" hint="City or area; leave empty if not local."><input className={inputCls} value={f.city} onChange={set("city")} placeholder="e.g. Sparks, Nevada, USA" /></Field>
              <Field label="Website URL *" hint="Your pages are used for internal links."><input className={inputCls} value={f.website} onChange={set("website")} placeholder="https://yoursite.com" /></Field>
              <Field label="Country" hint="For search results and spelling."><input className={inputCls} value={f.country} onChange={set("country")} /></Field>
            </div>
            <div className="mt-3 text-sm font-medium text-slate-700">Search Intent *</div>
            <div className="mt-1 grid gap-2 md:grid-cols-2">{INTENTS.map((x) => (
              <Radio key={x.key} checked={f.intent === x.key} onChange={() => setF({ ...f, intent: x.key })} label={x.label} hint={x.hint} />))}</div>
          </Step>

          <Step n="02" title="Content Settings">
            <div className="grid gap-3 md:grid-cols-3">
              <Field label="Content Type"><select className={inputCls} value={f.content_type} onChange={set("content_type")}>
                {CONTENT_TYPES.map((t) => <option key={t.key} value={t.key}>{t.label}</option>)}</select></Field>
              <Field label="Writing Tone"><select className={inputCls} value={f.tone} onChange={set("tone")}>
                {TONES.map((t) => <option key={t}>{t}</option>)}</select></Field>
              <Field label="Target Audience"><select className={inputCls} value={f.audience} onChange={set("audience")}>
                {AUDIENCES.map((t) => <option key={t}>{t}</option>)}</select></Field>
            </div>
            <div className="mt-3 text-sm font-medium text-slate-700">Content Length</div>
            <div className="mt-1 grid gap-2 md:grid-cols-4">{LENGTHS.map((l) => (
              <Radio key={l.key} checked={!f.custom && f.length === l.key} onChange={() => setF({ ...f, length: l.key, custom: 0 })}
                label={`${l.min.toLocaleString()}–${l.max.toLocaleString()} words`} />))}</div>
            <label className="mt-2 flex items-center gap-2 text-xs text-slate-600">Or exact number of words:
              <input type="number" min={0} step={1} className="w-28 rounded border border-slate-300 px-2 py-1" value={f.custom || ""} placeholder="e.g. 4500"
                onChange={(e) => setF({ ...f, custom: Number(e.target.value) || 0 })} /></label>
            {rewrite && (
              <div className="mt-3 grid gap-3 md:grid-cols-2">
                <Field label="Page URL to rewrite" hint="Your own page; robots.txt is respected."><input className={inputCls} value={f.rewrite_url} onChange={set("rewrite_url")} placeholder="https://yoursite.com/page" /></Field>
                <Field label="…or paste the existing text"><textarea className={inputCls} rows={3} value={f.rewrite_text} onChange={set("rewrite_text")} /></Field>
              </div>)}
            <div className="tech mt-4 text-sm font-medium text-slate-700">AI Writer</div>
            <div className="tech mt-1 grid gap-2 md:grid-cols-2 xl:grid-cols-3">{WRITERS.map((w) => (
              <Radio key={w.key} checked={active === w.key} disabled={!pv[w.key]} onChange={() => setWriter(w.key)}
                label={w.label} hint={pv[w.key] ? w.note : `set ${KEY_HELP[w.key]}`} />))}</div>
          </Step>

          <Step n="03" title="SEO Optimization Features">
            <ul className="grid gap-1.5 md:grid-cols-2">{features.map(([name, on, note]) => (
              <li key={name} className="flex items-start gap-2 rounded-md border border-slate-100 px-3 py-2 text-sm">
                <span className={`mt-1.5 h-2 w-2 shrink-0 rounded-full ${on ? "bg-green-500" : "bg-slate-300"}`} />
                <span><span className={on ? "text-slate-800" : "text-slate-500"}>{name}</span>
                  {note && <span className={`block text-xs text-slate-500 ${TECH_NOTE.test(note) ? "tech" : ""}`}>{note}</span>}</span>
              </li>))}</ul>
            {st?.surfer?.enabled && (
              <label className="mt-2 flex items-center gap-2 text-sm text-slate-700">
                <input type="checkbox" checked={f.use_surfer} onChange={(e) => setF({ ...f, use_surfer: e.target.checked })} />
                Use Surfer SEO for this article (1 Content Editor credit)</label>)}
          </Step>

          <details className="mt-6 rounded-lg border border-slate-200 p-3">
            <summary className="cursor-pointer text-sm font-semibold text-slate-700">More options (optional): author, facts, brand voice, competitors, language</summary>
            <div className="mt-3 grid gap-3 md:grid-cols-3">
              <Field label="Language"><input className={inputCls} value={f.language} onChange={set("language")} /></Field>
              {f.city && <Field label="Business address (schema)" hint="As on your Google Business Profile."><input className={inputCls} value={f.address} onChange={set("address")} /></Field>}
              {f.city && <Field label="Phone (schema)"><input className={inputCls} value={f.phone} onChange={set("phone")} /></Field>}
              <Field label="Author name" hint="Google asks who wrote it."><input className={inputCls} value={author} onChange={(e) => setAuthor(e.target.value)} placeholder="A real person" /></Field>
              <Field label="Author credentials"><input className={inputCls} value={credentials} onChange={(e) => setCredentials(e.target.value)} placeholder="e.g. 12 years guiding desert tours" /></Field>
              <Field label="First-hand experience notes" hint="Real examples, what customers ask. Used as facts.">
                <textarea className={inputCls} rows={2} value={experience} onChange={(e) => setExperience(e.target.value)} /></Field>
              <Field label="Approved business facts" hint="Prices, areas, guarantees. Only these may be stated about your business.">
                <textarea className={inputCls} rows={3} value={facts} onChange={(e) => setFacts(e.target.value)} /></Field>
              <Field label="Brand voice" hint="Style only, never facts.">
                <textarea className={inputCls} rows={3} value={voice} onChange={(e) => setVoice(e.target.value)} placeholder="e.g. Warm and direct, short sentences" /></Field>
              <Field label="Competitor URLs" hint="One per line; added to the researched pages.">
                <textarea className={inputCls} rows={3} value={f.urls} onChange={set("urls")} placeholder="https://..." /></Field>
            </div>
            <label className="mt-3 flex items-center gap-2 text-sm text-slate-700">
              <input type="checkbox" checked={f.brief_only} onChange={(e) => setF({ ...f, brief_only: e.target.checked })} />
              Brief only: stop after research and the outline; no draft.</label>
          </details>
        </div>

        <aside className="lg:pt-6">
          <div className="sticky top-4 rounded-xl border border-slate-200 bg-slate-50 p-4">
            <div className="text-sm font-bold text-slate-900">Your Content Brief</div>
            <div className="mt-3 flex items-start justify-between gap-2">
              <div><div className="text-[10px] font-semibold uppercase tracking-wide text-slate-500">Primary keyword</div>
                <div className="font-semibold text-slate-900">{f.keyword || "—"}</div></div>
              <span className={`rounded px-2 py-0.5 text-[11px] font-semibold ${ready ? "bg-green-100 text-green-800" : "bg-amber-100 text-amber-800"}`}>{ready ? "Ready" : !f.keyword.trim() ? "Enter a keyword" : "No writer"}</span>
            </div>
            <dl className="mt-3 divide-y divide-slate-200 text-xs">{[
              ["Location", f.city || "not local"], ["Search intent", INTENTS.find((x) => x.key === f.intent)?.label ?? ""],
              ["Content type", ctype.label], ["Length", `${minW.toLocaleString()}–${maxW.toLocaleString()} words`],
              ["Tone", f.tone], ["Audience", f.audience], ["Writer", WRITERS.find((w) => w.key === active)?.label ?? "none"],
              ["Internal links", f.website ? "from your website" : "no website"], ["Search results", serp],
            ].map(([k, v]) => (
              <div key={k} className={`flex justify-between gap-3 py-1.5 ${k === "Writer" || k === "Search results" ? "tech" : ""}`}><dt className="text-slate-500">{k}</dt><dd className="text-right font-medium text-slate-800">{v}</dd></div>))}</dl>
            {!writerOk && st && (
              <p className="mt-3 rounded border border-amber-300 bg-amber-50 p-2 text-xs text-amber-900">
                AI writing is not set up yet, so you get the researched structure with [WRITE] notes to fill in.
                <span className="tech"> No AI writer is available{writer ? ` (${WRITERS.find((w) => w.key === writer)?.label})` : ""}. Add a free key in backend/.env: {KEY_HELP.groq} or {KEY_HELP.gemini}, then restart the backend.</span></p>)}
            {writerOk && <p className="mt-3 text-xs text-slate-500">Estimated time: {minutes(active, (minW + maxW) / 2)}. You can leave this page and come back.</p>}
            <button disabled={starting || !f.keyword.trim() || (rewrite && !f.rewrite_text.trim() && !f.rewrite_url.trim())}
              onClick={async () => {
                setStarting(true); setStartError(""); setNotice("");
                try {
                  await api.post(`/api/projects/${project.id}/workflows`, { workflow: "content_research_write", inputs: {
                    writer, keyword: f.keyword.trim(), intent: f.intent, city: f.city, country: f.country, website: f.website.trim(),
                    language: f.language, content_type: f.content_type, tone: f.tone, audience: f.audience,
                    min_words: minW, max_words: maxW, brief_only: f.brief_only, use_surfer: f.use_surfer,
                    address: f.address, phone: f.phone, business_facts: facts, brand_voice: voice,
                    author: [author, credentials].filter(Boolean).join(", "), author_credentials: credentials, experience_notes: experience,
                    rewrite_text: rewrite ? f.rewrite_text : "", rewrite_url: rewrite ? f.rewrite_url : "",
                    urls: lines(f.urls).filter((u) => u.startsWith("http")) } });
                  setNotice(`“${f.keyword.trim()}” started. Watch it in Generating below; click Open draft when it is ready. You can enter the next keyword now.`);
                  setF({ ...f, keyword: "", city: "", rewrite_text: "", rewrite_url: "" });  // ready for the next page
                  setJobsKey((n) => n + 1);
                } catch (e) { setStartError(e instanceof Error ? e.message : "Could not start"); }
                setStarting(false);
              }}
              className="mt-4 w-full rounded-lg bg-slate-900 px-4 py-3 text-sm font-semibold text-white hover:bg-black disabled:cursor-not-allowed disabled:opacity-50">
              {starting ? "Starting..." : f.brief_only ? "Build SEO Brief" : rewrite ? "Rewrite Content" : "✦ Generate SEO Content"}</button>
            {notice && <p className="mt-2 rounded bg-green-50 p-2 text-xs text-green-800">{notice}</p>}
            <ErrorText error={startError} />
            <p className="mt-2 text-center text-[11px] text-slate-400">Every fact is checked; drafts need your approval.</p>
          </div>
          <GeneratingPanel projectId={project.id} refreshKey={jobsKey} onFinished={onDone} onOpen={onOpen} />
        </aside>
      </div>
    </section>
  );
}

function Collapsible({ title, children, defaultOpen = false }: { title: React.ReactNode; children: React.ReactNode; defaultOpen?: boolean }) {
  const [open, setOpen] = useState(defaultOpen);
  return (
    <div className="rounded border border-slate-200">
      <button className="flex w-full items-center justify-between px-3 py-2 text-left text-sm font-semibold" onClick={() => setOpen(!open)}>
        <span>{title}</span><span className="text-slate-400">{open ? "−" : "+"}</span></button>
      {open && <div className="border-t border-slate-100 p-3 text-sm">{children}</div>}
    </div>
  );
}

export function ResearchView({ projectId }: { projectId: number }) {
  const res = useData<AgentResult<Research>[]>(`/api/projects/${projectId}/results?result_type=content_research`);
  const ana = useData<AgentResult<{ analysis: Record<string, unknown>; model: string; generated_at: string; research_result_id: number }>[]>(
    `/api/projects/${projectId}/results?result_type=research_analysis`);
  const r = res.data?.[0];
  if (!r) return null;
  const o = r.output;
  const analysis = ana.data?.find((a) => a.output.research_result_id === r.id);
  return (
    <Card title={<span>Research: “{o.keyword}” <span className="text-xs font-normal text-slate-500">{o.country} · {o.language} · {fmtDate(o.collected_at)}</span></span>}
      actions={<Button variant="secondary" onClick={() => { res.reload(); ana.reload(); }}>Refresh</Button>}>
      <div className="space-y-2">
        {(o.warnings?.length ?? 0) > 0 && (
          <div className="rounded border border-amber-300 bg-amber-50 p-3 text-sm text-amber-900">
            <b>Why this run has little data:</b><ul className="ml-5 list-disc">{o.warnings!.map((w) => <li key={w}>{w}</li>)}</ul></div>)}
        <div className="tech"><Collapsible title="Sources: model, date and status of every response" defaultOpen>
          <table className="w-full text-xs">
            <thead><tr className="border-b text-left text-slate-500"><th className="py-1">Source</th><th>Model / endpoint</th><th>Retrieved</th><th>Status</th><th>Note</th></tr></thead>
            <tbody>{o.sources_status.map((s) => (
              <tr key={s.source} className="border-b border-slate-100 align-top">
                <td className="py-1">{SOURCE_NAMES[s.source] ?? s.source} <DataLabel label={s.label} /></td>
                <td className="font-mono">{s.model || "—"}</td><td>{s.status === "not_configured" ? "—" : fmtDate(s.retrieved_at)}</td>
                <td><Pill value={s.status} /></td><td className="text-slate-500">{s.note}</td></tr>))}</tbody>
          </table>
          <p className="mt-2 text-xs text-slate-500">Raw responses are stored with each run (result type content_research_raw), because AI answers change between runs.</p>
        </Collapsible></div>
        <Collapsible title={<>Search intent <DataLabel label="heuristic" /></>}>
          <p><b>Primary:</b> {o.search_intent.primary} · <b>Secondary:</b> {o.search_intent.secondary}</p>
          <ul className="ml-5 list-disc text-slate-600">{o.search_intent.evidence.map((e, i) => <li key={i}>{e}</li>)}</ul>
        </Collapsible>
        {o.fan_out && (
          <Collapsible title={<>Sub-questions people search ({o.fan_out.suggestions.length}) <DataLabel label="provider" /></>}>
            <p className="mb-2 text-xs text-slate-500">{o.fan_out.source}. {o.fan_out.note} AI Overviews and AI Mode answer a question by searching related
              sub-questions, so a page that answers these is easier to quote.</p>
            {o.fan_out.errors.length > 0 && <p className="mb-2 text-xs text-amber-700">{o.fan_out.errors.join("; ")}</p>}
            <div className="grid gap-4 md:grid-cols-2">
              <div><b>Questions</b><ul className="ml-5 list-disc">{o.fan_out.questions.map((q) => <li key={q}>{q}</li>)}</ul>
                {o.fan_out.questions.length === 0 && <p className="text-xs text-slate-500">none found</p>}</div>
              <div><b>All suggestions</b><p className="text-slate-600">{o.fan_out.suggestions.join(" · ") || "none"}</p></div>
            </div>
          </Collapsible>)}
        <Collapsible title={<>Google AI Overview <Pill value={o.ai_overview?.status ?? "not available"} /></>}>
          {o.ai_overview?.status === "present" ? (<>
            <p className="whitespace-pre-wrap">{o.ai_overview.text}</p>
            <p className="mt-2 text-xs"><b>Cited domains:</b> {o.ai_overview.cited_domains?.join(", ") || "none"}</p></>)
            : <p className="text-slate-500">{o.ai_overview?.status === "not triggered" ? "Google showed no AI Overview for this search." : (o.ai_overview?.note || "No SERP provider configured.")}</p>}
        </Collapsible>
        <Collapsible title={<>AI search answers ({o.llm_answers.filter((a) => a.status === "ok").length} of {o.llm_answers.length}) <DataLabel label="ai" /></>}>
          <p className="mb-2 text-xs text-slate-500">Question asked: {o.question_asked}</p>
          <div className="space-y-3">{o.llm_answers.map((a) => (
            <div key={a.source} className="rounded bg-slate-50 p-2">
              <div className="mb-1 flex flex-wrap items-center gap-2 text-xs"><b>{SOURCE_NAMES[a.source] ?? a.source}</b> <Pill value={a.status} />
                <span className="tech font-mono">{a.model}</span> {a.status === "ok" && <span>{fmtDate(a.retrieved_at)}</span>}</div>
              {a.status === "ok" ? (<>
                <p className="max-h-48 overflow-auto whitespace-pre-wrap">{a.answer}</p>
                <p className="mt-1 text-xs text-slate-600"><b>Sources:</b> {a.sources.map((s) => s.domain).join(", ") || "none cited"}</p></>)
                : <p className="text-xs text-slate-500">{a.note || a.error}</p>}
            </div>))}</div>
        </Collapsible>
        <Collapsible title={<>Top pages ({o.top_pages.length}) <DataLabel label="measured" /></>}>
          <table className="w-full text-xs">
            <thead><tr className="border-b text-left text-slate-500"><th className="py-1">#</th><th>Page</th><th>Type</th><th>Words</th><th>H2s</th><th>Unique angle (headings only it covers)</th></tr></thead>
            <tbody>{o.top_pages.map((p) => (
              <tr key={p.url} className="border-b border-slate-100 align-top">
                <td className="py-1">{p.rank ?? "–"}</td>
                <td className="max-w-[260px]"><div className="truncate font-medium">{p.title ?? p.url}</div><div className="truncate text-slate-400">{p.url}</div>
                  {p.error && <div className="text-amber-700">{p.error}</div>}</td>
                <td>{p.content_type ?? "—"}</td><td>{p.word_count ?? "—"}</td><td>{p.h2?.length ?? "—"}</td>
                <td className="text-slate-600">{p.unique_headings.join("; ") || "—"}</td></tr>))}</tbody>
          </table>
        </Collapsible>
        <Collapsible title={<>Common headings and rare topics <DataLabel label="measured" /></>}>
          <div className="grid gap-4 md:grid-cols-2">
            <div><b>Covered by 3+ pages</b><ul className="ml-5 list-disc">{o.common_headings.map((c, i) => <li key={i}>{c.topic} <span className="text-slate-400">({c.pages})</span></li>)}</ul>
              {o.common_headings.length === 0 && <p className="text-slate-500">not available</p>}</div>
            <div><b>Covered by only 1–2 pages</b><ul className="ml-5 list-disc">{o.rare_topics.slice(0, 30).map((c, i) => <li key={i}>{c.topic} <span className="text-slate-400">({c.pages})</span></li>)}</ul></div>
          </div>
        </Collapsible>
        <Collapsible title={`FAQs (${o.faqs.length}), entities and related terms`}>
          <div className="grid gap-4 md:grid-cols-3">
            <div><b>Questions</b><ul className="ml-5 list-disc">{o.faqs.map((f, i) => <li key={i}>{f.question} <span className="text-xs text-slate-400">{f.source}</span></li>)}</ul></div>
            <div><b>Entities</b> <Pill value={o.entities.status} />
              {o.entities.items.length ? <ul className="ml-5 list-disc">{o.entities.items.slice(0, 40).map((e, i) => <li key={i}>{e.name} <span className="text-xs text-slate-400">{e.type} · {e.pages} pages · salience {e.avg_salience}</span></li>)}</ul>
                : <p className="text-xs text-slate-500">{o.entities.note || "not available"}</p>}</div>
            <div><b>Related terms</b> <DataLabel label="provider" /><ul className="ml-5 list-disc">{o.related_terms.slice(0, 50).map((t, i) => <li key={i}>{t.term} <span className="text-xs text-slate-400">{t.source}</span></li>)}</ul>
              {o.related_terms.length === 0 && <p className="text-xs text-slate-500">not available</p>}</div>
          </div>
        </Collapsible>
        {analysis && (
          <Collapsible title={<>Analysis <DataLabel label={analysis.data_label === "heuristic" ? "heuristic" : "ai"} /> <span className="text-xs font-normal text-slate-500">{analysis.output.model} · {fmtDate(analysis.output.generated_at)}</span></>}>
            <AnalysisView a={analysis.output.analysis} />
          </Collapsible>
        )}
        {analysis && <OutlineReview key={analysis.id} taskId={analysis.task_id} rec={analysis.output.analysis.recommended_outline}
          questions={(o.faqs ?? []).map((f) => f.question)} />}
      </div>
    </Card>
  );
}

type Sec = { h2: string; h3: string[] };
function seedOutline(rec: unknown): { h1: string; sections: Sec[]; faq: string[] } {
  const r = (rec && typeof rec === "object" ? rec : {}) as { h1?: string; h2?: unknown; h3?: unknown; faq?: unknown };
  const h2 = Array.isArray(r.h2) ? r.h2.map(String) : [];
  const h3 = r.h3 && typeof r.h3 === "object" && !Array.isArray(r.h3) ? r.h3 as Record<string, unknown> : {};
  return { h1: String(r.h1 ?? ""), faq: Array.isArray(r.faq) ? r.faq.map(String) : [],
    sections: h2.map((h) => ({ h2: h, h3: Array.isArray(h3[h]) ? (h3[h] as unknown[]).map(String) : [] })) };
}

/** Brief review: edit the researched outline, then write the article from it, reusing this run's research. */
function OutlineReview({ taskId, rec, questions }: { taskId: number; rec: unknown; questions: string[] }) {
  const [o, setO] = useState(() => seedOutline(rec));
  const [busy, setBusy] = useState(false);
  const [msg, setMsg] = useState("");
  const [err, setErr] = useState("");
  const setSec = (i: number, v: Partial<Sec>) => setO({ ...o, sections: o.sections.map((x, j) => (j === i ? { ...x, ...v } : x)) });
  const move = (i: number, d: number) => {
    const s = [...o.sections]; const j = i + d; if (j < 0 || j >= s.length) return;
    [s[i], s[j]] = [s[j], s[i]]; setO({ ...o, sections: s });
  };
  const unused = questions.filter((q) => !o.faq.includes(q) && !o.sections.some((x) => x.h2 === q || x.h3.includes(q))).slice(0, 12);
  async function write() {
    setBusy(true); setErr(""); setMsg("");
    try {
      const t = await api.post<{ id: number }>("/api/content/write-from-outline", { task_id: taskId,
        outline: { h1: o.h1, faq: o.faq.filter((q) => q.trim()), sections: o.sections.filter((x) => x.h2.trim()).map((x) => ({ h2: x.h2, h3: x.h3.filter((y) => y.trim()) })) } });
      setMsg(`Writing started (run #${t.id}). It uses this research, so no new search is made. Follow it under Generating.`);
    } catch (e) { setErr(e instanceof Error ? e.message : "Could not start"); }
    setBusy(false);
  }
  return (
    <Collapsible defaultOpen title={<>Review the outline, then write <span className="text-xs font-normal text-slate-500">edit, reorder, add or remove sections</span></>}>
      <div className="space-y-2">
        <Field label="H1"><input className={inputCls} value={o.h1} onChange={(e) => setO({ ...o, h1: e.target.value })} /></Field>
        {o.sections.map((x, i) => (
          <div key={i} className="rounded-lg border border-slate-200 p-2">
            <div className="flex items-center gap-1">
              <span className="w-8 text-xs font-bold text-slate-400">H2</span>
              <input className={`${inputCls} font-medium`} value={x.h2} onChange={(e) => setSec(i, { h2: e.target.value })} />
              <button title="Move up" onClick={() => move(i, -1)} className="px-1.5 text-slate-500 hover:text-slate-900">↑</button>
              <button title="Move down" onClick={() => move(i, 1)} className="px-1.5 text-slate-500 hover:text-slate-900">↓</button>
              <button title="Remove section" onClick={() => setO({ ...o, sections: o.sections.filter((_, j) => j !== i) })} className="px-1.5 text-red-500 hover:text-red-700">×</button>
            </div>
            {x.h3.map((y, k) => (
              <div key={k} className="mt-1 flex items-center gap-1 pl-8">
                <span className="w-8 text-xs text-slate-400">H3</span>
                <input className={`${inputCls} text-sm`} value={y} onChange={(e) => setSec(i, { h3: x.h3.map((z, m) => (m === k ? e.target.value : z)) })} />
                <button onClick={() => setSec(i, { h3: x.h3.filter((_, m) => m !== k) })} className="px-1.5 text-red-500">×</button>
              </div>))}
            <button onClick={() => setSec(i, { h3: [...x.h3, ""] })} className="mt-1 pl-16 text-xs text-violet-700 hover:underline">+ H3</button>
          </div>))}
        <button onClick={() => setO({ ...o, sections: [...o.sections, { h2: "", h3: [] }] })} className="text-sm font-medium text-violet-700 hover:underline">+ Add H2 section</button>
        <div><div className="mb-1 text-sm font-semibold">FAQ questions</div>
          {o.faq.map((q, i) => <div key={i} className="mb-1 flex gap-1">
            <input className={`${inputCls} text-sm`} value={q} onChange={(e) => setO({ ...o, faq: o.faq.map((z, j) => (j === i ? e.target.value : z)) })} />
            <button onClick={() => setO({ ...o, faq: o.faq.filter((_, j) => j !== i) })} className="px-1.5 text-red-500">×</button></div>)}
          {unused.length > 0 && <div className="mt-1 text-xs text-slate-500">Questions searchers ask that the outline does not use yet (click to add to the FAQ):
            <div className="mt-1 flex flex-wrap gap-1">{unused.map((q) => <button key={q} onClick={() => setO({ ...o, faq: [...o.faq, q] })}
              className="rounded-full border border-slate-300 px-2 py-0.5 text-slate-700 hover:bg-slate-50">+ {q}</button>)}</div></div>}
        </div>
        <ErrorText error={err} />
        {msg && <p className="rounded bg-green-50 p-2 text-sm text-green-800">{msg}</p>}
        <Button onClick={write} disabled={busy || !o.sections.some((x) => x.h2.trim())}>{busy ? "Starting..." : "Write the article from this outline"}</Button>
        <p className="text-xs text-slate-500">Uses the same writer, length and tone as this research run. The writer follows these headings in this order.</p>
      </div>
    </Collapsible>
  );
}

function Value({ v }: { v: unknown }) {
  if (v === null || v === undefined || v === "") return <span className="text-slate-400">not available</span>;
  if (typeof v !== "object") return <span>{String(v)}</span>;
  if (Array.isArray(v)) return <ul className="ml-5 list-disc">{v.map((x, i) => <li key={i}><Value v={x} /></li>)}</ul>;
  return <div className="space-y-0.5">{Object.entries(v as Record<string, unknown>).map(([k, x]) => (
    <div key={k}><span className="font-semibold text-slate-600">{k.replace(/_/g, " ")}:</span> <Value v={x} /></div>))}</div>;
}

function AnalysisView({ a }: { a: Record<string, unknown> }) {
  const order = ["search_intent", "direct_answer", "content_gaps", "recommended_outline", "coverage_matrix", "why_sources_appear",
    "entities", "related_terms", "unique_value"];
  return <div className="space-y-3">{order.filter((k) => k in a).map((k) => (
    <div key={k}><div className="mb-1 text-xs font-bold uppercase tracking-wide text-slate-500">{k.replace(/_/g, " ")}</div><Value v={a[k]} /></div>))}</div>;
}

function Inline({ text }: { text: string }) {
  // links [a](url), **bold**, and [WRITE]/[FACT NEEDED] markers highlighted; rendered as React nodes (no raw HTML)
  const parts = text.split(/(\[[^\]]+\]\(https?:\/\/[^)\s]+\)|\*\*[^*]+\*\*|\[(?:WRITE|FACT NEEDED)[^\]]*\])/g);
  return <>{parts.map((t, i) => {
    const link = t.match(/^\[([^\]]+)\]\((https?:\/\/[^)\s]+)\)$/);
    if (link) return <a key={i} href={link[2]} target="_blank" rel="noreferrer" className="text-blue-700 underline" title={link[2]}>{link[1]}</a>;
    if (/^\*\*[^*]+\*\*$/.test(t)) return <b key={i}>{t.slice(2, -2)}</b>;
    if (/^\[(WRITE|FACT NEEDED)/.test(t)) return <span key={i} className="rounded bg-amber-100 px-1 text-amber-900">{t}</span>;
    return <span key={i}>{t}</span>;
  })}</>;
}

function Markdown({ md }: { md: string }) {
  // headings always start their own block, even if a blank line is missing
  const blocks = md.replace(/<!--[\s\S]*?-->/g, "").replace(/\n(#{2,3} )/g, "\n\n$1").split(/\n\s*\n/).map((b) => b.trim()).filter(Boolean);
  return <>{blocks.map((b, i) => {
    if (b.startsWith("### ")) return <h3 key={i} className="mt-4 text-base font-semibold"><Inline text={b.slice(4)} /></h3>;
    if (b.startsWith("## ")) return <h2 key={i} className="mt-6 text-lg font-bold"><Inline text={b.slice(3)} /></h2>;
    const lines = b.split("\n");
    if (lines.every((l) => /^\s*([-*]|\d+\.)\s/.test(l))) {
      const ordered = /^\s*\d+\./.test(lines[0]);
      const items = lines.map((l, j) => <li key={j}><Inline text={l.replace(/^\s*([-*]|\d+\.)\s/, "")} /></li>);
      return ordered ? <ol key={i} className="ml-6 list-decimal space-y-1">{items}</ol> : <ul key={i} className="ml-6 list-disc space-y-1">{items}</ul>;
    }
    if (lines.every((l) => l.trim().startsWith("|"))) {
      const rows = lines.filter((l) => !/^\s*\|[\s:-]+\|/.test(l)).map((l) => l.trim().replace(/^\||\|$/g, "").split("|"));
      return <table key={i} className="my-2 w-full border text-sm"><tbody>{rows.map((r, j) => (
        <tr key={j} className={j === 0 ? "bg-slate-50 font-semibold" : ""}>{r.map((c, k) => <td key={k} className="border px-2 py-1"><Inline text={c.trim()} /></td>)}</tr>))}</tbody></table>;
    }
    return <p key={i} className="mt-3 leading-7"><Inline text={lines.join(" ")} /></p>;
  })}</>;
}

function ArticlePreview({ d }: { d: Draft }) {
  return (
    <article className="rounded-lg border border-slate-200 bg-white p-5 text-[15px] text-slate-800">
      <div className="mb-3 rounded bg-slate-50 p-2 text-xs text-slate-600">
        <div className="text-blue-800">{d.title_tag}</div><div>{d.meta_description}</div></div>
      <h1 className="text-2xl font-bold">{d.h1}</h1>
      <p className="mt-3 border-l-4 border-blue-500 pl-3 font-medium leading-7"><Inline text={d.direct_answer} /></p>
      <Markdown md={d.body_markdown} />
      {d.faq.length > 0 && <><h2 className="mt-6 text-lg font-bold">Frequently asked questions</h2>
        {d.faq.map((f, i) => <div key={i} className="mt-3"><h3 className="font-semibold">{f.q}</h3><p className="leading-7"><Inline text={f.a} /></p></div>)}</>}
    </article>
  );
}

export function DraftReview({ projectId, focusId }: { projectId: number; focusId?: number | null }) {
  const res = useData<Approval[]>(`/api/projects/${projectId}/approvals`);
  const all = (res.data ?? []).filter((a) => a.action_type === "approve_content").sort((x, y) => y.id - x.id);
  const drafts = focusId && all.some((a) => a.id === focusId) ? [all.find((a) => a.id === focusId)!, ...all.filter((a) => a.id !== focusId)] : all;
  if (!res.data) return null;
  if (!drafts.length) return <Empty>No content yet. Fill in the form above and click “Generate SEO Content”.</Empty>;
  // every written article stays saved here, newest first; the newest (or the one you opened) is expanded
  return (
    <div className="space-y-3">
      <p className="text-xs text-slate-500">{drafts.length} saved article{drafts.length === 1 ? "" : "s"}. Click Open on any article to read, edit, copy or approve it.</p>
      {drafts.map((a, n) => <DraftCard key={a.id} a={a} onChange={res.reload} initialOpen={n === 0} />)}
    </div>
  );
}

/** Words a reader sees: link URLs, table rules and Markdown symbols are not counted. */
export function articleWords(d: Draft): number {
  const md = `${d.h1}\n${d.direct_answer}\n${d.body_markdown}\n${(d.faq ?? []).map((f) => `${f.q} ${f.a}`).join("\n")}`;
  return md.replace(/\[([^\]]+)\]\([^)]+\)/g, "$1").replace(/^\|?[\s:|-]+\|?$/gm, " ").replace(/[#*|>`_]/g, " ")
    .split(/\s+/).filter(Boolean).length;
}

type Social = { facebook_post: string; x_thread: string[]; linkedin_post: string; og_twitter_tags: string; model: string; generated_at: string;
  youtube: { title: string; description: string; tags: string[]; script_outline: string[]; shorts_ideas: string[] } };

function CopyBlock({ title, text }: { title: string; text: string }) {
  return (
    <div className="rounded-md border border-slate-200 p-3">
      <div className="mb-1 flex items-center justify-between"><b className="text-sm">{title}</b>
        <button className="text-xs text-blue-700" onClick={() => navigator.clipboard.writeText(text)}>Copy</button></div>
      <pre className="whitespace-pre-wrap font-sans text-sm text-slate-700">{text}</pre>
    </div>
  );
}

function SocialPanel({ approvalId, initial }: { approvalId: number; initial?: Social }) {
  const [s, setS] = useState<Social | undefined>(initial);
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState("");
  const run = async () => {
    setBusy(true); setErr("");
    try { setS(await api.post<Social>(`/api/approvals/${approvalId}/social`)); }
    catch (e) { setErr(e instanceof Error ? e.message : "Could not create the posts"); }
    finally { setBusy(false); }
  };
  return (
    <details className="rounded-lg border border-slate-200 p-3" open={!!s}>
      <summary className="cursor-pointer text-sm font-semibold">Social media versions (Facebook, X, LinkedIn, YouTube)</summary>
      <div className="mt-3 space-y-3">
        <div className="flex items-center gap-3">
          <Button variant="secondary" onClick={run} disabled={busy}>{busy ? "Writing…" : s ? "Write again" : "Create social posts"}</Button>
          <span className="text-xs text-slate-500">Rewritten for each platform from this article&apos;s own facts. Replace {"{URL}"} with the page link after publishing.</span>
        </div>
        <ErrorText error={err} />
        {s && <>
          <p className="text-xs text-slate-500"><DataLabel label="ai" /> {s.model} · {fmtDate(s.generated_at)}</p>
          <CopyBlock title="Facebook post" text={s.facebook_post} />
          <CopyBlock title={`X (Twitter) thread · ${s.x_thread.length} posts`} text={s.x_thread.map((t, i) => `${i + 1}/ ${t}`).join("\n\n")} />
          <CopyBlock title="LinkedIn post" text={s.linkedin_post} />
          <CopyBlock title="YouTube" text={`Title: ${s.youtube.title}\n\nDescription:\n${s.youtube.description}\n\nTags: ${s.youtube.tags.join(", ")}\n\nScript outline:\n${s.youtube.script_outline.map((x, i) => `${i + 1}. ${x}`).join("\n")}\n\nShorts ideas:\n${s.youtube.shorts_ideas.map((x) => `- ${x}`).join("\n")}`} />
          <CopyBlock title="Open Graph + Twitter Card tags (paste in <head>)" text={s.og_twitter_tags} />
        </>}
      </div>
    </details>
  );
}

function DraftCard({ a, onChange, initialOpen = false }: { a: Approval; onChange: () => void; initialOpen?: boolean }) {
  const p = a.payload as { draft: Draft; checks: Checks; label: Label };
  const [d, setD] = useState<Draft>(p.draft);
  const [checks, setChecks] = useState<Checks>(p.checks);
  const [error, setError] = useState("");
  const [open, setOpen] = useState(initialOpen);
  const [view, setView] = useState<"article" | "edit">("article");
  const pending = a.decision === "pending";
  const dirty = JSON.stringify(d) !== JSON.stringify(p.draft);
  const set = (k: keyof Draft) => (e: { target: { value: string } }) => setD({ ...d, [k]: e.target.value });

  async function save() {
    setError("");
    try {
      const out = await api.put<Approval>(`/api/approvals/${a.id}/content`, {
        title_tag: d.title_tag, meta_description: d.meta_description, h1: d.h1, direct_answer: d.direct_answer,
        body_markdown: d.body_markdown, faq: d.faq });
      setChecks((out.payload as { checks: Checks }).checks);
      onChange();
    } catch (e) { setError(e instanceof Error ? e.message : "Save failed"); }
  }
  async function decide(decision: "approved" | "rejected") {
    setError("");
    try { await api.post(`/api/approvals/${a.id}/decision`, { decision }); onChange(); }
    catch (e) { setError(e instanceof Error ? e.message : "Failed"); }
  }
  async function download(format: "html" | "md" | "docx" | "pdf") {
    setError("");
    try {
      const b = await api.blob(format === "pdf" ? `/api/approvals/${a.id}/export.pdf` : `/api/approvals/${a.id}/export?format=${format}`);
      const el = document.createElement("a");
      el.href = URL.createObjectURL(b);
      el.download = `${(d.h1 || a.target).toLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/^-|-$/g, "") || "article"}.${format}`;
      el.click();
    } catch (e) { setError(e instanceof Error ? e.message : "Download failed"); }
  }
  async function remove() {
    const name = d.title_tag || a.target;
    if (!window.confirm(`Delete "${name}"?\n\nThe article is removed for good. The research it was written from stays in the Research Library.`)) return;
    setError("");
    try { await api.del(`/api/approvals/${a.id}/content`); onChange(); }
    catch (e) { setError(e instanceof Error ? e.message : "Delete failed"); }
  }
  const markdown = `# ${d.h1}\n\n${d.direct_answer}\n\n${d.body_markdown}\n\n## FAQ\n\n${d.faq.map((f) => `### ${f.q}\n\n${f.a}`).join("\n\n")}`;

  return (
    <Card title={<span>{d.title_tag || a.target} <DataLabel label={p.label?.data_label === "heuristic" ? "heuristic" : "ai"} /></span>}
      actions={<div className="flex gap-2">
        <Button onClick={() => download("pdf")} disabled={dirty}>Download PDF</Button>
        <Button variant="secondary" onClick={() => setOpen(!open)}>{open ? "Hide" : "Open"}</Button>
        <button onClick={remove} title="Delete this article"
          className="rounded-lg border border-red-200 bg-white px-3 py-2 text-sm font-medium text-red-700 hover:bg-red-50">Delete</button></div>}>
      {!open && <ErrorText error={error} />}
      <div className="flex flex-wrap items-center gap-2 text-xs text-slate-600">
        <span className={`rounded px-2 py-0.5 font-semibold ${p.label?.data_label === "heuristic" ? "bg-amber-50 text-amber-800" : "bg-violet-50 text-violet-800"}`}>{p.label?.text ?? "AI-generated"}</span>
        {p.label?.edited_by_user && <span>edited by you {fmtDate((p.label as Label & { edited_at?: string }).edited_at)}</span>}
        {(() => {
          const n = articleWords(d);
          const t = (a.payload as { target_words?: [number, number] }).target_words;
          const ok = !t || !t[0] || n >= t[0];
          return <span className={`rounded px-2 py-0.5 font-bold ${ok ? "bg-slate-900 text-white" : "bg-amber-100 text-amber-900"}`}>
            {n.toLocaleString()} words{t && t[0] ? ` · target ${t[0].toLocaleString()}–${t[1].toLocaleString()}` : ""}</span>;
        })()}
        {p.label?.generated_at && <span>{fmtDate(p.label.generated_at)}</span>}
        <span>Keyword: <b>{a.target}</b></span> <span>Checks: <Pill value={checks.status} /></span>
        {checks.content_score && <span>Content score: <b>{checks.content_score.score ?? "—"}</b>{checks.content_score.score !== null && "/100"}</span>}
        <span>Decision: <Pill value={a.decision} /></span> {a.execution_detail && <span>{a.execution_detail}</span>}
      </div>
      {open && (
        <div className="mt-4 grid gap-4 xl:grid-cols-[1fr_380px]">
          <div className="space-y-3">
            <div className="flex gap-1 text-sm">{(["article", "edit"] as const).map((v) => (
              <button key={v} onClick={() => setView(v)} className={`rounded-md px-3 py-1.5 ${view === v ? "bg-slate-900 text-white" : "bg-slate-100 text-slate-700 hover:bg-slate-200"}`}>
                {v === "article" ? "Content" : "Edit"}</button>))}
              <button className="ml-auto rounded-md bg-slate-100 px-3 py-1.5 text-slate-700 hover:bg-slate-200" onClick={() => navigator.clipboard.writeText(markdown)}>Copy content</button>
              <button disabled={dirty} title={dirty ? "Save your edits first" : undefined} onClick={() => download("pdf")}
                className="rounded-md bg-slate-900 px-3 py-1.5 font-medium text-white hover:bg-black disabled:opacity-50">PDF</button>
              <button disabled={dirty} title={dirty ? "Save your edits first" : undefined} onClick={() => download("docx")}
                className="rounded-md bg-slate-100 px-3 py-1.5 text-slate-700 hover:bg-slate-200 disabled:opacity-50">Word</button></div>
            {view === "article" ? <ArticlePreview d={d} /> : <>
            <Field label={`Title tag (${d.title_tag.length}/60)`}><input className={inputCls} value={d.title_tag} onChange={set("title_tag")} disabled={!pending} /></Field>
            <Field label={`Meta description (${d.meta_description.length}/160)`}><textarea className={inputCls} rows={2} value={d.meta_description} onChange={set("meta_description")} disabled={!pending} /></Field>
            <Field label="H1"><input className={inputCls} value={d.h1} onChange={set("h1")} disabled={!pending} /></Field>
            <Field label={`Direct answer (${d.direct_answer.split(/\s+/).filter(Boolean).length} words, target 40-60)`}>
              <textarea className={inputCls} rows={3} value={d.direct_answer} onChange={set("direct_answer")} disabled={!pending} /></Field>
            <Field label="Body (Markdown)"><textarea className={`${inputCls} font-mono text-xs`} rows={22} value={d.body_markdown} onChange={set("body_markdown")} disabled={!pending} /></Field>
            <div><div className="mb-1 text-sm font-semibold">FAQ</div>{d.faq.map((f, i) => (
              <div key={i} className="mb-2 rounded border border-slate-200 p-2">
                <input className={`${inputCls} mb-1 font-semibold`} value={f.q} disabled={!pending}
                  onChange={(e) => { const faq = [...d.faq]; faq[i] = { ...f, q: e.target.value }; setD({ ...d, faq }); }} />
                <textarea className={inputCls} rows={2} value={f.a} disabled={!pending}
                  onChange={(e) => { const faq = [...d.faq]; faq[i] = { ...f, a: e.target.value }; setD({ ...d, faq }); }} />
              </div>))}</div>
            </>}
            <ErrorText error={error} />
            <div className="flex flex-wrap gap-2">
              {pending && <Button variant="secondary" onClick={save} disabled={!dirty}>Save and re-check</Button>}
              {pending && <Button onClick={() => decide("approved")} disabled={dirty || !checks.can_approve}>Approve</Button>}
              {pending && <Button variant="secondary" onClick={() => decide("rejected")}>Reject</Button>}
              <Button variant="secondary" onClick={() => navigator.clipboard.writeText(markdown)}>Copy as Markdown</Button>
              <span className="ml-auto flex items-center gap-1 text-xs text-slate-500">Download:
                {(["pdf", "docx", "html", "md"] as const).map((f) => (
                  <button key={f} disabled={dirty} title={dirty ? "Save your edits first" : undefined}
                    className="rounded-md border border-slate-300 bg-white px-2 py-1 text-slate-700 hover:bg-slate-50 disabled:opacity-50"
                    onClick={() => download(f)}>{{ pdf: "PDF", html: "HTML", md: "Markdown", docx: "Word" }[f]}</button>))}</span>
            </div>
            <a href={`/content/editor?approval=${a.id}`}
              className="flex items-center justify-between rounded-xl border border-violet-200 bg-violet-50 px-4 py-3 text-sm text-violet-900 hover:bg-violet-100">
              <span><b>Open the optimisation editor</b>: live Content Score against the top pages, term ranges, questions,
                entities, competitor exclusion, internal links, versions and Auto-Optimize.</span><span aria-hidden>→</span></a>
            <SocialPanel approvalId={a.id} initial={(a.payload as { social?: Social }).social} />
            {pending && dirty && <p className="text-xs text-slate-500">Save your edits first; the checks run again on every save.</p>}
          </div>
          <div className="space-y-3">
            {checks.content_score && <ScorePanel s={checks.content_score} />}
            {d.surfer_score && <SurferPanel s={d.surfer_score} />}
            <LinksPanel d={d} />
            {!checks.can_approve && <div className="rounded bg-red-50 p-2 text-xs text-red-800">
              <b>Before you can approve:</b>
              <ul className="ml-4 list-disc">{(checks.blocking?.length ? checks.blocking : [`${checks.facts_needed.length} [FACT NEEDED] marker(s)`]).map((b) => <li key={b}>{b}</li>)}</ul></div>}
            <details className="rounded border border-slate-200 p-3">
              <summary className="cursor-pointer text-sm font-semibold">Checks: {checks.checks.filter((c) => c.status === "pass").length} passed ·{" "}
                {checks.checks.filter((c) => c.status === "warn").length} to improve · {checks.checks.filter((c) => c.status === "fail").length} to fix <DataLabel label="heuristic" /></summary>
              <div className="mt-2">
              {["Google", "AI search", "Local", "Facts"].map((g) => {
                const list = checks.checks.filter((c) => (c.group ?? "Google") === g);
                if (!list.length) return null;
                return (
                  <div key={g} className="mb-3">
                    <div className="mb-1 text-[11px] font-bold uppercase tracking-wide text-slate-500">{g === "AI search" ? "AI Overviews & LLMs" : g}</div>
                    <ul className="space-y-1.5 text-xs">{list.map((c) => (
                      <li key={c.name} className="flex items-start gap-2"><span className="w-14 shrink-0"><Pill value={c.status} /></span><div><b>{c.name.replace(/_/g, " ")}</b>
                        <div className="text-slate-600">{c.detail}</div>
                        {c.basis && <div className="text-[11px] text-slate-400">Why: {c.basis}</div>}</div></li>))}</ul>
                  </div>);
              })}
              <p className="mt-2 text-xs text-slate-500">{checks.word_count} words · keyword density {checks.keyword_density}%</p>
              </div>
            </details>
            {checks.flagged_facts.length > 0 && (
              <div className="rounded border border-amber-200 bg-amber-50/50 p-3 text-xs">
                <div className="mb-1 font-semibold">Not in your approved facts: verify</div>
                <ul className="space-y-0.5">{checks.flagged_facts.map((f, i) => (
                  <li key={i}><span className="text-slate-500">{f.kind}:</span> <b>{f.value}</b> <span className={f.found_in === "nowhere" ? "text-red-700" : "text-slate-500"}>
                    ({f.found_in === "nowhere" ? "not in any source" : "only in research data"})</span></li>))}</ul>
              </div>
            )}
            {(p.draft.claims_to_verify?.length ?? 0) > 0 && (
              <div className="rounded border border-slate-200 p-3 text-xs"><div className="mb-1 font-semibold">Claims the writer asked you to verify</div>
                <ul className="ml-4 list-disc">{p.draft.claims_to_verify!.map((c, i) => <li key={i}>{c}</li>)}</ul></div>
            )}
            <div className="rounded border border-slate-200 p-3 text-xs text-slate-600">
              <p><b>Schema:</b> {p.draft.schema_suggestion || "—"}</p>
              {p.draft.schema_jsonld && (<details className="mt-1"><summary className="cursor-pointer">JSON-LD from your facts (copy into the page)</summary>
                <pre className="mt-1 max-h-60 overflow-auto rounded bg-slate-900 p-2 text-[11px] text-slate-100">{p.draft.schema_jsonld}</pre>
                <button className="mt-1 text-blue-700" onClick={() => navigator.clipboard.writeText(`<script type="application/ld+json">\n${p.draft.schema_jsonld}\n</script>`)}>Copy script tag</button>
                <p className="mt-1 text-slate-400">Replace any [FACT NEEDED] first, then test it in Google&apos;s Rich Results Test.</p></details>)}

            </div>
          </div>
        </div>
      )}
    </Card>
  );
}
