"use client";

import { ReactNode, useCallback, useEffect, useMemo, useRef, useState } from "react";
import { api, Project } from "@/lib/api";
import { onDataChange } from "@/lib/sync";
import { Button, Card, DataLabel, Empty, ErrorText, Field, inputCls } from "../ui";
import { Chip, Kpi, SearchBox, useSorted } from "../insights/shared";

/* ------------------------------------------------------------------ types */
type Parsed = { intent: string; niche?: string; location?: string; quantity?: number | null; website?: string; min_rating?: number | null;
  min_reviews?: number | null; max_reviews?: number | null; require_gbp?: boolean; require_phone?: boolean; segment?: string;
  selected_only?: boolean; no_send?: boolean; followup_days?: number; parse_notes?: string[]; parsed_by?: string };
type Plan = { parsed: Parsed; needs_input: string[]; warnings: string[]; steps: string[]; sources: string[]; lead_ids: number[]; ready: boolean };
type LogLine = { at: string; text: string };
type Campaign = { id: number; prompt: string; intent: string; plan: Plan; status: string; interrupted: boolean; error: string;
  progress: { stage?: string; added?: number; examined?: number; done?: number; total?: number; cells?: string[]; log?: LogLine[];
    excluded?: Record<string, number>; place?: string };
  result: { summary?: string; lead_ids?: number[]; excluded?: Record<string, number>; added?: number; requested?: number; short?: boolean };
  created_at: string; finished_at: string | null };
type Lead = { id: number; name: string; website: string; phone: string; email: string; address: string; category: string; city: string;
  rating: number | null; reviews: number | null; maps_url: string; source: string; source_url: string; on_google_maps: boolean | null;
  lead_score: number | null; temperature: string; seo_opportunity: number | null; stage: string; interest: string; qualified: boolean;
  do_not_contact: boolean; wa_number: string; wa_optin: boolean; hours: string; analysis: string; analysis_label: string;
  last_contacted_at: string | null; last_reply_at: string | null; created_at: string };
type ScorePart = { label: string; max: number; points: number | null; why: string };
type Msg = { id: number; lead_id: number; lead_name: string; lead_temperature: string; wa_number: string; wa_optin: boolean; kind: string;
  body: string; label: string; status: string; via: string; error: string; created_at: string; sent_at: string | null; click_to_chat: string };
type LeadDetail = Lead & { audit: { checks?: { id: string; label: string; passed: boolean | null; evidence: string }[]; error?: string };
  score_detail: { score?: number | null; parts?: Record<string, ScorePart>; method?: string; coverage?: number };
  notes: string; wa_optin_source: string; messages: Msg[]; chat: { id: number; direction: string; body: string; classification: string; at: string }[] };
type Dash = { total: number; temperature: Record<string, number>; by_city: [string, number][]; by_category: [string, number][];
  website: { with: number; without: number }; avg_seo_opportunity: number | null; seo_checked: number; messages: Record<string, number>;
  sent: number; replies: number; unread: number; interested: number; opted_out: number; qualified: number; converted: number;
  followups_due: number; whatsapp_connected: boolean; google_places: boolean; ai: boolean };
type Wa = { connected: boolean; webhook_ready: boolean; webhook_path: string; daily_limit: number; api_version: string; display_phone_number?: string;
  verified_name?: string; quality_rating?: string; template_name?: string; template_lang?: string; phone_number_id?: string };

const TABS = ["Command", "Dashboard", "Leads", "Outreach", "Inbox & follow-ups", "Activity", "Settings"] as const;
type Tab = (typeof TABS)[number];
const EXAMPLES = [
  "Find 50 moving companies in Chicago with no website and collect their contact information.",
  "Find 100 plumbing companies in New York that have a Google Business Profile, but either don't have a website or have a poorly optimized website.",
  "Analyze all collected leads and show me the 20 businesses with the highest potential for SEO services.",
  "Create personalized WhatsApp messages for all hot leads, but don't send them yet.",
  "Send the approved messages to selected leads and monitor their responses.",
  "Draft follow-ups for leads with no reply after 3 days",
];
const TEMP: Record<string, { dot: string; text: string }> = {
  hot: { dot: "bg-rose-600", text: "Hot" }, warm: { dot: "bg-amber-500", text: "Warm" }, cold: { dot: "bg-sky-600", text: "Cold" },
};
const STATUS_CLS: Record<string, string> = {
  awaiting_approval: "bg-amber-100 text-amber-900", needs_input: "bg-orange-100 text-orange-900", running: "bg-blue-100 text-blue-800",
  paused: "bg-slate-200 text-slate-800", stopped: "bg-slate-200 text-slate-700", done: "bg-green-100 text-green-800",
  failed: "bg-red-100 text-red-800", rejected: "bg-slate-100 text-slate-500", draft: "bg-slate-100 text-slate-700",
  approved: "bg-amber-100 text-amber-900", sent: "bg-blue-100 text-blue-800", delivered: "bg-green-100 text-green-800",
  read: "bg-green-200 text-green-900", sent_manually: "bg-blue-100 text-blue-800",
};
const fmt = (s: string | null) => (s ? new Date(s).toLocaleString([], { dateStyle: "medium", timeStyle: "short" }) : "");

function Badge({ s, label }: { s: string; label?: string }) {
  return <span className={`inline-block whitespace-nowrap rounded-full px-2 py-0.5 text-xs font-semibold ${STATUS_CLS[s] ?? "bg-slate-100 text-slate-700"}`}>{label ?? s.replace(/_/g, " ")}</span>;
}
function Temp({ t }: { t: string }) {
  if (!TEMP[t]) return <span className="text-xs italic text-slate-400">no score</span>;
  return <span className="inline-flex items-center gap-1.5 text-xs font-semibold text-slate-800"><span className={`h-2.5 w-2.5 rounded-full ${TEMP[t].dot}`} />{TEMP[t].text}</span>;
}
function Bars({ rows }: { rows: [string, number][] }) {
  const max = Math.max(1, ...rows.map((r) => r[1]));
  if (!rows.length) return <Empty>No leads yet.</Empty>;
  return (
    <ul className="space-y-1.5">
      {rows.map(([k, v]) => (
        <li key={k} className="grid grid-cols-[minmax(0,9rem)_1fr_2.5rem] items-center gap-2 text-sm" title={`${k}: ${v}`}>
          <span className="truncate text-slate-700">{k}</span>
          <span className="h-3 rounded-r bg-violet-200"><span className="block h-3 rounded-r bg-violet-600" style={{ width: `${(100 * v) / max}%` }} /></span>
          <span className="text-right font-medium tabular-nums text-slate-900">{v}</span>
        </li>
      ))}
    </ul>
  );
}

function useLoad<T>(path: string | null, every = 0) {
  const [data, setData] = useState<T | null>(null);
  const [error, setError] = useState("");
  const reload = useCallback(() => {
    if (!path) return;
    api.get<T>(path).then((d) => { setData(d); setError(""); }).catch((e) => setError(e instanceof Error ? e.message : "Load failed"));
  }, [path]);
  useEffect(() => onDataChange(reload), [reload]); // live sync
  useEffect(() => {
    Promise.resolve().then(reload);
    if (!every) return;
    const t = setInterval(reload, every);
    return () => clearInterval(t);
  }, [reload, every]);
  return { data, error, reload };
}

