"use client";

import { useCallback, useEffect, useState } from "react";
import { api } from "@/lib/api";
import { when } from "@/components/research/Library";

type FieldInfo = { name: string; label: string; secret: boolean; help: string; set: boolean; from_env: boolean; value: string | null };
export type Conn = {
  provider: string; label: string; kind: "oauth" | "key" | "uses" | "none"; priority: string; used_for: string; free: string; docs: string;
  needs?: string[]; fields: FieldInfo[]; account: string; configured: boolean;
  test: { at: string | null; ok: boolean | null; error: string };
};
type Usage = { provider: string; day: string; calls: number; cached: number; errors: number; last_error: string };

const PRIORITY: Record<string, string> = { Essential: "bg-violet-100 text-violet-800", High: "bg-sky-100 text-sky-800", Later: "bg-slate-100 text-slate-600" };

/** Settings > Data connections: credentials per workspace (stored encrypted on the server, never shown again),
 * Google sign-in, connection tests, disconnect and usage. */
export default function DataConnections() {
  const [list, setList] = useState<Conn[] | null>(null);
  const [redirect, setRedirect] = useState("");
  const [usage, setUsage] = useState<Usage[]>([]);
  const [today, setToday] = useState("");
  const [error, setError] = useState("");
  const [banner, setBanner] = useState<{ ok: boolean; text: string } | null>(null);

  const load = useCallback(() => {
    api.get<{ providers: Conn[]; redirect_uri: string }>("/api/connections")
      .then((d) => { setList(d.providers); setRedirect(d.redirect_uri); })
      .catch((e) => setError((e as Error).message));
    api.get<Usage[]>("/api/connections/usage").then((u) => { setToday(new Date().toISOString().slice(0, 10)); setUsage(u); }).catch(() => setUsage([]));
  }, []);
  useEffect(() => {
    Promise.resolve().then(() => {
      load();
      const q = new URLSearchParams(window.location.search);
      const g = q.get("google");
      if (g === "connected") setBanner({ ok: true, text: `Google account connected${q.get("account") ? `: ${q.get("account")}` : ""}.` });
      else if (g === "denied") setBanner({ ok: false, text: "Google sign-in was cancelled." });
      else if (g === "error") setBanner({ ok: false, text: q.get("msg") || "Google sign-in failed." });
      if (g) window.history.replaceState(null, "", "/settings#connections");
    });
  }, [load]);

  const update = (c: Conn) => setList((l) => (l ?? []).map((x) => (x.provider === c.provider ? c : x)));
  const totals = (p: string) => usage.filter((u) => u.provider === p).reduce((a, u) => ({ calls: a.calls + u.calls, cached: a.cached + u.cached, errors: a.errors + u.errors, today: a.today + (u.day === today ? u.calls : 0) }), { calls: 0, cached: 0, errors: 0, today: 0 });

  return (
    <section id="connections" className="mb-6 scroll-mt-20 rounded-2xl border border-slate-200 bg-white p-5 shadow-sm anim-in anim-in-2">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <h2 className="text-lg font-semibold">Data connections</h2>
          <p className="max-w-3xl text-sm text-slate-600">Free official data sources for keyword research and audits. Keys and Google access are stored encrypted for this workspace
            and never shown again. A source that is not connected shows its data as <i>unavailable</i>; nothing is guessed in its place.</p>
        </div>
      </div>
      {banner && <p className={`mt-3 rounded-lg px-3 py-2 text-sm ${banner.ok ? "bg-green-50 text-green-800" : "bg-red-50 text-red-800"}`}>{banner.text}</p>}
      {error && <p className="mt-3 text-sm text-red-700">{error}</p>}
      {!list ? <div className="mt-4 space-y-2">{[0, 1, 2].map((i) => <div key={i} className="skeleton h-16" />)}</div> : (
        <div className="mt-4 space-y-3">
          {list.map((c) => <ConnRow key={c.provider} c={c} all={list} redirect={redirect} onChange={update} usage={totals(c.provider)} reload={load} />)}
        </div>)}
      <p className="mt-4 text-xs text-slate-500">Paid sources are never switched on by the app. Google Ads, Search Console, Bing Webmaster, PageSpeed Insights and Gemini all have free use;
        Google Ads needs your own Ads account and developer token, and Gemini&apos;s free tier has daily limits.</p>
    </section>
  );
}

