"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { createPortal } from "react-dom";
import { api } from "@/lib/api";
import { DataLabel } from "../ui";
import { fmtNum } from "../insights/shared";

export type Brief = {
  keyword: string; page_type: string; intent: string; intent_source: string; suggested_url: string; h1: string;
  outline: { h2: string; h3: string[]; covers: string[] }[]; outline_source: string;
  secondary_keywords: { keyword: string; volume: number | null }[]; questions: string[]; entities: string[]; related_topics: string[]; entities_source: string;
  internal_links: { anchor: string; url: string; direction: string; why: string }[];
  serp: { source: string; is_google: boolean; fetched_at: string; features: string[] | null; top: { rank: number; url: string; title: string }[];
    common_headings: { heading: string; pages: number }[]; summary: { pages_read: number; median_words: number | null }; ai_overview: string | null };
  target_length: number | null; target_length_note: string; metrics: Record<string, number | null>; generated_at: string;
};

export function briefMarkdown(b: Brief) {
  const L = [`# Content brief: ${b.keyword}`, "", `- Page type: ${b.page_type}`, `- Search intent: ${b.intent} (${b.intent_source})`, `- Suggested URL: ${b.suggested_url}`,
    b.target_length ? `- Target length: about ${b.target_length} words (${b.target_length_note})` : `- Target length: ${b.target_length_note}`, "", `## Suggested H1`, b.h1, "",
    `## Heading structure (${b.outline_source})`, ...b.outline.flatMap((o) => [`- H2: ${o.h2}`, ...o.h3.map((h) => `  - H3: ${h}`)]), "",
    "## Secondary keywords", ...b.secondary_keywords.map((s) => `- ${s.keyword}${s.volume !== null ? ` (${s.volume}/mo)` : ""}`), "",
    "## Related questions", ...b.questions.map((q) => `- ${q}`), "", `## Important entities and topics (${b.entities_source})`, ...[...b.entities, ...b.related_topics].map((e) => `- ${e}`), "",
    "## Internal links", ...b.internal_links.filter((l) => l.url).map((l) => `- ${l.direction}: [${l.anchor}](${l.url}): ${l.why}`), "",
    `## Who ranks now (${b.serp.source}${b.serp.is_google ? "" : ", not Google"}, ${new Date(b.serp.fetched_at).toLocaleDateString()})`, ...b.serp.top.map((t) => `${t.rank}. ${t.title}: ${t.url}`)];
  return L.join("\n");
}