/* ------------------------------------------------------------------ main */
export default function ClientHunter({ project }: { project: Project }) {
  const P = `/api/projects/${project.id}`;
  const [tab, setTab] = useState<Tab>("Command");
  const [selected, setSelected] = useState<number[]>([]);
  const [openLead, setOpenLead] = useState<number | null>(null);
  const dash = useLoad<Dash>(`${P}/hunt/dashboard`, 20000);
  const leads = useLoad<Lead[]>(`${P}/hunt/leads`);
  const lastUnread = useRef<number | null>(null);
  const [toast, setToast] = useState("");
  useEffect(() => {
    const u = dash.data?.unread;
    if (u === undefined) return;
    if (lastUnread.current !== null && u > lastUnread.current) Promise.resolve().then(() => setToast(`New WhatsApp repl${u - lastUnread.current! > 1 ? "ies" : "y"}: check Inbox.`));
    lastUnread.current = u;
  }, [dash.data?.unread]);
  const refreshAll = useCallback(() => { dash.reload(); leads.reload(); }, [dash, leads]);

  return (
    <div className="space-y-4">
      {toast && (
        <div role="status" className="flex items-center justify-between rounded-lg border border-green-300 bg-green-50 p-3 text-sm text-green-900">
          <span>🔔 {toast}</span><button className="text-green-800 underline" onClick={() => { setToast(""); setTab("Inbox & follow-ups"); }}>Open inbox</button>
        </div>
      )}
      <nav className="sticky top-14 z-20 -mx-1 flex gap-1 overflow-x-auto rounded-xl border border-slate-200 bg-white/90 p-1 shadow-sm backdrop-blur lg:top-2">
        {TABS.map((t) => (
          <button key={t} onClick={() => setTab(t)} className={`whitespace-nowrap rounded-lg px-3 py-1.5 text-sm font-medium transition ${tab === t ? "bg-slate-900 text-white" : "text-slate-600 hover:bg-slate-100"}`}>
            {t}{t === "Inbox & follow-ups" && dash.data?.unread ? <span className="ml-1.5 rounded-full bg-rose-600 px-1.5 text-[11px] text-white">{dash.data.unread}</span> : null}
            {t === "Leads" && selected.length ? <span className="ml-1.5 rounded-full bg-blue-600 px-1.5 text-[11px] text-white">{selected.length}</span> : null}
          </button>
        ))}
      </nav>
      {tab === "Command" && <CommandTab P={P} selected={selected} onChanged={refreshAll} openLead={setOpenLead} leads={leads.data ?? []} />}
      {tab === "Dashboard" && <DashboardTab d={dash.data} error={dash.error} />}
      {tab === "Leads" && <LeadsTab P={P} rows={leads.data ?? []} error={leads.error} selected={selected} setSelected={setSelected} open={setOpenLead} />}
      {tab === "Outreach" && <OutreachTab P={P} onChanged={refreshAll} />}
      {tab === "Inbox & follow-ups" && <InboxTab P={P} open={setOpenLead} onChanged={refreshAll} />}
      {tab === "Activity" && <ActivityTab P={P} />}
      {tab === "Settings" && <SettingsTab P={P} dash={dash.data} onChanged={refreshAll} />}
      {openLead !== null && <LeadDrawer id={openLead} close={() => setOpenLead(null)} onChanged={refreshAll} />}
    </div>
  );
}

/* ------------------------------------------------------------------ Command */
function CommandTab({ P, selected, onChanged, openLead, leads }: { P: string; selected: number[]; onChanged: () => void; openLead: (id: number) => void; leads: Lead[] }) {
  const [prompt, setPrompt] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const list = useLoad<Campaign[]>(`${P}/hunt/campaigns`);
  const live = (list.data ?? []).some((c) => c.status === "running" && !c.interrupted);
  useEffect(() => {
    if (!live) return;
    const t = setInterval(() => { list.reload(); onChanged(); }, 3000);
    return () => clearInterval(t);
  }, [live, list, onChanged]);

  async function submit() {
    setBusy(true); setError("");
    try {
      await api.post(`${P}/hunt/commands`, { prompt, lead_ids: /\bselected\b/i.test(prompt) ? selected : [] });
      setPrompt(""); list.reload(); onChanged();
    } catch (e) { setError(e instanceof Error ? e.message : "Failed"); } finally { setBusy(false); }
  }
  async function act(c: Campaign, action: string) {
    setError("");
    try { await api.post(`/api/hunt/campaigns/${c.id}/${action}`); list.reload(); onChanged(); } catch (e) { setError(e instanceof Error ? e.message : "Failed"); }
  }
  const rows = list.data ?? [];
  return (
    <div className="space-y-4">
      <Card title="Tell the hunter what to do">
        <textarea className={`${inputCls} min-h-[84px]`} value={prompt} onChange={(e) => setPrompt(e.target.value)}
          placeholder="e.g. Find 50 moving companies in Chicago with no website and collect their contact information."
          onKeyDown={(e) => { if (e.key === "Enter" && (e.ctrlKey || e.metaKey) && prompt.trim().length > 2) submit(); }} />
        <div className="mt-2 flex flex-wrap items-center gap-2">
          <Button onClick={submit} disabled={busy || prompt.trim().length < 3}>{busy ? "Reading…" : "Make a plan"}</Button>
          <span className="text-xs text-slate-500">Nothing runs until you approve the plan. Your niche, location, number and filters are used exactly as written.</span>
          {selected.length > 0 && <span className="rounded-full bg-blue-50 px-2 py-0.5 text-xs text-blue-800">{selected.length} lead(s) selected in Leads (used when you say “selected”)</span>}
        </div>
        <div className="mt-3 flex flex-wrap gap-1.5">
          {EXAMPLES.map((x) => <button key={x} onClick={() => setPrompt(x)} className="max-w-full truncate rounded-full border border-slate-200 bg-slate-50 px-2.5 py-1 text-left text-xs text-slate-700 hover:border-slate-400">{x}</button>)}
        </div>
        <div className="mt-3"><ErrorText error={error} /></div>
      </Card>
      {list.error && <ErrorText error={list.error} />}
      {!rows.length ? <Empty>No commands yet. Try one of the examples above.</Empty> : rows.map((c) => <CampaignCard key={c.id} c={c} act={act} openLead={openLead} leads={leads} />)}
    </div>
  );
}

