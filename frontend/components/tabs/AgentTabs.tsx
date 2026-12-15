"use client";

import { useEffect, useRef, useState } from "react";
import { AgentResult, api, Project, Task } from "@/lib/api";
import { Button, Card, DataLabel, Empty, ErrorText, Field, inputCls, Pill } from "../ui";
import { fmtDate, lines, RunWorkflow, useData } from "./common";

/* ================= Main AI Orchestrator: understand a request, then run the plan ================= */

type PlanStep = { workflow: string; label: string; agents: string[]; inputs: Record<string, unknown>; warnings: string[] };
type Plan = { request: string; method: "ai" | "rules"; explanation: string; steps: PlanStep[] };
const DONE = ["completed", "failed", "awaiting_approval"];

export function OrchestratorCard({ project }: { project: Project }) {
  const [request, setRequest] = useState("");
  const [plan, setPlan] = useState<Plan | null>(null);
  const [progress, setProgress] = useState<Record<number, Task | "starting">>({});
  const [running, setRunning] = useState(false);
  const [error, setError] = useState("");
  const alive = useRef(true);
  useEffect(() => () => { alive.current = false; }, []);

  async function understand() {
    setError(""); setPlan(null); setProgress({});
    try {
      setPlan(await api.post<Plan>(`/api/projects/${project.id}/orchestrate`, { request }));
    } catch (e) { setError(e instanceof Error ? e.message : "Could not plan"); }
  }

  async function runPlan() {
    if (!plan) return;
    setRunning(true); setError("");
    for (let i = 0; i < plan.steps.length && alive.current; i++) {
      const s = plan.steps[i];
      setProgress((p) => ({ ...p, [i]: "starting" }));
      try {
        const task = await api.post<Task>(`/api/projects/${project.id}/workflows`, { workflow: s.workflow, inputs: s.inputs });
        let t: Task | undefined = task;
        while (alive.current && t && !DONE.includes(t.status)) {
          await new Promise((r) => setTimeout(r, 1500));
          t = (await api.get<Task[]>(`/api/projects/${project.id}/tasks`)).find((x) => x.id === task.id);
          if (t) setProgress((p) => ({ ...p, [i]: t as Task }));
        }
      } catch (e) {
        setError(e instanceof Error ? e.message : "A step could not start");
        break;
      }
    }
    setRunning(false);
  }

  return (
    <Card title={<span className="flex items-center gap-2">Ask the Main AI Orchestrator</span>}>
      <p className="mb-2 text-sm text-slate-600">Describe what you need in plain words. The orchestrator picks the agents, shows you the plan, and only runs it when you say so.</p>
      <textarea className={inputCls} rows={2} value={request} onChange={(e) => setRequest(e.target.value)}
        placeholder="e.g. Audit my website, check page speed, and tell me if ChatGPT mentions us" />
      <div className="mt-2 flex flex-wrap gap-2">
        <Button onClick={understand} disabled={request.trim().length < 3 || running}>Understand request</Button>
        {["Full SEO analysis of my site", "Am I visible in AI search?", "Check my backlinks", "Write a blog post about " + (project.main_keyword || "our services")].map((ex) => (
          <button key={ex} className="rounded-full border border-slate-200 px-2 py-0.5 text-xs text-slate-600 hover:bg-slate-50" onClick={() => setRequest(ex)}>{ex}</button>
        ))}
      </div>
      <ErrorText error={error} />
      {plan && (
        <div className="mt-4 space-y-3 border-t pt-3">
          <p className="text-sm text-slate-700"><DataLabel label={plan.method === "ai" ? "ai" : "heuristic"} /> {plan.explanation}</p>
          {plan.steps.length > 0 && (
            <>
              <ol className="space-y-2">{plan.steps.map((s, i) => {
                const pr = progress[i];
                return (
                  <li key={i} className="rounded-md border border-slate-200 p-3 text-sm">
                    <div className="flex flex-wrap items-center gap-2">
                      <b>{i + 1}. {s.label}</b>
                      {pr === "starting" ? <Pill value="queued" /> : pr ? <Pill value={pr.status} /> : null}
                    </div>
                    <div className="mt-1 text-xs text-slate-500">Agents: {s.agents.join(" → ")}</div>
                    {Object.keys(s.inputs).length > 0 && <div className="mt-1 font-mono text-xs text-slate-600">{JSON.stringify(s.inputs)}</div>}
                    {s.warnings.map((w) => <div key={w} className="mt-1 text-xs text-amber-700">{w}</div>)}
                    {pr && pr !== "starting" && pr.error && <div className="mt-1 text-xs text-red-700">{pr.error}</div>}
                  </li>
                );
              })}</ol>
              <Button onClick={runPlan} disabled={running}>{running ? "Running…" : "Run this plan"}</Button>
              <p className="text-xs text-slate-500">Steps run one after another. Results appear in their tabs; proposals wait in Approvals.</p>
            </>
          )}
        </div>
      )}
    </Card>
  );
}

