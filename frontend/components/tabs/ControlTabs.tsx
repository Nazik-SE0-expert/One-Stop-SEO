"use client";

import { useState } from "react";
import { api, Approval, Project, Task } from "@/lib/api";
import { Button, Card, DataLabel, Empty, ErrorText, Field, inputCls, Pill } from "../ui";
import { fmtDate, lines, RunWorkflow, useData } from "./common";
import { ValidationChecks } from "./AgentTabs";

type Contact = { id: number; name: string; email: string; phone: string; tags: string[]; email_consent: boolean;
  whatsapp_consent: boolean; consent_source: string; unsubscribed: boolean };

export function MarketingTab({ project }: { project: Project }) {
  const contacts = useData<Contact[]>(`/api/projects/${project.id}/contacts`);
  const [c, setC] = useState({ name: "", email: "", phone: "", tags: "", email_consent: false, whatsapp_consent: false, consent_source: "" });
  const [channel, setChannel] = useState<"email" | "whatsapp">("email");
  const [objective, setObjective] = useState("");
  const [audience, setAudience] = useState("");
  const [tags, setTags] = useState("");
  const [error, setError] = useState("");

  async function add() {
    try {
      await api.post(`/api/projects/${project.id}/contacts`, { ...c, tags: lines(c.tags) });
      setC({ name: "", email: "", phone: "", tags: "", email_consent: false, whatsapp_consent: false, consent_source: "" });
      contacts.reload();
    } catch (e) { setError(e instanceof Error ? e.message : "Could not add"); }
  }
  async function importCsv(file: File) {
    try { await api.upload(`/api/projects/${project.id}/contacts/import`, file); contacts.reload(); }
    catch (e) { setError(e instanceof Error ? e.message : "Import failed"); }
  }
  const eligible = (contacts.data ?? []).filter((x) => !x.unsubscribed &&
    (channel === "email" ? x.email_consent && x.email : x.whatsapp_consent && x.phone)).length;

  return (
    <div className="space-y-4">
      <Card title="Campaign draft">
        <div className="grid gap-3 md:grid-cols-2">
          <Field label="Channel">
            <select className={inputCls} value={channel} onChange={(e) => setChannel(e.target.value as "email" | "whatsapp")}>
              <option value="email">Email</option><option value="whatsapp">WhatsApp</option>
            </select>
          </Field>
          <Field label="Objective"><input className={inputCls} value={objective} onChange={(e) => setObjective(e.target.value)} placeholder="e.g. announce Eid cake pre-orders" /></Field>
          <Field label="Audience description (optional)"><input className={inputCls} value={audience} onChange={(e) => setAudience(e.target.value)} /></Field>
          <Field label="Only contacts with tags (optional)"><input className={inputCls} value={tags} onChange={(e) => setTags(e.target.value)} placeholder="e.g. customers, vip" /></Field>
        </div>
        <p className="my-2 text-sm text-slate-600">{eligible} contact(s) have given {channel} consent and are subscribed.</p>
        <RunWorkflow projectId={project.id} workflow={`${channel}_campaign`} label="Draft campaign" disabled={!objective}
          inputs={() => ({ objective, audience, tags: lines(tags) })} />
        <p className="mt-2 text-xs text-slate-500">Drafts go to the Approvals tab. Nothing is sent without your approval. Email sends only via a configured SMTP service.
          WhatsApp sending is not integrated yet, so approved WhatsApp messages must be sent through an authorised provider.</p>
      </Card>
      <Card title="Contacts" actions={
        <label className="cursor-pointer rounded-md border border-slate-300 bg-white px-3 py-1.5 text-sm hover:bg-slate-50">
          Import CSV<input type="file" accept=".csv" className="hidden" onChange={(e) => e.target.files?.[0] && importCsv(e.target.files[0])} />
        </label>}>
        <p className="mb-3 text-xs text-slate-500">CSV columns: name, email, phone, email_consent, whatsapp_consent, consent_source, tags (separate tags with ;). Only add people who agreed to hear from you.</p>
        <div className="mb-4 grid gap-2 md:grid-cols-4">
          <input className={inputCls} placeholder="Name" value={c.name} onChange={(e) => setC({ ...c, name: e.target.value })} />
          <input className={inputCls} placeholder="Email" value={c.email} onChange={(e) => setC({ ...c, email: e.target.value })} />
          <input className={inputCls} placeholder="Phone (+92...)" value={c.phone} onChange={(e) => setC({ ...c, phone: e.target.value })} />
          <input className={inputCls} placeholder="Tags" value={c.tags} onChange={(e) => setC({ ...c, tags: e.target.value })} />
          <input className={inputCls} placeholder="How consent was given" value={c.consent_source} onChange={(e) => setC({ ...c, consent_source: e.target.value })} />
          <label className="flex items-center gap-2 text-sm"><input type="checkbox" checked={c.email_consent} onChange={(e) => setC({ ...c, email_consent: e.target.checked })} /> Email consent</label>
          <label className="flex items-center gap-2 text-sm"><input type="checkbox" checked={c.whatsapp_consent} onChange={(e) => setC({ ...c, whatsapp_consent: e.target.checked })} /> WhatsApp consent</label>
          <Button onClick={add} disabled={!c.email && !c.phone}>Add contact</Button>
        </div>
        <ErrorText error={error} />
        {contacts.data?.length ? (
          <table className="w-full text-sm">
            <thead><tr className="border-b text-left text-slate-500"><th className="py-2">Name</th><th>Email</th><th>Phone</th><th>Consent</th><th>Tags</th><th></th></tr></thead>
            <tbody>{contacts.data.map((x) => (
              <tr key={x.id} className="border-b border-slate-100">
                <td className="py-1.5">{x.name}</td><td>{x.email}</td><td>{x.phone}</td>
                <td className="text-xs">{x.unsubscribed ? <Pill value="unsubscribed" /> : [x.email_consent && "email", x.whatsapp_consent && "whatsapp"].filter(Boolean).join(", ") || "none"}</td>
                <td className="text-xs">{x.tags.join(", ")}</td>
                <td className="space-x-2 text-right text-xs">
                  {!x.unsubscribed && <button className="text-blue-700" onClick={async () => { await api.post(`/api/contacts/${x.id}/unsubscribe`); contacts.reload(); }}>Unsubscribe</button>}
                  <button className="text-red-600" onClick={async () => { await api.del(`/api/contacts/${x.id}`); contacts.reload(); }}>Delete</button>
                </td>
              </tr>))}</tbody>
          </table>
        ) : <Empty>No contacts yet.</Empty>}
      </Card>
    </div>
  );
}

