"use client";

import { useEffect, useRef, useState } from "react";
import { api } from "@/lib/api";
import { FindingCard } from "./FindingCard";
import { Loading, Note, useLoad } from "./Panels";
import { ago, day, REPORT_KIND, type ApiRow, type ChatTurn, type CompetitorRow, type Finding, type JobRow, type Report, type ReportMeta,
  type SourceRow } from "./types";

const input = "rounded-md border border-slate-300 bg-white px-2.5 py-1.5 text-sm";
const btn = "rounded-md bg-slate-900 px-3 py-1.5 text-sm font-medium text-white hover:bg-slate-800 disabled:opacity-50";
const btn2 = "rounded-md border border-slate-300 bg-white px-3 py-1.5 text-sm font-medium text-slate-700 hover:bg-slate-50 disabled:opacity-50";

/* ---------------- Competitors ---------------- */
export function CompetitorsPanel() {
  const { data, err, load } = useLoad<CompetitorRow[]>("/api/ceo/competitors");
  const changes = useLoad<{ items: Finding[] }>("/api/ceo/findings?category=competitor&limit=20");
  const [domain, setDomain] = useState("");
  const [ours, setOurs] = useState("");
  const [tier, setTier] = useState("primary");
  const [msg, setMsg] = useState("");
  const [busy, setBusy] = useState(false);

  async function add() {
    setBusy(true); setMsg("");
    try { await api.post("/api/ceo/competitors", { domain, our_domain: ours, tier }); setDomain(""); await load(); setMsg("Added. It will be checked on the next competitor run (every 3 hours, each site at most daily)."); }
    catch (e) { setMsg((e as Error).message); } finally { setBusy(false); }
  }
  async function checkNow() {
    setBusy(true);
    try { await api.post("/api/ceo/jobs/competitors/run"); setMsg("Checking competitors now; refresh in a minute."); }
    catch (e) { setMsg((e as Error).message); } finally { setBusy(false); }
  }
  return (
    <div className="space-y-5">
      <p className="text-sm text-slate-600">Public pages only, as robots.txt allows: each site&apos;s home page and sitemap, compared with the previous check
        to spot new pages, removed pages and home-page changes. No private analytics, traffic or rankings are claimed.</p>
      <section className="rounded-xl border border-slate-200 bg-white p-4">
        <h2 className="font-semibold text-slate-900">Add a competitor</h2>
        <div className="mt-2 flex flex-wrap gap-2">
          <input value={domain} onChange={(e) => setDomain(e.target.value)} placeholder="competitor.com" className={`${input} min-w-0 flex-1`} aria-label="Competitor domain" />
          <input value={ours} onChange={(e) => setOurs(e.target.value)} placeholder="your site (to compare), e.g. yoursite.com" className={`${input} min-w-0 flex-1`} aria-label="Your domain" />
          <select value={tier} onChange={(e) => setTier(e.target.value)} className={input} aria-label="Tier"><option value="primary">Primary</option><option value="secondary">Secondary</option></select>
          <button onClick={add} disabled={busy || domain.length < 4} className={btn}>Add</button>
          <button onClick={checkNow} disabled={busy} className={btn2}>Check now</button>
        </div>
        {msg && <p className="mt-2 text-sm text-slate-600">{msg}</p>}
      </section>
      {err && <Note>Could not load: {err}</Note>}
      {!data ? (err ? null : <Loading />) : data.length === 0 ? <Note>No competitors yet. Competitors saved in your projects are added automatically.</Note> : (
        <div className="grid gap-3 md:grid-cols-2">{data.filter((c) => c.enabled).map((c) => (
          <article key={c.id} className="rounded-xl border border-slate-200 bg-white p-4">
            <div className="flex items-start justify-between gap-2">
              <div className="min-w-0"><h3 className="truncate font-semibold text-slate-900">{c.domain}</h3>
                <p className="text-xs text-slate-500">{c.tier} · {c.source === "platform" ? "from a project" : "added here"}{c.our_domain && ` · vs ${c.our_domain}`}</p></div>
              <button onClick={async () => { try { await api.del(`/api/ceo/competitors/${c.id}`); setMsg(`Stopped watching ${c.domain}.`); load(); } catch (e) { setMsg((e as Error).message); } }} className="text-xs text-slate-500 hover:text-red-700">Stop watching</button>
            </div>
            <dl className="mt-2 grid grid-cols-3 gap-2 text-center text-xs">
              <div className="rounded bg-slate-50 p-2"><dt className="text-slate-500">Sitemap URLs</dt><dd className="text-base font-semibold">{c.urls ?? "—"}</dd></div>
              <div className="rounded bg-slate-50 p-2"><dt className="text-slate-500">Checks</dt><dd className="text-base font-semibold">{c.snapshots}</dd></div>
              <div className="rounded bg-slate-50 p-2"><dt className="text-slate-500">Changes found</dt><dd className="text-base font-semibold">{c.changes}</dd></div>
            </dl>
            {c.home?.title && <p className="mt-2 truncate text-sm text-slate-700" title={c.home.title}>“{c.home.title}”</p>}
            {!!c.home?.schema_types?.length && <p className="truncate text-xs text-slate-500">Schema: {c.home.schema_types.join(", ")}</p>}
            <p className="mt-1 text-xs text-slate-500">Last check {ago(c.last_checked)}{c.last_status && ` · ${c.last_status}`}</p>
          </article>))}</div>)}
      <section><h2 className="mb-2 font-semibold text-slate-900">Detected changes</h2>
        {!changes.data ? <Loading err={changes.err} retry={changes.load} /> : changes.data.items.length ? <div className="space-y-2">{changes.data.items.map((f) => <FindingCard key={f.id} f={f} onChange={() => changes.load()} />)}</div>
          : <Note>No changes yet. The first check of each site is the baseline; changes appear from the second check.</Note>}</section>
    </div>
  );
}

