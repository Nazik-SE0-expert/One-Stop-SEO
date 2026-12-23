"use client";

import { useState } from "react";
import { api, Project } from "@/lib/api";
import { Button, Card, ErrorText, Field, inputCls, Pill } from "../ui";
import { fmtDate, lines, RunWorkflow, useData } from "./common";

type Run = { id: number; status: string; error: string | null; created_at: string; page: string; keyword: string; report_id: number | null };
type Check = { area: string; id: string; status: string; problem: string; why: string; fix: string; evidence: string; basis: string };
type Section = { n: number; title: string; status: string; summary: string; items: Record<string, unknown>[] };
type Report = {
  id: number; created_at: string; versions: number; page: string; keyword: string; approval_id: number | null;
  checks: Check[]; sections: Section[]; statuses: string[];
  ai_review: { status: string; note?: string; model?: string; label?: string; issues: Record<string, string>[] } | null;
  fixed_since_last_check?: string[]; new_failures?: string[];
};

const STATUS_CLS: Record<string, string> = {
  COMPLETED: "bg-green-100 text-green-800", PENDING: "bg-amber-100 text-amber-800", FAILED: "bg-red-100 text-red-800",
  "NOT AVAILABLE": "bg-slate-200 text-slate-700", "NOT REQUIRED": "bg-slate-100 text-slate-500",
};

function Status({ s }: { s: string }) {
  return <span className={`inline-block rounded px-2 py-0.5 text-[11px] font-semibold whitespace-nowrap ${STATUS_CLS[s] ?? "bg-slate-100"}`}>{s}</span>;
}

function show(v: unknown): string {
  if (v === null || v === undefined || v === "") return "—";
  if (typeof v === "boolean") return v ? "yes" : "no";
  if (typeof v === "string" || typeof v === "number") return String(v);
  if (Array.isArray(v)) return v.length ? v.map(show).join("; ") : "—";
  return Object.entries(v as Record<string, unknown>).map(([k, x]) => `${k.replace(/_/g, " ")}: ${show(x)}`).join(" · ");
}

/** One item of a report section: an issue (problem / why / fix), a check, or a labelled value. */
function Item({ it }: { it: Record<string, unknown> }) {
  if ("problem" in it && "fix" in it) {
    const status = (it.status as string) || (it.severity as string) || "";
    if (it.status === "pass" || it.status === "not_available") {
      return (
        <li className="flex flex-wrap items-baseline gap-2 py-1.5 text-sm">
          <Pill value={it.status === "pass" ? "pass" : "not_configured"} />
          <span className="font-medium text-slate-800">{String(it.area ?? "")} · {String(it.id ?? "")}</span>
          {it.status === "not_available" && <span className="text-slate-500">{show(it.evidence)}</span>}
        </li>);
    }
    return (
      <li className="space-y-1 py-2 text-sm">
        <div className="flex flex-wrap items-baseline gap-2">
          <Pill value={status === "fail" ? "fail" : status} />
          {"area" in it && <span className="text-xs text-slate-500">{String(it.area)}</span>}
          <span className="font-medium text-slate-900">{String(it.problem)}</span>
        </div>
        <p className="text-slate-600"><b className="font-medium">Why it matters:</b> {String(it.why)}</p>
        <p className="text-slate-600"><b className="font-medium">Fix:</b> {String(it.fix)}</p>
        {it.evidence ? <p className="break-words text-xs text-slate-500">Evidence: {show(it.evidence)}</p> : null}
        {it.basis ? <p className="text-[11px] text-slate-400">Basis: {String(it.basis)}</p> : null}
      </li>);
  }
  if ("label" in it && Object.keys(it).length <= 3 && "value" in it) {
    return <li className="py-1.5 text-sm"><b className="font-medium text-slate-700">{String(it.label)}:</b> <span className="break-words text-slate-600">{show(it.value)}</span>{it.status ? <> <Status s={String(it.status)} /></> : null}</li>;
  }
  if ("label" in it && "status" in it && Object.keys(it).length === 2) {
    return <li className="flex flex-wrap items-center gap-2 py-1.5 text-sm"><Status s={String(it.status)} />{String(it.label)}</li>;
  }
  if ("topic" in it) {
    return (
      <li className="flex flex-wrap items-center gap-2 py-1 text-sm">
        <span className="min-w-0 flex-1 text-slate-800">{String(it.topic)} <span className="text-xs text-slate-500">({String(it.competitor_pages)} competitor pages)</span></span>
        <span className="text-xs">original <Pill value={it.original_covers ? "present" : "fail"} /></span>
        <span className="text-xs">draft <Pill value={it.draft_covers ? "present" : "fail"} /></span>
      </li>);
  }
  if ("term" in it) {
    return (
      <li className="flex flex-wrap items-center gap-2 py-1 text-sm">
        <span className="font-medium text-slate-800">{String(it.term)}</span>
        <span className="text-xs text-slate-500">{String(it.role)} · {String(it.intent)} · {String(it.exact_uses)} exact uses</span>
        <span className="text-xs text-slate-600">{(it.sections as string[]).length
          ? `in: ${(it.sections as string[]).join(", ")}${(it.exact_in as string[] | undefined)?.length !== (it.sections as string[]).length ? " (exact phrase in: " + (((it.exact_in as string[]) || []).join(", ") || "none") + ")" : ""}`
          : "not placed in any section"}</span>
      </li>);
  }
  if ("url" in it && "works" in it) {
    return (
      <li className="flex flex-wrap items-center gap-2 py-1 text-sm">
        <Pill value={it.works ? "ok" : "fail"} /><span className="text-xs text-slate-500">{it.internal ? "internal" : "external"}{!it.internal && !it.from_research ? " · not from the research" : ""}</span>
        <span className="font-medium">{String(it.anchor)}</span>
        <a className="break-all text-blue-700 underline" href={String(it.url)} target="_blank" rel="noreferrer">{String(it.url)}</a>
      </li>);
  }
  if ("from_page" in it) {
    return <li className="py-1 text-sm"><Status s={String(it.status)} /> Link from <a className="break-all text-blue-700 underline" href={String(it.from_page)} target="_blank" rel="noreferrer">{String(it.from_page)}</a> with an anchor like “{String(it.suggested_anchor)}”</li>;
  }
  if ("src" in it) {
    return <li className="py-1.5 text-sm"><span className="break-all font-medium text-slate-800">{String(it.file)}</span> <span className="text-slate-500">alt: {it.alt === null ? "(none)" : `“${String(it.alt)}”`}</span><span className="block text-xs text-red-700">{(it.problems as string[]).join("; ")}</span></li>;
  }
  if ("kind" in it && "url" in it) {
    return <li className="py-1 text-sm"><span className="text-xs text-slate-500">#{show(it.rank)} · {String(it.kind)} · {show(it.words)} words</span> <a className="break-all text-blue-700 underline" href={String(it.url)} target="_blank" rel="noreferrer">{String(it.title || it.url)}</a></li>;
  }
  return <li className="break-words py-1 text-sm text-slate-600">{show(it)}</li>;
}

