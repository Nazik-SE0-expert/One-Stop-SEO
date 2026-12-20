"use client";

import { useEffect, useState } from "react";
import { BulbString } from "./Lights";

/**
 * "The system is working" stage, shown while a research run is in progress: the steps of the run in order as a
 * lit pipeline (done steps light up, the current one pulses, a light travels towards the next), the step being
 * worked on right now, an elapsed clock and a string of lights. Every step and status comes from the server;
 * nothing here is estimated or timed to look busy.
 */
export type StageStep = { key: string; label: string; status: string };
// waiting | running | ok, or a finished-without-data state such as unavailable / skipped / failed

const FINISHED = (s: string) => s !== "waiting" && s !== "running";
// step colours: no red, so a finished step never looks like an error
const STEP_COLORS = ["#0ea5e9", "#a855f7", "#10b981", "#f59e0b", "#06b6d4", "#d946ef", "#3b82f6", "#84cc16", "#6366f1"];

function clock(ms: number) {
  const s = Math.max(0, Math.floor(ms / 1000));
  return `${Math.floor(s / 60)}:${String(s % 60).padStart(2, "0")}`;
}

function utc(iso: string) { return new Date(/[zZ]|[+-]\d\d:?\d\d$/.test(iso) ? iso : `${iso}Z`).getTime(); }