function Status({ c }: { c: Conn }) {
  if (c.test.ok === false) return <span className="inline-flex items-center gap-1.5 text-sm text-red-700"><span className="h-2.5 w-2.5 rounded-full bg-red-500" />Failing</span>;
  if (c.configured && c.test.ok) return <span className="inline-flex items-center gap-1.5 text-sm text-green-700"><span className="h-2.5 w-2.5 rounded-full bg-green-500" />Connected</span>;
  if (c.configured) return <span className="inline-flex items-center gap-1.5 text-sm text-sky-700"><span className="h-2.5 w-2.5 rounded-full bg-sky-500" />Set up · not tested</span>;
  return <span className="inline-flex items-center gap-1.5 text-sm text-slate-500"><span className="h-2.5 w-2.5 rounded-full bg-slate-300" />Not connected</span>;
}

function ConnRow({ c, all, redirect, onChange, usage, reload }: {
  c: Conn; all: Conn[]; redirect: string; onChange: (c: Conn) => void; usage: { calls: number; cached: number; errors: number; today: number }; reload: () => void;
}) {
  const [open, setOpen] = useState(false);
  const [values, setValues] = useState<Record<string, string>>({});
  const [busy, setBusy] = useState("");
  const [msg, setMsg] = useState<{ ok: boolean; text: string } | null>(null);
  const google = all.find((x) => x.provider === "google");
  const needsGoogle = (c.needs ?? []).includes("google") && !google?.configured;

  async function act(name: string, f: () => Promise<void>) {
    setBusy(name); setMsg(null);
    try { await f(); } catch (e) { setMsg({ ok: false, text: (e as Error).message }); } finally { setBusy(""); }
  }
  const save = () => act("save", async () => {
    const body = Object.fromEntries(Object.entries(values).filter(([, v]) => v.trim() !== ""));
    if (!Object.keys(body).length) { setMsg({ ok: false, text: "Nothing to save: type a value first." }); return; }
    onChange(await api.put<Conn>(`/api/connections/${c.provider}`, { values: body }));
    setValues({}); setMsg({ ok: true, text: "Saved." });
  });
  const test = () => act("test", async () => {
    const r = await api.post<{ ok: boolean; message: string; info: Conn }>(`/api/connections/${c.provider}/test`);
    onChange(r.info); setMsg({ ok: r.ok, text: r.message });
  });
  const disconnect = () => act("disconnect", async () => {
    if (!confirm(`Disconnect ${c.label}? Its saved ${c.kind === "oauth" ? "Google access" : "key"} is removed from this workspace.`)) return;
    await api.del(`/api/connections/${c.provider}`); setMsg({ ok: true, text: "Disconnected." }); reload();
  });
  const signIn = () => act("google", async () => {
    const r = await api.post<{ url: string }>("/api/connections/google/start", { products: ["search_console", "google_ads"] });
    window.location.href = r.url;
  });
  const hasSaved = c.fields.some((f) => f.set && !f.from_env) || Boolean(c.account);

  return (
    <div className="rounded-xl border border-slate-200">
      <button onClick={() => setOpen(!open)} aria-expanded={open}
        className="grid w-full items-center gap-2 px-4 py-3 text-left sm:grid-cols-[minmax(0,1fr)_10rem_7rem_1.25rem]">
        <span className="min-w-0">
          <span className="flex flex-wrap items-center gap-2 font-medium text-slate-900">{c.label}
            <span className={`rounded px-1.5 py-0.5 text-[10px] font-semibold uppercase ${PRIORITY[c.priority] ?? PRIORITY.Later}`}>{c.priority}</span></span>
          <span className="mt-0.5 block text-xs text-slate-500">{c.used_for}</span>
        </span>
        <Status c={c} />
        <span className="text-xs text-slate-500">{usage.calls ? `${usage.today} today · ${usage.calls} in 30 d` : "No calls yet"}</span>
        <span className={`text-slate-400 transition ${open ? "rotate-180" : ""}`} aria-hidden>▾</span>
      </button>
      {open && (
        <div className="space-y-3 border-t border-slate-100 bg-slate-50/60 px-4 py-4 text-sm">
          <p className="text-slate-600"><b className="text-slate-800">Cost:</b> {c.free} <a className="text-violet-700 underline" href={c.docs} target="_blank" rel="noreferrer">Official docs</a></p>
          {c.account && <p className="text-slate-700">Signed in as <b>{c.account}</b></p>}
          {c.test.at && <p className={`text-xs ${c.test.ok ? "text-green-700" : "text-red-700"}`}>Last test {when(c.test.at)}: {c.test.ok ? "worked" : c.test.error}</p>}
          {needsGoogle && <p className="rounded-md bg-amber-50 px-3 py-2 text-amber-900">Connect the Google account first (above): this source uses your Google sign-in.</p>}
          {c.fields.length > 0 && (
            <div className="grid gap-3 md:grid-cols-2">
              {c.fields.map((f) => (
                <label key={f.name} className="block">
                  <span className="text-xs font-medium text-slate-700">{f.label}{f.set && <span className="ml-1 text-green-700">✓ {f.from_env ? "set on the server" : "saved"}</span>}</span>
                  <input type={f.secret ? "password" : "text"} autoComplete="off" value={values[f.name] ?? ""}
                    onChange={(e) => setValues({ ...values, [f.name]: e.target.value })}
                    placeholder={f.set ? (f.secret ? "•••••••• (type to replace)" : f.value ?? "set on the server") : ""}
                    className="mt-1 w-full rounded-md border border-slate-300 bg-white px-3 py-2 text-sm focus:border-violet-500 focus:outline-none focus:ring-2 focus:ring-violet-200" />
                  <span className="mt-0.5 block text-[11px] text-slate-500">{f.help}</span>
                </label>))}
            </div>)}
          {c.provider === "google" && (
            <p className="text-xs text-slate-600">In Google Cloud, add this exact address under <b>Authorised redirect URIs</b> of the OAuth client: <code className="select-all rounded bg-white px-1">{redirect}</code>.
              Enable the <b>Google Search Console API</b> and the <b>Google Ads API</b> in the same project. Sign-in happens on Google&apos;s own page; your password is never seen or stored.</p>)}
          {msg && <p className={`rounded-md px-3 py-2 ${msg.ok ? "bg-green-50 text-green-800" : "bg-red-50 text-red-800"}`}>{msg.text}</p>}
          <div className="flex flex-wrap gap-2">
            {c.fields.length > 0 && <button onClick={save} disabled={!!busy} className="rounded-lg bg-slate-900 px-3 py-1.5 font-medium text-white hover:bg-slate-700 disabled:opacity-50">{busy === "save" ? "Saving…" : "Save"}</button>}
            {c.provider === "google" && <button onClick={signIn} disabled={!!busy || !c.fields.every((f) => f.set)}
              title={c.fields.every((f) => f.set) ? "" : "Save the client ID and secret first"}
              className="rounded-lg bg-violet-600 px-3 py-1.5 font-medium text-white hover:bg-violet-700 disabled:opacity-50">{busy === "google" ? "Opening Google…" : c.account ? "Reconnect Google" : "Sign in with Google"}</button>}
            {c.kind !== "uses" && <button onClick={test} disabled={!!busy || (!c.configured && c.provider !== "pagespeed" && c.provider !== "trends")} className="rounded-lg border border-slate-300 bg-white px-3 py-1.5 font-medium hover:bg-slate-50 disabled:opacity-50">{busy === "test" ? "Testing…" : "Test connection"}</button>}
            {c.kind === "uses" && <button onClick={test} disabled={!!busy || !c.configured} className="rounded-lg border border-slate-300 bg-white px-3 py-1.5 font-medium hover:bg-slate-50 disabled:opacity-50">{busy === "test" ? "Testing…" : "Test connection"}</button>}
            {(hasSaved || c.configured) && c.kind !== "none" && c.provider !== "pagespeed" && <button onClick={disconnect} disabled={!!busy} className="rounded-lg border border-red-200 bg-white px-3 py-1.5 font-medium text-red-700 hover:bg-red-50 disabled:opacity-50">Disconnect</button>}
            {c.provider === "pagespeed" && hasSaved && <button onClick={disconnect} disabled={!!busy} className="rounded-lg border border-red-200 bg-white px-3 py-1.5 font-medium text-red-700 hover:bg-red-50 disabled:opacity-50">Remove key</button>}
          </div>
          {usage.calls > 0 && <p className="text-xs text-slate-500">Last 30 days: {usage.calls} calls, {usage.cached} answered from cache, {usage.errors} errors.</p>}
        </div>)}
    </div>
  );
}
