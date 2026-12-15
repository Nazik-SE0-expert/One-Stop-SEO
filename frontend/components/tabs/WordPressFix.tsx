"use client";

import { useState } from "react";
import { AgentResult, api, Project } from "@/lib/api";
import { Button, Card, DataLabel, ErrorText, Field, inputCls } from "../ui";
import { fmtDate, RunWorkflow, useData } from "./common";
import { ApprovalsTab } from "./ControlTabs";

type Status = { connected: boolean; status?: string; base_url?: string; username?: string; created_at?: string;
  info?: { name: string; seo_plugin: string; user: string; roles: string[] } };
type Fixes = { proposed: number; by_kind: Record<string, number>; pages_not_found_in_wordpress: number; seo_plugin: string;
  skipped_links: { url: string; target: string; why: string }[] };

const KINDS: [string, string][] = [["image_alt", "Missing image alt text"], ["internal_link", "Internal links (from the audit's suggestions)"],
  ["meta_description", "Meta descriptions (needs Yoast or Rank Math; verified after saving)"]];

export default function WordPressFix({ project }: { project: Project }) {
  const st = useData<Status>(`/api/projects/${project.id}/integrations/wordpress`);
  const fixes = useData<AgentResult<Fixes>[]>(`/api/projects/${project.id}/results?result_type=wordpress_fixes`);
  const [form, setForm] = useState({ site_url: project.website_url || "", username: "", app_password: "" });
  const [kinds, setKinds] = useState(KINDS.map((k) => k[0]));
  const [max, setMax] = useState(20);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [n, setN] = useState(0);
  const s = st.data;
  const f = fixes.data?.[0];

  async function connect() {
    setError(""); setBusy(true);
    try { await api.post(`/api/projects/${project.id}/integrations/wordpress`, form); setForm({ ...form, app_password: "" }); st.reload(); }
    catch (e) { setError(e instanceof Error ? e.message : "Connection failed"); }
    finally { setBusy(false); }
  }
  async function disconnect() {
    await api.del(`/api/projects/${project.id}/integrations/wordpress`); st.reload();
  }

  return (
    <div className="space-y-4">
      <div className="grid gap-4 lg:grid-cols-2">
        <Card title="1. Connect WordPress">
          {s?.connected ? (
            <div className="space-y-2 text-sm">
              <p>Connected to <b>{s.info?.name || s.base_url}</b> ({s.base_url}) as <b>{s.username}</b> · {s.info?.roles?.join(", ")} · since {fmtDate(s.created_at)}</p>
              <p>SEO plugin: {s.info?.seo_plugin ? <b>{s.info.seo_plugin === "yoast" ? "Yoast SEO" : "Rank Math"}</b> : "none detected"}</p>
              <p className="text-xs text-slate-500">The application password is stored encrypted and is never shown again. You can revoke it any time in WordPress (Users → Profile → Application Passwords).</p>
              <Button variant="secondary" onClick={disconnect}>Disconnect</Button>
            </div>
          ) : (
            <div className="space-y-2">
              <p className="text-sm text-slate-600">Use an <b>Application Password</b>, never your login password. In WordPress open <b>Users → Profile → Application Passwords</b>, type a name (e.g. One-Stop SEO), click <i>Add</i> and paste it here. The user needs the Editor or Administrator role.</p>
              <Field label="Site address"><input className={inputCls} value={form.site_url} onChange={(e) => setForm({ ...form, site_url: e.target.value })} placeholder="https://example.com" /></Field>
              <Field label="WordPress username"><input className={inputCls} value={form.username} onChange={(e) => setForm({ ...form, username: e.target.value })} autoComplete="off" /></Field>
              <Field label="Application password"><input type="password" className={inputCls} value={form.app_password} onChange={(e) => setForm({ ...form, app_password: e.target.value })} autoComplete="new-password" placeholder="xxxx xxxx xxxx xxxx xxxx xxxx" /></Field>
              <Button onClick={connect} disabled={busy || !form.site_url || !form.username || form.app_password.length < 8}>{busy ? "Testing…" : "Test and connect"}</Button>
              <ErrorText error={error || st.error} />
            </div>
          )}
        </Card>
        <Card title="2. Propose fixes from your latest audit">
          <div className="space-y-1">{KINDS.map(([k, l]) => (
            <label key={k} className="flex items-center gap-2 text-sm"><input type="checkbox" checked={kinds.includes(k)}
              onChange={(e) => setKinds(e.target.checked ? [...kinds, k] : kinds.filter((x) => x !== k))} /> {l}</label>))}</div>
          <div className="mt-2 w-40"><Field label="Most changes per run"><input type="number" min={1} max={60} className={inputCls} value={max} onChange={(e) => setMax(Number(e.target.value))} /></Field></div>
          <div className="mt-3">{s?.connected
            ? <RunWorkflow projectId={project.id} workflow="wordpress_fixes" label="Propose fixes" inputs={() => ({ kinds, max_changes: max })} onDone={() => { fixes.reload(); setN(n + 1); }} />
            : <p className="text-sm text-slate-500">Connect WordPress first.</p>}</div>
          <p className="mt-2 text-xs text-slate-500">Nothing is written until you approve each change below. Each approved change is read back from WordPress to verify it, and can be rolled back while nobody has edited the page since.</p>
          {f && <div className="mt-3 rounded-md border border-slate-200 p-2 text-sm">
            <p>Last run {fmtDate(f.created_at)}: <b>{f.output.proposed}</b> proposed {Object.entries(f.output.by_kind).map(([k, v]) => `${v} ${k.replace(/_/g, " ")}`).join(", ")} <DataLabel label="heuristic" /></p>
            {f.output.pages_not_found_in_wordpress > 0 && <p className="text-xs text-slate-500">{f.output.pages_not_found_in_wordpress} audited pages are not WordPress pages or posts (archives, home page, products) and were skipped.</p>}
            {f.output.skipped_links.length > 0 && <p className="text-xs text-slate-500">{f.output.skipped_links.length} link suggestions skipped: no matching text on the page to link.</p>}
          </div>}
        </Card>
      </div>
      <h3 className="text-lg font-semibold">3. Review, approve and roll back</h3>
      <ApprovalsTab key={n} project={project} actions={["wordpress_update"]} />
    </div>
  );
}
