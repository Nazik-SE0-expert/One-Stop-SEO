"use client";

import { Fragment, useState } from "react";
import { api, Project } from "@/lib/api";
import { Button, Card, DataLabel, Empty, ErrorText, Field, inputCls, Pill } from "../ui";
import { fmtDate, RunWorkflow, useData } from "./common";
import { ApprovalsTab } from "./ControlTabs";

type Check = { id: string; label: string; points: number; passed: boolean | null; evidence: string; why: string };
type Lead = { id: number; name: string; website: string; email: string; phone: string; address: string; category: string;
  source: string; source_url: string; stage: string; score: number | null; notes: string; do_not_contact: boolean; updated_at: string;
  audit: { opportunity_score?: number | null; checks?: Check[]; top_issues?: string[]; audited_at?: string; method?: string; error?: string } };
type List = { leads: Lead[]; stages: Record<string, number>; stage_order: string[] };

export default function Leads({ project }: { project: Project }) {
  const res = useData<List>(`/api/projects/${project.id}/leads`);
  const [category, setCategory] = useState("");
  const [city, setCity] = useState("");
  const [radius, setRadius] = useState(5);
  const [max, setMax] = useState(20);
  const [filter, setFilter] = useState("all");
  const [open, setOpen] = useState<number | null>(null);
  const [busy, setBusy] = useState<number | null>(null);
  const [error, setError] = useState("");
  const [n, setN] = useState(0);
  const [manual, setManual] = useState({ name: "", website: "", email: "" });
  const d = res.data;
  const rows = (d?.leads ?? []).filter((l) => filter === "all" || l.stage === filter);

  async function act(id: number, fn: () => Promise<unknown>) {
    setError(""); setBusy(id);
    try { await fn(); res.reload(); } catch (e) { setError(e instanceof Error ? e.message : "Failed"); } finally { setBusy(null); }
  }
  const patch = (l: Lead, body: Record<string, unknown>) => act(l.id, () => api.patch(`/api/leads/${l.id}`, body));
  async function csv() {
    const blob = await api.blob(`/api/projects/${project.id}/leads.csv`);
    const a = document.createElement("a"); a.href = URL.createObjectURL(blob); a.download = `leads-${project.id}.csv`; a.click();
  }

  return (
    <div className="space-y-4">
      <div className="grid gap-4 lg:grid-cols-3">
        <div className="lg:col-span-2"><Card title="Find businesses (OpenStreetMap, free)">
          <div className="grid gap-3 md:grid-cols-4">
            <Field label="Category"><input className={inputCls} value={category} onChange={(e) => setCategory(e.target.value)} placeholder="e.g. dentist" /></Field>
            <Field label="City"><input className={inputCls} value={city} onChange={(e) => setCity(e.target.value)} placeholder="e.g. Lahore" /></Field>
            <Field label="Radius (km)"><input type="number" min={1} max={25} className={inputCls} value={radius} onChange={(e) => setRadius(Number(e.target.value))} /></Field>
            <Field label="Most leads"><input type="number" min={1} max={50} className={inputCls} value={max} onChange={(e) => setMax(Number(e.target.value))} /></Field>
          </div>
          <div className="mt-3"><RunWorkflow projectId={project.id} workflow="lead_discovery" label="Find and audit"
            inputs={() => ({ category, city, radius_km: radius, max_leads: max })} onDone={res.reload} /></div>
          <p className="mt-2 text-xs text-slate-500">Businesses come from OpenStreetMap (coverage varies by city). Each website&apos;s public home page is checked with fixed rules; robots.txt is respected. E-mail addresses are only those listed on the map or typed by you; we don&apos;t scrape them.</p>
        </Card></div>
        <Card title="Add a lead by hand">
          <div className="space-y-2">
            <input className={inputCls} placeholder="Business name" value={manual.name} onChange={(e) => setManual({ ...manual, name: e.target.value })} />
            <input className={inputCls} placeholder="https://website.com" value={manual.website} onChange={(e) => setManual({ ...manual, website: e.target.value })} />
            <input className={inputCls} placeholder="email (optional)" value={manual.email} onChange={(e) => setManual({ ...manual, email: e.target.value })} />
            <Button disabled={!manual.name} onClick={() => act(0, async () => {
              await api.post(`/api/projects/${project.id}/leads`, { ...manual, email: manual.email || null }); setManual({ name: "", website: "", email: "" }); })}>Add lead</Button>
          </div>
        </Card>
      </div>
      <ErrorText error={error || res.error} />

      {d && <Card title={<span>Pipeline <DataLabel label="heuristic" /></span>} actions={<Button variant="secondary" onClick={csv}>Download CSV</Button>}>
        <div className="mb-3 flex flex-wrap gap-2">
          {["all", ...d.stage_order].map((s) => (
            <button key={s} onClick={() => setFilter(s)} className={`rounded-full border px-3 py-1 text-xs ${filter === s ? "border-violet-500 bg-violet-50 font-semibold" : "border-slate-200"}`}>
              {s} {s === "all" ? d.leads.length : d.stages[s]}</button>))}
        </div>
        {rows.length === 0 ? <Empty>No leads here yet.</Empty> : (
          <div className="overflow-x-auto"><table className="w-full text-sm">
            <thead><tr className="border-b text-left text-xs text-slate-500"><th className="py-2">Business</th><th>Opportunity</th><th>Stage</th><th>E-mail</th><th>Actions</th></tr></thead>
            <tbody>{rows.map((l) => (
              <Fragment key={l.id}>
                <tr className={`border-b border-slate-100 align-top ${l.do_not_contact ? "opacity-60" : ""}`}>
                  <td className="py-2"><b>{l.name}</b>{l.do_not_contact && <span className="ml-1 text-xs text-red-700">do not contact</span>}
                    <div className="text-xs text-slate-500">{l.category}{l.website && <> · <a className="text-blue-700" href={l.website} target="_blank" rel="noreferrer">{l.website.replace(/^https?:\/\//, "")}</a></>}
                      {l.phone && ` · ${l.phone}`}{l.source_url && <> · <a className="text-blue-700" href={l.source_url} target="_blank" rel="noreferrer">{l.source}</a></>}</div></td>
                  <td>{l.score == null ? <span className="text-xs text-slate-400" title={l.audit.error}>{!l.website ? "no website" : l.audit.error ? "not checked" : "not audited"}</span>
                    : <span className={`font-semibold ${l.score >= 40 ? "text-green-700" : l.score >= 15 ? "text-amber-700" : "text-slate-500"}`} title={l.audit.method}>{l.score}/100</span>}
                    {l.audit.error && <div className="max-w-[220px] text-xs text-slate-400">{l.audit.error}</div>}
                    {l.audit.top_issues?.length ? <div className="max-w-[220px] text-xs text-slate-500">{l.audit.top_issues.slice(0, 2).join(", ")}</div> : null}</td>
                  <td><select className="rounded border border-slate-300 px-1 py-0.5 text-xs" value={l.stage} onChange={(e) => patch(l, { stage: e.target.value })}>
                    {d.stage_order.map((s) => <option key={s}>{s}</option>)}</select></td>
                  <td><input className="w-44 rounded border border-slate-300 px-1 py-0.5 text-xs" defaultValue={l.email} placeholder="add e-mail"
                    onBlur={(e) => e.target.value !== l.email && patch(l, { email: e.target.value || null })} /></td>
                  <td className="space-x-2 whitespace-nowrap text-xs">
                    <button className="text-blue-700" onClick={() => setOpen(open === l.id ? null : l.id)}>{open === l.id ? "Hide" : "Details"}</button>
                    {l.website && <button className="text-blue-700" disabled={busy === l.id} onClick={() => act(l.id, () => api.post(`/api/leads/${l.id}/audit`))}>Re-audit</button>}
                    {!l.do_not_contact && <button className="text-blue-700" disabled={busy === l.id} onClick={() => act(l.id, async () => { await api.post(`/api/leads/${l.id}/outreach`); setN((x) => x + 1); })}>{busy === l.id ? "Working…" : "Draft e-mail"}</button>}
                    <button className="text-slate-500" onClick={() => patch(l, { do_not_contact: !l.do_not_contact })}>{l.do_not_contact ? "Allow contact" : "Do not contact"}</button>
                    <button className="text-red-700" onClick={() => confirm(`Delete ${l.name}?`) && act(l.id, () => api.del(`/api/leads/${l.id}`))}>Delete</button>
                  </td>
                </tr>
                {open === l.id && <tr className="border-b border-slate-100 bg-slate-50"><td colSpan={5} className="p-3">
                  {l.audit.checks ? <>
                    <p className="mb-1 text-xs text-slate-500">{l.audit.method} Audited {fmtDate(l.audit.audited_at)}.</p>
                    <ul className="grid gap-1 text-xs md:grid-cols-2">{l.audit.checks.map((c) => <li key={c.id}><Pill value={c.passed === null ? "n/a" : c.passed ? "pass" : "fail"} /> {c.label} <span className="text-slate-400">({c.points} pts) {c.evidence}</span></li>)}</ul>
                  </> : <p className="text-xs text-slate-500">Not audited.</p>}
                  <textarea className={`${inputCls} mt-2`} rows={2} defaultValue={l.notes} placeholder="Notes" onBlur={(e) => e.target.value !== l.notes && patch(l, { notes: e.target.value })} />
                </td></tr>}
              </Fragment>))}</tbody></table></div>)}
      </Card>}
      <h3 className="text-lg font-semibold">Outreach e-mails waiting for approval</h3>
      <p className="text-sm text-slate-500">Drafts are written by AI from the audit findings only. Approving sends one e-mail when SMTP is configured and the lead has an address; otherwise copy it and send it yourself.</p>
      <ApprovalsTab key={n} project={project} actions={["send_outreach"]} />
    </div>
  );
}
