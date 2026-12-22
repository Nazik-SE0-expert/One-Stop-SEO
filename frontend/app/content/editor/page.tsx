"use client";

import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { Suspense, useCallback, useEffect, useMemo, useRef, useState } from "react";
import { api } from "@/lib/api";
import { Shell } from "@/components/ui";
import { download, when } from "@/components/research/Library";
import { CountUp, Gauge, scoreColor } from "@/components/viz/Gauge";

type Part = { name: string; weight: number; value: number | null; how: string };
type Term = { term: string; pages: number; of: number; min: number; max: number; count: number; status: "missing" | "low" | "ok" | "high"; example_urls: string[] };
type Analysis = {
  scores: { content: number | null; seo: number | null; ai_search: number | null; competitor_average: number | null; target: number | null;
    seo_parts: Part[]; ai_parts: Part[]; note: string };
  keyword: { keyword: string; count: number; density_pct: number; density_limit: number; placement: Record<string, boolean> };
  terms: Term[]; terms_method: string; terms_pages: number;
  entities: { name: string; pages: number; present: boolean; wikidata: { id: string; description: string; url: string } | null }[];
  structure: { metric: string; value: number; range: { min: number; median: number; max: number } | null; status: string }[];
  questions: { question: string; covered: boolean; as_heading: boolean }[]; topics: { topic: string; covered: boolean }[];
  internal_links: { url: string; title: string; anchor: string; reason: string; linked: boolean }[];
  alerts: string[]; readability: { flesch: number | null; avg_sentence_words: number | null; long_sentences_pct: number | null };
  competitors: { url: string; rank: number | null; title: string; words: number; h2: number; content_score: number | null }[];
  all_competitors: { url: string; rank: number | null; title: string; readable: boolean; excluded: boolean; not_readable_reason?: string }[];
  excluded: string[]; target_words: number;
  research: { keyword: string; country: string; collected_at: string; pages_analysed: number; pages_found: number };
};
type State = { approval_id: number; project_id: number; decision: string; markdown: string; title_tag: string; meta_description: string;
  keyword: string; country: string; excluded: string[]; versions: number };
type Version = { n: number; at: string; note: string; words: number; h1: string };

const FORMATS: [string, string, string, boolean][] = [["H2", "## ", "", true], ["H3", "### ", "", true], ["B", "**", "**", false],
  ["• List", "- ", "", true], ["Link", "[", "](https://)", false]];
const TABS = ["Scores", "Terms", "Structure", "Questions", "Competitors", "Links", "Alerts"] as const;
const TERM_COLOR = { missing: "bg-red-50 text-red-800 border-red-200", low: "bg-amber-50 text-amber-800 border-amber-200",
  ok: "bg-green-50 text-green-800 border-green-200", high: "bg-orange-100 text-orange-900 border-orange-300" };

export default function ContentEditorPage() {
  return <Suspense fallback={null}><Editor /></Suspense>;
}

