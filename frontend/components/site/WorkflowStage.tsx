"use client";

import { useEffect, useState } from "react";
import { createPortal } from "react-dom";
import type { Task } from "@/lib/api";
import { BULB_COLORS } from "./Lights";
import { StageStep, WorkingStage } from "./WorkingStage";

/**
 * While a workflow runs, the page's other content is covered by the "system working" stage, so only the run is in
 * view: its name, the steps in order and the step being worked on. "Keep working in the background" shrinks it to a
 * small live badge; the run itself is unaffected either way. Steps come from the agent's reported plan or, for
 * multi-agent workflows, from the workflow's real agent steps.
 */
const NAMES: Record<string, string> = {
  keyword_explorer: "Keyword research", keyword_research: "Keyword research", local_keyword_research: "Local keyword research",
  local_seo: "Local SEO analysis", competitor_analysis: "Competitor analysis", competitor_gap: "Competitor gap analysis",
  rank_grid: "Local rank grid scan", geo_analysis: "AI search visibility check", existing_site_seo: "Complete SEO analysis",
  new_website: "New website SEO plan", onpage_optimization: "On-page optimisation", content_brief: "Content brief",
  backlink_research: "Backlink research", design_suggestions: "Design suggestions", lead_discovery: "Lead discovery",
  monitoring: "Monitoring check", roadmap: "SEO strategy", wordpress_fixes: "WordPress fixes",
};

function subjectOf(t: Task): string {
  const i = t.input || {};
  const pick = (k: string) => (typeof i[k] === "string" ? (i[k] as string).trim() : "");
  const where = [pick("city"), Array.isArray(i.locations) ? (i.locations as string[]).join(", ") : "", pick("country")].filter(Boolean)[0];
  const what = pick("seed") || pick("keyword") || pick("category") || pick("url") || pick("domain");
  return [what && `“${what}”`, where].filter(Boolean).join(" · ");
}

export function stageSteps(t: Task, children: Task[]): StageStep[] {
  if (children.length > 1)
    return children.map((c) => ({ key: String(c.id), label: c.agent_name,
      status: c.status === "completed" ? "ok" : c.status === "queued" ? "waiting" : c.status === "running" ? "running" : c.status }));
  const plan = t.live?.plan;
  if (plan?.length) {
    const at = Math.max(0, plan.findIndex((p) => p.key === t.live?.step));
    return plan.map((p, i) => ({ key: p.key, label: p.label, status: i < at ? "ok" : i === at ? "running" : "waiting" }));
  }
  const agent = children[0]?.agent_name;
  return [
    { key: "start", label: "Starting the agents", status: t.status === "queued" ? "running" : "ok" },
    { key: "work", label: agent ? `${agent} at work` : "Working on it", status: t.status === "queued" ? "waiting" : "running" },
  ];
}

export function WorkflowStage({ task, steps: children, fallbackTitle }: { task: Task; steps: Task[]; fallbackTitle: string }) {
  const [small, setSmall] = useState(false);
  const [mounted, setMounted] = useState(false);
  useEffect(() => { Promise.resolve().then(() => setMounted(true)); }, []);
  const steps = stageSteps(task, children);
  const name = NAMES[task.task_type] || fallbackTitle;
  const done = steps.filter((s) => s.status !== "waiting" && s.status !== "running").length;
  if (!mounted) return null;
  if (small)
    return createPortal(
      <button onClick={() => setSmall(false)} className="fixed bottom-5 right-5 z-[60] flex items-center gap-3 rounded-full bg-[#070b1a] px-4 py-2.5 text-sm text-white shadow-2xl ring-1 ring-white/15 transition hover:ring-white/30">
        <span className="flex gap-1">{BULB_COLORS.slice(0, 5).map((c, i) => (
          <span key={c} className="h-2 w-2 animate-pulse rounded-full" style={{ background: c, animationDelay: `${i * 150}ms` }} />))}</span>
        {name} · {done}/{steps.length}
        <span className="text-sky-300">Show</span>
      </button>, document.body);
  return createPortal(
    <div className="fixed inset-0 z-[60] overflow-y-auto bg-slate-950/55 p-3 backdrop-blur-md sm:p-6">
      <div className="mx-auto mt-[6vh] max-w-3xl" style={{ animation: "ws-in .4s cubic-bezier(.42,0,.58,1) both" }}>
        <WorkingStage title={`${name} in progress`} subject={subjectOf(task)} steps={steps} now={task.live?.stage}
          startedAt={task.started_at || task.created_at} onHide={() => setSmall(true)} />
      </div>
    </div>, document.body);
}