/** Content brief for a keyword or a cluster, built from the run's data and live SERP research. */
export default function BriefPanel({ projectId, resultId, target, onClose }: { projectId: number; resultId: number; target: { keyword?: string; clusterId?: number }; onClose: () => void }) {
  const [b, setB] = useState<Brief | null>(null);
  const [error, setError] = useState("");
  const [copied, setCopied] = useState(false);
  useEffect(() => {
    let live = true;
    api.post<Brief>(`/api/projects/${projectId}/keyword-research/brief`, { result_id: resultId, keyword: target.keyword ?? "", cluster_id: target.clusterId ?? null })
      .then((x) => { if (live) setB(x); }).catch((e) => { if (live) setError((e as Error).message); });
    return () => { live = false; };
  }, [projectId, resultId, target.keyword, target.clusterId]);
  useEffect(() => { const k = (e: KeyboardEvent) => e.key === "Escape" && onClose(); window.addEventListener("keydown", k); return () => window.removeEventListener("keydown", k); }, [onClose]);

  const download = () => {
    if (!b) return;
    const a = document.createElement("a");
    a.href = URL.createObjectURL(new Blob([briefMarkdown(b)], { type: "text/markdown" }));
    a.download = `brief-${b.keyword.replace(/\W+/g, "-")}.md`; a.click(); URL.revokeObjectURL(a.href);
  };
  return createPortal(
    <div className="fixed inset-0 z-[70] flex justify-end bg-slate-900/40 backdrop-blur-sm" role="dialog" aria-modal="true" aria-label="Content brief" onClick={onClose}>
      <div className="h-full w-full max-w-3xl overflow-y-auto bg-white shadow-2xl" onClick={(e) => e.stopPropagation()}>
        <div className="sticky top-0 z-10 flex flex-wrap items-center gap-2 border-b border-slate-200 bg-white/95 px-5 py-3 backdrop-blur">
          <h2 className="mr-auto text-lg font-semibold">Content brief{b ? `: ${b.keyword}` : ""}</h2>
          {b && <>
            <button onClick={() => { navigator.clipboard?.writeText(briefMarkdown(b)); setCopied(true); setTimeout(() => setCopied(false), 1500); }} className="rounded-lg border border-slate-300 px-3 py-1.5 text-sm font-medium hover:bg-slate-50">{copied ? "Copied ✓" : "Copy"}</button>
            <button onClick={download} className="rounded-lg border border-slate-300 px-3 py-1.5 text-sm font-medium hover:bg-slate-50">Download .md</button>
            <Link href={`/content?project=${projectId}&keyword=${encodeURIComponent(b.keyword)}`} className="rounded-lg bg-violet-600 px-3 py-1.5 text-sm font-medium text-white hover:bg-violet-700">Write this content</Link></>}
          <button onClick={onClose} className="rounded-lg px-2 py-1.5 text-slate-500 hover:bg-slate-100" aria-label="Close">✕</button>
        </div>
        {error ? <p className="m-5 rounded-lg bg-red-50 p-3 text-sm text-red-700">{error}</p> : !b ? (
          <div className="space-y-3 p-5"><p className="text-sm text-slate-600">Reading the current search results and the pages that rank… this takes up to a minute.</p>{[0, 1, 2, 3].map((i) => <div key={i} className="skeleton h-16" />)}</div>
        ) : (
          <div className="space-y-5 p-5 text-sm">
            <div className="grid gap-3 sm:grid-cols-4">
              {[["Page type", b.page_type], ["Search intent", b.intent], ["Suggested URL", b.suggested_url], ["Target length", b.target_length ? `~${b.target_length.toLocaleString()} words` : "n/a"]].map(([l, v]) => (
                <div key={l} className="rounded-lg bg-slate-50 p-3"><div className="text-[11px] font-semibold uppercase tracking-wide text-slate-500">{l}</div><div className={`mt-0.5 break-words font-medium text-slate-900 ${l === "Suggested URL" ? "font-mono text-xs" : "first-letter:uppercase"}`}>{v}</div></div>))}
            </div>
            <section><h3 className="font-semibold">Suggested H1</h3><p className="mt-1 rounded-lg border border-slate-200 p-3 text-base font-semibold">{b.h1}</p></section>
            <section><h3 className="font-semibold">Heading structure <DataLabel label={b.outline_source.startsWith("AI") ? "ai" : "heuristic"} /></h3>
              <p className="text-xs text-slate-500">{b.outline_source}</p>
              <ol className="mt-2 space-y-2">{b.outline.map((o, i) => (
                <li key={i} className="rounded-lg border border-slate-200 p-3"><b>H2 · {o.h2}</b>
                  {o.h3.length > 0 && <ul className="mt-1 list-disc pl-5 text-slate-600">{o.h3.map((h) => <li key={h}>H3 · {h}</li>)}</ul>}
                  {o.covers.length > 0 && <p className="mt-1 text-[11px] text-slate-500">Covers: {o.covers.join(", ")}</p>}</li>))}</ol></section>
            <div className="grid gap-4 md:grid-cols-2">
              <section><h3 className="font-semibold">Secondary keywords</h3>
                {b.secondary_keywords.length ? <ul className="mt-1 space-y-0.5">{b.secondary_keywords.map((s) => <li key={s.keyword} className="flex justify-between gap-2"><span>{s.keyword}</span><span className="tabular-nums text-slate-500">{fmtNum(s.volume) ?? "n/a"}</span></li>)}</ul> : <p className="text-slate-500">None in this cluster.</p>}</section>
              <section><h3 className="font-semibold">Related questions</h3>
                {b.questions.length ? <ul className="mt-1 list-disc space-y-0.5 pl-5">{b.questions.map((q) => <li key={q}>{q}</li>)}</ul> : <p className="text-slate-500">No questions found in the results or keywords.</p>}</section>
            </div>
            <section><h3 className="font-semibold">Important entities and topics</h3><p className="text-xs text-slate-500">{b.entities_source}</p>
              <div className="mt-1 flex flex-wrap gap-1.5">{[...b.entities, ...b.related_topics].map((e) => <span key={e} className="rounded-full bg-slate-100 px-2.5 py-1 text-xs">{e}</span>)}</div></section>
            <section><h3 className="font-semibold">Internal linking suggestions</h3>
              <ul className="mt-1 space-y-1">{b.internal_links.map((l, i) => <li key={i} className="rounded-lg bg-slate-50 p-2">{l.url ? <><b>{l.direction}</b>: <a className="text-violet-700 underline" href={l.url} target="_blank" rel="noreferrer">{l.url.replace(/^https?:\/\/[^/]+/, "") || "/"}</a> with anchor “{l.anchor}”<div className="text-xs text-slate-500">{l.why}</div></> : <span className="text-slate-500">{l.why}</span>}</li>)}</ul></section>
            <section><h3 className="font-semibold">Who ranks now</h3>
              <p className="text-xs text-slate-500">{b.serp.source}{b.serp.is_google ? "" : " (not Google rankings)"} · {new Date(b.serp.fetched_at).toLocaleString()} · {b.serp.summary.pages_read} pages read{b.serp.features?.length ? ` · SERP features: ${b.serp.features.join(", ")}` : ""}</p>
              <ol className="mt-1 list-decimal space-y-0.5 pl-5">{b.serp.top.map((t) => <li key={t.url}><a className="text-violet-700 hover:underline" href={t.url} target="_blank" rel="noreferrer">{t.title || t.url}</a></li>)}</ol>
              {b.serp.common_headings.length > 0 && <p className="mt-2 text-xs text-slate-600">Headings used by several ranking pages: {b.serp.common_headings.map((h) => `${h.heading} (${h.pages})`).join(" · ")}</p>}</section>
          </div>)}
      </div>
    </div>, document.body);
}