function CampaignCard({ c, act, openLead, leads }: { c: Campaign; act: (c: Campaign, a: string) => void; openLead: (id: number) => void; leads: Lead[] }) {
  const p = c.plan?.parsed ?? ({} as Parsed);
  const [showLog, setShowLog] = useState(c.status === "running");
  const want = p.quantity ?? 0;
  const done = c.intent === "find" ? c.progress?.added ?? 0 : c.progress?.done ?? 0;
  const total = c.intent === "find" ? want : c.progress?.total ?? 0;
  const ids = c.result?.lead_ids ?? [];
  const byId = new Map(leads.map((l) => [l.id, l]));
  const status = c.interrupted ? "paused" : c.status;
  return (
    <section className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
      <div className="flex flex-wrap items-start justify-between gap-2">
        <div className="min-w-0">
          <div className="flex flex-wrap items-center gap-2"><Badge s={status} label={c.interrupted ? "interrupted" : undefined} /><span className="text-xs uppercase tracking-wide text-slate-500">{c.intent} · #{c.id} · {fmt(c.created_at)}</span></div>
          <p className="mt-1 text-sm font-medium text-slate-900">“{c.prompt}”</p>
        </div>
        <div className="flex flex-wrap gap-2">
          {c.status === "awaiting_approval" && <><Button onClick={() => act(c, "approve")}>Approve & run</Button><Button variant="secondary" onClick={() => act(c, "reject")}>Reject</Button></>}
          {c.status === "needs_input" && <Button variant="secondary" onClick={() => act(c, "reject")}>Dismiss</Button>}
          {c.status === "running" && !c.interrupted && <><Button variant="secondary" onClick={() => act(c, "pause")}>Pause</Button><Button variant="danger" onClick={() => act(c, "stop")}>Stop</Button></>}
          {(c.status === "paused" || c.interrupted) && <><Button onClick={() => act(c, "resume")}>Resume</Button><Button variant="danger" onClick={() => act(c, "stop")}>Stop</Button></>}
        </div>
      </div>
      {(c.status === "awaiting_approval" || c.status === "needs_input") && (
        <div className="mt-3 grid gap-3 lg:grid-cols-2">
          <div className="rounded-lg bg-slate-50 p-3 text-sm">
            <div className="mb-1 text-xs font-semibold uppercase tracking-wide text-slate-500">Understood as <span className="font-normal normal-case">({p.parsed_by})</span></div>
            <dl className="grid grid-cols-[8rem_1fr] gap-x-2 gap-y-0.5">
              {p.niche !== undefined && <><dt className="text-slate-500">Niche</dt><dd className="font-medium">{p.niche || "—"}</dd></>}
              {p.location !== undefined && <><dt className="text-slate-500">Location</dt><dd className="font-medium">{p.location || "—"}</dd></>}
              {p.quantity !== undefined && <><dt className="text-slate-500">How many</dt><dd className="font-medium">{p.quantity ?? "—"}</dd></>}
              {p.website && p.website !== "any" && <><dt className="text-slate-500">Website</dt><dd>{p.website.replace(/_/g, " ")}</dd></>}
              {p.min_rating ? <><dt className="text-slate-500">Min rating</dt><dd>{p.min_rating}</dd></> : null}
              {p.min_reviews ? <><dt className="text-slate-500">Min reviews</dt><dd>{p.min_reviews}</dd></> : null}
              {p.max_reviews ? <><dt className="text-slate-500">Max reviews</dt><dd>&lt; {p.max_reviews}</dd></> : null}
              {p.require_gbp && <><dt className="text-slate-500">Google profile</dt><dd>required</dd></>}
              {p.segment && <><dt className="text-slate-500">Leads</dt><dd>{p.segment}</dd></>}
            </dl>
            {(p.parse_notes ?? []).map((n) => <p key={n} className="mt-1 text-xs text-slate-500">{n}</p>)}
          </div>
          <div className="space-y-2 text-sm">
            {c.plan.needs_input.map((n) => <p key={n} className="rounded-md bg-orange-50 p-2 text-orange-900"><b>Needs your input:</b> {n}</p>)}
            {c.plan.warnings.map((w) => <p key={w} className="rounded-md bg-amber-50 p-2 text-amber-900">⚠ {w}</p>)}
            <ol className="list-decimal space-y-0.5 pl-5 text-slate-700">{c.plan.steps.map((s) => <li key={s}>{s}</li>)}</ol>
          </div>
        </div>
      )}
      {["running", "paused", "stopped", "done", "failed"].includes(c.status) && (
        <div className="mt-3 space-y-2">
          {total > 0 && (
            <div>
              <div className="flex justify-between text-xs text-slate-600"><span>{c.progress?.stage ?? ""}{c.progress?.place ? ` · ${c.progress.place}` : ""}</span><span className="tabular-nums">{done} / {total}</span></div>
              <div className="mt-1 h-2 rounded-full bg-slate-100"><div className="h-2 rounded-full bg-violet-600 transition-all" style={{ width: `${Math.min(100, (100 * done) / total)}%` }} /></div>
            </div>
          )}
          {c.result?.summary && <p className={`rounded-md p-2 text-sm ${c.result.short ? "bg-amber-50 text-amber-900" : "bg-green-50 text-green-900"}`}>{c.result.summary}</p>}
          {c.error && <ErrorText error={c.error} />}
          {(c.result?.excluded || c.progress?.excluded) && Object.keys(c.result?.excluded ?? c.progress?.excluded ?? {}).length > 0 && (
            <div className="text-xs text-slate-600"><b>Excluded by your filters:</b> {Object.entries(c.result?.excluded ?? c.progress?.excluded ?? {}).map(([k, v]) => `${k} (${v})`).join(" · ")}</div>
          )}
          {c.progress?.log?.length ? (
            <div>
              <button className="text-xs text-blue-700 underline" onClick={() => setShowLog(!showLog)}>{showLog ? "Hide" : "Show"} live log</button>
              {showLog && <pre className="mt-1 max-h-56 overflow-auto whitespace-pre-wrap rounded-md bg-slate-900 p-2 text-[11px] leading-relaxed text-slate-100">{c.progress.log.map((l) => `${new Date(l.at).toLocaleTimeString()}  ${l.text}`).join("\n")}</pre>}
            </div>
          ) : null}
        </div>
      )}
      {ids.length > 0 && (
        <ol className="mt-3 divide-y divide-slate-100 rounded-lg border border-slate-200 text-sm">
          {ids.map((id, i) => { const l = byId.get(id); return (
            <li key={id} className="flex items-center justify-between gap-2 px-3 py-1.5">
              <button className="truncate text-left font-medium text-blue-800 hover:underline" onClick={() => openLead(id)}>{i + 1}. {l?.name ?? `Lead #${id}`}</button>
              {l && <span className="flex shrink-0 items-center gap-3"><Temp t={l.temperature} /><span className="tabular-nums font-semibold">{l.lead_score ?? "—"}</span></span>}
            </li>); })}
        </ol>
      )}
    </section>
  );
}

