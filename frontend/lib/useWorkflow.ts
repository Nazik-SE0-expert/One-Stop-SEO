"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { api, Task } from "./api";

const DONE = ["completed", "failed", "awaiting_approval"];

/** Starts orchestrator workflows and polls until they finish. */
export function useWorkflow(projectId: number, onFinished?: (t: Task) => void) {
  const [running, setRunning] = useState<Task | null>(null);
  const [last, setLast] = useState<Task | null>(null);
  const [error, setError] = useState("");
  const timer = useRef<ReturnType<typeof setInterval> | null>(null);
  const finishedRef = useRef(onFinished);
  useEffect(() => {
    finishedRef.current = onFinished;
  });

  useEffect(() => () => { if (timer.current) clearInterval(timer.current); }, []);

  const start = useCallback(async (workflow: string, inputs: Record<string, unknown> = {}) => {
    setError("");
    try {
      const task = await api.post<Task>(`/api/projects/${projectId}/workflows`, { workflow, inputs });
      setRunning(task);
      if (timer.current) clearInterval(timer.current);
      timer.current = setInterval(async () => {
        const tasks = await api.get<Task[]>(`/api/projects/${projectId}/tasks`);
        const t = tasks.find((x) => x.id === task.id);
        if (!t) return;
        setRunning(t);
        if (DONE.includes(t.status)) {
          if (timer.current) clearInterval(timer.current);
          setRunning(null);
          setLast(t);
          finishedRef.current?.(t);
        }
      }, 1500);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Could not start");
    }
  }, [projectId]);

  return { start, running, last, error, busy: running !== null };
}
