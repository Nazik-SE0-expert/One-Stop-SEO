"use client";

import Link from "next/link";
import { useState } from "react";
import { DataLabel } from "../ui";
import { downloadCsv } from "../insights/shared";
import { Explorer, KwRow } from "./types";
import { SavedApi } from "./useSaved";

const PLATFORM = new Set(["chatgpt", "ai_overviews", "gemini", "perplexity"]);
const FALLBACK = [["chatgpt", "ChatGPT"], ["ai_overviews", "Google AI Overviews"], ["gemini", "Gemini"], ["perplexity", "Perplexity"],
  ["conversational", "Conversational search queries"], ["comparison", "Comparison queries"], ["informational_questions", "Informational questions"],
  ["transactional_questions", "Transactional questions"]].map(([key, label]) => ({ key, label }));

type Item = { text: string; kind: "ai" | "collected"; group: string };

/** AI Search research. Collected keywords (real Autocomplete / Ads phrases) and AI-written suggestions are kept apart
 * and labelled; AI suggestions never carry volumes and are not claimed to be searched on any platform. */
export default function AiSearch({ o, saved, sourcesAi, projectId }: { o: Explorer; saved: SavedApi; sourcesAi: boolean; projectId: number }) {
  const ai = o.ai_search;
  const groups = ai?.groups ?? FALLBACK;
  const conversational = o.rows.filter((r) => r.question || r.words >= 6).map((r) => r.keyword);
  const rules: Record<string, string[]> = ai?.rules ?? { conversational };
  const [open, setOpen] = useState<Set<string>>(new Set(groups.slice(0, 2).map((g) => g.key)));
  const [picked, setPicked] = useState<Set<string>>(new Set());
  const [msg, setMsg] = useState("");
  const rowsBy = new Map(o.rows.map((r) => [r.keyword, r]));
  const itemsOf = (key: string): Item[] => [
    ...((ai?.ai ?? {})[key] ?? []).map((text) => ({ text, kind: "ai" as const, group: key })),
    ...(rules[key] ?? []).map((text) => ({ text, kind: "collected" as const, group: key })),
  ];
  const all = groups.flatMap((g) => itemsOf(g.key));
  const toggle = (t: string) => setPicked((p) => { const n = new Set(p); if (n.has(t)) n.delete(t); else n.add(t); return n; });
  const asRow = (t: string): KwRow => rowsBy.get(t) ?? ({ keyword: t, volume: null, cpc: null, competition: null, difficulty: null, intent: null, intent_label: null, trend: [],
    sources: ["AI suggestion"], position: null, ranking_url: null, words: t.split(" ").length, long_tail: false, low_competition: false, local: false, question: t.endsWith("?"),
    trend_change: null, opportunity: null, cluster_id: -1, cluster: "", role: "other", meta: { source: { source: ai?.ai_source ?? "AI", type: "ai_suggestion", verified: false, collected_at: o.generated_at, country: o.country, language: o.language } } } as KwRow);

  async function savePicked() {
    await saved.save([...picked].map(asRow));
    setMsg(`${picked.size} saved to ${saved.lists.find((l) => l.id === saved.listId)?.name ?? "Saved keywords"}.`);
    setPicked(new Set());
  }
  function exportAll(onlyPicked: boolean) {
    downloadCsv(`ai-search-${o.seed}.csv`, all.filter((i) => !onlyPicked || picked.has(i.text)).map((i) => ({
      group: groups.find((g) => g.key === i.group)?.label, suggestion: i.text,
      kind: i.kind === "ai" ? `AI-written (${ai?.ai_source ?? ""}), not measured` : "collected search phrase, sorted by rule",
      search_volume: i.kind === "collected" ? rowsBy.get(i.text)?.volume ?? "" : "" })));
  }

  return (
    <div className="space-y-4">
      <div className="rounded-xl border border-sky-200 bg-sky-50 p-4 text-sm text-sky-950">
        <b>How to read this.</b> <span className="inline-flex items-center gap-1 rounded bg-purple-100 px-1.5 text-xs font-semibold text-purple-800">AI-written</span> prompts are suggestions of how people
        might phrase the topic in each assistant. No AI platform publishes search volumes, so none are shown and they are not claimed to be searched.
        <span className="mx-1 inline-flex items-center gap-1 rounded bg-blue-100 px-1.5 text-xs font-semibold text-blue-800">Collected</span> items are real search phrases from this research, sorted into the groups by rule.
        {!sourcesAi && <> To get AI-written prompts per assistant, <Link href="/settings#connections" className="font-medium underline">connect Gemini (free)</Link>.</>}
        {ai?.ai_source && <span className="tech"> Written by {ai.ai_source}.</span>}
      </div>

      <div className="flex flex-wrap items-center gap-2">
        <button onClick={() => setOpen(new Set(groups.map((g) => g.key)))} className="rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-sm font-medium hover:bg-slate-50">Expand all</button>
        <button onClick={() => setOpen(new Set())} className="rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-sm font-medium hover:bg-slate-50">Collapse all</button>
        <button onClick={() => exportAll(false)} disabled={!all.length} className="rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-sm font-medium hover:bg-slate-50 disabled:opacity-50">Export all (CSV)</button>
        {picked.size > 0 && <>
          <span className="ml-2 text-sm font-medium">{picked.size} selected</span>
          <button onClick={savePicked} disabled={saved.busy} className="rounded-lg bg-violet-600 px-3 py-1.5 text-sm font-medium text-white hover:bg-violet-700 disabled:opacity-50">Save to list</button>
          <button onClick={() => { navigator.clipboard?.writeText([...picked].join("\n")); setMsg("Copied."); }} className="rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-sm font-medium">Copy</button>
          <button onClick={() => exportAll(true)} className="rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-sm font-medium">Export selected</button>
          <button onClick={() => setPicked(new Set())} className="text-sm text-slate-600 underline">Clear</button></>}
        {msg && <span className="text-sm text-green-700" role="status">{msg}</span>}
      </div>

      <div className="grid gap-3 lg:grid-cols-2">
        {groups.map((g) => {
          const items = itemsOf(g.key);
          const isOpen = open.has(g.key);
          const platform = PLATFORM.has(g.key);
          return (
            <section key={g.key} className="rounded-xl border border-slate-200 bg-white shadow-sm">
              <button onClick={() => setOpen((s) => { const n = new Set(s); if (n.has(g.key)) n.delete(g.key); else n.add(g.key); return n; })} aria-expanded={isOpen}
                className="flex w-full items-center justify-between gap-2 px-4 py-3 text-left">
                <span><b className="text-slate-900">{g.label}</b> <span className="text-sm text-slate-500">({items.length})</span>
                  <span className="block text-xs text-slate-500">{platform ? "Prompt ideas in the style this assistant is used for" : "Query style found in AI search"}</span></span>
                <span className={`text-slate-400 transition ${isOpen ? "rotate-180" : ""}`}>▾</span>
              </button>
              {isOpen && (items.length === 0
                ? <p className="border-t border-slate-100 px-4 py-4 text-sm text-slate-500">{platform ? (sourcesAi ? "The AI model returned nothing for this group." : "Needs an AI connection: there is no measured data on what people ask this assistant.") : "None of the collected keywords fit this group."}</p>
                : <ul className="max-h-80 overflow-y-auto border-t border-slate-100">
                    {items.map((i) => (
                      <li key={i.kind + i.text} className="flex items-center gap-2 border-b border-slate-50 px-4 py-2 text-sm last:border-0 hover:bg-slate-50">
                        <input type="checkbox" checked={picked.has(i.text)} onChange={() => toggle(i.text)} aria-label={`Select ${i.text}`} />
                        <span className="min-w-0 flex-1">{i.text}</span>
                        {i.kind === "ai" ? <DataLabel label="ai" /> : <span className="rounded bg-blue-100 px-1.5 py-0.5 text-[11px] font-semibold text-blue-800" title="A real search phrase collected in this research">Collected{rowsBy.get(i.text)?.volume != null && ` · ${rowsBy.get(i.text)!.volume!.toLocaleString()}/mo`}</span>}
                        <button onClick={() => navigator.clipboard?.writeText(i.text)} className="text-xs text-slate-500 hover:text-slate-900" aria-label={`Copy ${i.text}`}>Copy</button>
                      </li>))}
                  </ul>)}
            </section>);
        })}
      </div>

      {((ai?.entities?.length ?? 0) > 0 || (ai?.related_topics?.length ?? 0) > 0) && (
        <section className="rounded-xl border border-slate-200 bg-white p-4 text-sm shadow-sm">
          <h3 className="font-semibold">Entities and topics to cover <DataLabel label="ai" /></h3>
          <div className="mt-2 flex flex-wrap gap-1.5">{[...(ai?.entities ?? []), ...(ai?.related_topics ?? [])].map((e) => <span key={e} className="rounded-full bg-purple-50 px-2.5 py-1 text-xs text-purple-900">{e}</span>)}</div>
        </section>)}
      <p className="text-xs text-slate-500">Use these to check how assistants answer: <Link className="text-violet-700 underline" href={`/geo?project=${projectId}&${[...picked].slice(0, 10).map((q) => `question=${encodeURIComponent(q)}`).join("&")}`}>check {picked.size ? "the selected prompts" : "prompts"} in AI answers</Link>.</p>
    </div>
  );
}
