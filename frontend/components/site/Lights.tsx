"use client";

/**
 * A string of coloured light bulbs hanging from a wire, lighting up one after another (a chase).
 * `lit` (0..1) keeps that share of the bulbs on steadily, e.g. the share of a run's steps that are done;
 * the rest keep chasing so the string always shows the system is working. Purely visual: it carries no data.
 */
export const BULB_COLORS = ["#f43f5e", "#f59e0b", "#22c55e", "#06b6d4", "#3b82f6", "#a855f7", "#ec4899"];

export function BulbString({ count = 28, lit, dark = false, className = "" }: {
  count?: number; lit?: number; dark?: boolean; className?: string;
}) {
  const W = 1000, H = 60, spans = Math.max(2, Math.round(count / 4));
  const span = W / spans;
  // the wire: shallow sagging curves between hooks
  const wire = Array.from({ length: spans }, (_, i) => `M${i * span},8 Q${i * span + span / 2},34 ${(i + 1) * span},8`).join(" ");
  const yAt = (x: number) => {
    const t = (x % span) / span;
    return 8 + 52 * t * (1 - t); // the same quadratic curve: 8 at the hooks, 21 in the middle
  };
  const on = lit === undefined ? -1 : Math.round(Math.max(0, Math.min(1, lit)) * count);
  const period = Math.max(2.4, count * 0.11);
  return (
    <svg viewBox={`0 0 ${W} ${H}`} className={`block h-auto w-full ${className}`} aria-hidden>
      <defs>
        {BULB_COLORS.map((c, i) => (
          <radialGradient key={c} id={`bulb-halo-${i}`}>
            <stop offset="0" stopColor={c} stopOpacity="0.9" /><stop offset="1" stopColor={c} stopOpacity="0" />
          </radialGradient>
        ))}
        <style>{`
          .bulb{animation:bulb-chase ${period}s linear infinite}
          .bulb-on{animation:bulb-steady 2.2s ease-in-out infinite}
          @keyframes bulb-chase{0%,100%{opacity:.22}6%{opacity:1}16%{opacity:.85}30%{opacity:.22}}
          @keyframes bulb-steady{0%,100%{opacity:.85}50%{opacity:1}}
          @media (prefers-reduced-motion: reduce){.bulb,.bulb-on{animation:none;opacity:.8}}
        `}</style>
      </defs>
      <path d={wire} fill="none" stroke={dark ? "#475569" : "#94a3b8"} strokeWidth={1.6} vectorEffect="non-scaling-stroke" />
      {Array.from({ length: count }, (_, i) => {
        const x = (i + 0.5) * (W / count), y = yAt(x);
        const ci = i % BULB_COLORS.length, c = BULB_COLORS[ci];
        const steady = on >= 0 && i < on;
        return (
          <g key={i} className={steady ? "bulb-on" : "bulb"} style={{ animationDelay: steady ? `${(i % 5) * 0.2}s` : `${(i * period) / count}s` }}>
            <ellipse cx={x} cy={y + 15} rx={17} ry={17} fill={`url(#bulb-halo-${ci})`} />
            <rect x={x - 3} y={y} width={6} height={6} rx={1.5} fill={dark ? "#64748b" : "#94a3b8"} />
            <ellipse cx={x} cy={y + 14} rx={5.5} ry={8} fill={c} />
            <ellipse cx={x - 1.8} cy={y + 11} rx={1.6} ry={2.6} fill="#fff" opacity={0.7} />
          </g>
        );
      })}
    </svg>
  );
}