function ReportView({ project, run, onChange }: { project: Project; run: Run; onChange: () => void }) {
  const rep = useData<Report>(`/api/projects/${project.id}/page-optimizer/${run.id}/report`);
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState("");
  const [open, setOpen] = useState<Set<number>>(() => new Set([2]));
  const toggle = (n: number) => setOpen((o) => { const x = new Set(o); if (x.has(n)) x.delete(n); else x.add(n); return x; });
  const r = rep.data;
  async function revalidate() {
    setBusy(true); setErr("");
    try { await api.post(`/api/projects/${project.id}/page-optimizer/${run.id}/revalidate`, {}); rep.reload(); onChange(); }
    catch (e) { setErr(e instanceof Error ? e.message : "Re-check failed"); }
    finally { setBusy(false); }
  }
  if (rep.error) return <ErrorText error={rep.error} />;
  if (!r) return <p className="text-sm text-slate-500" aria-busy="true">Loading the report…</p>;
  const counts = r.statuses.map((s) => [s, r.sections.filter((x) => x.status === s).length] as const).filter(([, n]) => n);
  return (
    <div className="space-y-4">
      <Card title={<span className="break-all">Report: {r.page}</span>} actions={
        <div className="flex flex-wrap gap-2">
          {r.approval_id && <a href={`/content/editor?approval=${r.approval_id}`} className="rounded-md border border-slate-300 px-3 py-1.5 text-sm font-medium hover:bg-slate-50">Open draft in editor</a>}
          {r.approval_id && <Button disabled={busy} onClick={revalidate}>{busy ? "Checking…" : "Re-validate after editing"}</Button>}
        </div>}>
        <p className="text-sm text-slate-600">Keyword <b>{r.keyword}</b> · checked {fmtDate(r.created_at)} · version {r.versions}. Nothing on your live site has been changed by this run.</p>
        <div className="mt-3 flex flex-wrap gap-2">{counts.map(([s, n]) => <span key={s} className="flex items-center gap-1 text-sm"><Status s={s} /> {n}</span>)}</div>
        {r.fixed_since_last_check && (
          <p className="mt-3 rounded-md bg-slate-50 px-3 py-2 text-sm text-slate-700">
            Verified fixed since the last check: {r.fixed_since_last_check.length ? r.fixed_since_last_check.join(", ") : "none"}.
            {r.new_failures?.length ? ` New problems: ${r.new_failures.join(", ")}.` : ""}
          </p>)}
        <ErrorText error={err} />
      </Card>
      {r.sections.map((s) => (
        <div key={s.n} className="rounded-xl border border-slate-200 bg-white">
          <button className="flex w-full flex-wrap items-center gap-2 px-4 py-3 text-left" aria-expanded={open.has(s.n)}
            onClick={() => toggle(s.n)}>
            <span className="w-6 text-sm font-semibold text-slate-400">{s.n}</span>
            <span className="min-w-0 flex-1 font-semibold text-slate-900">{s.title}</span>
            <Status s={s.status} />
            <span className="w-full pl-8 text-sm text-slate-600">{s.summary}</span>
          </button>
          {open.has(s.n) && (
            <div className="border-t border-slate-100 px-4 pb-3">
              {s.items.length ? <ul className="divide-y divide-slate-100">{s.items.map((it, k) => <Item key={k} it={it} />)}</ul>
                : <p className="py-2 text-sm text-slate-500">Nothing to list.</p>}
              {s.n === 12 && r.ai_review && (
                <div className="mt-3 rounded-md bg-slate-50 p-3 text-sm">
                  <p className="font-medium text-slate-800">AI second opinion <Status s={r.ai_review.status} /></p>
                  <p className="text-xs text-slate-500">{r.ai_review.label || r.ai_review.note}</p>
                  <ul className="divide-y divide-slate-200">{r.ai_review.issues.map((x, k) => <Item key={k} it={{ ...x, evidence: x.quote }} />)}</ul>
                </div>)}
            </div>)}
        </div>))}
    </div>);
}