/* ================= Agents directory ================= */

type AgentInfo = { name: string; description: string; workflows: string[] };

export function AgentsTab() {
  const agents = useData<AgentInfo[]>("/api/agents");
  return (
    <div className="space-y-4">
      <ErrorText error={agents.error} />
      <div className="grid gap-3 md:grid-cols-2">
        {agents.data?.map((a, i) => (
          <div key={a.name} className={`rounded-lg border p-4 ${i === 0 ? "border-violet-300 bg-violet-50 md:col-span-2" : "border-slate-200 bg-white"}`}>
            <h3 className="font-semibold">{a.name}</h3>
            <p className="mt-1 text-sm text-slate-600">{a.description}</p>
            {i > 0 && <p className="mt-2 text-xs text-slate-400">Used in: {a.workflows.map((w) => w.replace(/_/g, " ")).join(", ")}</p>}
          </div>
        ))}
      </div>
    </div>
  );
}

/* ================= Validation ================= */

type Check = { status: "pass" | "warn" | "fail"; rule: string; detail: string };
type ValidationItem = { target: string; status: string; checks: Check[]; readability?: { flesch: number | null; avg_sentence_words: number | null } };

export function ValidationChecks({ checks }: { checks: Check[] }) {
  if (!checks.length) return <p className="text-xs text-green-700">All checks passed.</p>;
  return (
    <ul className="space-y-1 text-xs">{checks.map((c, i) => (
      <li key={i} className="flex gap-2"><Pill value={c.status} /><span className="text-slate-700">{c.detail}</span></li>
    ))}</ul>
  );
}

export function ValidationReport({ projectId }: { projectId: number }) {
  const res = useData<AgentResult<{ items: ValidationItem[]; totals: Record<string, number>; note: string }>[]>(
    `/api/projects/${projectId}/results?result_type=validation_report`);
  const r = res.data?.[0];
  if (!r) return null;
  return (
    <Card title={<span>Validation Agent: latest check <DataLabel label="heuristic" /></span>}
      actions={<Button variant="secondary" onClick={res.reload}>Refresh</Button>}>
      <p className="mb-3 text-xs text-slate-500">{fmtDate(r.created_at)} · {r.output.totals.pass ?? 0} passed, {r.output.totals.warn ?? 0} warnings, {r.output.totals.fail ?? 0} failed. {r.output.note}</p>
      <div className="space-y-3">{r.output.items.map((it, i) => (
        <div key={i} className="rounded-md border border-slate-200 p-3">
          <div className="mb-1 flex items-center gap-2 text-sm"><Pill value={it.status} /> <b>{it.target}</b>
            {it.readability?.flesch != null && <span className="text-xs text-slate-400">reading ease {it.readability.flesch}</span>}</div>
          <ValidationChecks checks={it.checks} />
        </div>
      ))}</div>
    </Card>
  );
}

/* ================= GEO ================= */

type GeoCheck = { id: string; label: string; passed: boolean | null; evidence: string; fix: string; weight: number };
type GeoReadiness = { readiness_score: number | null; score_note: string; checks: GeoCheck[]; recommendations: string[];
  crawler_access: { bot: string; purpose: string; allowed: boolean }[]; llms_txt_found: boolean; robots_txt_found: boolean };
type VisRun = { engine: string; question: string; run: number; status: string; model?: string; answer?: string; error?: string;
  mentioned?: boolean; cited?: boolean; visible?: boolean; position?: number | null; competitors?: string[]; cited_domains?: string[] };