function CampaignPreview({ payload }: { payload: Record<string, unknown> }) {
  const d = (payload.draft ?? {}) as Record<string, unknown>;
  const followUps = (d.follow_ups ?? []) as Record<string, unknown>[];
  return (
    <div className="space-y-2 text-sm">
      {Array.isArray(d.subject_lines) && <p><b>Subject options:</b> {(d.subject_lines as string[]).join(" | ")}</p>}
      <pre className="whitespace-pre-wrap rounded bg-slate-50 p-3">{String(d.body ?? d.message ?? "")}</pre>
      {followUps.length > 0 && <div><b>Follow-ups:</b>{followUps.map((f, i) => (
        <pre key={i} className="mt-1 whitespace-pre-wrap rounded bg-slate-50 p-2 text-xs">After {String(f.send_after_days)} day(s): {String(f.subject ?? "")}{"\n"}{String(f.body ?? f.message ?? "")}</pre>))}</div>}
      {d.suggested_send_time ? <p className="text-xs text-slate-500">Suggested timing: {String(d.suggested_send_time)}</p> : null}
    </div>
  );
}

export function ApprovalsTab({ project, actions }: { project: Project; actions?: string[] }) {
  const res = useData<Approval[]>(`/api/projects/${project.id}/approvals`);
  const [edits, setEdits] = useState<Record<number, string>>({});
  const [error, setError] = useState("");
  const shown = (res.data ?? []).filter((a) => !actions || actions.includes(a.action_type));
  const pending = shown.filter((a) => a.decision === "pending");
  const decided = shown.filter((a) => a.decision !== "pending");

  async function decide(a: Approval, decision: "approved" | "rejected") {
    setError("");
    try {
      await api.post(`/api/approvals/${a.id}/decision`, { decision, proposed_value: edits[a.id] });
      res.reload();
    } catch (e) { setError(e instanceof Error ? e.message : "Failed"); }
  }
  async function rollback(a: Approval) {
    try { await api.post(`/api/approvals/${a.id}/rollback`); res.reload(); }
    catch (e) { setError(e instanceof Error ? e.message : "Failed"); }
  }

  return (
    <div className="space-y-4">
      <ErrorText error={error} />
      <Card title={`Waiting for your decision (${pending.length})`} actions={<Button variant="secondary" onClick={res.reload}>Refresh</Button>}>
        {pending.length === 0 ? <Empty>Nothing to review. Changes proposed by agents will appear here before anything is applied or sent.</Empty> : (
          <div className="space-y-4">{pending.map((a) => (
            <div key={a.id} className="rounded-lg border border-amber-200 bg-amber-50/40 p-4">
              <div className="mb-2 flex flex-wrap items-center gap-2 text-sm">
                <Pill value={a.action_type} /> <b>{a.field}</b> on <span className="font-mono text-xs">{a.target}</span> <DataLabel label="ai" />
              </div>
              <p className="mb-3 text-sm text-slate-700"><b>Reason:</b> {a.reason}</p>
              {a.action_type === "approve_content" ? (
                <p className="rounded bg-white p-2 text-sm">AI-written article for <b>{a.target}</b>. Open the <b>Content</b> tab to read, edit and approve it with its code checks.</p>
              ) : a.action_type === "send_campaign" ? <CampaignPreview payload={a.payload} /> : (
                <div className="grid gap-3 md:grid-cols-2">
                  <div><div className="text-xs font-semibold text-slate-500">Current</div>
                    <div className="rounded bg-white p-2 text-sm">{a.current_value || <i className="text-slate-400">empty</i>}</div></div>
                  <div><div className="text-xs font-semibold text-slate-500">Proposed (you can edit before approving)</div>
                    <textarea className={inputCls} rows={2} value={edits[a.id] ?? a.proposed_value}
                      onChange={(e) => setEdits({ ...edits, [a.id]: e.target.value })} /></div>
                </div>
              )}
              {a.action_type === "send_outreach" && <p className="mt-2 text-sm"><b>Subject:</b> {String(a.payload?.subject ?? "")}</p>}
              {a.action_type === "wordpress_update" && <p className="mt-2 text-xs text-slate-500">Approving writes this change to WordPress now, reads it back to verify it, and keeps a backup so you can roll it back.{typeof a.payload?.link === "string" && <> <a className="text-blue-700" href={a.payload.link} target="_blank" rel="noreferrer">Open page</a></>}</p>}
              {a.action_type === "update_external_page" && <p className="mt-2 text-xs text-slate-500">No CMS is connected: approving records your decision, and you apply the change in your website editor.</p>}
              {(() => {
                const v = a.payload?.validation as { status: string; checks: { status: "pass" | "warn" | "fail"; rule: string; detail: string }[] } | undefined;
                return v ? (
                  <div className="mt-3 rounded-md border border-slate-200 bg-white p-2">
                    <div className="mb-1 flex items-center gap-2 text-xs font-semibold text-slate-600">Validation Agent <Pill value={v.status} /> <DataLabel label="heuristic" /></div>
                    <ValidationChecks checks={v.checks} />
                  </div>
                ) : null;
              })()}
              <div className="mt-3 flex gap-2">
                <Button onClick={() => decide(a, "approved")} disabled={a.action_type === "approve_content" && !(a.payload?.checks as { can_approve?: boolean } | undefined)?.can_approve}>Approve</Button>
                <Button variant="secondary" onClick={() => decide(a, "rejected")}>Reject</Button>
              </div>
            </div>))}</div>
        )}
      </Card>
      {decided.length > 0 && (
        <Card title="History">
          <table className="w-full text-sm">
            <thead><tr className="border-b text-left text-slate-500"><th className="py-2">Action</th><th>Target</th><th>Decision</th><th>Result</th><th></th></tr></thead>
            <tbody>{decided.map((a) => (
              <tr key={a.id} className="border-b border-slate-100 align-top">
                <td className="py-1.5">{a.action_type.replace(/_/g, " ")} {a.field}</td>
                <td className="max-w-[200px] truncate font-mono text-xs">{a.target}</td>
                <td><Pill value={a.decision} /><div className="text-xs text-slate-400">{fmtDate(a.decision_date)}</div></td>
                <td><Pill value={a.execution_status} /><div className="text-xs text-slate-600">{a.execution_detail}</div></td>
                <td>{a.execution_status === "applied" && ["update_page_field", "wordpress_update"].includes(a.action_type) &&
                  <button className="text-xs text-blue-700" onClick={() => rollback(a)}>Roll back</button>}</td>
              </tr>))}</tbody>
          </table>
        </Card>
      )}
    </div>
  );
}