export function WorkingStage({ title, subject, steps, now, startedAt, onHide, hideLabel = "Keep working in the background", footnote }: {
  title: string; subject?: string; steps: StageStep[]; now?: string; startedAt?: string | null;
  onHide?: () => void; hideLabel?: string; footnote?: string;
}) {
  const [tick, setTick] = useState(0);
  useEffect(() => {
    const t = setInterval(() => setTick(Date.now()), 1000);
    return () => clearInterval(t);
  }, []);
  const done = steps.filter((s) => FINISHED(s.status)).length;
  const idx = steps.findIndex((s) => s.status === "running");
  const current = idx >= 0 ? steps[idx] : steps.find((s) => s.status === "waiting");
  const share = steps.length ? done / steps.length : 0;
  const elapsed = startedAt && tick ? clock(tick - utc(startedAt)) : null;

  return (
    <section className="ws-root relative overflow-hidden rounded-3xl bg-[#070b1a] p-5 text-slate-200 shadow-2xl ring-1 ring-white/10 sm:p-7"
      role="status" aria-live="polite">
      <style>{`
        .ws-orb{animation:ws-float 9s ease-in-out infinite}
        .ws-orb-2{animation-duration:12s;animation-direction:reverse}
        @keyframes ws-float{0%,100%{transform:translate(0,0)}50%{transform:translate(24px,-18px)}}
        .ws-shine{background:linear-gradient(90deg,#7dd3fc,#c4b5fd,#f0abfc,#7dd3fc);background-size:300% 100%;-webkit-background-clip:text;background-clip:text;color:transparent;animation:ws-shine 6s linear infinite}
        @keyframes ws-shine{to{background-position:300% 0}}
        .ws-spin{animation:ws-spin 1.4s linear infinite;transform-box:fill-box;transform-origin:center}
        @keyframes ws-spin{to{transform:rotate(360deg)}}
        .ws-ping{animation:ws-ping 1.8s cubic-bezier(0,0,.2,1) infinite;transform-box:fill-box;transform-origin:center}
        @keyframes ws-ping{0%{transform:scale(1);opacity:.7}100%{transform:scale(2.4);opacity:0}}
        .ws-dots::after{content:"";animation:ws-dots 1.5s steps(4) infinite}
        @keyframes ws-dots{0%{content:""}25%{content:"."}50%{content:".."}75%{content:"..."}}
        .ws-step{animation:ws-in .45s cubic-bezier(.42,0,.58,1) both}
        @keyframes ws-in{from{opacity:0;transform:translateY(6px)}to{opacity:1;transform:none}}
        @media (prefers-reduced-motion: reduce){.ws-orb,.ws-shine,.ws-spin,.ws-ping,.ws-step{animation:none}.ws-dots::after{content:"..."}}
      `}</style>
      <div className="pointer-events-none absolute inset-0">
        <div className="ws-orb absolute -left-24 -top-24 h-72 w-72 rounded-full bg-sky-600/25 blur-3xl" />
        <div className="ws-orb ws-orb-2 absolute -right-20 top-10 h-80 w-80 rounded-full bg-fuchsia-600/20 blur-3xl" />
        <div className="ws-orb absolute bottom-0 left-1/3 h-64 w-64 rounded-full bg-violet-600/20 blur-3xl" />
        <div className="absolute inset-0 bg-[radial-gradient(rgba(148,163,184,.08)_1px,transparent_1px)] [background-size:22px_22px]" />
      </div>

      <div className="relative">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <span className="inline-flex items-center gap-2 rounded-full border border-emerald-400/30 bg-emerald-400/10 px-3 py-1 text-[11px] font-semibold uppercase tracking-[.2em] text-emerald-200">
            <span className="relative flex h-2 w-2"><span className="absolute inline-flex h-full w-full animate-ping rounded-full bg-emerald-400 opacity-70" /><span className="relative inline-flex h-2 w-2 rounded-full bg-emerald-400" /></span>
            System working
          </span>
          <span className="text-sm tabular-nums text-slate-300">
            {steps.length > 0 && <>{done} of {steps.length} steps done</>}
            {elapsed && <span className="ml-3 rounded-md bg-white/5 px-2 py-0.5 text-slate-400">{elapsed}</span>}
          </span>
        </div>

        <h2 className="ws-shine mt-4 text-2xl font-semibold tracking-tight sm:text-3xl">{title}</h2>
        {subject && <p className="mt-1 truncate text-sm text-slate-400">{subject}</p>}

        {steps.length > 1 && <Pipeline steps={steps} />}

        <div className="mt-5 rounded-2xl border border-sky-400/20 bg-sky-400/[.07] px-4 py-3">
          <p className="text-[11px] font-semibold uppercase tracking-[.18em] text-sky-300/80">Now</p>
          <p className="ws-dots mt-0.5 text-base font-medium text-white">{now || current?.label || "Starting"}</p>
        </div>

        <ol className="mt-4 grid gap-2 sm:grid-cols-2">
          {steps.map((s, i) => {
            const c = STEP_COLORS[i % STEP_COLORS.length];
            const run = s.status === "running", ok = s.status === "ok", other = FINISHED(s.status) && !ok;
            return (
              <li key={s.key} className={`ws-step flex items-center gap-3 rounded-xl border px-3 py-2 text-sm transition ${run ? "border-white/20 bg-white/[.07] text-white" : ok ? "border-white/5 text-slate-300" : "border-white/5 text-slate-500"}`}
                style={{ animationDelay: `${i * 60}ms` }}>
                <span className="relative flex h-6 w-6 shrink-0 items-center justify-center rounded-full text-[11px] font-semibold"
                  style={{ background: ok ? `${c}33` : run ? "transparent" : "rgba(255,255,255,.05)", color: ok ? c : "#cbd5e1" }}>
                  {run && <span className="absolute inset-0 animate-spin rounded-full border-2 border-white/10" style={{ borderTopColor: c }} />}
                  {ok ? "✓" : run ? "" : other ? "–" : i + 1}
                </span>
                <span className="flex-1">{s.label}</span>
                {other && <span className="text-[10px] uppercase tracking-wide text-slate-500">{s.status.replace("_", " ")}</span>}
              </li>
            );
          })}
        </ol>

        <BulbString className="mt-5" dark lit={share} count={30} />

        <div className="mt-2 flex flex-wrap items-center justify-between gap-2 text-xs text-slate-500">
          <span>{footnote || "Live progress reported by the server: each step lights up when it really finishes."}</span>
          {onHide && <button onClick={onHide} className="rounded-lg border border-white/10 px-3 py-1.5 text-slate-300 transition hover:border-white/30 hover:text-white">{hideLabel}</button>}
        </div>
      </div>
    </section>
  );
}

