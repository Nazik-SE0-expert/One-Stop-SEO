"use client";

import { useState } from "react";
import { Project } from "@/lib/api";
import { Card } from "@/components/ui";
import { Icons, ToolPage } from "@/components/insights/shared";
import { RunWorkflow } from "@/components/tabs/common";
import { ApprovalsTab } from "@/components/tabs/ControlTabs";

function OnPage({ project }: { project: Project }) {
  const [target, setTarget] = useState<"external" | "generated">(project.website_url ? "external" : "generated");
  const [key, setKey] = useState(0);
  return (
    <div className="space-y-5">
      <Card title="Propose on-page improvements">
        <p className="mb-3 text-sm text-slate-600">The On-Page SEO Agent reads your pages and proposes better <b>titles</b>, <b>meta descriptions</b> and <b>H1 headings</b>, each with the current value, the proposed value and the reason. Nothing changes until you approve it below.</p>
        <div className="mb-4 grid gap-2 sm:grid-cols-2">
          {([["external", "My live website", project.website_url || "add a website URL to the project first"],
            ["generated", "Website built in this tool", "pages created by the Website Design agent"]] as const).map(([k, l, d]) => (
            <label key={k} className={`flex cursor-pointer items-start gap-2 rounded-lg border p-3 text-sm ${target === k ? "border-blue-600 bg-blue-50" : "border-slate-200 hover:bg-slate-50"}`}>
              <input type="radio" name="op-target" className="mt-1" checked={target === k} onChange={() => setTarget(k)} />
              <span><b className="font-medium">{l}</b><span className="block text-xs text-slate-500">{d}</span></span>
            </label>))}
        </div>
        <RunWorkflow projectId={project.id} workflow="onpage_optimization" label="Propose on-page fixes"
          disabled={target === "external" && !project.website_url}
          inputs={() => ({ target })} onDone={() => setKey((k) => k + 1)} />
        <p className="mt-2 text-xs text-slate-500">Live website: approved changes are marked for you to apply in your CMS (no CMS connection yet). Built website: approved changes are applied, validated and can be rolled back.</p>
      </Card>
      <h2 className="text-lg font-semibold text-slate-900">Proposed changes</h2>
      <ApprovalsTab key={key} project={project} actions={["update_external_page", "update_page_field"]} />
    </div>
  );
}

export default function OnPagePage() {
  return (
    <ToolPage title="On-page SEO" icon={Icons.report} subtitle="Better titles, meta descriptions and headings for your pages, applied only after your approval.">
      {(p) => <OnPage project={p} />}
    </ToolPage>
  );
}