type VisGroup = { answers: number; visible: number; mentioned: number; cited: number; rate: number | null; consistency?: string };
type VisEngine = { name: string; kind: string; note?: string; available: boolean; reason: string; selected?: boolean };
type GeoVisibility = { model: string; mention_rate: number | null; mentions: number; answered: number; note: string; tested_at: string;
  visibility_rate?: number | null; citation_rate?: number | null; avg_position?: number | null; answers?: number; failed?: number;
  runs_per_question?: number; method?: string; by_engine?: Record<string, VisGroup>; by_question?: Record<string, VisGroup>;
  engines?: Record<string, VisEngine>; share_of_voice?: { name: string; answers: number; share: number | null }[];
  top_cited_domains?: { domain: string; answers: number }[]; serp_presence?: Record<string, number | null>; runs?: VisRun[];
  why_not_visible?: { severity: string; reason: string; fix: string; questions?: string[] }[];
  questions: ({ question: string; answer?: string; brand_mentioned?: boolean; domain_mentioned?: boolean; competitors_mentioned?: string[]; brands_mentioned?: string[]; error?: string } | string)[] };
type VisOverview = { engines: Record<string, VisEngine>; max_runs: number; max_questions: number;
  history: { tested_at: string; visibility_rate: number | null; answers: number | null; runs_per_question: number; by_engine: Record<string, number | null> }[] };

const rateTone = (r: number | null | undefined) => r == null ? "text-slate-400" : r >= 50 ? "text-green-700" : r > 0 ? "text-amber-700" : "text-red-700";

