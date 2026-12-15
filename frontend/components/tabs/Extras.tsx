"use client";

import { useState } from "react";
import { AgentResult, api, Project } from "@/lib/api";
import { Button, Card, DataLabel, Empty, ErrorText, Field, inputCls } from "../ui";
import { fmtDate, lines, useData } from "./common";

async function save(path: string, name: string) {
  const blob = await api.blob(path);
  const a = document.createElement("a");
  a.href = URL.createObjectURL(blob); a.download = name; a.click();
}
function saveText(text: string, name: string) {
  const a = document.createElement("a");
  a.href = URL.createObjectURL(new Blob([text], { type: "text/plain" })); a.download = name; a.click();
}

/* ---------- llms.txt + robots.txt ---------- */
type Robots = { text: string; current: string; notes: string[]; blocked_bots: string[]; wordpress: boolean };

export function AiFilesGenerator({ project }: { project: Project }) {
  const [llms, setLlms] = useState("");
  const [robots, setRobots] = useState<Robots | null>(null);
  const [opts, setOpts] = useState({ allow_ai_search: true, allow_ai_training: true, extra: "" });
  const [err, setErr] = useState("");
  async function run(fn: () => Promise<void>) { setErr(""); try { await fn(); } catch (e) { setErr(e instanceof Error ? e.message : "Failed"); } }
  return (
    <div className="grid gap-4 lg:grid-cols-2">
      <Card title={<span>llms.txt generator <DataLabel label="measured" /></span>} actions={<Button variant="secondary" onClick={() => run(async () => setLlms(await api.text(`/api/projects/${project.id}/generate/llms.txt`)))}>Generate</Button>}>
        <p className="text-sm text-slate-600">A Markdown index of your indexable pages (from the latest audit) for AI tools, following the llmstxt.org proposal. It is optional and not an official standard: upload it to your site root as <code>/llms.txt</code>.</p>
        {llms && <><textarea className={`${inputCls} mt-2 font-mono text-xs`} rows={12} value={llms} onChange={(e) => setLlms(e.target.value)} />
          <div className="mt-2 flex gap-3 text-sm"><button className="text-blue-700" onClick={() => navigator.clipboard.writeText(llms)}>Copy</button><button className="text-blue-700" onClick={() => saveText(llms, "llms.txt")}>Download</button></div></>}
      </Card>
      <Card title="robots.txt generator">
        <label className="flex items-center gap-2 text-sm"><input type="checkbox" checked={opts.allow_ai_search} onChange={(e) => setOpts({ ...opts, allow_ai_search: e.target.checked })} /> Allow AI search bots (ChatGPT search, Perplexity, Claude search)</label>
        <label className="flex items-center gap-2 text-sm"><input type="checkbox" checked={opts.allow_ai_training} onChange={(e) => setOpts({ ...opts, allow_ai_training: e.target.checked })} /> Allow AI training bots (GPTBot, ClaudeBot, Google-Extended, CCBot)</label>
        <div className="mt-2"><Field label="Extra paths to block (optional)" hint="One per line, e.g. /staging/"><textarea className={inputCls} rows={2} value={opts.extra} onChange={(e) => setOpts({ ...opts, extra: e.target.value })} /></Field></div>
        <div className="mt-2"><Button onClick={() => run(async () => setRobots(await api.post<Robots>(`/api/projects/${project.id}/generate/robots`,
          { allow_ai_search: opts.allow_ai_search, allow_ai_training: opts.allow_ai_training, extra_disallow: lines(opts.extra) })))}>Generate</Button></div>
        {robots && <div className="mt-3 grid gap-2 md:grid-cols-2">
          <div><p className="text-xs font-semibold text-slate-500">Current (live)</p><pre className="max-h-64 overflow-auto rounded bg-slate-50 p-2 text-xs">{robots.current || "(no robots.txt)"}</pre></div>
          <div><p className="text-xs font-semibold text-slate-500">Proposed</p><pre className="max-h-64 overflow-auto rounded bg-violet-50 p-2 text-xs">{robots.text}</pre>
            <div className="mt-1 flex gap-3 text-sm"><button className="text-blue-700" onClick={() => navigator.clipboard.writeText(robots.text)}>Copy</button><button className="text-blue-700" onClick={() => saveText(robots.text, "robots.txt")}>Download</button></div></div>
          {robots.notes.length > 0 && <ul className="ml-4 list-disc text-xs text-slate-600 md:col-span-2">{robots.notes.map((n) => <li key={n}>{n}</li>)}</ul>}
        </div>}
        <p className="mt-2 text-xs text-slate-500">Nothing is changed on your site. Replace your robots.txt yourself after review.</p>
      </Card>
      <div className="lg:col-span-2"><ErrorText error={err} /></div>
    </div>
  );
}