function Editor() {
  const id = Number(useSearchParams().get("approval")) || null;
  const [st, setSt] = useState<State | null>(null);
  const [md, setMd] = useState("");
  const [title, setTitle] = useState("");
  const [meta, setMeta] = useState("");
  const [excluded, setExcluded] = useState<string[]>([]);
  const [an, setAn] = useState<Analysis | null>(null);
  const [busy, setBusy] = useState(false);
  const [tab, setTab] = useState<(typeof TABS)[number]>("Scores");
  const [msg, setMsg] = useState("");
  const [dirty, setDirty] = useState(false);
  const [versions, setVersions] = useState<Version[] | null>(null);
  const [termFilter, setTermFilter] = useState<"all" | Term["status"]>("all");
  const [optimizing, setOptimizing] = useState(false);
  const ta = useRef<HTMLTextAreaElement>(null);
  const pending = st?.decision === "pending";

  useEffect(() => {
    if (!id) return;
    api.get<State>(`/api/approvals/${id}/editor`).then((s) => {
      setSt(s); setMd(s.markdown); setTitle(s.title_tag); setMeta(s.meta_description); setExcluded(s.excluded || []);
    }).catch((e) => setMsg(e.message));
  }, [id]);

  // live analysis: re-scored ~0.7 s after you stop typing (or when competitors are excluded)
  const loaded = !!st;
  useEffect(() => {
    if (!id || !loaded) return;
    const t = setTimeout(() => {
      setBusy(true);
      api.post<Analysis>(`/api/approvals/${id}/analyze`, { markdown: md, excluded }).then(setAn)
        .catch((e) => setMsg(e.message)).finally(() => setBusy(false));
    }, 700);
    return () => clearTimeout(t);
  }, [id, loaded, md, excluded]);

  const words = useMemo(() => md.replace(/[#*_>`|\-\[\]()]/g, " ").split(/\s+/).filter(Boolean).length, [md]);
  const edit = (v: string) => { setMd(v); setDirty(true); };

  function wrap(before: string, after = "", line = false) {
    const el = ta.current; if (!el) return;
    const [s, e] = [el.selectionStart, el.selectionEnd];
    const sel = md.slice(s, e) || (line ? "Heading" : "text");
    const lineStart = line ? md.lastIndexOf("\n", s - 1) + 1 : s;
    const next = line ? md.slice(0, lineStart) + before + md.slice(lineStart) : md.slice(0, s) + before + sel + after + md.slice(e);
    edit(next);
    requestAnimationFrame(() => { el.focus(); const p = line ? s + before.length : s + before.length + sel.length; el.setSelectionRange(p, p); });
  }
  function insertAtCursor(text: string) {
    const el = ta.current; if (!el) return;
    const s = el.selectionStart;
    edit(md.slice(0, s) + text + md.slice(el.selectionEnd));
    requestAnimationFrame(() => { el.focus(); el.setSelectionRange(s + text.length, s + text.length); });
  }
  function find(term: string) {
    const el = ta.current; if (!el) return;
    const i = md.toLowerCase().indexOf(term.toLowerCase(), el.selectionEnd);
    const at = i >= 0 ? i : md.toLowerCase().indexOf(term.toLowerCase());
    if (at < 0) { setMsg(`"${term}" is not in the text yet.`); return; }
    el.focus(); el.setSelectionRange(at, at + term.length);
    const lines = md.slice(0, at).split("\n").length;
    el.scrollTop = Math.max(0, (lines - 5) * 20);
  }
  const save = useCallback(async () => {
    if (!id) return;
    try {
      const r = await api.put<{ versions: number }>(`/api/approvals/${id}/markdown`, { markdown: md, title_tag: title, meta_description: meta });
      setDirty(false); setMsg(`Saved. The previous text is kept as version ${r.versions}.`); setVersions(null);
      setSt((o) => o && { ...o, versions: r.versions });
    } catch (e) { setMsg((e as Error).message); }
  }, [id, md, title, meta]);
  async function optimize() {
    if (!id) return;
    setOptimizing(true); setMsg("");
    try {
      const r = await api.post<{ markdown: string; applied: { covers: string }[]; note: string }>(`/api/approvals/${id}/optimize`, { markdown: md, excluded });
      if (r.applied.length) { setMd(r.markdown); setDirty(false); setSt((o) => o && { ...o, versions: o.versions + 1 }); }
      setMsg(r.note); setVersions(null);
    } catch (e) { setMsg((e as Error).message); } finally { setOptimizing(false); }
  }
  async function showVersions() {
    if (!id) return;
    setVersions(await api.get<Version[]>(`/api/approvals/${id}/versions`));
  }
  async function restore(n: number) {
    if (!id || !confirm("Replace the current text with this version? The current text is kept as a version first.")) return;
    const r = await api.post<{ markdown: string }>(`/api/approvals/${id}/versions/${n}/restore`);
    setMd(r.markdown); setDirty(false); setVersions(null); setMsg(`Version ${n + 1} restored.`);
    setSt((o) => o && { ...o, versions: o.versions + 1 });
  }
  useEffect(() => {
    const k = (e: KeyboardEvent) => { if ((e.ctrlKey || e.metaKey) && e.key === "s") { e.preventDefault(); if (pending) save(); } };
    window.addEventListener("keydown", k);
    return () => window.removeEventListener("keydown", k);
  }, [save, pending]);

  const s = an?.scores;
  const terms = (an?.terms ?? []).filter((t) => termFilter === "all" || t.status === termFilter);
  return (
    <Shell>
      <div className="mb-4 flex flex-wrap items-center gap-3">
        <Link href="/content" className="text-sm text-violet-700 hover:underline">← Content Writer</Link>
        <h1 className="text-xl font-bold">Content editor{st ? `: ${st.keyword}` : ""}</h1>
        {an && <span className="text-xs text-slate-500">Scored against {an.research.pages_analysed} of {an.research.pages_found} top pages for “{an.research.keyword}” ({an.research.country}), researched {when(an.research.collected_at)}</span>}
      </div>
      {msg && <p className="mb-3 rounded-lg bg-slate-900 px-3 py-2 text-sm text-white">{msg} <button className="ml-2 text-slate-400" onClick={() => setMsg("")}>×</button></p>}
      {!id ? <p className="text-slate-600">Open a draft from the <Link href="/content" className="text-violet-700 underline">Content Writer</Link> to edit it here.</p> :
        !st ? <div className="skeleton h-96" /> : (
        <div className="grid gap-4 xl:grid-cols-[minmax(0,1fr)_400px]">
          {/* ---------------- editor ---------------- */}
          <section className="flex min-h-[75vh] min-w-0 flex-col rounded-2xl border border-slate-200 bg-white shadow-sm">
            <div className="grid gap-2 border-b border-slate-100 p-3 md:grid-cols-2">
              <label className="text-xs text-slate-500">Title tag ({title.length}/60)
                <input value={title} onChange={(e) => { setTitle(e.target.value); setDirty(true); }} disabled={!pending}
                  className={`mt-0.5 w-full rounded-md border px-2 py-1.5 text-sm text-slate-900 ${title.length > 60 ? "border-amber-400" : "border-slate-300"}`} /></label>
              <label className="text-xs text-slate-500">Meta description ({meta.length}/160)
                <input value={meta} onChange={(e) => { setMeta(e.target.value); setDirty(true); }} disabled={!pending}
                  className={`mt-0.5 w-full rounded-md border px-2 py-1.5 text-sm text-slate-900 ${meta.length > 160 ? "border-amber-400" : "border-slate-300"}`} /></label>
            </div>
            <div className="flex flex-wrap items-center gap-1 border-b border-slate-100 px-3 py-2 text-sm">
              {FORMATS.map(([l, before, after, line]) =>
                <button key={l} onClick={() => wrap(before, after, line)} disabled={!pending} className="rounded-md px-2 py-1 font-medium text-slate-700 hover:bg-slate-100 disabled:opacity-40">{l}</button>)}
              <span className="ml-auto text-xs text-slate-500"><b className="text-slate-800">{words.toLocaleString()}</b> words{an?.target_words ? ` · target ≈ ${an.target_words.toLocaleString()}` : ""}</span>
            </div>
            <textarea ref={ta} value={md} onChange={(e) => edit(e.target.value)} readOnly={!pending} spellCheck
              className="min-h-[60vh] flex-1 resize-none p-4 font-mono text-[13px] leading-5 text-slate-800 outline-none" />
            <div className="flex flex-wrap items-center gap-2 border-t border-slate-100 p-3 text-sm">
              {pending && <button onClick={save} disabled={!dirty} className="rounded-lg bg-violet-600 px-4 py-2 font-semibold text-white hover:bg-violet-700 disabled:opacity-40">Save (Ctrl+S)</button>}
              {pending && <button onClick={optimize} disabled={optimizing || dirty} title={dirty ? "Save first" : "Adds missing terms, questions and entities using facts from the researched pages"}
                className="rounded-lg border border-violet-300 bg-violet-50 px-3 py-2 font-medium text-violet-800 hover:bg-violet-100 disabled:opacity-40">
                {optimizing ? "Optimising…" : "✦ Auto-Optimize"}</button>}
              <button onClick={showVersions} className="rounded-lg border border-slate-300 px-3 py-2 hover:bg-slate-50">Versions ({st.versions})</button>
              <button onClick={() => navigator.clipboard.writeText(md).then(() => setMsg("Copied."))} className="rounded-lg border border-slate-300 px-3 py-2 hover:bg-slate-50">Copy</button>
              <span className="ml-auto flex items-center gap-1 text-xs text-slate-500">Export{dirty ? " (save first)" : ""}:
                {([["pdf", "PDF", `/api/approvals/${id}/export.pdf`], ["docx", "Word", `/api/approvals/${id}/export?format=docx`],
                  ["html", "HTML", `/api/approvals/${id}/export?format=html`], ["md", "MD", `/api/approvals/${id}/export?format=md`]] as const).map(([ext, l, path]) =>
                  <button key={ext} disabled={dirty} onClick={() => download(path, `${st.keyword.replace(/\s+/g, "-")}.${ext}`)}
                    className="rounded-md border border-slate-300 px-2 py-1 text-slate-700 hover:bg-slate-50 disabled:opacity-40">{l}</button>)}</span>
              {!pending && <span className="w-full text-xs text-amber-700">This draft was {st.decision}; it is read-only.</span>}
            </div>
            {versions && <div className="border-t border-slate-100 p-3 text-sm">
              {versions.length === 0 ? <p className="text-slate-500">No earlier versions yet. Each save keeps the previous text.</p> :
                versions.slice().reverse().map((v) => <div key={v.n} className="flex items-center gap-3 py-1">
                  <span className="w-8 text-slate-400">v{v.n + 1}</span><span className="flex-1 truncate">{when(v.at)} · {v.note} · {v.words?.toLocaleString()} words · {v.h1}</span>
                  {pending && <button onClick={() => restore(v.n)} className="text-violet-700 hover:underline">Restore</button>}</div>)}</div>}
          </section>

          {/* ---------------- guidance ---------------- */}
          <aside className="flex min-w-0 max-h-[calc(100vh-7rem)] flex-col rounded-2xl border border-slate-200 bg-white shadow-sm xl:sticky xl:top-4">
            <div className="flex items-center gap-4 border-b border-slate-100 p-4">
              <Gauge value={s?.content ?? null} size={112} label="Content" marker={s?.target} markerLabel={`Target ${s?.target}: competitor average + 5`} />
              <div className="flex-1 space-y-1.5 text-sm">
                <Row label="SEO part" v={s?.seo} /><Row label="AI-search part" v={s?.ai_search} />
                <div className="text-xs text-slate-500">Competitors avg <b className="text-slate-800">{s?.competitor_average ?? "—"}</b> · target <b className="text-slate-800">{s?.target ?? "—"}</b></div>
                <div className="text-[11px] text-slate-400">{busy ? "Re-scoring…" : "Live: updates as you type"}</div>
              </div>
            </div>
            <div className="flex flex-wrap gap-1 border-b border-slate-100 px-2 py-1.5 text-xs">
              {TABS.map((t) => <button key={t} onClick={() => setTab(t)} className={`whitespace-nowrap rounded-md px-2.5 py-1.5 font-medium ${tab === t ? "bg-slate-900 text-white" : "text-slate-600 hover:bg-slate-100"}`}>
                {t}{t === "Alerts" && an?.alerts.length ? ` (${an.alerts.length})` : t === "Terms" && an ? ` (${an.terms.filter((x) => x.status === "missing").length} missing)` : ""}</button>)}
            </div>
            <div className="min-h-0 flex-1 overflow-y-auto p-4 text-sm">
              {!an ? <div className="space-y-2">{[0, 1, 2, 3].map((i) => <div key={i} className="skeleton h-8" />)}</div> : <>
                {tab === "Scores" && <div className="space-y-4">
                  {[["SEO part (60%)", s!.seo_parts], ["AI-search part (40%)", s!.ai_parts]].map(([h, parts]) => (
                    <div key={h as string}><h3 className="mb-1.5 text-xs font-semibold uppercase tracking-wide text-slate-500">{h as string}</h3>
                      {(parts as Part[]).map((p) => <div key={p.name} className="mb-2">
                        <div className="flex justify-between text-xs"><span className="font-medium text-slate-800">{p.name} <span className="text-slate-400">· weight {p.weight}</span></span>
                          <span className="tabular-nums" style={{ color: scoreColor(p.value) }}>{p.value === null ? "n/a" : `${p.value}%`}</span></div>
                        <div className="mt-0.5 h-1.5 rounded bg-slate-100"><div className="h-1.5 rounded transition-all duration-700" style={{ width: `${p.value ?? 0}%`, background: scoreColor(p.value) }} /></div>
                        <div className="mt-0.5 text-[11px] text-slate-500">{p.how}</div></div>)}</div>))}
                  <div className="rounded-lg bg-slate-50 p-2.5 text-xs text-slate-600">
                    <b>Keyword “{an.keyword.keyword}”</b>: used {an.keyword.count}x, density {an.keyword.density_pct}% (limit {an.keyword.density_limit}%).
                    <div className="mt-1 flex flex-wrap gap-1">{Object.entries(an.keyword.placement).map(([k, v]) =>
                      <span key={k} className={`rounded px-1.5 py-0.5 ${v ? "bg-green-100 text-green-800" : "bg-red-100 text-red-800"}`}>{v ? "✓" : "✗"} {k.replace(/_/g, " ")}</span>)}</div></div>
                  <div className="rounded-lg bg-slate-50 p-2.5 text-xs text-slate-600"><b>Readability</b> (Flesch reading ease, higher = easier):{" "}
                    {an.readability.flesch ?? "n/a"} · {an.readability.avg_sentence_words ?? "n/a"} words per sentence · {an.readability.long_sentences_pct ?? "n/a"}% sentences over 25 words</div>
                  <p className="text-[11px] leading-relaxed text-slate-500">{s!.note}</p>
                </div>}
                {tab === "Terms" && <div>
                  <p className="mb-2 text-xs text-slate-500">{an.terms_method}</p>
                  <div className="mb-2 flex flex-wrap gap-1 text-xs">{(["all", "missing", "low", "ok", "high"] as const).map((f) =>
                    <button key={f} onClick={() => setTermFilter(f)} className={`rounded-full border px-2 py-0.5 ${termFilter === f ? "border-slate-900 bg-slate-900 text-white" : "border-slate-300"}`}>{f}</button>)}</div>
                  <p className="mb-2 text-[11px] text-slate-500">Each chip: <b>your uses / suggested range</b>.
                    <span className="ml-1 text-red-700">red = missing</span>, <span className="text-amber-700">amber = below range</span>,
                    <span className="text-green-700"> green = in range</span>, <span className="text-orange-800">orange = well above (overuse)</span>. Click a chip to find it in the text.</p>
                  <div className="flex flex-wrap gap-1.5">{terms.map((t) =>
                    <button key={t.term} onClick={() => find(t.term)} title={`${t.pages} of ${t.of} top pages use it · e.g. ${t.example_urls[0] ?? ""}`}
                      className={`rounded-md border px-2 py-1 text-xs ${TERM_COLOR[t.status]}`}>{t.term} <b className="tabular-nums">{t.count}/{t.min}-{t.max}</b></button>)}</div>
                  {an.terms.length === 0 && <p className="text-slate-500">No term ranges: fewer than 2 competitor pages could be read.</p>}
                  <h3 className="mb-1 mt-4 text-xs font-semibold uppercase tracking-wide text-slate-500">Entities from top pages <span className="tech normal-case text-slate-400">(heuristic, Wikidata-linked)</span></h3>
                  <div className="flex flex-wrap gap-1.5">{an.entities.map((e) =>
                    <span key={e.name} title={e.wikidata?.description || `${e.pages} pages mention it`} className={`rounded-md border px-2 py-1 text-xs ${e.present ? "border-green-200 bg-green-50 text-green-800" : "border-slate-200 bg-slate-50 text-slate-700"}`}>
                      {e.present ? "✓ " : ""}{e.name}{e.wikidata && <a href={e.wikidata.url} target="_blank" rel="noreferrer" className="ml-1 text-violet-600">↗</a>}</span>)}
                    {an.entities.length === 0 && <span className="text-slate-500">No recurring names found.</span>}</div>
                </div>}
                {tab === "Structure" && <table className="w-full text-xs"><thead><tr className="text-left text-slate-500"><th className="py-1">Metric</th><th>Yours</th><th>Top pages (25–75%)</th><th></th></tr></thead>
                  <tbody>{an.structure.map((r) => <tr key={r.metric} className="border-t border-slate-100"><td className="py-1.5 font-medium">{r.metric}</td><td className="tabular-nums"><CountUp value={r.value} /></td>
                    <td className="tabular-nums text-slate-600">{r.range ? `${r.range.min}–${r.range.max} (median ${r.range.median})` : "n/a"}</td>
                    <td>{r.status === "ok" ? <span className="text-green-700">✓</span> : r.status === "low" ? <span className="text-amber-700">add more</span> : r.status === "high" ? <span className="text-orange-700">well above</span> : ""}</td></tr>)}</tbody></table>}
                {tab === "Questions" && <div className="space-y-3">
                  <div><h3 className="mb-1 text-xs font-semibold uppercase text-slate-500">Questions searchers ask</h3>
                    {an.questions.map((q) => <div key={q.question} className="flex gap-2 py-0.5"><span className={q.covered ? "text-green-600" : "text-red-500"}>{q.covered ? "✓" : "○"}</span>
                      <button className="text-left hover:text-violet-700" onClick={() => insertAtCursor(`\n\n### ${q.question}\n\n`)} title="Insert as an H3 at the cursor">{q.question}</button></div>)}</div>
                  <div><h3 className="mb-1 text-xs font-semibold uppercase text-slate-500">Topics most top pages cover</h3>
                    {an.topics.map((t) => <div key={t.topic} className="flex gap-2 py-0.5"><span className={t.covered ? "text-green-600" : "text-red-500"}>{t.covered ? "✓" : "○"}</span>{t.topic}</div>)}</div>
                </div>}
                {tab === "Competitors" && <div>
                  <p className="mb-2 text-xs text-slate-500">Untick a page to leave it out; terms, ranges and the target are recalculated.</p>
                  {an.all_competitors.map((c) => {
                    const sc = an.competitors.find((x) => x.url === c.url);
                    return <label key={c.url} className={`mb-1.5 flex items-start gap-2 rounded-lg border p-2 ${c.readable ? "border-slate-200" : "border-dashed border-slate-200 opacity-60"}`}>
                      <input type="checkbox" className="mt-1" disabled={!c.readable} checked={c.readable && !excluded.includes(c.url)}
                        onChange={(e) => setExcluded(e.target.checked ? excluded.filter((u) => u !== c.url) : [...excluded, c.url])} />
                      <span className="min-w-0 flex-1"><span className="block truncate text-xs font-medium">{c.rank ? `#${c.rank} ` : ""}{c.title || c.url}</span>
                        <span className="block truncate text-[11px] text-slate-500">{c.url}</span>
                        <span className="text-[11px] text-slate-600">{c.readable ? (sc ? `score ${sc.content_score ?? "—"} · ${sc.words?.toLocaleString()} words · ${sc.h2} H2` : "excluded") : `not used: ${c.not_readable_reason || "could not be read"}`}</span></span></label>;
                  })}</div>}
                {tab === "Links" && <div>
                  {an.internal_links.length === 0 ? <p className="text-slate-500">No internal link suggestions. Add your website URL in the Content Writer so its pages are read.</p> :
                    an.internal_links.map((l) => <div key={l.url} className="mb-2 rounded-lg border border-slate-200 p-2">
                      <div className="truncate text-xs font-medium">{l.title || l.url}</div><div className="truncate text-[11px] text-slate-500">{l.url}</div>
                      <div className="text-[11px] text-slate-600">{l.reason}</div>
                      {l.linked ? <span className="text-xs text-green-700">✓ already linked</span> :
                        <button disabled={!pending} onClick={() => insertAtCursor(`[${l.anchor}](${l.url})`)} className="mt-1 text-xs font-medium text-violet-700 hover:underline">Insert link at cursor: “{l.anchor}”</button>}</div>)}</div>}
                {tab === "Alerts" && (an.alerts.length === 0 ? <p className="text-green-700">No over-optimisation or repetition found.</p> :
                  <ul className="space-y-2">{an.alerts.map((a) => <li key={a} className="rounded-lg bg-amber-50 p-2 text-amber-900">{a}</li>)}</ul>)}
              </>}
            </div>
          </aside>
        </div>)}
    </Shell>
  );
}

function Row({ label, v }: { label: string; v: number | null | undefined }) {
  return <div><div className="flex justify-between text-xs"><span className="text-slate-600">{label}</span><b style={{ color: scoreColor(v) }}><CountUp value={v} /></b></div>
    <div className="mt-0.5 h-1.5 rounded bg-slate-100"><div className="h-1.5 rounded transition-all duration-700" style={{ width: `${v ?? 0}%`, background: scoreColor(v) }} /></div></div>;
}