function VisibilityResult({ v, overview }: { v: AgentResult<GeoVisibility>; overview?: VisOverview | null }) {
  const o = v.output;
  const [open, setOpen] = useState<string | null>(null);
  if (!o.by_engine) {  // result stored before multi-run checks
    return <Card title={<span>AI answer test <DataLabel label="ai" /></span>}>
      <p className="text-sm">Mentioned in <b>{o.mentions}</b> of {o.answered} answers{o.mention_rate != null && <> ({o.mention_rate}%)</>} · {fmtDate(o.tested_at)}</p>
      <p className="mt-1 text-xs text-amber-700">{o.note} Run the check again for rates over repeated runs.</p></Card>;
  }
  const engines = o.engines ?? {};
  const runs = o.runs ?? [];
  const hist = overview?.history ?? [];
  return (
    <div className="space-y-4">
      <div className="grid gap-4 sm:grid-cols-4">
        {[["Visibility rate", o.visibility_rate, "named or cited"], ["Mention rate", o.mention_rate, "brand named in the answer"],
          ["Citation rate", o.citation_rate, "your domain among the sources"]].map(([l, val, hint]) => (
          <Card key={l as string}><p className="text-xs text-slate-500">{l as string} <DataLabel label="ai" /></p>
            <p className={`text-3xl font-bold ${rateTone(val as number | null)}`}>{val == null ? "n/a" : `${val}%`}</p>
            <p className="text-xs text-slate-400">{hint as string}</p></Card>
        ))}
        <Card><p className="text-xs text-slate-500">Answers checked</p><p className="text-3xl font-bold">{o.answers}</p>
          <p className="text-xs text-slate-400">{o.questions.length} questions × {o.runs_per_question} runs{o.failed ? ` · ${o.failed} failed` : ""}
            {o.avg_position != null && ` · avg. position ${o.avg_position}`}</p></Card>
      </div>
      <p className="text-xs text-amber-700">{o.method} {o.note}</p>

      <div className="grid gap-4 lg:grid-cols-2">
        <Card title="By engine">
          <table className="w-full text-sm"><thead><tr className="text-left text-xs text-slate-500"><th className="py-1">Engine</th><th>Rate</th><th>Named</th><th>Cited</th><th>Answers</th></tr></thead>
            <tbody>{Object.entries(engines).map(([id, e]) => {
              const g = o.by_engine?.[id];
              return <tr key={id} className="border-t border-slate-100 align-top">
                <td className="py-1.5 pr-2">{e.name} <span className="text-xs text-slate-400">{e.kind === "simulation" ? "simulated" : "live"}</span></td>
                {g ? <><td className={`font-semibold ${rateTone(g.rate)}`}>{g.rate ?? "n/a"}%</td><td>{g.mentioned}</td><td>{g.cited}</td><td>{g.answers}</td></>
                  : <td colSpan={4} className="text-xs text-slate-400">not checked{!e.available ? `: ${e.reason}` : e.selected === false ? " (not selected)" : ""}</td>}
              </tr>;
            })}</tbody></table>
        </Card>
        <Card title="Why you may not be visible">
          {o.why_not_visible?.length ? <ul className="space-y-2 text-sm">{o.why_not_visible.map((w, i) => (
            <li key={i}><Pill value={w.severity} /> {w.reason}<p className="text-xs text-slate-500">Fix: {w.fix}</p>
              {w.questions && <p className="text-xs text-slate-400">{w.questions.join(" · ")}</p>}</li>))}</ul>
            : <p className="text-sm text-green-700">No blocking reasons found in the measured data.</p>}
        </Card>
      </div>

      <Card title="By question">
        <table className="w-full text-sm"><thead><tr className="text-left text-xs text-slate-500"><th className="py-1">Question</th><th>Rate</th><th>Result across runs</th><th>Your search position</th><th /></tr></thead>
          <tbody>{Object.entries(o.by_question ?? {}).map(([q, g]) => (
            <tr key={q} className="border-t border-slate-100 align-top">
              <td className="py-1.5 pr-2">{q}
                {open === q && <ul className="mt-2 space-y-2">{runs.filter((r) => r.question === q).map((r, i) => (
                  <li key={i} className="rounded border border-slate-200 p-2 text-xs">
                    <div className="mb-1 flex flex-wrap gap-2"><b>{engines[r.engine]?.name ?? r.engine}</b> run {r.run}
                      <Pill value={r.status !== "ok" ? r.status : r.visible ? "pass" : "fail"} />
                      {r.competitors?.length ? <span className="text-slate-500">competitors: {r.competitors.join(", ")}</span> : null}</div>
                    {r.error ? <p className="text-red-700">{r.error}</p> : <p className="whitespace-pre-wrap text-slate-700">{r.answer}</p>}
                    {r.cited_domains?.length ? <p className="mt-1 text-slate-400">Sources: {r.cited_domains.join(", ")}</p> : null}
                  </li>))}</ul>}
              </td>
              <td className={`font-semibold ${rateTone(g.rate)}`}>{g.rate ?? "n/a"}%</td>
              <td><Pill value={g.consistency ?? ""} /> <span className="text-xs text-slate-400">{g.visible}/{g.answers}</span></td>
              <td className="text-xs">{o.serp_presence && q in o.serp_presence ? (o.serp_presence[q] ? `#${o.serp_presence[q]} on DuckDuckGo` : "not in top 10") : "–"}</td>
              <td><button className="text-xs text-blue-700" onClick={() => setOpen(open === q ? null : q)}>{open === q ? "Hide answers" : "Show answers"}</button></td>
            </tr>))}</tbody></table>
      </Card>

      <div className="grid gap-4 lg:grid-cols-3">
        <Card title="Share of voice">
          {o.share_of_voice?.length ? <ul className="space-y-1 text-sm">{o.share_of_voice.map((s) => (
            <li key={s.name}><div className="flex justify-between"><span className={s.name === "You" ? "font-semibold" : ""}>{s.name}</span><span>{s.share}% · {s.answers}</span></div>
              <div className="h-1.5 rounded bg-slate-100"><div className={`h-1.5 rounded ${s.name === "You" ? "bg-violet-500" : "bg-slate-400"}`} style={{ width: `${s.share ?? 0}%` }} /></div></li>))}</ul>
            : <p className="text-sm text-slate-500">Nobody tracked was named. Add competitors to compare.</p>}
          <p className="mt-2 text-xs text-slate-400">Answers naming you vs each competitor you track.</p>
        </Card>
        <Card title="Most cited sources">
          {o.top_cited_domains?.length ? <ul className="text-sm">{o.top_cited_domains.map((d) => (
            <li key={d.domain} className="flex justify-between border-b border-slate-100 py-0.5"><span>{d.domain}</span><span className="text-slate-500">{d.answers}</span></li>))}</ul>
            : <p className="text-sm text-slate-500">No sources were cited.</p>}
        </Card>
        <Card title="History">
          {hist.length > 1 ? <div className="flex h-28 items-end gap-1">{hist.slice(-12).map((h, i) => (
            <div key={i} className="flex flex-1 flex-col items-center" title={`${fmtDate(h.tested_at)}: ${h.visibility_rate ?? "n/a"}% of ${h.answers ?? "?"} answers`}>
              <span className="text-[10px] text-slate-500">{h.visibility_rate ?? "–"}</span>
              <div className="w-full rounded-t bg-violet-400" style={{ height: `${Math.max(2, h.visibility_rate ?? 0) * 0.8}px` }} /></div>))}</div>
            : <p className="text-sm text-slate-500">Run the check again later to see the trend.</p>}
          <p className="mt-2 text-xs text-slate-400">Visibility rate per check · latest {fmtDate(o.tested_at)}</p>
        </Card>
      </div>
    </div>
  );
}