/** The steps as lit stations on a track; a light travels from the current station towards the next one. */
function Pipeline({ steps }: { steps: StageStep[] }) {
  const n = steps.length, W = 1000, H = 70, pad = 28, gap = (W - 2 * pad) / (n - 1), y = 30;
  const xs = steps.map((_, i) => pad + i * gap);
  const doneUpTo = steps.reduce((m, s, i) => (FINISHED(s.status) ? i : m), -1);
  const run = steps.findIndex((s) => s.status === "running");
  const reach = Math.max(doneUpTo, run);
  return (
    <svg viewBox={`0 0 ${W} ${H}`} className="mt-5 block h-auto w-full" aria-hidden>
      <defs>
        <linearGradient id="ws-track" x1="0" x2="1">
          {STEP_COLORS.map((c, i) => <stop key={c} offset={i / (STEP_COLORS.length - 1)} stopColor={c} />)}
        </linearGradient>
        <filter id="ws-glow" filterUnits="userSpaceOnUse" x="0" y="0" width={W} height={H}>
          <feGaussianBlur stdDeviation="4" result="b" /><feMerge><feMergeNode in="b" /><feMergeNode in="SourceGraphic" /></feMerge>
        </filter>
      </defs>
      <line x1={xs[0]} x2={xs[n - 1]} y1={y} y2={y} stroke="rgba(255,255,255,.1)" strokeWidth={4} strokeLinecap="round" />
      {reach > 0 && <line x1={xs[0]} x2={xs[reach]} y1={y} y2={y} stroke="url(#ws-track)" strokeWidth={4} strokeLinecap="round" filter="url(#ws-glow)"
        style={{ transition: "all .7s cubic-bezier(.42,0,.58,1)" }} />}
      {run >= 0 && run < n - 1 && (
        <circle r={5} cy={y} fill="#fff" filter="url(#ws-glow)">
          <animate attributeName="cx" from={xs[run]} to={xs[run + 1]} dur="1.6s" repeatCount="indefinite" calcMode="spline" keyTimes="0;1" keySplines="0.42 0 0.58 1" />
          <animate attributeName="opacity" values="0;1;1;0" dur="1.6s" repeatCount="indefinite" />
        </circle>
      )}
      {steps.map((s, i) => {
        const c = STEP_COLORS[i % STEP_COLORS.length];
        const isRun = s.status === "running", fin = FINISHED(s.status);
        return (
          <g key={s.key}>
            {isRun && <circle className="ws-ping" cx={xs[i]} cy={y} r={10} fill={c} />}
            <circle cx={xs[i]} cy={y} r={isRun ? 11 : 9} fill={fin ? c : "#0b1224"} stroke={fin || isRun ? c : "rgba(255,255,255,.2)"} strokeWidth={2.5}
              filter={fin || isRun ? "url(#ws-glow)" : undefined} opacity={fin && s.status !== "ok" ? 0.45 : 1} />
            {isRun && <circle className="ws-spin" cx={xs[i]} cy={y} r={16} fill="none" stroke={c} strokeWidth={2} strokeDasharray="10 8" />}
            {s.status === "ok" && <path d={`M${xs[i] - 4},${y} l3,3 l5,-6`} fill="none" stroke="#fff" strokeWidth={2} strokeLinecap="round" strokeLinejoin="round" />}
            <text x={xs[i]} y={y + 34} textAnchor="middle" fontSize={13} fill={isRun ? "#fff" : fin ? "#94a3b8" : "#475569"}>{i + 1}</text>
          </g>
        );
      })}
    </svg>
  );
}
