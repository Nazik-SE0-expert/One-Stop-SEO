"use client";

import { useCallback, useEffect, useState } from "react";
import { api } from "@/lib/api";
import { Shell } from "@/components/ui";
import { ContentPanel, FindingsPanel, HealthPanel, Loading, Note, OverviewPanel } from "./Panels";
import { ChatPanel, CompetitorsPanel, ReportsPanel, ResearchPanel, SettingsPanel } from "./Panels2";
import type { Overview } from "./types";

const TABS: [string, string][] = [
  ["overview", "Overview"], ["alerts", "Live alerts"], ["updates", "Updates"], ["recommendations", "Recommendations"],
  ["competitors", "Competitors"], ["health", "Tool health"], ["content", "Content quality"], ["research", "Research center"],
  ["reports", "Reports"], ["chat", "CEO Chat"], ["settings", "Settings"],
];

export default function CeoCenter() {
  const [allowed, setAllowed] = useState<boolean | null>(null);
  const [o, setO] = useState<Overview | null>(null);
  const [err, setErr] = useState("");
  const [tab, setTab] = useState("overview");

  const [liveErr, setLiveErr] = useState("");  // a failed refresh while data is already shown
  const checkAccess = useCallback(() => {
    const t = new URLSearchParams(window.location.search).get("tab");
    return api.get<{ allowed: boolean }>("/api/ceo/access").then((a) => {
      setErr("");
      setAllowed(a.allowed);
      if (t && TABS.some(([k]) => k === t)) setTab(t);
    }).catch((e) => setErr((e as Error).message));
  }, []);
  useEffect(() => { checkAccess(); }, [checkAccess]);
  useEffect(() => {
    if (!allowed) return;
    const load = () => api.get<Overview>("/api/ceo/overview")
      .then((d) => { setO(d); setLiveErr(""); })
      .catch((e) => setLiveErr((e as Error).message));
    load();
    const id = setInterval(load, 60000);  // live status and alert counts
    return () => clearInterval(id);
  }, [allowed]);

  function open(k: string) {
    setTab(k);
    window.history.replaceState(null, "", k === "overview" ? "/ceo" : `/ceo?tab=${k}`);
  }
  const badge = (k: string) => k === "alerts" && o?.critical ? o.critical : k === "recommendations" && o?.pending_recommendations ? o.pending_recommendations : 0;

  return (
    <Shell>
      <header className="mb-5 flex flex-wrap items-center gap-3 anim-in">
        <div className="grid h-11 w-11 shrink-0 place-items-center rounded-xl bg-gradient-to-br from-violet-600 to-sky-500 text-white shadow-lg shadow-violet-500/20">
          <svg viewBox="0 0 24 24" className="h-6 w-6" fill="none" stroke="currentColor" strokeWidth="1.8" aria-hidden><path d="M12 3l2.5 5 5.5.8-4 3.9.9 5.5L12 15.6 7.1 18.2 8 12.7 4 8.8l5.5-.8z" /></svg>
        </div>
        <div className="min-w-0 flex-1">
          <h1 className="text-2xl font-bold tracking-tight text-slate-900">AI SEO CEO Command Center</h1>
          <p className="text-sm text-slate-600">Research, monitoring and advice. It never changes your SEO tool, website or content: you decide and implement.</p>
        </div>
      </header>
      {liveErr && o && <p role="status" className="mb-3 rounded-lg border border-amber-200 bg-amber-50 px-3 py-2 text-sm text-amber-900">Live update failed ({liveErr}). Showing the last data; retrying every minute.</p>}
      {err ? <Loading err={err} retry={checkAccess} />
        : allowed === null ? <Loading />
          : !allowed ? <Note>The Command Center is for the platform owner. Add your account&apos;s email to <code>CEO_ADMIN_EMAILS</code> in backend/.env and restart the backend.</Note>
            : (
              <>
                <nav aria-label="Command Center sections" className="-mx-4 mb-5 overflow-x-auto border-b border-slate-200 px-4 sm:mx-0 sm:px-0">
                  <div className="flex min-w-max gap-1">{TABS.map(([k, l]) => (
                    <button key={k} onClick={() => open(k)} aria-current={tab === k ? "page" : undefined}
                      className={`-mb-px flex shrink-0 items-center gap-1.5 border-b-2 px-3 py-2.5 text-sm font-medium ${tab === k ? "border-violet-600 text-violet-700" : "border-transparent text-slate-600 hover:text-slate-900"}`}>
                      {l}{badge(k) > 0 && <span className="rounded-full bg-red-600 px-1.5 text-[11px] font-semibold text-white">{badge(k)}</span>}
                    </button>))}</div>
                </nav>
                <div key={tab} className="anim-page">
                  {tab === "overview" && (o ? <OverviewPanel o={o} onOpen={open} /> : <Loading err={liveErr} />)}
                  {tab === "alerts" && <FindingsPanel view="alerts" intro="Critical (P0) and high (P1) findings: serious failures, major quality problems and important Google updates." />}
                  {tab === "updates" && <FindingsPanel view="updates" intro="Everything the CEO found, newest first, with sources and recommendations." />}
                  {tab === "recommendations" && <FindingsPanel view="recommendations" intro="Suggested improvements with evidence, priority, confidence and how to verify them. Accept, defer or reject: the decision is recorded; the change is yours to make." />}
                  {tab === "competitors" && <CompetitorsPanel />}
                  {tab === "health" && <HealthPanel />}
                  {tab === "content" && <ContentPanel />}
                  {tab === "research" && <ResearchPanel />}
                  {tab === "reports" && <ReportsPanel />}
                  {tab === "chat" && <ChatPanel />}
                  {tab === "settings" && <SettingsPanel />}
                </div>
              </>)}
    </Shell>
  );
}