export function GeoTab({ project }: { project: Project }) {
  const ready = useData<AgentResult<GeoReadiness>[]>(`/api/projects/${project.id}/results?result_type=geo_readiness`);
  const vis = useData<AgentResult<GeoVisibility>[]>(`/api/projects/${project.id}/results?result_type=geo_visibility`);
  const overview = useData<VisOverview>(`/api/projects/${project.id}/ai-visibility`);
  const [prompts, setPrompts] = useState(() => (typeof window === "undefined" ? "" : new URLSearchParams(window.location.search).getAll("question").join("\n")));  // from Keyword Research
  const [rivals, setRivals] = useState("");
  const [runs, setRuns] = useState(3);
  const [picked, setPicked] = useState<string[] | null>(null);
  const engines = overview.data?.engines ?? {};
  const chosen = picked ?? Object.keys(engines).filter((e) => engines[e].available);
  const r = ready.data?.[0]?.output;
  const v = vis.data?.[0];
  return (
    <div className="space-y-4">
      <Card title="GEO: visibility in AI search">
        {!project.website_url ? <Empty>Add a website URL in the Overview tab first.</Empty> : (
          <>
            <Field label="Questions to test (optional)" hint="One per line. Leave empty to use questions built from your niche, services and keywords.">
              <textarea className={inputCls} rows={3} value={prompts} onChange={(e) => setPrompts(e.target.value)}
                placeholder={`Best ${project.niche || "service"} in ${project.target_country || "my city"}?`} />
            </Field>
            <div className="mt-3 grid gap-3 md:grid-cols-2">
              <Field label="Competitor domains to compare (optional)" hint="One per line. Competitors saved in this project are added automatically.">
                <textarea className={inputCls} rows={2} value={rivals} onChange={(e) => setRivals(e.target.value)} placeholder="competitor.com" />
              </Field>
              <Field label="Runs per question" hint="AI answers change between runs, so each question is asked several times and a rate is shown.">
                <select className={inputCls} value={runs} onChange={(e) => setRuns(Number(e.target.value))}>
                  {Array.from({ length: overview.data?.max_runs ?? 5 }, (_, i) => i + 1).map((n) => <option key={n} value={n}>{n}</option>)}
                </select>
              </Field>
            </div>
            <div className="mt-3">
              <p className="mb-1 text-sm font-medium">Engines</p>
              <div className="grid gap-1 sm:grid-cols-2">{Object.entries(engines).map(([id, e]) => (
                <label key={id} className={`flex items-start gap-2 text-sm ${e.available ? "" : "text-slate-400"}`} title={e.note || e.reason}>
                  <input type="checkbox" className="mt-1" disabled={!e.available} checked={e.available && chosen.includes(id)}
                    onChange={(ev) => setPicked(ev.target.checked ? [...chosen, id] : chosen.filter((x) => x !== id))} />
                  <span>{e.name} <span className="text-xs">{e.kind === "simulation" ? "(simulated, free)" : e.available ? "(live)" : `(not checked: ${e.reason})`}</span></span>
                </label>))}</div>
            </div>
            <div className="mt-3"><RunWorkflow projectId={project.id} workflow="geo_analysis" label="Run GEO analysis"
              inputs={() => ({ prompts: lines(prompts), runs, engines: chosen, competitors: lines(rivals) })}
              onDone={() => { ready.reload(); vis.reload(); overview.reload(); }} /></div>
            <p className="mt-2 text-xs text-slate-500">Readiness is measured from your robots.txt and pages. Simulated engines use the free AI model (alone, or reading free DuckDuckGo results);
              they are not live Google AI Overviews, ChatGPT or Perplexity results. Live engines need their own API key.</p>
          </>
        )}
      </Card>
      {r && (
        <div className="grid gap-4 lg:grid-cols-3">
          <Card title={<span>AI-search readiness <DataLabel label="measured" /></span>}>
            <div className="text-4xl font-bold">{r.readiness_score ?? "n/a"}<span className="text-base font-normal text-slate-400">/100</span></div>
            <p className="mt-1 text-xs text-slate-500"><DataLabel label="heuristic" /> {r.score_note}</p>
            <p className="mt-3 text-sm">llms.txt: {r.llms_txt_found ? "found" : "not found"} · robots.txt: {r.robots_txt_found ? "found" : "not found"}</p>
          </Card>
          <Card title="AI crawler access (robots.txt)">
            <table className="w-full text-xs"><tbody>{r.crawler_access.map((c) => (
              <tr key={c.bot} className="border-b border-slate-100"><td className="py-1 font-mono">{c.bot}</td><td className="text-slate-500">{c.purpose}</td>
                <td>{c.allowed ? <span className="text-green-700">allowed</span> : <span className="font-semibold text-red-700">blocked</span>}</td></tr>
            ))}</tbody></table>
          </Card>
          <Card title="What to fix first">
            {r.recommendations.length ? <ol className="ml-5 list-decimal space-y-1 text-sm">{r.recommendations.map((x) => <li key={x}>{x}</li>)}</ol>
              : <p className="text-sm text-green-700">All readiness checks passed.</p>}
          </Card>
          <div className="lg:col-span-3">
            <Card title="Readiness checks">
              <table className="w-full text-sm"><tbody>{r.checks.map((c) => (
                <tr key={c.id} className="border-b border-slate-100 align-top">
                  <td className="py-1.5 pr-2">{c.passed === null ? <Pill value="n/a" /> : <Pill value={c.passed ? "pass" : "fail"} />}</td>
                  <td className="pr-3">{c.label}</td><td className="text-xs text-slate-500">{c.evidence}</td>
                </tr>))}</tbody></table>
            </Card>
          </div>
        </div>
      )}
      {v ? <VisibilityResult v={v} overview={overview.data} />
        : r && <Empty>No AI answer test yet. It runs when an AI model is configured in backend/.env.</Empty>}
    </div>
  );
}