/* ---------------- Research center ---------------- */
export function ResearchPanel() {
  const [kind, setKind] = useState("google");
  const { data, err } = useLoad<SourceRow[]>(`/api/ceo/research?kind=${kind}&limit=80`);
  const tabs: [string, string][] = [["google", "Google & Chrome"], ["industry", "Industry"], ["github", "GitHub"]];
  return (
    <div className="space-y-3">
      <p className="text-sm text-slate-600">Everything the CEO has read, newest first. <b>Official</b> marks an official source; everything else is a
        third-party report and is never presented as a confirmed Google update.</p>
      <div className="flex gap-1" role="tablist">{tabs.map(([k, l]) => (
        <button key={k} role="tab" aria-selected={kind === k} onClick={() => setKind(k)}
          className={`rounded-full px-3 py-1 text-sm ${kind === k ? "bg-slate-900 text-white" : "bg-white text-slate-700 ring-1 ring-slate-200"}`}>{l}</button>))}</div>
      {err && <Note>Could not load: {err}</Note>}
      {!data ? (err ? null : <Loading />) : data.length === 0 ? <Note>Nothing read yet.</Note> : (
        <ul className="divide-y divide-slate-100 rounded-xl border border-slate-200 bg-white">{data.map((s) => (
          <li key={s.id} className="p-3">
            <div className="flex flex-wrap items-center gap-2 text-xs text-slate-500">
              <span className="font-medium text-slate-700">{s.source}</span>
              {s.official ? <span className="rounded-full bg-emerald-50 px-2 py-0.5 font-medium text-emerald-700">Official</span>
                : <span className="rounded-full bg-slate-100 px-2 py-0.5">Third-party</span>}
              <span>{day(s.published_at) || `read ${ago(s.discovered_at)}`}</span>
              {s.kind === "github" && s.data?.stars != null && <span>★ {String(s.data.stars)} · {String(s.data.licence ?? "no licence")}</span>}
            </div>
            <a href={s.url} target="_blank" rel="noreferrer noopener" className="mt-1 block font-medium text-slate-900 hover:text-violet-700 [overflow-wrap:anywhere]">{s.title}</a>
            {s.summary && <p className="mt-0.5 line-clamp-2 text-sm text-slate-600">{s.summary}</p>}
            {s.modules.length > 0 && <p className="mt-1 text-xs text-violet-700">May affect: {s.modules.join(", ")}</p>}
          </li>))}</ul>)}
    </div>
  );
}

