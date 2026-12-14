"use client";

import Link from "next/link";
import { SystemStatus } from "@/lib/api";
import { Icons, ToolPage } from "@/components/insights/shared";
import { useData } from "@/components/tabs/common";
import { TOOLS, TOOL_GROUPS, toolHref } from "@/components/site/tools";

export default function ToolsPage() {
  const status = useData<SystemStatus & { research_sources?: Record<string, boolean> }>("/api/status");
  const ready = (needs?: "provider" | "llm") => !needs || !status.data ? true
    : needs === "provider" ? status.data.seo_provider.enabled : status.data.llm.enabled;
  return (
    <ToolPage title="SEO Tools" icon={Icons.tools} subtitle="Every tool and agent in one place. Each opens on the selected project.">
      {(p) => (
        <div className="space-y-6">
          {TOOL_GROUPS.map((g) => (
            <section key={g}>
              <h2 className="mb-2 text-xs font-semibold uppercase tracking-wider text-slate-500">{g}</h2>
              <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
                {TOOLS.filter((t) => t.group === g).map((t) => (
                  <Link key={t.name} href={toolHref(t, p.id)} className="group rounded-xl border border-slate-200 bg-white p-4 shadow-sm transition hover:-translate-y-0.5 hover:border-blue-400 hover:shadow-md">
                    <div className="flex items-center justify-between gap-2">
                      <b className="text-slate-900 group-hover:text-blue-700">{t.name}</b>
                      <span className="flex gap-1">
                        {t.badge && <span className="rounded-full bg-violet-100 px-2 text-[10px] font-semibold text-violet-700">{t.badge}</span>}
                        {!ready(t.needs) && <span className="rounded-full bg-amber-100 px-2 text-[10px] font-semibold text-amber-800" title="Add the API key in backend/.env">{t.needs === "provider" ? "needs DataForSEO" : "needs AI key"}</span>}
                      </span>
                    </div>
                    <p className="mt-1 text-sm text-slate-600">{t.desc}</p>
                    <span className="mt-2 inline-block text-xs font-medium text-blue-700">Open →</span>
                  </Link>
                ))}
              </div>
            </section>
          ))}
        </div>
      )}
    </ToolPage>
  );
}
