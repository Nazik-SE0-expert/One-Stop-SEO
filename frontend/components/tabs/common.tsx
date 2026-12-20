"use client";

import { useCallback, useEffect, useState } from "react";
import { api, Task } from "@/lib/api";
import { onDataChange } from "@/lib/sync";
import { useWorkflow } from "@/lib/useWorkflow";
import { Button, ErrorText, Pill } from "../ui";
import { WorkflowStage } from "../site/WorkflowStage";

/** Loads a JSON endpoint and exposes a reload function. */
export function useData<T>(path: string) {
  const [data, setData] = useState<T | null>(null);
  const [error, setError] = useState("");
  const reload = useCallback(() => {
    api.get<T>(path).then((d) => { setData(d); setError(""); })
      .catch((e) => setError(e instanceof Error ? e.message : "Load failed"));
  }, [path]);
  useEffect(() => { reload(); }, [reload]);
  useEffect(() => onDataChange(reload), [reload]); // live sync: other sections, tabs and background jobs
  return { data, error, reload };
}

/** Button that runs a workflow, shows live status, and reports the outcome. */
export function RunWorkflow({
  projectId, workflow, label, inputs, onDone, disabled, big,
}: {
  projectId: number; workflow: string; label: string; inputs?: () => Record<string, unknown>;
  onDone?: (t: Task) => void; disabled?: boolean; big?: boolean;
}) {
  const wf = useWorkflow(projectId, onDone);
  return (
    <div className="space-y-2">
      <div className="flex flex-wrap items-center gap-3">
        {big ? (
          <button disabled={wf.busy || disabled} onClick={() => wf.start(workflow, inputs ? inputs() : {})}
            className="w-full rounded-lg bg-slate-900 px-4 py-3 text-sm font-semibold text-white hover:bg-black disabled:cursor-not-allowed disabled:opacity-50">
            {wf.busy ? "Running..." : label}</button>
        ) : (
          <Button disabled={wf.busy || disabled} onClick={() => wf.start(workflow, inputs ? inputs() : {})}>
            {wf.busy ? "Running..." : label}
          </Button>)}
        {wf.running && <span className="text-sm text-slate-600"><Pill value={wf.running.status} /> agents are working; this can take a minute.</span>}
        {wf.running && <WorkflowStage task={wf.running} steps={wf.steps} fallbackTitle={label} />}
        {wf.last && !wf.running && (
          <span className="text-sm text-slate-600">
            Last run: <Pill value={wf.last.status} />
            {wf.last.status === "awaiting_approval" && " Review the proposals in the Approvals tab."}
          </span>
        )}
      </div>
      <ErrorText error={wf.error} />
      {!wf.running && wf.notes.failed.map((n) => <ErrorText key={n} error={n} />)}
      {!wf.running && wf.last?.error && !wf.notes.failed.length && <ErrorText error={wf.last.error + " See the Tasks tab for details."} />}
      {!wf.running && wf.notes.skipped.map((n) => <p key={n} className="rounded-md bg-slate-50 px-3 py-2 text-sm text-slate-600">Not run: {n}</p>)}
    </div>
  );
}

export function Unavailable() {
  return <span className="text-xs italic text-slate-400" title="No data source returned this metric">unavailable</span>;
}

export function lines(s: string): string[] {
  return s.split(/[\n,]/).map((x) => x.trim()).filter(Boolean);
}

export function fmtDate(s: string | null | undefined) {
  // the API stores UTC without a zone suffix; without "Z" the browser would read it as local time
  return s ? new Date(/[zZ]|[+-]\d\d:?\d\d$/.test(s) ? s : `${s}Z`).toLocaleString() : "";
}