/* ---------------- Reports ---------------- */
export function ReportsPanel() {
  const list = useLoad<ReportMeta[]>("/api/ceo/reports");
  const [openId, setOpenId] = useState<number | null>(null);
  const rep = useLoad<Report>(openId ? `/api/ceo/reports/${openId}` : null);
  const [busy, setBusy] = useState(false);
  const shown = openId ?? list.data?.[0]?.id ?? null;
  useEffect(() => { if (!openId && list.data?.[0]) Promise.resolve().then(() => setOpenId(list.data![0].id)); }, [list.data, openId]);

  async function make(kind: string) {
    setBusy(true);
    try { const r = await api.post<Report>("/api/ceo/reports", { kind }); await list.load(); setOpenId(r.id); }
    finally { setBusy(false); }
  }
  function download() {
    if (!rep.data) return;
    const url = URL.createObjectURL(new Blob([rep.data.markdown], { type: "text/markdown;charset=utf-8" }));
    const a = document.createElement("a");
    a.href = url; a.download = `${rep.data.title.replace(/[^\w-]+/g, "-").replace(/^-+|-+$/g, "")}.md`;
    document.body.appendChild(a); a.click(); a.remove();
    setTimeout(() => URL.revokeObjectURL(url), 10000);  // revoking at once can cancel the download in some browsers
  }
  return (
    <div className="grid gap-4 lg:grid-cols-[240px_minmax(0,1fr)]">
      <aside className="space-y-2">
        <div className="flex flex-wrap gap-2">
          <button disabled={busy} onClick={() => make("daily")} className={btn2}>New daily</button>
          <button disabled={busy} onClick={() => make("weekly")} className={btn2}>New weekly</button>
        </div>
        {!list.data ? <Loading err={list.err} retry={list.load} /> : list.data.length === 0 ? <Note>No reports yet. The daily report is written once a day.</Note> : (
          <ul className="max-h-[60vh] space-y-1 overflow-y-auto">{list.data.map((r) => (
            <li key={r.id}><button onClick={() => setOpenId(r.id)}
              className={`w-full rounded-lg px-3 py-2 text-left text-sm ${shown === r.id ? "bg-slate-900 text-white" : "bg-white text-slate-700 ring-1 ring-slate-200 hover:bg-slate-50"}`}>
              <span className="block font-medium">{REPORT_KIND[r.kind] ?? r.kind}</span><span className="text-xs opacity-80">{day(r.period_end)}</span></button></li>))}</ul>)}
      </aside>
      <section className="min-w-0 rounded-xl border border-slate-200 bg-white p-4">
        {!rep.data ? (shown ? <Loading err={rep.err} retry={rep.load} /> : <Note>Pick a report.</Note>) : (
          <>
            <div className="flex flex-wrap items-start justify-between gap-2">
              <div><h2 className="text-lg font-bold text-slate-900">{rep.data.title}</h2>
                <p className="text-xs text-slate-500">{new Date(rep.data.period_start).toLocaleString()} – {new Date(rep.data.period_end).toLocaleString()}</p></div>
              <button onClick={download} className={btn2}>Download .md</button>
            </div>
            <div className="mt-3 space-y-4">{rep.data.sections.map((s, i) => (
              <div key={i}>
                <h3 className="font-semibold text-slate-900">{i + 1}. {s.heading}</h3>
                {s.text && <p className="mt-1 text-sm text-slate-700">{s.text}</p>}
                {s.items.length > 0 && <ul className="mt-1 list-disc space-y-1 pl-5 text-sm text-slate-700">{s.items.map((it, n) => (
                  <li key={n} className="[overflow-wrap:anywhere]">{it.text ? it.text : it.url ? (
                    <><a href={it.url} target="_blank" rel="noreferrer noopener" className="text-violet-700 hover:underline">{it.title}</a>
                      <span className="text-slate-500"> — {it.source}{it.official ? " (official)" : ""} {day(it.published)}</span></>)
                    : <><b>[{it.priority}] {it.title}</b>{(it.status === "resolved" || it.status === "dismissed") && <span className="ml-1 rounded-full bg-emerald-50 px-1.5 text-xs font-medium text-emerald-700">{it.status}</span>} — {it.recommendation} <span className="text-slate-500">({it.confidence}%, {it.basis})</span></>}</li>))}</ul>}
                {s.table && s.table.length > 1 && (
                  <div className="mt-2 overflow-x-auto">
                    <table className="min-w-full text-left text-sm">
                      <thead><tr className="border-b border-slate-200 text-xs uppercase text-slate-500">{s.table[0].map((h, k) => <th key={k} className="px-2 py-1.5 font-semibold">{h}</th>)}</tr></thead>
                      <tbody>{s.table.slice(1).map((row, r) => (
                        <tr key={r} className="border-b border-slate-100 last:border-0">{row.map((c, k) => <td key={k} className="px-2 py-1.5 text-slate-700 [overflow-wrap:anywhere]">{c}</td>)}</tr>))}</tbody>
                    </table>
                  </div>)}
              </div>))}</div>
          </>)}
      </section>
    </div>
  );
}