/* ================= Monitoring ================= */

type Schedule = { enabled: boolean; interval_hours: number; email_alerts: boolean; last_run_at: string | null;
  next_run_at: string | null; scheduler_running: boolean; email_available: boolean };
type MonitorReport = { has_baseline: boolean; baseline: string | null; score_before: number | null; score_after: number | null;
  start_page: { url: string; status: number | null; response_ms: number | null; error: string | null }; ssl_days_left: number | null;
  pages_before: number; pages_after: number; pages_added: string[]; pages_removed: string[];
  new_issues: { url: string; issue_type: string; severity: string }[]; resolved_issues: { url: string; issue_type: string; severity: string }[];
  new_issues_total: number; resolved_issues_total: number; page_changes: { url: string; field: string; before: unknown; after: unknown }[];
  alerts: string[]; note: string; checked_at: string; email_alert?: string };

export function MonitoringTab({ project }: { project: Project }) {
  const res = useData<AgentResult<MonitorReport>[]>(`/api/projects/${project.id}/results?result_type=monitoring_report`);
  const sched = useData<Schedule>(`/api/projects/${project.id}/monitoring/schedule`);
  const [form, setForm] = useState<{ enabled: boolean; interval_hours: number; email_alerts: boolean } | null>(null);
  const [error, setError] = useState("");
  const f = form ?? (sched.data ? { enabled: sched.data.enabled, interval_hours: sched.data.interval_hours, email_alerts: sched.data.email_alerts } : null);
  const m = res.data?.[0]?.output;

  async function save() {
    if (!f) return;
    setError("");
    try { await api.put(`/api/projects/${project.id}/monitoring/schedule`, f); setForm(null); sched.reload(); }
    catch (e) { setError(e instanceof Error ? e.message : "Save failed"); }
  }

  return (
    <div className="space-y-4">
      <div className="grid gap-4 lg:grid-cols-2">
        <Card title="Run a monitoring check now">
          {!project.website_url ? <Empty>Add a website URL first.</Empty> : (
            <RunWorkflow projectId={project.id} workflow="monitoring" label="Check for changes" onDone={res.reload} />
          )}
          <p className="mt-2 text-xs text-slate-500">Re-crawls the site and compares it with the previous crawl: uptime, SSL expiry, new and fixed issues, and changed titles, descriptions, H1s, canonicals, status codes and noindex.</p>
        </Card>
        <Card title="Automatic monitoring">
          {f && (
            <div className="space-y-2 text-sm">
              <label className="flex items-center gap-2"><input type="checkbox" checked={f.enabled} onChange={(e) => setForm({ ...f, enabled: e.target.checked })} /> Check automatically</label>
              <label className="flex items-center gap-2">Every
                <select className={`${inputCls} w-32`} value={f.interval_hours} onChange={(e) => setForm({ ...f, interval_hours: Number(e.target.value) })}>
                  {[[6, "6 hours"], [12, "12 hours"], [24, "day"], [72, "3 days"], [168, "week"]].map(([h, l]) => <option key={h} value={h}>{l}</option>)}
                </select></label>
              <label className="flex items-center gap-2"><input type="checkbox" checked={f.email_alerts} disabled={!sched.data?.email_available}
                onChange={(e) => setForm({ ...f, email_alerts: e.target.checked })} /> Email me when there are alerts
                {!sched.data?.email_available && <span className="text-xs text-slate-400">(needs SMTP in backend/.env)</span>}</label>
              <Button onClick={save}>Save schedule</Button>
              <p className="text-xs text-slate-500">Last run: {fmtDate(sched.data?.last_run_at) || "never"}{sched.data?.next_run_at && ` · next: ${fmtDate(sched.data.next_run_at)}`}
                {sched.data && !sched.data.scheduler_running && " · the background scheduler is switched off in settings"}</p>
            </div>
          )}
          <ErrorText error={error || sched.error} />
        </Card>
      </div>
      {m && (
        <>
          {m.alerts.length > 0 && (
            <div className="rounded-lg border border-red-200 bg-red-50 p-4">
              <h3 className="mb-1 font-semibold text-red-800">Alerts</h3>
              <ul className="ml-5 list-disc text-sm text-red-800">{m.alerts.map((a) => <li key={a}>{a}</li>)}</ul>
              {m.email_alert && <p className="mt-1 text-xs text-red-700">Email: {m.email_alert}</p>}
            </div>
          )}
          <div className="grid gap-4 sm:grid-cols-4">
            {[["Start page", m.start_page.status ? `${m.start_page.status} · ${m.start_page.response_ms} ms` : "down"],
              ["Health score", `${m.score_before ?? "–"} → ${m.score_after ?? "–"}`],
              ["New / fixed issues", `${m.new_issues_total} / ${m.resolved_issues_total}`],
              ["SSL expires in", m.ssl_days_left != null ? `${m.ssl_days_left} days` : "n/a"]].map(([k, val]) => (
              <div key={k} className="rounded-lg border border-slate-200 bg-white p-4"><div className="text-xs text-slate-500">{k}</div><div className="text-xl font-bold">{val}</div></div>
            ))}
            <p className="text-xs text-slate-500 sm:col-span-4"><DataLabel label="measured" /> Checked {fmtDate(m.checked_at)}{m.baseline && `, compared with ${fmtDate(m.baseline)}`}. {m.note}</p>
          </div>
          {m.has_baseline && (
            <div className="grid gap-4 lg:grid-cols-2">
              <Card title={`New issues (${m.new_issues_total})`}>
                {m.new_issues.length ? <ul className="space-y-1 text-sm">{m.new_issues.map((i, k) => <li key={k}><Pill value={i.severity} /> {i.issue_type.replace(/_/g, " ")} <span className="text-xs text-slate-500">{i.url}</span></li>)}</ul> : <p className="text-sm text-slate-500">None.</p>}
              </Card>
              <Card title={`Fixed issues (${m.resolved_issues_total})`}>
                {m.resolved_issues.length ? <ul className="space-y-1 text-sm">{m.resolved_issues.map((i, k) => <li key={k}><Pill value="completed" /> {i.issue_type.replace(/_/g, " ")} <span className="text-xs text-slate-500">{i.url}</span></li>)}</ul> : <p className="text-sm text-slate-500">None.</p>}
              </Card>
              <div className="lg:col-span-2"><Card title={`Page changes (${m.page_changes.length})`}>
                {m.page_changes.length ? (
                  <table className="w-full text-xs"><thead><tr className="border-b text-left text-slate-500"><th className="py-1">Page</th><th>Field</th><th>Before</th><th>After</th></tr></thead>
                    <tbody>{m.page_changes.map((c, k) => (
                      <tr key={k} className="border-b border-slate-100 align-top"><td className="max-w-[220px] truncate py-1">{c.url}</td><td>{c.field}</td>
                        <td className="text-slate-500">{String(c.before ?? "")}</td><td>{String(c.after ?? "")}</td></tr>))}</tbody></table>
                ) : <p className="text-sm text-slate-500">No changes to watched fields.{m.pages_added.length > 0 && ` ${m.pages_added.length} new page(s) found.`}</p>}
              </Card></div>
            </div>
          )}
        </>
      )}
      {res.data && !m && <Empty>No monitoring runs yet. The first run becomes the baseline.</Empty>}
    </div>
  );
}

