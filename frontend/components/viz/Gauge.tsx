"use client";

import { useEffect, useRef, useState } from "react";

/** Animated number: counts from the previous value to the new one (real values only; null shows a dash). */
export function CountUp({ value, ms = 700 }: { value: number | null | undefined; ms?: number }) {
  const [shown, setShown] = useState<number | null>(value ?? null);
  const from = useRef<number | null>(value ?? null);
  useEffect(() => {
    if (value === null || value === undefined) return;
    const reduce = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    const start = from.current ?? 0;
    const dur = reduce || start === value ? 0 : ms;
    const t0 = performance.now();
    let raf = 0;
    const tick = (t: number) => {
      const k = dur ? Math.min(1, (t - t0) / dur) : 1;
      const v = Math.round(start + (value - start) * (1 - Math.pow(1 - k, 3)));
      from.current = v;
      setShown(v);
      if (k < 1) raf = requestAnimationFrame(tick);
    };
    raf = requestAnimationFrame(tick);
    return () => cancelAnimationFrame(raf);
  }, [value, ms]);
  return <>{value === null || value === undefined ? "—" : (shown ?? value).toLocaleString()}</>;
}

export function scoreColor(v: number | null | undefined) {
  if (v === null || v === undefined) return "#94a3b8";
  return v >= 70 ? "#16a34a" : v >= 45 ? "#d97706" : "#dc2626";
}

/** Circular 0-100 gauge that fills smoothly. Optional marker for a target (e.g. competitor average + 5). */
export function Gauge({ value, size = 120, label, marker, markerLabel }: {
  value: number | null | undefined; size?: number; label?: string; marker?: number | null; markerLabel?: string;
}) {
  const r = size / 2 - 9, c = 2 * Math.PI * r;
  const v = value ?? 0;
  const angle = (m: number) => (m / 100) * 2 * Math.PI - Math.PI / 2;
  return (
    <div className="relative inline-grid place-items-center" style={{ width: size, height: size }}>
      <svg width={size} height={size} className="-rotate-0">
        <circle cx={size / 2} cy={size / 2} r={r} fill="none" stroke="#e2e8f0" strokeWidth="9" />
        <circle cx={size / 2} cy={size / 2} r={r} fill="none" stroke={scoreColor(value)} strokeWidth="9" strokeLinecap="round"
          strokeDasharray={c} strokeDashoffset={c * (1 - v / 100)} transform={`rotate(-90 ${size / 2} ${size / 2})`}
          style={{ transition: "stroke-dashoffset .9s cubic-bezier(.2,.7,.2,1), stroke .4s" }} />
        {marker !== null && marker !== undefined && (
          <g><title>{markerLabel}</title>
            <circle cx={size / 2 + r * Math.cos(angle(marker))} cy={size / 2 + r * Math.sin(angle(marker))} r="5" fill="#0f172a" stroke="#fff" strokeWidth="2" /></g>)}
      </svg>
      <div className="absolute text-center">
        <div className="text-2xl font-bold tabular-nums" style={{ color: scoreColor(value) }}><CountUp value={value} /></div>
        {label && <div className="text-[10px] font-semibold uppercase tracking-wide text-slate-500">{label}</div>}
      </div>
    </div>);
}
