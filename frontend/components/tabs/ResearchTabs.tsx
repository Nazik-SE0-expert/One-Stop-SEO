"use client";

import Link from "next/link";
import { useCallback, useEffect, useRef, useState } from "react";
import { AgentResult, Project, api } from "@/lib/api";
import { Button, Card, DataLabel, Empty, ErrorText, Field, inputCls, Pill } from "../ui";
import { GraphNode, SiteGraph } from "../viz/SiteGraph";
import { download } from "../research/Library";
import { fmtDate, lines, RunWorkflow, Unavailable, useData } from "./common";
import { PageSpeedCard } from "./AgentTabs";
import { WorkingStage } from "../site/WorkingStage";
import KeywordExplorer from "../insights/KeywordExplorer";

type AuditData = {
  categories: Record<string, string>;
  checks: Record<string, { severity: string; category: string; description: string; why: string; fix: string }>;
  analysis: SiteAnalysis | null;
  issues: { id: number; url: string; issue_type: string; severity: string; category: string; detail: string }[];
  pages: { url: string; status_code: number | null; title: string | null; word_count: number; response_ms: number }[];
};
type SiteAnalysis = {
  pages_analysed: number; method: string; llms_txt: boolean | null;
  cannibalization: { urls: string[]; topic: string; intent: string; recommendation: string; data_note: string;
    titles: Record<string, string | null>; evidence: { a: string; b: string; title_h1_overlap: number; body_similarity: number }[] }[];
  near_duplicates: { a: string; b: string; similarity: number }[];
  keyword_stuffing: { url: string; phrase: string; count: number; share: number; words: number; note: string }[];
  link_suggestions: { source: string; target: string; anchor: string; reason: string; priority: string; similarity: number }[];
  weak_pages: { url: string; inbound_links: number }[];
  ai_crawlers: { bot: string; kind: string; purpose: string; allowed: boolean; evidence: string }[];
};
type AuditSummary = {
  pages_crawled: number; issues_total: number; health_score: number | null; health_score_note: string;
  issues_by_severity: Record<string, number>; robots_txt_found: boolean; sitemap_found: boolean; crawled_at: string;
  blocked_by_robots: number; checks_run?: number; avg_response_ms?: number | null; ssl_days_left?: number | null;
  sitemap_urls?: number; external_links_checked?: number; images_checked?: number; crawl_complete?: boolean;
  start_url?: string; skipped_by_pattern?: number; stop_reason?: string; crawl_seconds?: number; not_checked_rate_limited?: { pages: number; links: number }; patterns?: { include: string[]; exclude: string[]; sitemap_url: string };
};
type Live = { task_id: number | null; status: string | null; error?: string; started_at?: string | null;
  live: { stage: string; done: number; total: number; queued?: number; graph?: { nodes: [string, number | null, number | null][]; edges: [number, number][] };
    step?: string; plan?: { key: string; label: string }[] } | null };
type Graph = { nodes: (GraphNode & { id: number })[]; edges: [number, number][]; orphans: number; note: string };
type Win = { issue_type: string; title: string; severity: string; category: string; pages: number; urls: string[]; effort: string; why: string; fix: string };