/* ------------------------------------------------------------------ Dashboard */
function DashboardTab({ d, error }: { d: Dash | null; error: string }) {
  if (error) return <ErrorText error={error} />;
  if (!d) return <div className="skeleton h-40" />;
  const m = d.messages;
  return (
    <div className="space-y-4">
      <div className="grid grid-cols-2 gap-3 md:grid-cols-4 xl:grid-cols-6">
        <Kpi label="Leads collected" value={d.total} />
        <Kpi label="Hot" value={d.temperature.hot} tone="red" hint="score ≥ 65" />
        <Kpi label="Warm" value={d.temperature.warm} tone="amber" hint="score 40–64" />
        <Kpi label="Cold" value={d.temperature.cold} tone="blue" hint={`${d.temperature.unscored} without enough data`} />
        <Kpi label="Avg SEO opportunity" value={d.avg_seo_opportunity} hint={`${d.seo_checked} websites checked`} />
        <Kpi label="Follow-ups due" value={d.followups_due} tone={d.followups_due ? "amber" : "slate"} />
        <Kpi label="Messages sent" value={d.sent} tone="blue" hint={`${m.approved} approved, ${m.draft} drafts`} />
        <Kpi label="Replies" value={d.replies} hint={`${d.unread} unread`} />
        <Kpi label="Interested" value={d.interested} tone="green" />
        <Kpi label="Opted out" value={d.opted_out} hint="never messaged again" />
        <Kpi label="Qualified" value={d.qualified} />
        <Kpi label="Converted (won)" value={d.converted} tone="green" />
      </div>
      <div className="grid gap-4 lg:grid-cols-3">
        <Card title="Leads by location"><Bars rows={d.by_city} /></Card>
        <Card title="Leads by business category"><Bars rows={d.by_category} /></Card>
        <Card title="Website availability">
          <Bars rows={[["Has a website", d.website.with], ["No website", d.website.without]]} />
          <h3 className="mb-2 mt-4 text-sm font-semibold text-slate-800">Message pipeline</h3>
          <Bars rows={[["Drafts", m.draft], ["Approved", m.approved], ["Sent (API)", m.sent + m.delivered + m.read], ["Sent by hand", m.sent_manually], ["Delivered/read", m.delivered + m.read], ["Failed", m.failed]]} />
        </Card>
      </div>
      <p className="text-xs text-slate-500">Lead score <DataLabel label="heuristic" /> is a published rule (website opportunity, Google listing gaps, activity, contact, fit). Map facts <DataLabel label="provider" /> come from {d.google_places ? "Google Places and " : ""}OpenStreetMap.</p>
    </div>
  );
}