export function TasksTab({ project }: { project: Project }) {
  const res = useData<Task[]>(`/api/projects/${project.id}/tasks`);
  const all = res.data ?? [];
  const workflows = all.filter((t) => t.parent_id === null);
  return (
    <Card title="Task history" actions={<Button variant="secondary" onClick={res.reload}>Refresh</Button>}>
      {workflows.length === 0 ? <Empty>No workflows have run yet.</Empty> : (
        <div className="space-y-3">{workflows.map((w) => (
          <div key={w.id} className="rounded border border-slate-200 p-3">
            <div className="flex flex-wrap items-center gap-2 text-sm">
              <b>#{w.id} {w.task_type.replace(/_/g, " ")}</b> <Pill value={w.status} />
              <span className="text-xs text-slate-500">{fmtDate(w.created_at)}</span>
            </div>
            {w.error && <p className="mt-1 text-xs text-red-700">{w.error}</p>}
            <ul className="mt-2 space-y-1">{all.filter((s) => s.parent_id === w.id).reverse().map((s) => (
              <li key={s.id} className="text-sm">
                <span className="text-slate-400">↳</span> {s.agent_name} <Pill value={s.status} />
                {s.started_at && s.finished_at && <span className="text-xs text-slate-400"> {((+new Date(s.finished_at) - +new Date(s.started_at)) / 1000).toFixed(1)}s</span>}
                {s.error && <div className={`ml-4 text-xs ${s.status === "failed" ? "text-red-700" : "text-slate-500"}`}>{s.error}</div>}
              </li>))}</ul>
          </div>))}</div>
      )}
    </Card>
  );
}