/* ---------------- CEO chat ---------------- */
const SUGGEST = ["What did you research today?", "Is our keyword tool producing accurate results?", "Is our content quality good enough?",
  "What are competitors doing better?", "What Google updates should I know about?", "Which feature should I improve first?",
  "What bugs are currently unresolved?"];

function inline(t: string) {
  return t.split(/(\*\*[^*]+\*\*)/g).map((part, i) =>
    part.startsWith("**") && part.endsWith("**") ? <b key={i}>{part.slice(2, -2)}</b> : <span key={i}>{part}</span>);
}

/** Plain text with light formatting: **bold** and lines starting with "-", "*" or "•" as a list. */
function Answer({ text }: { text: string }) {
  const lines = text.split("\n");
  return (
    <div className="space-y-1 text-sm leading-relaxed text-slate-800 [overflow-wrap:anywhere]">{lines.map((l, i) => {
      const m = l.match(/^\s*([-*•]|\d+\.)\s+(.*)$/);
      if (m) return <p key={i} className="flex gap-2 pl-1"><span aria-hidden className="text-slate-400">•</span><span>{inline(m[2])}</span></p>;
      return l.trim() ? <p key={i}>{inline(l)}</p> : <div key={i} className="h-1" />;
    })}</div>);
}

export function ChatPanel() {
  const hist = useLoad<ChatTurn[]>("/api/ceo/chat");
  const [turns, setTurns] = useState<ChatTurn[]>([]);
  const [q, setQ] = useState("");
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState("");
  const end = useRef<HTMLDivElement>(null);
  const all = [...(hist.data ?? []), ...turns];
  useEffect(() => { end.current?.scrollIntoView({ behavior: "smooth", block: "nearest" }); }, [all.length]);

  async function ask(text: string) {
    if (text.trim().length < 2) return;
    setBusy(true); setErr(""); setQ("");
    try { const r = await api.post<ChatTurn>("/api/ceo/chat", { question: text }); setTurns((t) => [...t, { ...r, question: text }]); }
    catch (e) { setErr((e as Error).message); } finally { setBusy(false); }
  }
  return (
    <div className="flex flex-col gap-3">
      <p className="text-sm text-slate-600">Answers come only from the CEO&apos;s stored research and monitoring records, with references like [F12] (finding) or
        [S3] (source). If nothing on record answers it, it says so.</p>
      <div className="max-h-[60vh] min-h-[240px] space-y-3 overflow-y-auto rounded-xl border border-slate-200 bg-white p-4">
        {hist.err && <Loading err={`earlier conversation — ${hist.err}`} retry={hist.load} />}
        {all.length === 0 && !hist.err && <p className="text-sm text-slate-500">Ask a question, or pick one below.</p>}
        {all.map((t, i) => (
          <div key={i} className="space-y-2">
            <p className="ml-auto max-w-[85%] rounded-2xl rounded-br-sm bg-slate-900 px-3 py-2 text-sm text-white">{t.question}</p>
            <div className="max-w-[95%] rounded-2xl rounded-bl-sm bg-slate-50 px-3 py-2">
              <Answer text={t.answer} />
              <p className="mt-1 text-[11px] text-slate-500">{t.basis === "ai" ? "Written by the AI model from the records below" : "Assembled from records"}
                {t.cited.length > 0 && ` · ${t.cited.slice(0, 12).join(", ")}`}</p>
            </div>
          </div>))}
        {busy && <div className="skeleton h-16" />}
        <div ref={end} />
      </div>
      <div className="flex flex-wrap gap-1.5">{SUGGEST.map((s) => (
        <button key={s} disabled={busy} onClick={() => ask(s)} className="rounded-full bg-white px-3 py-1 text-xs text-slate-700 ring-1 ring-slate-200 hover:bg-slate-50">{s}</button>))}</div>
      <form onSubmit={(e) => { e.preventDefault(); ask(q); }} className="flex gap-2">
        <input value={q} onChange={(e) => setQ(e.target.value)} placeholder="Ask the AI CEO…" className={`${input} min-w-0 flex-1`} aria-label="Question" maxLength={1000} />
        <button disabled={busy || q.trim().length < 2} className={btn}>Ask</button>
      </form>
      {err && <p className="text-sm text-red-700">{err}</p>}
    </div>
  );
}

