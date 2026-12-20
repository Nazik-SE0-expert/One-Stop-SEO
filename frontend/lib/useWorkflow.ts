"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { api, Task } from "./api";

const DONE = ["completed", "failed", "awaiting_approval"];

/** Starts orchestrator workflows and polls until they finish. */
export function useWorkflow(projectId: number, onFinished?: (t: Task) => void) {
  const [running, setRunning] = useState<Task | null>(null);
  const [steps, setSteps] = useState<Task[]>([]);  // the running workflow's agent steps
  const [last, setLast] = useState<Task | null>(null);
  const [error, setError] = useState("");
  const [notes, setNotes] = useState<StepNotes>({ failed: [], skipped: [] });
  const timer = useRef<ReturnType<typeof setInterval> | null>(null);
  const finishedRef = useRef(onFinished);
  useEffect(() => {
    finishedRef.current = onFinished;
  });

  useEffect(() => () => { if (timer.current) clearInterval(timer.current); }, []);

  const start = useCallback(async (workflow: string, inputs: Record<string, unknown> = {}) => {
    setError("");
    setNotes({ failed: [], skipped: [] });
    try {
      const task = await api.post<Task>(`/api/projects/${projectId}/workflows`, { workflow, inputs });
      setRunning(task);
      setSteps([]);
      if (timer.current) clearInterval(timer.current);
      timer.current = setInterval(async () => {
        const tasks = await api.get<Task[]>(`/api/projects/${projectId}/tasks`);
        const t = tasks.find((x) => x.id === task.id);
        if (!t) return;
        setRunning(t);
        setSteps(tasks.filter((x) => x.parent_id === task.id).sort((a, b) => a.id - b.id));
        if (DONE.includes(t.status)) {
          if (timer.current) clearInterval(timer.current);
          setRunning(null);
          setLast(t);
          setNotes(stepNotes(tasks, t.id));
          finishedRef.current?.(t);
        }
      }, 1500);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Could not start");
    }
  }, [projectId]);

  return { start, running, steps, last, error, notes, busy: running !== null };
}

export type StepNotes = { failed: string[]; skipped: string[] };

/** What each step of a finished run said: the real reason a step failed, and why a step was skipped. */
export function stepNotes(tasks: Task[], workflowId: number): StepNotes {
  const steps = tasks.filter((x) => x.parent_id === workflowId && x.error);
  const clean = (e: string) => e.replace(/^\w+(Error|Exception): /, "").replace(/^Skipped: /, "");
  return {
    failed: steps.filter((x) => x.status === "failed").map((x) => `${x.agent_name}: ${clean(x.error)}`),
    skipped: steps.filter((x) => x.status !== "failed" && x.error.startsWith("Skipped:") && !/Nothing new to validate/.test(x.error))
      .map((x) => `${x.agent_name}: ${clean(x.error)}`),
  };
}