/* ================= Backlink checker results ================= */

type LinkCheck = { own_site: string; source: string; totals: Record<string, number>; anchor_text: [string, number][];
  checked: { url: string; status: number | null; found: boolean; follow: boolean | null; page_indexable: boolean | null; error: string;
    links: { href: string; anchor: string; rel: string[] }[] }[] };

export function BacklinkCheckResults({ projectId }: { projectId: number }) {
  const res = useData<AgentResult<LinkCheck>[]>(`/api/projects/${projectId}/results?result_type=backlink_check`);
  const r = res.data?.[0];
  if (!r) return null;
  const t = r.output.totals;
  return (
    <Card title={<span>Existing backlinks <DataLabel label="measured" /></span>} actions={<Button variant="secondary" onClick={res.reload}>Refresh</Button>}>
      <p className="mb-3 text-sm">{t.checked} checked · <b className="text-green-700">{t.live} live</b> · {t.missing} link missing · {t.follow} follow · {t.nofollow_or_sponsored} nofollow/sponsored · {t.on_noindex_pages} on noindex pages · {t.errors} could not be checked
        <span className="ml-2 text-xs text-slate-500">({r.output.source}, {fmtDate(r.created_at)})</span></p>
      <table className="w-full text-sm">
        <thead><tr className="border-b text-left text-slate-500"><th className="py-2">Linking page</th><th>Link</th><th>Type</th><th>Anchor text</th><th>Page indexable</th></tr></thead>
        <tbody>{r.output.checked.map((c) => (
          <tr key={c.url} className="border-b border-slate-100 align-top">
            <td className="max-w-[260px] truncate py-1.5"><a className="text-blue-700" href={c.url} target="_blank" rel="noreferrer">{c.url}</a></td>
            <td>{c.error ? <span className="text-xs text-amber-700">{c.error}</span> : <Pill value={c.found ? "pass" : "fail"} />}</td>
            <td className="text-xs">{c.found ? (c.follow ? "follow" : c.links[0]?.rel.join(", ") || "nofollow") : ""}</td>
            <td className="text-xs">{c.links.map((l) => l.anchor || "(no text)").join("; ")}</td>
            <td className="text-xs">{c.page_indexable == null ? "" : c.page_indexable ? "yes" : "no (noindex)"}</td>
          </tr>))}</tbody>
      </table>
      {r.output.anchor_text.length > 0 && <p className="mt-3 text-xs text-slate-500">Anchor text mix: {r.output.anchor_text.map(([a, n]) => `${a} (${n})`).join(", ")}</p>}
    </Card>
  );
}