/* ------------------------------------------------------------------ Leads */
function LeadsTab({ P, rows, error, selected, setSelected, open }: { P: string; rows: Lead[]; error: string; selected: number[]; setSelected: (ids: number[]) => void; open: (id: number) => void }) {
  const [q, setQ] = useState("");
  const [temp, setTemp] = useState("all");
  const [web, setWeb] = useState("all");
  const [interest, setInterest] = useState("all");
  const filtered = useMemo(() => rows.filter((l) => {
    const s = `${l.name} ${l.city} ${l.category} ${l.address} ${l.phone} ${l.website}`.toLowerCase();
    return (!q || s.includes(q.toLowerCase())) && (temp === "all" || (temp === "none" ? !l.temperature : l.temperature === temp))
      && (web === "all" || (web === "with" ? !!l.website : !l.website)) && (interest === "all" || l.interest === interest);
  }), [rows, q, temp, web, interest]);
  const { sorted, header } = useSorted(filtered, { key: "lead_score", dir: "desc" });
  const sel = new Set(selected);
  async function dl(kind: "csv" | "xlsx") {
    const blob = await api.blob(`${P}/hunt/export.${kind}`);
    const a = document.createElement("a"); a.href = URL.createObjectURL(blob); a.download = `client-hunter-leads.${kind}`; a.click();
  }
  return (
    <Card title={`Lead database (${filtered.length} of ${rows.length})`} actions={<><Button variant="secondary" onClick={() => dl("csv")}>Export CSV</Button><Button variant="secondary" onClick={() => dl("xlsx")}>Export Excel</Button></>}>
      <div className="mb-3 flex flex-wrap items-center gap-2">
        <SearchBox value={q} onChange={setQ} placeholder="Search name, city, phone…" />
        {["all", "hot", "warm", "cold", "none"].map((t) => <Chip key={t} active={temp === t} onClick={() => setTemp(t)}>{t === "none" ? "no score" : t}</Chip>)}
        <span className="mx-1 h-5 w-px bg-slate-200" />
        {[["all", "any site"], ["with", "has website"], ["without", "no website"]].map(([k, l]) => <Chip key={k} active={web === k} onClick={() => setWeb(k)}>{l}</Chip>)}
        <span className="mx-1 h-5 w-px bg-slate-200" />
        {[["all", "any reply"], ["interested", "interested"], ["not_interested", "not interested"]].map(([k, l]) => <Chip key={k} active={interest === k} onClick={() => setInterest(k)}>{l}</Chip>)}
        {selected.length > 0 && <button className="text-xs text-blue-700 underline" onClick={() => setSelected([])}>Clear selection ({selected.length})</button>}
      </div>
      {error && <ErrorText error={error} />}
      {!rows.length ? <Empty>No leads yet. Give the hunter a “Find …” command.</Empty> : (
        <div className="overflow-x-auto">
          <table className="w-full min-w-[920px] text-sm">
            <thead className="border-b border-slate-200 text-left text-xs text-slate-500">
              <tr>
                <th className="w-8 px-2"><input type="checkbox" aria-label="Select all shown" checked={sorted.length > 0 && sorted.every((l) => sel.has(l.id))}
                  onChange={(e) => setSelected(e.target.checked ? [...new Set([...selected, ...sorted.map((l) => l.id)])] : selected.filter((id) => !sorted.some((l) => l.id === id)))} /></th>
                {header("name", "Business")}{header("city", "Location")}{header("lead_score", "Score")}{header("temperature", "Group")}
                {header("seo_opportunity", "SEO opp.")}{header("rating", "Rating")}{header("reviews", "Reviews")}<th className="px-2 py-2 font-medium">Website</th>
                <th className="px-2 py-2 font-medium">Phone</th>{header("stage", "Stage")}
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {sorted.map((l) => (
                <tr key={l.id} className={`hover:bg-slate-50 ${l.do_not_contact ? "opacity-60" : ""}`}>
                  <td className="px-2"><input type="checkbox" aria-label={`Select ${l.name}`} checked={sel.has(l.id)} onChange={(e) => setSelected(e.target.checked ? [...selected, l.id] : selected.filter((x) => x !== l.id))} /></td>
                  <td className="max-w-[16rem] px-2 py-2"><button className="truncate text-left font-medium text-blue-800 hover:underline" onClick={() => open(l.id)}>{l.name}</button>
                    <div className="truncate text-xs text-slate-500">{l.category}{l.interest === "interested" ? " · 💬 interested" : ""}{l.do_not_contact ? " · opted out" : ""}{l.qualified ? " · ✓ qualified" : ""}</div></td>
                  <td className="max-w-[10rem] truncate px-2 text-slate-600">{l.city.split(",")[0]}</td>
                  <td className="px-2 font-semibold tabular-nums">{l.lead_score ?? <span className="font-normal text-slate-400">—</span>}</td>
                  <td className="px-2"><Temp t={l.temperature} /></td>
                  <td className="px-2 tabular-nums">{l.seo_opportunity ?? <span className="text-slate-400">—</span>}</td>
                  <td className="px-2 tabular-nums">{l.rating ?? <span className="text-slate-400" title="Not available from this source">—</span>}</td>
                  <td className="px-2 tabular-nums">{l.reviews ?? <span className="text-slate-400" title="Not available from this source">—</span>}</td>
                  <td className="max-w-[10rem] truncate px-2">{l.website ? <a className="text-blue-700 hover:underline" href={l.website} target="_blank" rel="noreferrer">{l.website.replace(/^https?:\/\/(www\.)?/, "")}</a> : <span className="text-rose-700">none</span>}</td>
                  <td className="whitespace-nowrap px-2 text-slate-700">{l.phone || <span className="text-slate-400">—</span>}{l.phone && !l.wa_number && <span className="ml-1 text-xs text-amber-700" title="Country code unknown: not usable for WhatsApp">⚠</span>}</td>
                  <td className="px-2 text-slate-600">{l.stage}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </Card>
  );
}

/* ------------------------------------------------------------------ Lead drawer */
function LeadDrawer({ id, close, onChanged }: { id: number; close: () => void; onChanged: () => void }) {
  const { data: l, error, reload } = useLoad<LeadDetail>(`/api/hunt/leads/${id}`);
  const [err, setErr] = useState("");
  const [busy, setBusy] = useState("");
  const [optin, setOptin] = useState("");
  const [phone, setPhone] = useState<string | null>(null);
  async function run(key: string, fn: () => Promise<unknown>) {
    setBusy(key); setErr("");
    try { await fn(); reload(); onChanged(); } catch (e) { setErr(e instanceof Error ? e.message : "Failed"); } finally { setBusy(""); }
  }
  const patch = (body: Record<string, unknown>) => run("patch", () => api.patch(`/api/hunt/leads/${id}`, body));
  const parts = Object.entries(l?.score_detail?.parts ?? {});
  return (
    <div className="fixed inset-0 z-50 flex justify-end bg-slate-900/40" onClick={close}>
      <aside className="h-full w-full max-w-2xl overflow-y-auto bg-white p-5 shadow-2xl" onClick={(e) => e.stopPropagation()} aria-label="Lead details">
        <div className="mb-3 flex items-start justify-between gap-2">
          <div><h2 className="text-lg font-bold text-slate-900">{l?.name ?? "…"}</h2><p className="text-sm text-slate-500">{l?.category} · {l?.address}</p></div>
          <button onClick={close} className="rounded-md px-2 py-1 text-slate-500 hover:bg-slate-100" aria-label="Close">✕</button>
        </div>
        {(error || err) && <ErrorText error={error || err} />}
        {l && (
          <div className="space-y-4 text-sm">
            <div className="grid grid-cols-2 gap-2 sm:grid-cols-4">
              <Kpi label="Lead score" value={l.lead_score} hint={<Temp t={l.temperature} />} />
              <Kpi label="SEO opportunity" value={l.seo_opportunity} hint="home page" />
              <Kpi label="Rating" value={l.rating} hint={l.reviews !== null ? `${l.reviews} reviews` : "not from this source"} />
              <Kpi label="Google listing" value={l.on_google_maps ? "Yes" : l.on_google_maps === false ? "No" : null} hint={l.source} />
            </div>
            <div className="flex flex-wrap gap-x-4 gap-y-1">
              {l.website ? <a className="text-blue-700 underline" href={l.website} target="_blank" rel="noreferrer">Website</a> : <span className="text-rose-700">No website</span>}
              {l.maps_url && <a className="text-blue-700 underline" href={l.maps_url} target="_blank" rel="noreferrer">Google Maps</a>}
              {l.source_url && !l.maps_url && <a className="text-blue-700 underline" href={l.source_url} target="_blank" rel="noreferrer">Map listing</a>}
              <span>📞 {l.phone || "none"}{l.wa_number ? ` (WhatsApp: +${l.wa_number})` : l.phone ? " — country unknown, not usable for WhatsApp" : ""}</span>
            </div>
            {l.hours && <p className="text-xs text-slate-500">Hours: {l.hours}</p>}
            <section>
              <h3 className="mb-1 flex items-center gap-2 font-semibold">Analysis <DataLabel label={l.analysis_label || "heuristic"} /></h3>
              <p className="text-slate-700">{l.analysis || "Not analysed yet."}</p>
              <div className="mt-2 flex flex-wrap gap-2">
                <Button variant="secondary" disabled={!!busy} onClick={() => run("an", () => api.post(`/api/hunt/leads/${id}/analyze`))}>{busy === "an" ? "Checking…" : "Re-check website"}</Button>
                <Button variant="secondary" disabled={!!busy} onClick={() => run("ai", () => api.post(`/api/hunt/leads/${id}/analyze?ai=true`))}>{busy === "ai" ? "Writing…" : "AI analysis"}</Button>
              </div>
            </section>
            {parts.length > 0 && (
              <section>
                <h3 className="mb-1 font-semibold">Why this score</h3>
                <table className="w-full text-xs"><tbody className="divide-y divide-slate-100">
                  {parts.map(([k, p]) => (
                    <tr key={k}><td className="py-1 pr-2 font-medium text-slate-800">{p.label}</td>
                      <td className="whitespace-nowrap py-1 pr-2 tabular-nums">{p.points === null ? <span className="italic text-slate-400">not measured</span> : `${p.points} / ${p.max}`}</td>
                      <td className="py-1 text-slate-600">{p.why}</td></tr>
                  ))}
                </tbody></table>
                <p className="mt-1 text-xs text-slate-500">{l.score_detail.method}</p>
              </section>
            )}
            {(l.audit?.checks ?? []).length > 0 && (
              <details><summary className="cursor-pointer font-semibold">Website checks ({l.audit.checks!.filter((c) => c.passed === false).length} failed)</summary>
                <ul className="mt-1 space-y-0.5 text-xs">{l.audit.checks!.map((c) => <li key={c.id}>{c.passed === null ? "◌" : c.passed ? "✅" : "❌"} {c.label} <span className="text-slate-500">— {c.evidence}</span></li>)}</ul>
              </details>
            )}
            <section className="rounded-lg border border-slate-200 p-3">
              <h3 className="mb-2 font-semibold">Your decisions</h3>
              <div className="flex flex-wrap gap-2">
                <Button variant={l.qualified ? "primary" : "secondary"} disabled={!!busy} onClick={() => patch({ qualified: !l.qualified })}>{l.qualified ? "✓ Qualified" : "Mark qualified"}</Button>
                <select className={`${inputCls} w-auto`} value={l.interest} onChange={(e) => patch({ interest: e.target.value })} aria-label="Interest">
                  <option value="unknown">Interest: unknown</option><option value="interested">Interested</option><option value="not_interested">Not interested</option>
                </select>
                <select className={`${inputCls} w-auto`} value={l.stage} onChange={(e) => patch({ stage: e.target.value })} aria-label="Stage">
                  {["new", "contacted", "replied", "meeting", "won", "lost"].map((s) => <option key={s} value={s}>Stage: {s}</option>)}
                </select>
                <Button variant={l.do_not_contact ? "danger" : "secondary"} disabled={!!busy} onClick={() => patch({ do_not_contact: !l.do_not_contact })}>{l.do_not_contact ? "Do not contact ✓" : "Do not contact"}</Button>
              </div>
              <div className="mt-3 grid gap-2 sm:grid-cols-[1fr_auto]">
                <input className={inputCls} placeholder="Phone with country code, e.g. +1 312 555 0100" value={phone ?? l.phone} onChange={(e) => setPhone(e.target.value)} />
                <Button variant="secondary" disabled={phone === null || !!busy} onClick={() => { patch({ phone }); setPhone(null); }}>Save phone</Button>
              </div>
              <div className="mt-3">
                {l.wa_optin ? <p className="text-green-800">✓ WhatsApp opt-in recorded: {l.wa_optin_source} <button className="ml-2 text-xs underline" onClick={() => patch({ wa_optin: false })}>remove</button></p> : (
                  <div className="grid gap-2 sm:grid-cols-[1fr_auto]">
                    <input className={inputCls} value={optin} onChange={(e) => setOptin(e.target.value)} placeholder="Only if they agreed: how and when? (e.g. replied to our ad on 12 Dec)" />
                    <Button variant="secondary" disabled={optin.trim().length < 5 || !!busy} onClick={() => patch({ wa_optin: true, wa_optin_source: optin })}>Record opt-in</Button>
                  </div>
                )}
                <p className="mt-1 text-xs text-slate-500">WhatsApp’s rules allow business-initiated API messages only to people who opted in. Without opt-in you can still send an approved message yourself from your phone.</p>
              </div>
            </section>
            <section>
              <div className="mb-1 flex items-center justify-between"><h3 className="font-semibold">Messages & conversation</h3>
                <Button disabled={!!busy || !l.wa_number || l.do_not_contact} onClick={() => run("draft", () => api.post(`/api/hunt/leads/${id}/draft`))}>{busy === "draft" ? "Writing…" : l.last_contacted_at ? "Draft follow-up" : "Draft WhatsApp message"}</Button></div>
              {l.messages.length === 0 && l.chat.length === 0 ? <Empty>No messages yet.</Empty> : (
                <ul className="space-y-2">
                  {l.messages.filter((m) => !["sent", "delivered", "read", "sent_manually"].includes(m.status)).map((m) => (
                    <li key={`m${m.id}`} className="rounded-lg border border-dashed border-slate-300 p-2"><div className="mb-1 flex gap-2"><Badge s={m.status} /><DataLabel label={m.label === "template" ? "heuristic" : "ai"} /><span className="text-xs text-slate-500">{m.kind}</span></div><p className="whitespace-pre-wrap">{m.body}</p>{m.error && <p className="text-xs text-red-700">{m.error}</p>}</li>
                  ))}
                  {l.chat.map((c) => (
                    <li key={`c${c.id}`} className={`max-w-[85%] rounded-2xl px-3 py-2 ${c.direction === "out" ? "ml-auto bg-green-100" : "bg-slate-100"}`}>
                      <p className="whitespace-pre-wrap">{c.body}</p><p className="mt-0.5 text-[11px] text-slate-500">{fmt(c.at)}{c.classification ? ` · ${c.classification.replace("_", " ")}` : ""}</p>
                    </li>
                  ))}
                </ul>
              )}
              <p className="mt-1 text-xs text-slate-500">Approve and send drafts in the Outreach tab.</p>
            </section>
          </div>
        )}
      </aside>
    </div>
  );
}

/* ------------------------------------------------------------------ Outreach */
function OutreachTab({ P, onChanged }: { P: string; onChanged: () => void }) {
  const { data, error, reload } = useLoad<Msg[]>(`${P}/hunt/messages`);
  const wa = useLoad<Wa>(`${P}/whatsapp`);
  const [filter, setFilter] = useState("draft");
  const [sel, setSel] = useState<number[]>([]);
  const [err, setErr] = useState("");
  const [edit, setEdit] = useState<Record<number, string>>({});
  const rows = (data ?? []).filter((m) => filter === "all" || (filter === "sent" ? ["sent", "delivered", "read", "sent_manually"].includes(m.status) : m.status === filter));
  async function act(fn: () => Promise<unknown>) {
    setErr("");
    try { await fn(); reload(); onChanged(); } catch (e) { setErr(e instanceof Error ? e.message : "Failed"); }
  }
  const count = (s: string) => (data ?? []).filter((m) => (s === "sent" ? ["sent", "delivered", "read", "sent_manually"].includes(m.status) : m.status === s)).length;
  return (
    <Card title="WhatsApp outreach" actions={filter === "draft" && sel.length > 0 ? <Button onClick={() => act(async () => { await api.post(`${P}/hunt/messages/approve`, { ids: sel }); setSel([]); })}>Approve {sel.length} selected</Button> : undefined}>
      <div className="mb-3 flex flex-wrap gap-2">
        {[["draft", "Drafts"], ["approved", "Approved"], ["sent", "Sent"], ["failed", "Failed"], ["rejected", "Rejected"], ["all", "All"]].map(([k, l]) => (
          <Chip key={k} active={filter === k} onClick={() => { setFilter(k); setSel([]); }}>{l} {k !== "all" ? `(${count(k)})` : ""}</Chip>
        ))}
      </div>
      <p className="mb-3 rounded-md bg-slate-50 p-2 text-xs text-slate-600">
        {wa.data?.connected ? <>WhatsApp Cloud API connected ({wa.data.display_phone_number}). API sending is used only for leads with recorded opt-in, max {wa.data.daily_limit}/day; first contact uses your approved template “{wa.data.template_name || "not set"}”.</>
          : <>WhatsApp is not connected: approved messages are sent by you with <b>Open in WhatsApp</b> (your own phone), then mark them sent.</>} Editing a message removes its approval.
      </p>
      {(error || err) && <ErrorText error={error || err} />}
      {!rows.length ? <Empty>No messages here. Give a command like “Create personalized WhatsApp messages for all hot leads, but don’t send them yet.”</Empty> : (
        <ul className="space-y-3">
          {rows.map((m) => (
            <li key={m.id} className="rounded-lg border border-slate-200 p-3">
              <div className="mb-2 flex flex-wrap items-center gap-2">
                {m.status === "draft" && <input type="checkbox" aria-label={`Select message to ${m.lead_name}`} checked={sel.includes(m.id)} onChange={(e) => setSel(e.target.checked ? [...sel, m.id] : sel.filter((x) => x !== m.id))} />}
                <b className="text-slate-900">{m.lead_name}</b><Temp t={m.lead_temperature} /><Badge s={m.status} /><DataLabel label={m.label === "template" ? "heuristic" : "ai"} />
                <span className="text-xs text-slate-500">{m.kind} · {m.wa_number ? `+${m.wa_number}` : "no WhatsApp number"} · {m.wa_optin ? "opt-in ✓" : "no opt-in"}{m.sent_at ? ` · sent ${fmt(m.sent_at)}${m.via === "manual" ? " by you" : ""}` : ""}</span>
              </div>
              {edit[m.id] !== undefined ? (
                <textarea className={`${inputCls} min-h-[110px]`} value={edit[m.id]} onChange={(e) => setEdit({ ...edit, [m.id]: e.target.value })} />
              ) : <p className="whitespace-pre-wrap text-sm text-slate-800">{m.body}</p>}
              {m.error && <p className="mt-1 text-xs text-red-700">{m.error}</p>}
              <div className="mt-2 flex flex-wrap gap-2">
                {edit[m.id] !== undefined ? <>
                  <Button onClick={() => act(async () => { await api.patch(`/api/hunt/messages/${m.id}`, { body: edit[m.id] }); const n = { ...edit }; delete n[m.id]; setEdit(n); })}>Save</Button>
                  <Button variant="secondary" onClick={() => { const n = { ...edit }; delete n[m.id]; setEdit(n); }}>Cancel</Button>
                </> : <>
                  {["draft", "approved"].includes(m.status) && <Button variant="secondary" onClick={() => setEdit({ ...edit, [m.id]: m.body })}>Edit</Button>}
                  {m.status === "draft" && <Button onClick={() => act(() => api.post(`/api/hunt/messages/${m.id}/approve`))}>Approve</Button>}
                  {m.status === "approved" && wa.data?.connected && m.wa_optin && <Button onClick={() => act(() => api.post(`/api/hunt/messages/${m.id}/send`))}>Send via WhatsApp API</Button>}
                  {m.status === "approved" && m.click_to_chat && <a href={m.click_to_chat} target="_blank" rel="noreferrer" className="rounded-md bg-green-600 px-3 py-1.5 text-sm font-medium text-white hover:bg-green-700">Open in WhatsApp</a>}
                  {m.status === "approved" && <Button variant="secondary" onClick={() => act(() => api.post(`/api/hunt/messages/${m.id}/sent-manually`))}>I sent it</Button>}
                  {["draft", "approved"].includes(m.status) && <Button variant="secondary" onClick={() => act(() => api.post(`/api/hunt/messages/${m.id}/reject`))}>Reject</Button>}
                </>}
              </div>
            </li>
          ))}
        </ul>
      )}
    </Card>
  );
}

/* ------------------------------------------------------------------ Inbox & follow-ups */
type In = { id: number; lead_id: number | null; lead_name: string; from: string; body: string; classification: string; seen: boolean; at: string };
const CLS: Record<string, string> = { interested: "bg-green-100 text-green-800", opt_out: "bg-red-100 text-red-800", question: "bg-blue-100 text-blue-800", other: "bg-slate-100 text-slate-700" };
function InboxTab({ P, open, onChanged }: { P: string; open: (id: number) => void; onChanged: () => void }) {
  const inbox = useLoad<In[]>(`${P}/hunt/inbox`, 15000);
  const fu = useLoad<Lead[]>(`${P}/hunt/followups`);
  const [err, setErr] = useState("");
  const markSeen = () => api.post(`${P}/hunt/inbox/seen`).then(() => { inbox.reload(); onChanged(); });
  return (
    <div className="grid gap-4 lg:grid-cols-2">
      <Card title="Replies" actions={(inbox.data ?? []).some((x) => !x.seen) ? <Button variant="secondary" onClick={markSeen}>Mark all read</Button> : undefined}>
        {inbox.error && <ErrorText error={inbox.error} />}
        {!(inbox.data ?? []).length ? <Empty>No replies yet. Replies arrive through the WhatsApp webhook (see Settings). Replies to messages you sent by hand stay in your phone’s WhatsApp; update the lead’s interest yourself.</Empty> : (
          <ul className="divide-y divide-slate-100">
            {inbox.data!.map((r) => (
              <li key={r.id} className={`py-2 ${r.seen ? "" : "bg-green-50/60"}`}>
                <div className="flex flex-wrap items-center gap-2 text-sm">
                  {r.lead_id ? <button className="font-semibold text-blue-800 hover:underline" onClick={() => open(r.lead_id!)}>{r.lead_name}</button> : <b>+{r.from} (not a lead)</b>}
                  <span className={`rounded-full px-2 py-0.5 text-xs font-semibold ${CLS[r.classification] ?? CLS.other}`}>{r.classification.replace("_", " ")}</span>
                  <span className="text-xs text-slate-500">{fmt(r.at)}</span>
                </div>
                <p className="mt-0.5 whitespace-pre-wrap text-sm text-slate-800">{r.body}</p>
                {r.classification === "opt_out" && <p className="text-xs text-red-700">Opted out: marked “do not contact”, pending drafts cancelled.</p>}
              </li>
            ))}
          </ul>
        )}
      </Card>
      <Card title={`Follow-up reminders (${(fu.data ?? []).length})`}>
        <p className="mb-2 text-xs text-slate-500">Leads you messaged 3+ days ago with no reply (max 2 follow-ups; opt-outs never appear). Drafting needs your approval before anything is sent.</p>
        {err && <ErrorText error={err} />}
        {!(fu.data ?? []).length ? <Empty>No follow-ups due.</Empty> : (
          <ul className="divide-y divide-slate-100">
            {fu.data!.map((l) => (
              <li key={l.id} className="flex items-center justify-between gap-2 py-2 text-sm">
                <button className="truncate text-left font-medium text-blue-800 hover:underline" onClick={() => open(l.id)}>{l.name}</button>
                <span className="flex shrink-0 items-center gap-2 text-xs text-slate-500">last sent {fmt(l.last_contacted_at)}
                  <Button variant="secondary" onClick={() => api.post(`/api/hunt/leads/${l.id}/draft`).then(() => { fu.reload(); onChanged(); }).catch((e) => setErr(e.message))}>Draft follow-up</Button></span>
              </li>
            ))}
          </ul>
        )}
      </Card>
    </div>
  );
}

/* ------------------------------------------------------------------ Activity */
function ActivityTab({ P }: { P: string }) {
  const { data, error } = useLoad<{ at: string; action: string; detail: string }[]>(`${P}/hunt/activity`, 15000);
  return (
    <Card title="Activity log">
      {error && <ErrorText error={error} />}
      {!(data ?? []).length ? <Empty>Nothing yet.</Empty> : (
        <ul className="divide-y divide-slate-100 text-sm">
          {data!.map((a, i) => <li key={i} className="grid gap-1 py-1.5 sm:grid-cols-[11rem_11rem_1fr]"><span className="text-xs text-slate-500">{fmt(a.at)}</span><code className="text-xs text-violet-800">{a.action}</code><span className="text-slate-700">{a.detail}</span></li>)}
        </ul>
      )}
    </Card>
  );
}

/* ------------------------------------------------------------------ Settings */
function Row({ ok, title, children }: { ok: boolean; title: string; children: ReactNode }) {
  return <li className="flex gap-2"><span aria-hidden>{ok ? "🟢" : "⚪"}</span><div><b>{title}</b> <span className="text-slate-600">{children}</span></div></li>;
}
type Profile = { business_name?: string; your_name?: string; services?: string; website?: string };
function ProfileCard({ P }: { P: string }) {
  const prof = useLoad<Profile>(`${P}/hunt/profile`);
  const [f, setF] = useState<Profile | null>(null);
  const [msg, setMsg] = useState("");
  const v = f ?? prof.data ?? {};
  const set = (k: keyof Profile, x: string) => setF({ ...v, [k]: x });
  async function save() {
    setMsg("");
    try { await api.put(`${P}/hunt/profile`, { business_name: v.business_name ?? "", your_name: v.your_name ?? "", services: v.services ?? "", website: v.website ?? "" }); setF(null); prof.reload(); setMsg("Saved."); }
    catch (e) { setMsg(e instanceof Error ? e.message : "Failed"); }
  }
  const ready = !!(prof.data?.business_name && prof.data?.services);
  return (
    <Card title="Your outreach profile (who messages come from)">
      {!ready && <p className="mb-3 rounded-md bg-orange-50 p-2 text-sm text-orange-900">Required before any message is drafted, so outreach never goes out under the wrong business name.</p>}
      <div className="grid gap-3 sm:grid-cols-2">
        <Field label="Your business name"><input className={inputCls} value={v.business_name ?? ""} onChange={(e) => set("business_name", e.target.value)} placeholder="e.g. Rank Local Studio" /></Field>
        <Field label="Your name (optional)"><input className={inputCls} value={v.your_name ?? ""} onChange={(e) => set("your_name", e.target.value)} placeholder="e.g. Nazik" /></Field>
        <Field label="What you offer"><input className={inputCls} value={v.services ?? ""} onChange={(e) => set("services", e.target.value)} placeholder="e.g. Local SEO, Google Business Profile setup, websites" /></Field>
        <Field label="Your website (optional)"><input className={inputCls} value={v.website ?? ""} onChange={(e) => set("website", e.target.value)} placeholder="https://…" /></Field>
      </div>
      <div className="mt-3 flex items-center gap-3"><Button onClick={save} disabled={!f || !(v.business_name ?? "").trim() || (v.services ?? "").trim().length < 3}>Save profile</Button>{msg && <span className="text-sm text-slate-600">{msg}</span>}</div>
    </Card>
  );
}

function SettingsTab({ P, dash, onChanged }: { P: string; dash: Dash | null; onChanged: () => void }) {
  const wa = useLoad<Wa>(`${P}/whatsapp`);
  const [f, setF] = useState({ access_token: "", phone_number_id: "", template_name: "", template_lang: "en" });
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState("");
  async function connect() {
    setBusy(true); setErr("");
    try { await api.post(`${P}/whatsapp`, f); setF({ ...f, access_token: "" }); wa.reload(); onChanged(); } catch (e) { setErr(e instanceof Error ? e.message : "Failed"); } finally { setBusy(false); }
  }
  const w = wa.data;
  return (
    <div className="grid gap-4 lg:grid-cols-2">
      <div className="lg:col-span-2"><ProfileCard P={P} /></div>
      <Card title="WhatsApp Business Platform (official Cloud API)">
        {w?.connected ? (
          <div className="space-y-2 text-sm">
            <p className="text-green-800">✓ Connected: <b>{w.display_phone_number}</b> ({w.verified_name}){w.quality_rating ? ` · quality ${w.quality_rating}` : ""}</p>
            <p>First-contact template: <b>{w.template_name || "not set"}</b> ({w.template_lang}). Daily cap: {w.daily_limit}. Graph API {w.api_version}.</p>
            <Button variant="danger" onClick={() => api.del(`${P}/whatsapp`).then(() => { wa.reload(); onChanged(); })}>Disconnect</Button>
          </div>
        ) : (
          <div className="space-y-3">
            <Field label="Permanent access token" hint="From Meta Business Settings → System users. Stored encrypted; never shown again."><input type="password" autoComplete="off" className={inputCls} value={f.access_token} onChange={(e) => setF({ ...f, access_token: e.target.value })} /></Field>
            <Field label="Phone number ID" hint="WhatsApp Manager → API Setup (a number, not your phone number)"><input className={inputCls} value={f.phone_number_id} onChange={(e) => setF({ ...f, phone_number_id: e.target.value.trim() })} /></Field>
            <div className="grid grid-cols-[1fr_6rem] gap-2">
              <Field label="Approved template name" hint="With 2 body variables: {{1}} = business name, {{2}} = your message"><input className={inputCls} value={f.template_name} onChange={(e) => setF({ ...f, template_name: e.target.value.trim() })} placeholder="intro_offer" /></Field>
              <Field label="Language"><input className={inputCls} value={f.template_lang} onChange={(e) => setF({ ...f, template_lang: e.target.value.trim() })} /></Field>
            </div>
            <Button onClick={connect} disabled={busy || f.access_token.length < 20 || !/^\d{5,}$/.test(f.phone_number_id)}>{busy ? "Checking with Meta…" : "Connect"}</Button>
            <ErrorText error={err} />
          </div>
        )}
        <div className="mt-4 rounded-md bg-slate-50 p-3 text-xs text-slate-700">
          <b>Replies (webhook):</b> {w?.webhook_ready ? "ready." : "not ready: set WHATSAPP_VERIFY_TOKEN and WHATSAPP_APP_SECRET in backend/.env and restart."} In Meta’s app dashboard set the callback URL to your public HTTPS address + <code>{w?.webhook_path}</code> (on this computer use a tunnel such as cloudflared or ngrok), the same verify token, and subscribe to <code>messages</code>.
        </div>
      </Card>
      <Card title="Data sources & rules">
        <ul className="space-y-2 text-sm">
          <Row ok={!!dash?.google_places} title="Google Places API">{dash?.google_places ? "on: ratings, reviews, phone, website, hours, Maps link." : "off. Add GOOGLE_PLACES_API_KEY for Google ratings/reviews/profile data (1,000 free requests a month, then billed by Google)."}</Row>
          <Row ok title="OpenStreetMap">always on, free; no ratings or reviews.</Row>
          <Row ok={!!dash?.ai} title="AI writer">{dash?.ai ? "on: personalised drafts and analyses from each lead’s facts." : "off: drafts use a fixed template filled with facts."}</Row>
          <Row ok={!!w?.connected} title="WhatsApp Cloud API">{w?.connected ? "connected." : "not connected: you send approved messages yourself."}</Row>
        </ul>
        <h3 className="mb-1 mt-4 text-sm font-semibold">What this module never does</h3>
        <ul className="list-disc space-y-0.5 pl-5 text-xs text-slate-600">
          <li>Scrape Google Maps or WhatsApp Web, or use a phone session. Only official APIs and public map data.</li>
          <li>Run a command, send a message or a follow-up without your approval.</li>
          <li>Send API messages to people without recorded opt-in, or message anyone who replied STOP / is marked “do not contact”.</li>
          <li>Change your niche, location, number or filters. Filters that can’t be checked exclude the business instead.</li>
          <li>Invent ratings, reviews, volumes or results. Missing data shows as “—”.</li>
        </ul>
        <p className="mt-3 text-xs text-slate-500">Meta bills delivered marketing-template messages per message (rate by country); replies inside an open 24-hour conversation are free.</p>
      </Card>
    </div>
  );
}
