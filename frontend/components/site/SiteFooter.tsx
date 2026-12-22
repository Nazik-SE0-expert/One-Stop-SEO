"use client";

import Link from "next/link";
import { SyncIndicator } from "./LiveSync";
import { useEffect, useState } from "react";
import { API_URL } from "@/lib/api";
import { AGENT_GROUPS, AGENTS } from "./agents";
import { Logo, useSession } from "./SiteHeader";

type Status = {
  llm: { enabled: boolean; model: string };
  seo_provider: { enabled: boolean };
  email_sending: { enabled: boolean };
  pagespeed?: { enabled: boolean };
  monitor_scheduler?: { enabled: boolean };
  audit_checks?: number;
};

/** Live integration status from the backend (/api/status), so nothing on this bar is made up. */
export function StatusBar({ light = false }: { light?: boolean }) {
  const [status, setStatus] = useState<Status | null>(null);
  const [down, setDown] = useState(false);
  useEffect(() => {
    fetch(`${API_URL}/api/status`).then((r) => (r.ok ? r.json() : Promise.reject()))
      .then(setStatus).catch(() => setDown(true));
  }, []);
  const item = (on: boolean, text: string) => (
    <span key={text} className="flex items-center gap-1.5">
      <span className={`h-2 w-2 rounded-full ${on ? "bg-emerald-400 shadow-[0_0_8px_#34d399]" : "bg-slate-500"}`} />
      {text}
    </span>
  );
  return (
    <div className={`flex flex-wrap items-center gap-x-5 gap-y-2 text-xs ${light ? "text-slate-500" : "text-slate-400"}`}>
      {down ? item(false, "One-Stop SEO can't be reached right now. Please try again in a moment.")
        : !status ? null
        : [<span key="tech" className="tech flex flex-wrap items-center gap-x-5 gap-y-2">{[
            item(true, "Backend online"),
            <SyncIndicator key="sync" />,
            item(status.llm.enabled, status.llm.enabled ? `AI agents: ${status.llm.model}` : "AI agents: no model key configured"),
            item(status.seo_provider.enabled, status.seo_provider.enabled ? "Keyword data: DataForSEO" : "Keyword data: provider not configured"),
            item(status.email_sending.enabled, status.email_sending.enabled ? "Email sending: SMTP" : "Email sending: not configured"),
            item(Boolean(status.monitor_scheduler?.enabled), status.monitor_scheduler?.enabled ? "Monitoring scheduler: on" : "Monitoring scheduler: off"),
            ...(status.audit_checks ? [item(true, `Audit: ${status.audit_checks} checks`)] : []),
          ]}</span>]}
    </div>
  );
}

const LABELS = [
  ["Checked live", "Checked directly on the website", "bg-emerald-400"],
  ["Market data", "From search and map data", "bg-sky-400"],
  ["AI-written", "Written by AI from your facts", "bg-violet-400"],
  ["Estimate", "Scored with our rules", "bg-amber-400"],
] as const;

export default function SiteFooter() {
  const { signedIn } = useSession();
  return (
    <footer className="border-t border-white/10 bg-slate-950 text-slate-300">
      <div className="mx-auto max-w-7xl px-4 py-12 sm:px-6">
        <div className="grid gap-10 lg:grid-cols-[1.2fr_3fr]">
          {/* brand */}
          <div>
            <Link href="/" className="flex items-center gap-2.5">
              <Logo />
              <span className="text-lg font-extrabold tracking-wide text-white">ONE-STOP SEO</span>
            </Link>
            <p className="mt-3 max-w-xs text-sm text-slate-400">
              Website creation, SEO and consent-based marketing by a team of AI agents, with a human approving every change and every message.
            </p>
            <div className="mt-5 space-y-1.5">
              <p className="text-[11px] font-bold tracking-widest text-slate-500 uppercase">Data labels</p>
              {LABELS.map(([name, text, dot]) => (
                <p key={name} className="flex items-center gap-2 text-xs text-slate-400">
                  <span className={`h-2 w-2 rounded-full ${dot}`} /><b className="text-slate-300">{name}</b> {text}
                </p>
              ))}
            </div>
          </div>

          {/* agents by group + platform links */}
          <div className="grid gap-8 sm:grid-cols-3 lg:grid-cols-5">
            {AGENT_GROUPS.filter((g) => g !== "Orchestration").map((g) => (
              <div key={g}>
                <p className="mb-3 text-[11px] font-bold tracking-widest text-slate-500 uppercase">{g}</p>
                <ul className="space-y-2 text-sm">
                  {AGENTS.filter((a) => a.group === g || (g === "Build" && a.group === "Orchestration")).map((a) => (
                    <li key={a.slug}>
                      <Link href={`/#agent-${a.slug}`} className="text-slate-400 hover:text-white">
                        {a.name.replace(/ Agent$/, "")}
                      </Link>
                    </li>
                  ))}
                </ul>
              </div>
            ))}
            <div>
              <p className="mb-3 text-[11px] font-bold tracking-widest text-slate-500 uppercase">Platform</p>
              <ul className="space-y-2 text-sm">
                {(signedIn
                  ? [["/dashboard", "Dashboard"], ["/keywords", "Keyword Research"], ["/competitors", "Competitor Analysis"],
                    ["/local-grid", "Local Rank Grid"], ["/tools", "All SEO tools"], ["/reports", "Reports"], ["/projects/new", "Start a project"]]
                  : [["/register", "Create an account"], ["/login", "Sign in"]]
                ).map(([href, label]) => (
                  <li key={href}><Link href={href} className="text-slate-400 hover:text-white">{label}</Link></li>
                ))}
                <li><Link href="/#pipeline" className="text-slate-400 hover:text-white">How it works</Link></li>
                <li><Link href="/#safeguards" className="text-slate-400 hover:text-white">Safeguards</Link></li>
                <li className="tech"><a href={`${API_URL}/docs`} target="_blank" rel="noreferrer" className="text-slate-400 hover:text-white">API documentation</a></li>
              </ul>
            </div>
          </div>
        </div>

        <div className="mt-10 grid gap-4 border-t border-white/10 pt-6">
          <StatusBar />
          <div className="flex flex-wrap items-center justify-between gap-3 text-xs text-slate-500">
            <p>© 2026 One-Stop SEO · Final Year Project (BS-IT)</p>
            <p>No ranking guarantees · No invented metrics · Nothing is published or sent without your approval</p>
          </div>
        </div>
      </div>
    </footer>
  );
}