/* ================= PageSpeed (Core Web Vitals) ================= */

type Psi = { scores?: Record<string, number | null>; lab?: Record<string, string>; field?: Record<string, { p75: number; category: string }> | null;
  field_note?: string | null; opportunities?: { title: string; savings: string }[]; error?: string };

export function PageSpeedCard({ projectId }: { projectId: number }) {
  const res = useData<AgentResult<Record<string, Psi>>[]>(`/api/projects/${projectId}/results?result_type=pagespeed`);
  const r = res.data?.[0];
  if (!r) return null;
  return (
    <Card title={<span>Google PageSpeed Insights <DataLabel label="provider" /></span>}>
      <div className="grid gap-4 md:grid-cols-2">{Object.entries(r.output).map(([strategy, p]) => (
        <div key={strategy} className="rounded-md border border-slate-200 p-3 text-sm">
          <h3 className="mb-2 font-semibold capitalize">{strategy}</h3>
          {p.error ? <p className="text-xs text-red-700">{p.error}</p> : (
            <>
              <div className="mb-2 flex flex-wrap gap-3">{Object.entries(p.scores ?? {}).map(([k, v]) => (
                <div key={k} className="text-center"><div className={`text-xl font-bold ${v == null ? "" : v >= 90 ? "text-green-700" : v >= 50 ? "text-amber-600" : "text-red-700"}`}>{v ?? "–"}</div>
                  <div className="text-[11px] text-slate-500">{k.replace("-", " ")}</div></div>))}</div>
              <p className="text-xs text-slate-500">Lab: {Object.entries(p.lab ?? {}).map(([k, v]) => `${k} ${v}`).join(" · ")}</p>
              <p className="mt-1 text-xs text-slate-500">Real users: {p.field ? Object.entries(p.field).map(([k, v]) => `${k} ${v.category.toLowerCase()}`).join(" · ") : p.field_note}</p>
              {p.opportunities && p.opportunities.length > 0 && <ul className="mt-2 ml-4 list-disc text-xs">{p.opportunities.map((o) => <li key={o.title}>{o.title} {o.savings && <span className="text-slate-500">({o.savings})</span>}</li>)}</ul>}
            </>
          )}
        </div>
      ))}</div>
      <p className="mt-2 text-xs text-slate-500">{fmtDate(r.created_at)}</p>
    </Card>
  );
}