export function AuditTab({ project }: { project: Project }) {
  const audit = useData<AuditData>(`/api/projects/${project.id}/audit`);
  const summary = useData<AgentResult<AuditSummary>[]>(`/api/projects/${project.id}/results?result_type=audit_summary`);
  const [form, setForm] = useState({ url: project.website_url || "", scope: "full" as "full" | "quick", max: "", psi: true, include: "", exclude: "", sitemap: "" });
  const [finished, setFinished] = useState(false);  // an audit finished while this page was open: show the report card
  const reportRef = useRef<HTMLDivElement>(null);
  const [sev, setSev] = useState("all");
  const [cat, setCat] = useState("all");
  const [psiKey, setPsiKey] = useState(0);
  const [live, setLive] = useState<Live | null>(null);
  const [startErr, setStartErr] = useState("");
  const [starting, setStarting] = useState(false);
  const [doneKey, setDoneKey] = useState(0);
  const s = summary.data?.[0]?.output;
  const all = audit.data?.issues ?? [];
  const issues = all.filter((i) => (sev === "all" || i.severity === sev) && (cat === "all" || i.category === cat));
  const cats = audit.data?.categories ?? {};
  const running = live?.status === "queued" || live?.status === "running";
  const reload = useCallback(() => { audit.reload(); summary.reload(); setPsiKey((k) => k + 1); setDoneKey((k) => k + 1); }, [audit, summary]);

  // real crawl progress: polled while an audit of this site is running (also picks up one started elsewhere)
  useEffect(() => {
    let stop = false, wasRunning = false, timer: ReturnType<typeof setTimeout>;
    const tick = async () => {
      try {
        const l = await api.get<Live>(`/api/projects/${project.id}/audit/live`);
        if (stop) return;
        setLive(l);
        const r = l.status === "queued" || l.status === "running";
        if (wasRunning && !r) {
          reload();
          if (l.status === "completed") { setFinished(true); setTimeout(() => reportRef.current?.scrollIntoView({ behavior: "smooth", block: "start" }), 600); }
        }
        wasRunning = r;
        if (r) timer = setTimeout(tick, 1500);
      } catch { /* the next start retries */ }
    };
    tick();
    return () => { stop = true; clearTimeout(timer); };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [project.id, starting]);

  async function start() {
    setStartErr(""); setStarting(true); setFinished(false);
    try {
      await api.post(`/api/projects/${project.id}/workflows`, { workflow: "site_audit", inputs: {
        website_url: form.url.trim(), url: form.url.trim(), full_site: form.scope === "full",
        max_pages: Number(form.max) || (form.scope === "quick" ? 50 : 0), pagespeed: form.psi,
        include: lines(form.include), exclude: lines(form.exclude), sitemap_url: form.sitemap.trim() } });
    } catch (e) { setStartErr(e instanceof Error ? e.message : "Could not start"); }
    setStarting(false);
  }

  const lg = live?.live?.graph;
  return (
    <div className="space-y-4">
      <Card title={`Audit a website${audit.data ? ` · ${Object.keys(audit.data.checks).length} checks` : ""}`}>
        <div className="grid gap-3 md:grid-cols-[minmax(0,1fr)_auto] md:items-end">
          <Field label="Website"><input className={inputCls} value={form.url} onChange={(e) => setForm({ ...form, url: e.target.value })} placeholder="https://example.com" /></Field>
          <button onClick={start} disabled={starting || running || !/^(https?:\/\/)?[^\s/]+\.[^\s]+/.test(form.url.trim())}
            className="h-10 rounded-lg bg-gradient-to-r from-violet-600 to-sky-600 px-5 text-sm font-semibold text-white shadow-sm transition hover:brightness-110 disabled:opacity-50">
            {running ? "Checking the website…" : starting ? "Starting…" : form.scope === "full" ? "Check the whole website" : "Start quick check"}</button>
        </div>
        <div className="mt-3 inline-flex rounded-lg border border-slate-200 bg-slate-50 p-1 text-sm" role="radiogroup" aria-label="How much to check">
          {([["full", "Whole website · every page it can reach (up to 1,000)"], ["quick", "Quick check · first 50 pages"]] as const).map(([k, l]) => (
            <button key={k} role="radio" aria-checked={form.scope === k} onClick={() => setForm({ ...form, scope: k })}
              className={`rounded-md px-3 py-1.5 transition ${form.scope === k ? "bg-white font-medium text-slate-900 shadow-sm" : "text-slate-600 hover:text-slate-900"}`}>{l}</button>))}
        </div>
        <details className="mt-3 text-sm">
          <summary className="cursor-pointer text-slate-600">More options: only some sections, skip sections, sitemap, PageSpeed</summary>
          <div className="mt-2 grid gap-3 md:grid-cols-4">
            <Field label="Page limit (optional)" hint="Leave empty for the choice above"><input className={inputCls} type="number" min={1} max={1000} value={form.max} onChange={(e) => setForm({ ...form, max: e.target.value })} placeholder={form.scope === "full" ? "1000" : "50"} /></Field>
            <Field label="Only crawl URLs containing" hint="One per line, e.g. /blog/ or /product/*/reviews"><textarea className={inputCls} rows={2} value={form.include} onChange={(e) => setForm({ ...form, include: e.target.value })} /></Field>
            <Field label="Skip URLs containing" hint="One per line, e.g. /tag/ or ?page="><textarea className={inputCls} rows={2} value={form.exclude} onChange={(e) => setForm({ ...form, exclude: e.target.value })} /></Field>
            <Field label="Sitemap URL (optional)" hint="Used in addition to /sitemap.xml and robots.txt"><input className={inputCls} value={form.sitemap} onChange={(e) => setForm({ ...form, sitemap: e.target.value })} placeholder="https://example.com/page-sitemap.xml" /></Field>
          </div>
          <label className="mt-2 flex items-center gap-2"><input type="checkbox" checked={form.psi} onChange={(e) => setForm({ ...form, psi: e.target.checked })} />
            Also test speed with Google PageSpeed (Core Web Vitals, mobile and desktop; sends the start URL to Google)</label>
        </details>
        <ErrorText error={startErr} />
        <p className="mt-2 text-xs text-slate-500">{form.scope === "full"
          ? "The whole-website check crawls every page it can reach from the home page and the sitemap (up to 1,000 pages or 15 minutes of crawling), then checks links, images, security and site settings and builds the report. Small sites take a few minutes, large ones up to about 20."
          : "A quick check crawls the first 50 pages for at most 2 minutes, then runs the same checks."} The crawler identifies itself as OneStopSEO-Bot, respects robots.txt and Crawl-delay, slows down when a site asks it to, and only visits pages on this site.</p>
      </Card>

      {running && (() => {
        const ll = live?.live, plan = ll?.plan ?? [];
        const at = Math.max(0, plan.findIndex((x) => x.key === ll?.step));
        const steps = plan.length ? plan.map((x, n) => ({ key: x.key, label: x.label, status: n < at ? "ok" : n === at ? "running" : "waiting" }))
          : [{ key: "wait", label: "Waiting to start", status: "running" }];
        const counts = ll && ll.total > 0 && ll.step === "crawl" ? ` · ${ll.done} page${ll.done === 1 ? "" : "s"} crawled${ll.queued ? `, ${ll.queued} links waiting` : ""}` : "";
        return <WorkingStage title={form.scope === "full" || (live?.live?.total ?? 0) > 50 ? "Checking the whole website" : "Website audit in progress"}
          subject={form.url.trim()} steps={steps} now={ll ? `${ll.stage}${counts}` : undefined} startedAt={live?.started_at}
          footnote="Every page, link and setting is really fetched and checked; the report is built from what was found." />;
      })()}
      {running && (
        <Card title={<span className="flex items-center gap-2"><span className="running-dot" /> {live?.live?.stage ?? "Waiting to start"}</span>}>
          {live?.live && live.live.total > 0 && <>
            <div className="mb-1 flex justify-between text-xs text-slate-600"><span><b className="text-slate-900">{live.live.done}</b> pages crawled of at most {live.live.total}</span>
              {live.live.queued !== undefined && <span>{live.live.queued} links waiting</span>}</div>
            <div className="mb-3 h-1.5 overflow-hidden rounded-full bg-slate-100"><div className="h-1.5 rounded-full bg-violet-600 transition-all duration-500" style={{ width: `${Math.min(100, (100 * live.live.done) / live.live.total)}%` }} /></div></>}
          {lg && lg.nodes.length > 0
            ? <SiteGraph nodes={lg.nodes.map(([path, status, depth]) => ({ path, status, depth }))} edges={lg.edges} height={360} />
            : <p className="text-sm text-slate-500">The graph appears as soon as the first page is crawled.</p>}
          <p className="mt-2 text-xs text-slate-500">Live from the crawler: every dot is a page actually fetched, every line a link found on it. Crawling stops after 2 minutes or at the page limit, whichever comes first.</p>
        </Card>)}
      {s && !running && (finished || doneKey === 0) && (
        <div ref={reportRef} className="anim-in overflow-hidden rounded-2xl border border-violet-200 bg-gradient-to-br from-violet-50 via-white to-sky-50 p-5 shadow-sm">
          <div className="flex flex-wrap items-center justify-between gap-4">
            <div>
              <p className="text-[11px] font-semibold uppercase tracking-[.18em] text-violet-700">{finished ? "Done · your report is ready" : "Latest report"}</p>
              <h3 className="mt-1 text-lg font-semibold text-slate-900">{s.start_url || form.url}</h3>
              <p className="text-sm text-slate-600">{s.pages_crawled} pages checked · {s.issues_total} issues ({s.issues_by_severity.high ?? 0} high) · health {s.health_score ?? "n/a"}/100
                {s.crawl_complete === false ? ` · partial: ${s.stop_reason || "limit reached"}` : " · every reachable page checked"}</p>
            </div>
            <div className="flex flex-wrap gap-2">
              <button onClick={() => download(`/api/projects/${project.id}/audit/report.pdf`, "website-audit-report.pdf").catch((e) => setStartErr(e.message))}
                className="rounded-lg bg-gradient-to-r from-violet-600 to-sky-600 px-4 py-2 text-sm font-semibold text-white shadow-sm hover:brightness-110">Download the report (PDF)</button>
              <button onClick={() => download(`/api/projects/${project.id}/audit/report.pdf?kind=checklist`, "audit-checklist.pdf").catch((e) => setStartErr(e.message))}
                className="rounded-lg border border-slate-300 bg-white px-4 py-2 text-sm font-medium text-slate-700 hover:bg-slate-50">Fix checklist (PDF)</button>
            </div>
          </div>
        </div>)}
      {live?.status === "failed" && live.error && <ErrorText error={`The last audit did not finish. ${live.error}${s ? " The results below are from the previous audit." : ""}`} />}
      {s && !running && (
        <div className="grid gap-4 sm:grid-cols-4">
          {[["Health score", s.health_score ?? "n/a"], ["Pages crawled", s.pages_crawled], ["Issues", s.issues_total],
            ["High severity", s.issues_by_severity.high ?? 0]].map(([k, v]) => (
            <div key={k as string} className="rounded-lg border border-slate-200 bg-white p-4">
              <div className="text-xs text-slate-500">{k}</div><div className="text-2xl font-bold">{v}</div>
            </div>
          ))}
          <p className="text-xs text-slate-500 sm:col-span-4">
            <DataLabel label="measured" /> {s.start_url && <><b>{s.start_url}</b> · </>}Crawled {fmtDate(s.crawled_at)}{s.crawl_complete === false && ` (partial crawl: ${s.stop_reason || "page limit reached"})`}{s.crawl_seconds != null && ` in ${Math.round(s.crawl_seconds)} s`}. robots.txt {s.robots_txt_found ? "found" : "missing"},
            sitemap {s.sitemap_found ? `found (${s.sitemap_urls ?? 0} URLs)` : "missing"}, {s.blocked_by_robots} URL(s) skipped by robots.txt
            {s.avg_response_ms != null && `, average response ${s.avg_response_ms} ms`}{s.ssl_days_left != null && `, SSL valid for ${s.ssl_days_left} more days`}
            {s.external_links_checked != null && `, ${s.external_links_checked} external links and ${s.images_checked} images checked`}
            {!!s.skipped_by_pattern && `, ${s.skipped_by_pattern} URL(s) left out by your patterns`}{!!(s.not_checked_rate_limited?.pages || s.not_checked_rate_limited?.links) && `. The site rate-limited the crawler, so ${s.not_checked_rate_limited.pages} page(s) and ${s.not_checked_rate_limited.links} link(s) were not checked (not counted as errors)`}. {s.health_score_note}
          </p>
        </div>
      )}
      {audit.data && all.length > 0 && !running && (
        <div className="flex flex-wrap gap-2">
          <button onClick={() => setCat("all")} className={`rounded-full border px-3 py-1 text-xs ${cat === "all" ? "border-blue-700 bg-blue-50 text-blue-800" : "border-slate-200 bg-white"}`}>All ({all.length})</button>
          {Object.entries(cats).map(([k, label]) => {
            const n = all.filter((i) => i.category === k).length;
            return n ? <button key={k} onClick={() => setCat(k)} className={`rounded-full border px-3 py-1 text-xs ${cat === k ? "border-blue-700 bg-blue-50 text-blue-800" : "border-slate-200 bg-white"}`}>{label} ({n})</button> : null;
          })}
        </div>
      )}
      {s && !running && <AuditResults key={`results-${doneKey}`} projectId={project.id} />}
      {audit.data?.analysis && !running && <SiteAnalysisCard a={audit.data.analysis} />}
      {!running && <PageSpeedCard key={`psi-${psiKey}`} projectId={project.id} />}
      {audit.data && all.length > 0 && !running && (
        <Card title={`Issues: ${groupIssues(issues).length} kinds on ${new Set(issues.map((i) => i.url)).size} page(s)`} actions={<>
          <select className={inputCls} value={sev} onChange={(e) => setSev(e.target.value)}>
            <option value="all">All severities</option><option value="high">High (critical)</option>
            <option value="medium">Medium (warning)</option><option value="low">Low (notice)</option>
          </select>
          <button className="rounded-md border border-slate-300 bg-white px-3 py-1.5 text-sm hover:bg-slate-50" onClick={async () => {
            const b = await api.blob(`/api/projects/${project.id}/audit/export.csv`);
            const a = document.createElement("a"); a.href = URL.createObjectURL(b); a.download = `audit-${project.id}.csv`; a.click();
          }}>Download CSV</button></>}>
          <IssueGroups issues={issues} checks={audit.data.checks} cats={cats} />
          <div className="mt-4 border-t pt-4">
            <p className="mb-2 text-sm text-slate-600">Ask the On-Page SEO Agent to propose fixes for title, description and H1 issues. Nothing changes until you approve.</p>
            <RunWorkflow projectId={project.id} workflow="onpage_optimization" label="Propose on-page fixes"
              inputs={() => ({ target: "external" })} />
          </div>
        </Card>
      )}
    </div>
  );
}

type Issue = AuditData["issues"][number];
const SEV_RANK: Record<string, number> = { high: 0, medium: 1, low: 2 };

/** One entry per kind of issue (sorted by severity, then by how many pages it affects). */
function groupIssues(issues: Issue[]) {
  const by = new Map<string, Issue[]>();
  for (const i of issues) by.set(i.issue_type, [...(by.get(i.issue_type) ?? []), i]);
  return [...by.entries()].map(([type, rows]) => ({ type, rows, severity: rows[0].severity, category: rows[0].category }))
    .sort((a, b) => (SEV_RANK[a.severity] ?? 3) - (SEV_RANK[b.severity] ?? 3) || b.rows.length - a.rows.length);
}

function IssueGroups({ issues, checks, cats }: { issues: Issue[]; checks: AuditData["checks"]; cats: Record<string, string> }) {
  const [open, setOpen] = useState<string | null>(null);
  const [more, setMore] = useState(0);
  const groups = groupIssues(issues);
  const shown = groups.slice(0, 25 + more);
  return (
    <div>
      <ul className="divide-y divide-slate-100 rounded-lg border border-slate-200">
        {shown.map((g) => {
          const c = checks[g.type], isOpen = open === g.type;
          return (
            <li key={g.type}>
              <button onClick={() => setOpen(isOpen ? null : g.type)} aria-expanded={isOpen}
                className="flex w-full items-center gap-3 px-3 py-2.5 text-left text-sm hover:bg-slate-50">
                <Pill value={g.severity} />
                <span className="min-w-0 flex-1">
                  <span className="font-medium text-slate-900">{c?.description || g.type.replace(/_/g, " ")}</span>
                  <span className="ml-2 text-xs text-slate-400">{cats[g.category]}</span>
                </span>
                <span className="shrink-0 rounded-full bg-slate-100 px-2 py-0.5 text-xs font-semibold tabular-nums text-slate-700">{g.rows.length} page{g.rows.length === 1 ? "" : "s"}</span>
                <span className={`shrink-0 text-slate-400 transition ${isOpen ? "rotate-90" : ""}`}>›</span>
              </button>
              {isOpen && (
                <div className="border-t border-slate-100 bg-slate-50/60 px-3 py-3 text-sm">
                  {c?.why && <p className="text-slate-700"><b>Why it matters:</b> {c.why}</p>}
                  {c?.fix && <p className="mt-1 text-slate-700"><b>How to fix:</b> {c.fix}</p>}
                  <ul className="mt-2 max-h-72 space-y-1 overflow-y-auto">
                    {g.rows.map((i) => (
                      <li key={i.id} className="flex flex-col gap-0.5 rounded-md bg-white px-2 py-1.5 sm:flex-row sm:gap-3">
                        <a className="truncate text-blue-700 sm:w-80 sm:shrink-0" href={i.url} target="_blank" rel="noreferrer" title={i.url}>{short(i.url)}</a>
                        <span className="min-w-0 break-words text-slate-600">{i.detail}</span>
                      </li>))}
                  </ul>
                </div>)}
            </li>);
        })}
      </ul>
      {groups.length > shown.length && (
        <button onClick={() => setMore((m) => m + 25)} className="mt-2 text-sm text-blue-700">Show {Math.min(25, groups.length - shown.length)} more kinds of issue</button>)}
    </div>
  );
}

const short = (u: string) => { try { const x = new URL(u); return x.pathname + x.search || "/"; } catch { return u; } };

/** After an audit: the site graph, Quick Wins, and the two ways forward (fix it yourself, or on WordPress with approval). */
function AuditResults({ projectId }: { projectId: number }) {
  const graph = useData<Graph>(`/api/projects/${projectId}/audit/graph`);
  const wins = useData<{ items: Win[]; method: string }>(`/api/projects/${projectId}/audit/quick-wins`);
  const wp = useData<{ connected: boolean; base_url?: string }>(`/api/projects/${projectId}/integrations/wordpress`);
  const [err, setErr] = useState("");
  const [open, setOpen] = useState<string | null>(null);
  const get = (path: string, name: string) => { setErr(""); download(path, name).catch((e) => setErr(e instanceof Error ? e.message : "Download failed")); };
  const g = graph.data;
  return (
    <div className="space-y-4">
      <div className="grid gap-4 xl:grid-cols-[minmax(0,1.4fr)_minmax(0,1fr)]">
        <Card title={<span>Site structure <DataLabel label="measured" /></span>}>
          {!g ? <div className="skeleton h-80" /> : g.nodes.length === 0 ? <Empty>No crawled pages saved.</Empty> : <>
            <SiteGraph nodes={g.nodes} edges={g.edges} />
            <p className="mt-2 text-xs text-slate-500">{g.orphans > 0 ? <><b className="text-red-700">{g.orphans} orphan page{g.orphans > 1 ? "s" : ""}</b> (red ring). </> : "No orphan pages. "}{g.note} Hover a dot for details.</p></>}
        </Card>
        <Card title={<span>Quick wins <DataLabel label="heuristic" /></span>}>
          {!wins.data ? <div className="skeleton h-80" /> : wins.data.items.length === 0 ? <Empty>No low-effort fixes found.</Empty> : <>
            <ol className="space-y-2">{wins.data.items.map((w, n) => (
              <li key={w.issue_type} className="rounded-lg border border-slate-200 p-2.5">
                <button className="flex w-full items-start gap-2 text-left" onClick={() => setOpen(open === w.issue_type ? null : w.issue_type)}>
                  <span className="grid h-6 w-6 shrink-0 place-items-center rounded-full bg-slate-900 text-xs font-bold text-white">{n + 1}</span>
                  <span className="min-w-0 flex-1"><span className="block text-sm font-medium text-slate-900">{w.title}</span>
                    <span className="text-xs text-slate-500">{w.pages} page{w.pages > 1 ? "s" : ""} · {w.severity} · {w.category}</span></span>
                  <span className="text-slate-400">{open === w.issue_type ? "−" : "+"}</span></button>
                {open === w.issue_type && <div className="mt-2 space-y-1 pl-8 text-xs text-slate-600">
                  {w.why && <p><b>Why:</b> {w.why}</p>}{w.fix && <p><b>Fix:</b> {w.fix}</p>}
                  <ul className="max-h-32 overflow-y-auto">{w.urls.map((u) => <li key={u} className="truncate"><a href={u} target="_blank" rel="noreferrer" className="text-blue-700 hover:underline">{u}</a></li>)}</ul></div>}
              </li>))}</ol>
            <p className="mt-2 text-[11px] text-slate-500">{wins.data.method}</p></>}
        </Card>
      </div>
      <div className="grid gap-4 md:grid-cols-2">
        <div className="card-lift rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
          <div className="text-xs font-bold uppercase tracking-wide text-slate-500">Option A</div>
          <h3 className="text-lg font-semibold text-slate-900">Keep the report and fix it yourself</h3>
          <p className="mt-1 text-sm text-slate-600">A printable checklist in priority order (one tick box per page), the full report, and a spreadsheet for your developer.</p>
          <div className="mt-3 flex flex-wrap gap-2">
            <Button onClick={() => get(`/api/projects/${projectId}/audit/report.pdf?kind=checklist`, "audit-checklist.pdf")}>Fix checklist (PDF)</Button>
            <Button variant="secondary" onClick={() => get(`/api/projects/${projectId}/audit/checklist.csv`, "audit-checklist.csv")}>Checklist (CSV)</Button>
            <Button variant="secondary" onClick={() => get(`/api/projects/${projectId}/audit/report.pdf`, "audit-report.pdf")}>Full report (PDF)</Button>
          </div>
        </div>
        <div className="card-lift rounded-xl border border-violet-200 bg-violet-50/40 p-5 shadow-sm">
          <div className="text-xs font-bold uppercase tracking-wide text-violet-700">Option B</div>
          <h3 className="text-lg font-semibold text-slate-900">Fix it on WordPress, with your approval</h3>
          <p className="mt-1 text-sm text-slate-600">Connect with an application password (never your login password). The agent proposes alt text, internal links and meta descriptions;
            nothing is written until you approve each change, every change is checked by reading it back, and can be rolled back.</p>
          <div className="mt-3 flex flex-wrap items-center gap-2">
            <Link href={`/wordpress?project=${projectId}`} className="rounded-md bg-violet-700 px-3 py-2 text-sm font-semibold text-white hover:bg-violet-800">
              {wp.data?.connected ? "Propose and review fixes" : "Connect WordPress"}</Link>
            <span className="text-xs text-slate-500">{wp.data?.connected ? <>Connected: {wp.data.base_url}</> : "Not connected. Other site builders: use Option A."}</span>
          </div>
        </div>
      </div>
      <ErrorText error={err} />
    </div>
  );
}

function SiteAnalysisCard({ a }: { a: SiteAnalysis }) {
  const [tab, setTabRaw] = useState<"cannibal" | "links" | "ai" | "content">("cannibal");
  const [lim, setLim] = useState(10);  // long lists show 10 at a time (a large site can have hundreds)
  const setTab = (k: typeof tab) => { setTabRaw(k); setLim(10); };
  const more = (n: number) => n > lim && (
    <button onClick={() => setLim((x) => x + 20)} className="mt-2 rounded-md border border-slate-200 bg-white px-3 py-1 text-xs text-blue-700 hover:bg-slate-50">
      Show {Math.min(20, n - lim)} more of {n - lim} remaining</button>);
  const tabs: [typeof tab, string][] = [["cannibal", `Cannibalisation (${a.cannibalization.length})`],
    ["links", `Internal link suggestions (${a.link_suggestions.length})`], ["content", `Duplicates & stuffing (${a.near_duplicates.length + a.keyword_stuffing.length})`],
    ["ai", "AI crawler access"]];
  return (
    <Card title={<>Site analysis <DataLabel label="measured" /></>}>
      <div className="mb-3 flex flex-wrap gap-2">{tabs.map(([k, l]) => (
        <button key={k} onClick={() => setTab(k)} className={`rounded-full border px-3 py-1 text-xs ${tab === k ? "border-blue-700 bg-blue-50 text-blue-800" : "border-slate-200 bg-white"}`}>{l}</button>))}</div>
      {tab === "cannibal" && (a.cannibalization.length ? (
        <div className="space-y-3">{a.cannibalization.slice(0, lim).map((g, n) => (
          <div key={n} className="rounded-md border border-slate-200 p-3 text-sm">
            <div className="font-semibold">Topic “{g.topic}” · {g.intent} intent · {g.urls.length} pages</div>
            <ul className="mt-1 list-disc pl-5">{g.urls.slice(0, 10).map((u) => <li key={u}><a className="text-blue-700" href={u} target="_blank" rel="noreferrer">{short(u)}</a> <span className="text-slate-500">“{g.titles[u]}”</span></li>)}
              {g.urls.length > 10 && <li className="text-slate-500">and {g.urls.length - 10} more pages</li>}</ul>
            <div className="mt-1 text-xs text-slate-600">Evidence: {g.evidence.slice(0, 3).map((e) => `${short(e.a)} ↔ ${short(e.b)}: title/H1 overlap ${Math.round(e.title_h1_overlap * 100)}%, text similarity ${Math.round(e.body_similarity * 100)}%`).join("; ")}</div>
            <div className="mt-1"><b>Recommendation:</b> {g.recommendation}.</div>
            <div className="text-xs text-slate-500">{g.data_note}</div>
          </div>))}{more(a.cannibalization.length)}</div>
      ) : <Empty>No pages compete for the same topic and intent. Pages are only flagged when the title/H1, the body text and the intent all match.</Empty>)}
      {tab === "links" && (a.link_suggestions.length ? (
        <div className="overflow-x-auto"><table className="w-full text-sm">
          <thead><tr className="border-b text-left text-slate-500"><th className="py-2">Priority</th><th>Add a link on</th><th>Pointing to</th><th>Anchor text</th><th>Why</th></tr></thead>
          <tbody>{a.link_suggestions.slice(0, lim).map((l, n) => (
            <tr key={n} className="border-b border-slate-100 align-top">
              <td className="py-1.5"><Pill value={l.priority} /></td>
              <td className="pr-3"><a className="text-blue-700" href={l.source} target="_blank" rel="noreferrer">{short(l.source)}</a></td>
              <td className="pr-3"><a className="text-blue-700" href={l.target} target="_blank" rel="noreferrer">{short(l.target)}</a></td>
              <td className="pr-3 font-medium">{l.anchor}</td><td className="text-xs text-slate-600">{l.reason}</td></tr>))}</tbody>
        </table>
        {more(a.link_suggestions.length)}
        {a.weak_pages.length > 0 && <p className="mt-2 text-xs text-slate-500">{a.weak_pages.length} page(s) have 0–1 inbound internal links: {a.weak_pages.slice(0, 8).map((w) => short(w.url)).join(", ")}{a.weak_pages.length > 8 ? "…" : ""}</p>}
        </div>
      ) : <Empty>No missing links between related pages were found.</Empty>)}
      {tab === "content" && (
        <div className="space-y-3 text-sm">
          {a.near_duplicates.length ? <div><div className="font-semibold">Near-duplicate pages</div><ul className="list-disc pl-5">{a.near_duplicates.slice(0, lim).map((d, n) => <li key={n}>{short(d.a)} ↔ {short(d.b)}: {Math.round(d.similarity * 100)}% the same text</li>)}</ul>{more(a.near_duplicates.length)}</div>
            : <p className="text-slate-600">No near-duplicate pages.</p>}
          {a.keyword_stuffing.length ? <div><div className="font-semibold">Possible keyword stuffing</div><ul className="list-disc pl-5">{a.keyword_stuffing.slice(0, lim).map((k) => <li key={k.url}>{short(k.url)}: “{k.phrase}” {k.count}× in {k.words} words ({k.share}%), {k.note}</li>)}</ul>{more(a.keyword_stuffing.length)}</div>
            : <p className="text-slate-600">No unnatural keyword repetition found.</p>}
        </div>)}
      {tab === "ai" && (
        <div className="overflow-x-auto"><table className="w-full text-sm">
          <thead><tr className="border-b text-left text-slate-500"><th className="py-2">Crawler</th><th>Used for</th><th>Type</th><th>Access</th></tr></thead>
          <tbody>{a.ai_crawlers.map((b) => (
            <tr key={b.bot} className="border-b border-slate-100"><td className="py-1.5 font-medium">{b.bot}</td><td>{b.purpose}</td><td>{b.kind}</td>
              <td className={b.allowed ? "text-green-700" : "text-red-700"}>{b.allowed ? "Allowed" : "Blocked"} <span className="text-xs text-slate-400">({b.evidence})</span></td></tr>))}</tbody>
        </table>
        <p className="mt-2 text-xs text-slate-500">llms.txt: {a.llms_txt == null ? "not checked" : a.llms_txt ? "found" : "not found (optional proposal)"}. Blocking training bots is a business choice; blocking search bots keeps you out of AI answers.</p></div>)}
      <p className="mt-3 text-xs text-slate-400">{a.pages_analysed} pages analysed. Method: {a.method}</p>
    </Card>
  );
}

type Kw = { id: number; phrase: string; cluster: string; intent: string; intent_label: string; idea_label: string;
  volume: number | null; cpc: number | null; difficulty: number | null; provider: string; retrieved_at: string };

export function KeywordsTab({ project }: { project: Project }) {
  const kws = useData<Kw[]>(`/api/projects/${project.id}/keywords`);
  const [seed, setSeed] = useState(project.main_keyword || project.niche);
  const [country, setCountry] = useState(project.target_country);
  const [cluster, setCluster] = useState("all");
  const clusters = [...new Set((kws.data ?? []).map((k) => k.cluster))].sort();
  const rows = (kws.data ?? []).filter((k) => cluster === "all" || k.cluster === cluster);

  return (
    <div className="space-y-6">
      <KeywordExplorer project={project} />
      <details className="rounded-xl border border-slate-200 bg-white p-4">
      <summary className="cursor-pointer text-sm font-medium text-slate-700">Keywords saved by full SEO workflows ({kws.data?.length ?? 0})</summary>
      <div className="mt-3 space-y-4">
      <Card title="Basic keyword research (used by the complete SEO analysis)">
        <div className="flex flex-wrap items-end gap-4">
          <Field label="Seed keyword"><input className={inputCls} value={seed} onChange={(e) => setSeed(e.target.value)} /></Field>
          <Field label="Country"><input className={inputCls} value={country} onChange={(e) => setCountry(e.target.value)} /></Field>
          <RunWorkflow projectId={project.id} workflow="keyword_research" label="Research keywords"
            inputs={() => ({ seed_keyword: seed, country })} onDone={kws.reload} disabled={!seed} />
        </div>
        <p className="mt-2 text-xs text-slate-500">Volume, CPC and difficulty come only from the SEO data provider. Without one, they show as unavailable.</p>
      </Card>
      {rows.length > 0 ? (
        <Card title={`${kws.data!.length} keywords`} actions={
          <select className={inputCls} value={cluster} onChange={(e) => setCluster(e.target.value)}>
            <option value="all">All clusters</option>{clusters.map((c) => <option key={c}>{c}</option>)}
          </select>}>
          <div className="overflow-x-auto">
            <table className="w-full text-sm">
              <thead><tr className="border-b text-left text-slate-500">
                <th className="py-2">Keyword</th><th>Cluster</th><th>Intent</th><th>Volume</th><th>CPC</th><th>Difficulty</th><th>Source</th></tr></thead>
              <tbody>{rows.map((k) => (
                <tr key={k.id} className="border-b border-slate-100">
                  <td className="py-1.5 pr-3 font-medium">{k.phrase}</td>
                  <td className="pr-3">{k.cluster}</td>
                  <td className="pr-3 whitespace-nowrap">{k.intent} <DataLabel label={k.intent_label} /></td>
                  <td>{k.volume ?? <Unavailable />}</td><td>{k.cpc ?? <Unavailable />}</td><td>{k.difficulty ?? <Unavailable />}</td>
                  <td className="whitespace-nowrap text-xs text-slate-500"><DataLabel label={k.idea_label} /> {k.provider} · {new Date(k.retrieved_at).toLocaleDateString()}</td>
                </tr>))}</tbody>
            </table>
          </div>
        </Card>
      ) : kws.data && <Empty>No keywords saved by workflows yet.</Empty>}
      </div>
      </details>
    </div>
  );
}

type Comp = { id: number; domain: string; data: { pages_ok: number; avg_word_count: number | null; top_topics: string[];
  topic_gaps_vs_your_site: string[]; gap_note: string; page_titles: string[]; uses_structured_data: boolean } };
type Opp = { opportunities: { title: string; why: string; evidence: string; priority: string }[]; summary: string };

export function CompetitorsTab({ project }: { project: Project }) {
  const comps = useData<Comp[]>(`/api/projects/${project.id}/competitors`);
  const opps = useData<AgentResult<Opp>[]>(`/api/projects/${project.id}/results?result_type=competitor_opportunities`);
  const [domains, setDomains] = useState("");
  const opp = opps.data?.[0];
  return (
    <div className="space-y-4">
      <Card title="Competitor analysis">
        <Field label="Competitor domains" hint="One per line or comma-separated (max 5). Leave empty to discover them via the SEO data provider, if configured.">
          <textarea className={inputCls} rows={3} value={domains} onChange={(e) => setDomains(e.target.value)} placeholder="competitor1.com&#10;competitor2.com" />
        </Field>
        <div className="mt-3">
          <RunWorkflow projectId={project.id} workflow="competitor_analysis" label="Analyse competitors"
            inputs={() => ({ competitors: lines(domains) })} onDone={() => { comps.reload(); opps.reload(); }} />
        </div>
      </Card>
      {comps.data?.map((c) => (
        <Card key={c.id} title={<span>{c.domain} <DataLabel label="measured" /></span>}>
          <p className="text-sm text-slate-600">{c.data.pages_ok} pages sampled · avg {c.data.avg_word_count ?? "n/a"} words ·
            structured data {c.data.uses_structured_data ? "used" : "not found"}</p>
          <p className="mt-2 text-sm"><b>Main topics:</b> {c.data.top_topics.slice(0, 12).join(", ")}</p>
          <p className="mt-1 text-sm"><b>Topics they cover that your site does not:</b>{" "}
            {c.data.topic_gaps_vs_your_site.length ? c.data.topic_gaps_vs_your_site.join(", ") : c.data.gap_note || "none found"}</p>
        </Card>
      ))}
      {opp && (
        <Card title={<span>Opportunities <DataLabel label="ai" /></span>}>
          <p className="mb-3 text-sm text-slate-700">{opp.output.summary}</p>
          <ul className="space-y-2">{opp.output.opportunities.map((o, i) => (
            <li key={i} className="text-sm"><Pill value={o.priority} /> <b>{o.title}</b>: {o.why} <span className="text-xs text-slate-500">[{o.evidence}]</span></li>
          ))}</ul>
        </Card>
      )}
    </div>
  );
}

type RoadmapItem = { task: string; why: string; priority: string; evidence: string };
type Roadmap = { summary?: string; days_30: RoadmapItem[]; days_60: RoadmapItem[]; days_90: RoadmapItem[] };

export function RoadmapTab({ project }: { project: Project }) {
  const res = useData<AgentResult<Roadmap>[]>(`/api/projects/${project.id}/results?result_type=roadmap`);
  const [goals, setGoals] = useState("");
  const r = res.data?.[0];
  return (
    <div className="space-y-4">
      <Card title="Full SEO Strategy Agent: 30/60/90-day roadmap">
        <Field label="Business goals (optional)"><input className={inputCls} value={goals} onChange={(e) => setGoals(e.target.value)} placeholder="e.g. more cake orders from Lahore" /></Field>
        <div className="mt-3">
          <RunWorkflow projectId={project.id} workflow="roadmap" label="Generate roadmap" inputs={() => ({ goals })} onDone={res.reload} />
        </div>
        <p className="mt-2 text-xs text-slate-500">Uses your latest audit, keyword, competitor, local SEO, GEO, backlink and monitoring results. Without an AI model, a rule-based plan is produced.</p>
      </Card>
      {r && (
        <>
          <p className="text-sm text-slate-600"><DataLabel label={r.data_label} /> {r.source} · {fmtDate(r.created_at)}{r.output.summary ? ` · ${r.output.summary}` : ""}</p>
          <div className="grid gap-4 lg:grid-cols-3">
            {([["days_30", "First 30 days"], ["days_60", "Days 31-60"], ["days_90", "Days 61-90"]] as const).map(([k, label]) => (
              <Card key={k} title={label}>
                <ul className="space-y-3">{(r.output[k] ?? []).map((t, i) => (
                  <li key={i} className="text-sm">
                    <div className="font-medium">{t.task} <Pill value={t.priority} /></div>
                    <div className="text-slate-600">{t.why}</div>
                    <div className="text-xs text-slate-400">{t.evidence}</div>
                  </li>))}</ul>
              </Card>
            ))}
          </div>
        </>
      )}
    </div>
  );
}
