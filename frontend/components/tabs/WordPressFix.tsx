"use client";

import { useEffect, useState } from "react";
import { AgentResult, api, Project } from "@/lib/api";
import { Button, Card, DataLabel, ErrorText, Field, inputCls } from "../ui";
import { fmtDate, RunWorkflow, useData } from "./common";
import { ApprovalsTab } from "./ControlTabs";

type Status = { connected: boolean; status?: string; base_url?: string; username?: string; created_at?: string;
  info?: { name: string; seo_plugin: string; user: string; roles: string[]; helper_plugin?: boolean } };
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
  const [authBusy, setAuthBusy] = useState(false);
  const [hidden, setHidden] = useState(false);
  const [n, setN] = useState(0);
  const s = st.data;
  const f = fixes.data?.[0];

  async function connect() {
    setError(""); setBusy(true);
    try { await api.post(`/api/projects/${project.id}/integrations/wordpress`, form); setForm({ ...form, app_password: "" }); st.reload(); }
    catch (e) { setError(e instanceof Error ? e.message : "Connection failed"); }
    finally { setBusy(false); }
  }
  /** WordPress's own "Authorize Application" page. Over https WordPress sends the new password straight back
   * (handled below); on http (localhost) it shows it on screen to copy. */
  async function authorize() {
    setError(""); setAuthBusy(true);
    const tab = window.open("", "_blank");  // opened in the click, so pop-up blockers allow it
    if (tab) tab.opener = null;
    try {
      const back = `${window.location.origin}/wordpress?project=${project.id}`;
      const r = await api.get<{ authorize_url: string; auto_return: boolean; site_url: string; login_hidden: boolean }>(
        `/api/projects/${project.id}/integrations/wordpress/authorize?site_url=${encodeURIComponent(form.site_url)}&return_url=${encodeURIComponent(back)}`);
      setForm((f) => ({ ...f, site_url: r.site_url })); setHidden(r.login_hidden);
      if (r.auto_return) { tab?.close(); window.location.href = r.authorize_url; }
      else if (tab) tab.location.href = r.authorize_url;
      else window.open(r.authorize_url, "_blank");
    } catch (e) { tab?.close(); setError(e instanceof Error ? e.message : "Could not open WordPress"); }
    finally { setAuthBusy(false); }
  }
  // Back from WordPress (https only): ?site_url=…&user_login=…&password=… → connect, then drop them from the address.
  useEffect(() => {
    const q = new URLSearchParams(window.location.search);
    const site = q.get("site_url"), login = q.get("user_login"), pass = q.get("password");
    if (!site && !q.has("success")) return;
    ["site_url", "user_login", "password", "success"].forEach((k) => q.delete(k));
    window.history.replaceState(null, "", `${window.location.pathname}?${q}`);
    if (!site || !login || !pass) { Promise.resolve().then(() => setError("WordPress did not approve the connection.")); return; }
    const body = { site_url: site, username: login, app_password: pass };
    Promise.resolve().then(() => { setBusy(true); return api.post(`/api/projects/${project.id}/integrations/wordpress`, body); })
      .then(() => st.reload())
      .catch((e) => { setForm((f) => ({ ...f, site_url: site, username: login })); setError(e instanceof Error ? e.message : "Connection failed"); })
      .finally(() => setBusy(false));
  // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);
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
              <p>SEO plugin: {s.info?.seo_plugin ? <b>{s.info.seo_plugin === "yoast" ? "Yoast SEO" : "Rank Math"}</b> : "none detected"}
                {" · "}One-Stop SEO Helper: {s.info?.helper_plugin ? <b className="text-green-700">installed</b> : <>not installed <span className="text-xs text-slate-500">(optional; needed to save meta descriptions)</span></>}</p>
              {!s.info?.helper_plugin && <HelperPlugin />}
              <p className="text-xs text-slate-500">The application password is stored encrypted and is never shown again. You can revoke it any time in WordPress (Users → Profile → Application Passwords).</p>
              <Button variant="secondary" onClick={disconnect}>Disconnect</Button>
            </div>
          ) : (
            <div className="space-y-2">
              <Field label="Site address"><input className={inputCls} value={form.site_url} onChange={(e) => setForm({ ...form, site_url: e.target.value })} placeholder="https://example.com" /></Field>
              <div className="rounded-md border border-blue-200 bg-blue-50 p-2 text-sm text-slate-700">
                <Button onClick={authorize} disabled={authBusy || !form.site_url}>{authBusy ? "Opening…" : "Log in with WordPress"}</Button>
                <ol className="mt-2 list-decimal space-y-0.5 pl-5 text-xs">
                  <li>Your own WordPress opens in a new tab. Log in there with your <b>normal</b> username and password (One-Stop SEO never sees them).</li>
                  <li>Click <i>Yes, I approve of this connection</i>. WordPress makes a password just for One-Stop SEO and shows it.</li>
                  <li>Copy that password, paste it below with your username, and click <i>Test and connect</i>.</li>
                </ol>
                {hidden && <p className="mt-1 rounded bg-amber-100 p-1.5 text-xs text-amber-900">This site hides its login page (a security plugin), so the new tab may say &quot;Page not found&quot;. In that tab, log in at your usual WordPress login address first, then click <i>Log in with WordPress</i> here again.</p>}
                <p className="mt-1 text-xs text-slate-500">The user needs the Editor or Administrator role. You can revoke access any time in WordPress (Users → Profile → Application Passwords).</p>
              </div>
              <Field label="WordPress username"><input className={inputCls} value={form.username} onChange={(e) => setForm({ ...form, username: e.target.value })} autoComplete="off" /></Field>
              <Field label="Password WordPress showed you (application password, not your login password)"><input type="password" className={inputCls} value={form.app_password} onChange={(e) => setForm({ ...form, app_password: e.target.value })} autoComplete="new-password" placeholder="xxxx xxxx xxxx xxxx xxxx xxxx" /></Field>
              <Button onClick={connect} disabled={busy || !form.site_url || !form.username || form.app_password.length < 8}>{busy ? "Testing…" : "Test and connect"}</Button>
              <ErrorText error={error || st.error} />
              {/Helper plugin/i.test(error || "") && <HelperPlugin login />}
              <details className="text-xs text-slate-600">
                <summary className="cursor-pointer font-medium text-slate-700">Connection problems?</summary>
                <ul className="mt-1 list-disc space-y-1 pl-5">
                  <li><b>&quot;did not receive the login&quot;</b>: the web server removes the Authorization header. Easiest fix: install the One-Stop SEO Helper plugin below (version 1.1 or newer passes the login on), then connect again. Or add <code className="rounded bg-slate-100 px-1">SetEnvIf Authorization &quot;(.*)&quot; HTTP_AUTHORIZATION=$1</code> to the site&apos;s <code>.htaccess</code> (above the WordPress block), or ask the host to pass it to PHP.</li>
                  <li><b>&quot;refused&quot;</b>: the username or password is wrong, or you used your normal login password (WordPress never accepts that from an app). Click <i>Log in with WordPress</i> and paste the password WordPress shows. Or make one yourself: log in to WordPress, open <b>Users → Profile</b>, scroll to <b>Application Passwords</b>, type <i>One-Stop SEO</i>, click <i>Add</i>, and paste the password it shows (spaces are fine).</li>
                  <li><b>&quot;Could not find the WordPress REST API&quot;</b>: enter the site&apos;s home address (Settings → General → Site Address). Plain permalinks, www or not, and WordPress in a sub-folder are all handled. Test it by opening <code className="rounded bg-slate-100 px-1">your-site/?rest_route=/</code> in a browser: it should show JSON text. If it does not, a security plugin (Wordfence, Solid Security, &quot;Disable REST API&quot;) has turned the API off: allow it for logged-in users.</li>
                  <li>The site must use <b>https://</b>: application passwords are never sent over plain http.</li>
                </ul>
                <HelperPlugin />
              </details>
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

/** Optional companion plugin: makes SEO meta writable through the REST API (only for users who may edit the page). */
function HelperPlugin({ login = false }: { login?: boolean }) {
  const [err, setErr] = useState("");
  async function get() {
    setErr("");
    try {
      const b = await api.blob("/api/integrations/wordpress/helper-plugin.zip");
      const a = document.createElement("a"); a.href = URL.createObjectURL(b); a.download = "onestop-seo-helper.zip"; a.click();
    } catch (e) { setErr(e instanceof Error ? e.message : "Download failed"); }
  }
  if (login) return (
    <div className="rounded-md border border-amber-300 bg-amber-50 p-2 text-xs text-slate-700">
      <b className="text-slate-900">Fix in 3 steps, no file editing:</b>
      <ol className="mt-1 list-decimal space-y-0.5 pl-5">
        <li><button onClick={get} className="font-medium text-blue-700 hover:underline">Download onestop-seo-helper.zip</button></li>
        <li>In WordPress: Plugins → Add New → Upload Plugin → choose the zip → Install → Activate. (Already installed? Delete the old copy and upload this one.)</li>
        <li>Come back here and click <i>Test and connect</i> again.</li>
      </ol>
      <ErrorText error={err} />
    </div>
  );
  return (
    <div className="mt-2 rounded-md border border-slate-200 bg-slate-50 p-2 text-xs text-slate-600">
      <b className="text-slate-800">Optional: One-Stop SEO Helper plugin.</b> Yoast SEO and Rank Math don&apos;t let other tools save meta descriptions,
      so those fixes otherwise stay manual. The plugin (one small, readable PHP file) allows it only for users who may edit that page, and adds a
      status check for the login header. It sends no data anywhere. Install: Plugins → Add New → Upload Plugin.
      <div className="mt-1"><button onClick={get} className="font-medium text-blue-700 hover:underline">Download onestop-seo-helper.zip</button></div>
      <ErrorText error={err} />
    </div>
  );
}