export default function PageOptimizer({ project }: { project: Project }) {
  const runs = useData<Run[]>(`/api/projects/${project.id}/page-optimizer/runs`);
  const [f, setF] = useState({ url: "", keyword: project.main_keyword || "", secondary: "", country: project.target_country || "",
    audience: project.audience || "", competitors: "", facts: "", pagespeed: true });
  const [sel, setSel] = useState<number | null>(null);
  const list = runs.data ?? [];
  const current = list.find((x) => x.id === sel) ?? list.find((x) => x.report_id) ?? null;
  const valid = /^https?:\/\/\S+$/.test(f.url.trim()) && f.keyword.trim().length > 1;
  const set = (k: keyof typeof f) => (e: { target: { value: string } }) => setF({ ...f, [k]: e.target.value });
  return (
    <div className="space-y-5">
      <Card title="Optimise an existing page">
        <p className="mb-3 text-sm text-slate-600">
          Runs in a fixed order: website and page analysis, live search and competitor research, intent and gaps, a rewritten draft,
          then an independent validation and a 14-part report. Nothing is published: the draft waits for your approval, and the original page is saved first.
        </p>
        <div className="grid gap-3 sm:grid-cols-2">
          <Field label="Page URL" hint="The live page to improve"><input className={inputCls} value={f.url} onChange={set("url")} placeholder="https://example.com/service/" /></Field>
          <Field label="Primary keyword"><input className={inputCls} value={f.keyword} onChange={set("keyword")} /></Field>
          <Field label="Secondary keywords" hint="Comma separated (optional)"><input className={inputCls} value={f.secondary} onChange={set("secondary")} /></Field>
          <Field label="Target country"><input className={inputCls} value={f.country} onChange={set("country")} /></Field>
          <Field label="Target audience"><input className={inputCls} value={f.audience} onChange={set("audience")} /></Field>
          <Field label="Competitor URLs" hint="Optional, one per line. Used as well as (or, without search results, instead of) live results.">
            <textarea className={inputCls} rows={2} value={f.competitors} onChange={set("competitors")} /></Field>
        </div>
        <Field label="Verified business facts" hint="Prices, services, areas, experience: only what is true. The writer never invents these; missing facts become [FACT NEEDED].">
          <textarea className={inputCls} rows={3} value={f.facts} onChange={set("facts")} /></Field>
        <label className="mb-3 flex items-center gap-2 text-sm text-slate-700">
          <input type="checkbox" checked={f.pagespeed} onChange={(e) => setF({ ...f, pagespeed: e.target.checked })} />
          Include Google PageSpeed (mobile lab test, adds about a minute)
        </label>
        <RunWorkflow projectId={project.id} workflow="page_optimization" label="Analyse and optimise page" disabled={!valid}
          inputs={() => ({ rewrite_url: f.url.trim(), keyword: f.keyword.trim(), secondary_keywords: f.secondary.split(",").map((s) => s.trim()).filter(Boolean),
            country: f.country, audience: f.audience, urls: lines(f.competitors), business_facts: f.facts, pagespeed: f.pagespeed,
            website: (() => { try { return new URL(f.url.trim()).origin; } catch { return ""; } })() })}
          onDone={() => { runs.reload(); setSel(null); }} />
        {!valid && <p className="mt-2 text-xs text-slate-500">Enter the full page address and a primary keyword.</p>}
      </Card>
      <ErrorText error={runs.error} />
      {list.length > 0 && (
        <Card title="Runs">
          <ul className="divide-y divide-slate-100">
            {list.map((x) => (
              <li key={x.id} className="flex flex-wrap items-center gap-2 py-2 text-sm">
                <Pill value={x.status} />
                <span className="min-w-0 flex-1 break-all">{x.page} <span className="text-slate-500">· {x.keyword} · {fmtDate(x.created_at)}</span></span>
                {x.report_id ? <Button onClick={() => setSel(x.id)}>{current?.id === x.id ? "Showing" : "View report"}</Button>
                  : <span className="text-xs text-slate-500">{x.status === "running" || x.status === "queued" ? "working…" : x.error || "no report"}</span>}
              </li>))}
          </ul>
        </Card>)}
      {current && current.report_id && <ReportView key={`${current.id}-${current.report_id}`} project={project} run={current} onChange={runs.reload} />}
    </div>);
}