/* ---------------- Settings: alerts, jobs, data sources ---------------- */
type NotifySettings = { email_min_priority: string; telegram_min_priority: string; in_app_min_priority: string; mode: string; paused: boolean };

export function SettingsPanel() {
  const ns = useLoad<{ settings: NotifySettings; channels: { email: boolean; telegram: boolean } }>("/api/ceo/settings/notifications");
  const jobs = useLoad<{ jobs: JobRow[]; recent: { job: string; status: string; summary: string; error: string; at: string }[] }>("/api/ceo/jobs");
  const apis = useLoad<ApiRow[]>("/api/ceo/apis");
  const [msg, setMsg] = useState("");

  async function save(patch: Partial<NotifySettings>) {
    try { const r = await api.put<{ settings: NotifySettings }>("/api/ceo/settings/notifications", patch); ns.setData({ ...ns.data!, settings: r.settings }); setMsg("Saved."); }
    catch (e) { setMsg((e as Error).message); }
  }
  async function run(name: string) {
    try {
      await api.post(`/api/ceo/jobs/${name}/run`);
      setMsg(`Started “${name}”. Results appear in a moment.`);
      setTimeout(() => jobs.load(), 4000);
    } catch (e) { setMsg(`Could not start “${name}”: ${(e as Error).message}`); }
  }
  const pri = (k: keyof NotifySettings, label: string, enabled = true) => (
    <label className="flex items-center justify-between gap-2 text-sm">
      <span className="text-slate-700">{label}{!enabled && <span className="text-xs text-slate-500"> (not set up)</span>}</span>
      <select disabled={!enabled} value={String(ns.data?.settings[k] ?? "")} onChange={(e) => save({ [k]: e.target.value })} className={input}>
        <option value="P0">P0 only</option><option value="P1">P1 and above</option><option value="P2">P2 and above</option>
        <option value="P3">Everything</option>{k !== "in_app_min_priority" && <option value="off">Off</option>}</select>
    </label>);
  const stateCls = (s: string) => s === "ok" ? "text-emerald-700" : s === "failing" || s === "error" || s === "dead" || s === "failed" ? "text-red-700"
    : s === "unavailable" || s === "not configured" || s === "waiting" ? "text-amber-700" : "text-slate-500";
  return (
    <div className="space-y-5">
      <section className="rounded-xl border border-slate-200 bg-white p-4">
        <h2 className="font-semibold text-slate-900">Alerts</h2>
        {!ns.data ? <Loading err={ns.err} retry={ns.load} /> : (
          <div className="mt-2 grid gap-3 md:grid-cols-2">
            {pri("in_app_min_priority", "Sidebar badge counts")}
            {pri("email_min_priority", "Email", ns.data.channels.email)}
            {pri("telegram_min_priority", "Telegram", ns.data.channels.telegram)}
            <label className="flex items-center justify-between gap-2 text-sm"><span className="text-slate-700">Frequency</span>
              <select value={ns.data.settings.mode} onChange={(e) => save({ mode: e.target.value })} className={input}>
                <option value="immediate">Immediately</option><option value="hourly">Hourly digest</option><option value="daily">Daily digest</option></select></label>
            <label className="flex items-center gap-2 text-sm"><input type="checkbox" checked={ns.data.settings.paused} onChange={(e) => save({ paused: e.target.checked })} /> Pause email and Telegram alerts</label>
            <p className="text-xs text-slate-500 md:col-span-2">Email uses the SMTP settings plus CEO_ALERT_EMAIL; Telegram needs TELEGRAM_BOT_TOKEN and TELEGRAM_CHAT_ID in backend/.env.
              The same finding is never sent twice; related findings are grouped into one message.</p>
          </div>)}
        {msg && <p className="mt-2 text-sm text-slate-600">{msg}</p>}
      </section>
      <section className="rounded-xl border border-slate-200 bg-white p-4">
        <h2 className="font-semibold text-slate-900">Research jobs</h2>
        {!jobs.data ? <Loading err={jobs.err} retry={jobs.load} /> : (
          <div className="mt-2 overflow-x-auto"><table className="w-full min-w-[720px] text-sm">
            <thead><tr className="text-left text-xs uppercase tracking-wide text-slate-500"><th className="py-2">Job</th><th>Every</th><th>Status</th><th>Last run</th><th>Next</th><th>Result</th><th /></tr></thead>
            <tbody className="divide-y divide-slate-100">{jobs.data.jobs.map((j) => (
              <tr key={j.name} className="align-top">
                <td className="py-2"><b className="text-slate-800">{j.name}</b><span className="block text-xs text-slate-500">{j.what}</span></td>
                <td className="whitespace-nowrap">{j.interval_minutes >= 1440 ? `${Math.round(j.interval_minutes / 1440)} d` : j.interval_minutes >= 60 ? `${Math.round(j.interval_minutes / 60)} h` : `${j.interval_minutes} min`}</td>
                <td className={stateCls(j.status)}>{j.status}{j.failures ? ` (${j.failures})` : ""}</td>
                <td className="whitespace-nowrap text-slate-600">{ago(j.last_run_at)}</td>
                <td className="whitespace-nowrap text-slate-600">{j.enabled ? ago(j.next_run_at) : "stopped"}</td>
                <td className="max-w-[320px] text-xs text-slate-600 [overflow-wrap:anywhere]">{j.error ? <span className={j.status === "waiting" ? "text-amber-800" : "text-red-700"}>{j.error.split("\n")[0]}</span> : j.summary}</td>
                <td><button onClick={() => run(j.name)} className="text-xs font-medium text-violet-700 hover:underline">{j.enabled ? "Run now" : "Retry"}</button></td>
              </tr>))}</tbody></table></div>)}
      </section>
      <section className="rounded-xl border border-slate-200 bg-white p-4">
        <h2 className="font-semibold text-slate-900">Data sources and APIs</h2>
        {!apis.data ? <Loading err={apis.err} retry={apis.load} /> : (
          <div className="mt-2 overflow-x-auto"><table className="w-full min-w-[720px] text-sm">
            <thead><tr className="text-left text-xs uppercase tracking-wide text-slate-500"><th className="py-2">Source</th><th>Purpose</th><th>Cost</th><th>Limits / credentials</th><th>State</th><th>Last OK</th></tr></thead>
            <tbody className="divide-y divide-slate-100">{apis.data.map((a) => (
              <tr key={a.name} className="align-top">
                <td className="py-2 font-medium text-slate-800">{a.name}</td><td className="text-slate-600">{a.purpose}</td>
                <td className="text-slate-600">{a.cost}</td><td className="text-xs text-slate-600">{a.quota}{a.credentials && a.credentials !== "none" && <><br />{a.credentials}</>}</td>
                <td className={stateCls(a.state)} title={a.last_error}>{a.state}{a.calls ? ` · ${a.calls} calls, ${a.errors} errors` : ""}
                  {a.state === "unavailable" && <span className="block text-xs text-slate-500">{a.last_error}</span>}</td>
                <td className="whitespace-nowrap text-slate-600">{ago(a.last_ok_at)}</td>
              </tr>))}</tbody></table></div>)}
      </section>
    </div>
  );
}
