"use client";

import Link from "next/link";
import { useCallback, useEffect, useState } from "react";
import { api } from "@/lib/api";
import { Shell } from "@/components/ui";
import { when } from "@/components/research/Library";

type Check = { group: string; name: string; status: "ok" | "error" | "configured" | "not_configured"; detail: string; used_for: string; ms: number | null };

const DOT: Record<Check["status"], string> = { ok: "bg-green-500", error: "bg-red-500", configured: "bg-sky-500", not_configured: "bg-slate-300" };
const WORD: Record<Check["status"], string> = { ok: "Working", error: "Failing", configured: "Configured", not_configured: "Not set up" };

export default function SettingsPage() {
  const [data, setData] = useState<{ checked_at: string; checks: Check[]; note: string } | null>(null);
  const [busy, setBusy] = useState(false);
  const load = useCallback((refresh = false) => {
    setBusy(true);
    api.get<{ checked_at: string; checks: Check[]; note: string }>(`/api/status/live${refresh ? "?refresh=true" : ""}`)
      .then(setData).finally(() => setBusy(false));
  }, []);
  useEffect(() => { load(); }, [load]);
  const groups = data ? [...new Set(data.checks.map((c) => c.group))] : [];
  const count = (s: Check["status"]) => data?.checks.filter((c) => c.status === s).length ?? 0;

  return (
    <Shell>
      <header className="mb-6 anim-in">
        <h1 className="text-2xl font-bold tracking-tight">Settings & Integrations</h1>
        <p className="text-sm text-slate-600">What every data source is doing right now, and how to connect your website and Google account.</p>
      </header>

      <section className="mb-6 grid gap-3 sm:grid-cols-3 anim-in anim-in-1">
        <Link href="/wordpress" className="card-lift rounded-xl border border-slate-200 bg-white p-4">
          <div className="font-semibold">WordPress</div>
          <p className="mt-1 text-sm text-slate-600">Connect with an Application Password (never your login password) to apply approved fixes.</p>
          <span className="mt-2 inline-block text-sm font-medium text-violet-700">Manage connection →</span>
        </Link>
        <Link href="/gbp" className="card-lift rounded-xl border border-slate-200 bg-white p-4">
          <div className="font-semibold">Google (Business Profile, Search Console)</div>
          <p className="mt-1 text-sm text-slate-600">Official Google sign-in (OAuth). We never ask for your Google password.</p>
          <span className="mt-2 inline-block text-sm font-medium text-violet-700">Connect Google →</span>
        </Link>
        <Link href="/team" className="card-lift rounded-xl border border-slate-200 bg-white p-4">
          <div className="font-semibold">Team & clients</div>
          <p className="mt-1 text-sm text-slate-600">Workspaces, members and read-only client access.</p>
          <span className="mt-2 inline-block text-sm font-medium text-violet-700">Open →</span>
        </Link>
      </section>

      <section className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm anim-in anim-in-2">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <h2 className="text-lg font-semibold">System Status</h2>
            <p className="text-xs text-slate-500">{data ? `Checked ${when(data.checked_at)}. ${data.note}` : "Checking every source…"}</p>
          </div>
          <div className="flex items-center gap-3 text-sm">
            {data && <span className="text-slate-600"><b className="text-green-700">{count("ok")}</b> working · <b className="text-red-700">{count("error")}</b> failing · <b className="text-slate-500">{count("not_configured")}</b> not set up</span>}
            <button onClick={() => load(true)} disabled={busy} className="rounded-lg border border-slate-300 px-3 py-1.5 font-medium hover:bg-slate-50 disabled:opacity-50">
              {busy ? "Checking…" : "Check again"}</button>
          </div>
        </div>
        {!data ? <div className="mt-4 space-y-2">{[0, 1, 2, 3].map((i) => <div key={i} className="skeleton h-10" />)}</div> :
          groups.map((g) => (
            <div key={g} className="mt-5">
              <h3 className="mb-1 text-xs font-semibold uppercase tracking-wide text-slate-500">{g}</h3>
              <div className="divide-y divide-slate-100 rounded-xl border border-slate-100">
                {data.checks.filter((c) => c.group === g).map((c) => (
                  <div key={c.name} className="grid gap-1 px-3 py-2.5 text-sm sm:grid-cols-[minmax(0,1.2fr)_110px_minmax(0,2fr)]">
                    <div className="flex items-center gap-2 font-medium"><span className={`h-2.5 w-2.5 shrink-0 rounded-full ${DOT[c.status]}`} />{c.name}</div>
                    <div className="text-xs text-slate-600 sm:text-sm">{WORD[c.status]}{c.ms !== null ? ` · ${c.ms} ms` : ""}</div>
                    <div className="text-xs text-slate-600"><span className={c.status === "error" ? "text-red-700" : ""}>{c.detail}</span>
                      <span className="block text-slate-400">Used for: {c.used_for}</span></div>
                  </div>))}
              </div>
            </div>))}
        <p className="mt-5 rounded-lg bg-slate-50 p-3 text-xs text-slate-600">
          API keys live in <code>backend/.env</code> (copy <code>backend/.env.example</code>) and are never sent to the browser.
          Free options are listed in <code>docs/FREE_SERVICES.md</code>. Restart the backend after changing keys.</p>
      </section>
    </Shell>
  );
}