/* ---------- content calendar + bulk ---------- */
type CalItem = { date: string; keyword: string; page_type: string; secondary: string[]; priority_basis: string; status: string };
type Cal = { items: CalItem[]; skipped_existing: { keyword: string; existing_page: string }[]; unscheduled: number; method: string; source_seed: string };

export function ContentPlanner({ project }: { project: Project }) {
  const res = useData<AgentResult<Cal>[]>(`/api/projects/${project.id}/results?result_type=content_calendar`);
  const [form, setForm] = useState({ weeks: 8, per_week: 2, start: new Date().toISOString().slice(0, 10) });
  const [picked, setPicked] = useState<string[]>([]);
  const [words, setWords] = useState(1500);
  const [msg, setMsg] = useState("");
  const [err, setErr] = useState("");
  const cal = res.data?.[0];
  async function make() {
    setErr("");
    try { await api.post(`/api/projects/${project.id}/content-calendar`, form); res.reload(); setPicked([]); }
    catch (e) { setErr(e instanceof Error ? e.message : "Failed"); }
  }
  async function bulk() {
    setErr(""); setMsg("");
    try {
      const out = await api.post<{ tasks: number[]; note: string }>(`/api/projects/${project.id}/content/bulk`,
        { keywords: picked, settings: { min_words: Math.round(words * 0.9), max_words: Math.round(words * 1.1), country: project.target_country } });
      setMsg(`${out.tasks.length} articles queued. ${out.note}`); setPicked([]);
    } catch (e) { setErr(e instanceof Error ? e.message : "Failed"); }
  }
  return (
    <Card title={<span>Content calendar and bulk writing <DataLabel label="heuristic" /></span>}>
      <div className="grid gap-3 md:grid-cols-4">
        <Field label="Weeks"><input type="number" min={1} max={26} className={inputCls} value={form.weeks} onChange={(e) => setForm({ ...form, weeks: Number(e.target.value) })} /></Field>
        <Field label="Posts per week"><input type="number" min={1} max={7} className={inputCls} value={form.per_week} onChange={(e) => setForm({ ...form, per_week: Number(e.target.value) })} /></Field>
        <Field label="Start"><input type="date" className={inputCls} value={form.start} onChange={(e) => setForm({ ...form, start: e.target.value })} /></Field>
        <div className="flex items-end"><Button onClick={make}>Build calendar</Button></div>
      </div>
      <ErrorText error={err} />
      {cal ? <div className="mt-4">
        <div className="mb-2 flex flex-wrap items-center justify-between gap-2">
          <p className="text-xs text-slate-500">{cal.output.method} Seed: {cal.output.source_seed} · {fmtDate(cal.created_at)} · {cal.output.skipped_existing.length} topics already have a page · {cal.output.unscheduled} more topics not scheduled</p>
          <div className="flex gap-3 text-sm"><button className="text-blue-700" onClick={() => save(`/api/projects/${project.id}/content-calendar.csv`, "content-calendar.csv")}>CSV</button>
            <button className="text-blue-700" onClick={() => save(`/api/projects/${project.id}/content-calendar.ics`, "content-calendar.ics")}>Calendar (.ics)</button></div>
        </div>
        <table className="w-full text-sm"><thead><tr className="border-b text-left text-xs text-slate-500"><th className="py-1" /><th>Date</th><th>Topic</th><th>Page type</th><th>Why this topic</th></tr></thead>
          <tbody>{cal.output.items.map((it) => (
            <tr key={it.date + it.keyword} className="border-b border-slate-100 align-top">
              <td className="py-1"><input type="checkbox" checked={picked.includes(it.keyword)} onChange={(e) => setPicked(e.target.checked ? [...picked, it.keyword].slice(0, 20) : picked.filter((k) => k !== it.keyword))} /></td>
              <td className="whitespace-nowrap">{it.date}</td><td><b>{it.keyword}</b><div className="text-xs text-slate-500">{it.secondary.join(", ")}</div></td>
              <td>{it.page_type}</td><td className="text-xs text-slate-600">{it.priority_basis}</td></tr>))}</tbody></table>
        <div className="mt-3 flex flex-wrap items-end gap-3 rounded-md border border-slate-200 p-3">
          <p className="text-sm"><b>{picked.length}</b> selected (max 20)</p>
          <Field label="Words per article"><input type="number" min={300} max={6000} step={100} className={`${inputCls} w-32`} value={words} onChange={(e) => setWords(Number(e.target.value))} /></Field>
          <Button disabled={!picked.length} onClick={bulk}>Write selected (one at a time)</Button>
          <p className="w-full text-xs text-slate-500">Each article goes through the normal research, writing and checks, and waits for your approval in the drafts list.</p>
          {msg && <p className="w-full text-sm text-green-700">{msg}</p>}
        </div>
      </div> : res.data && <div className="mt-3"><Empty>No calendar yet. It is built from your latest Keyword Research clusters.</Empty></div>}
    </Card>
  );
}
