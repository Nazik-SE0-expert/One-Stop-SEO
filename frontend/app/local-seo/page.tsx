"use client";

import { useState } from "react";
import LocalAuditStudio from "@/components/local/LocalAuditStudio";
import LocalSeoAudit from "@/components/tabs/LocalSeoAudit";
import { Icons, ToolPage } from "@/components/insights/shared";
import { Shell } from "@/components/ui";

function ViewSwitch({ view, set }: { view: "audit" | "project"; set: (v: "audit" | "project") => void }) {
  return (
    <div className="mb-4 ml-12 inline-flex rounded-xl border border-slate-200 bg-white/70 p-1 text-sm shadow-sm backdrop-blur lg:ml-0">
      {([["audit", "Live audit · any business"], ["project", "This project: NAP, schema & profile suggestions"]] as const).map(([k, l]) => (
        <button key={k} onClick={() => set(k)} className={`rounded-lg px-3 py-1.5 transition ${view === k ? "bg-slate-900 text-white" : "text-slate-600 hover:text-slate-900"}`}>{l}</button>
      ))}
    </div>
  );
}

export default function LocalSeoPage() {
  const [view, setView] = useState<"audit" | "project">("audit");
  if (view === "project")
    return (
      <ToolPage title="Local SEO Research" module="local_seo" icon={Icons.grid}
        subtitle="NAP consistency, LocalBusiness schema, location pages, nearby competitors from OpenStreetMap and a Google Business Profile checklist with suggestions you copy in yourself.">
        {(p) => <><ViewSwitch view={view} set={setView} /><LocalSeoAudit project={p} /></>}
      </ToolPage>
    );
  return <Shell><ViewSwitch view={view} set={setView} /><LocalAuditStudio /></Shell>;
}
