"use client";

import { useRouter } from "next/navigation";
import { useEffect, useMemo, useState } from "react";
import { getActiveProject } from "@/lib/api";
import { useData } from "../tabs/common";
import { BulbString } from "./Lights";

/**
 * Animated map of how the sections are connected (Sheetgo-style "connect sheets" diagram):
 * rounded section cards, connector lines with dots at both ends, and data dots travelling along every connection.
 * A connection that ran in the last 24 hours glows and moves faster. Hover a line for what moves and when it last
 * ran; click a card to open that section. Data: GET /api/projects/{id}/connections (the same flows the backend runs).
 */
type Flow = { id: string; from: string; to: string; when: string; what: string; runs: number; last_run: string | null; last_detail: string };
type NodeDef = { id: string; label: string; sub: string; href: string; icon: string; x: number; y: number; c: [string, string] };
type EdgeDef = { id: string; from: string; to: string; flow?: string; label: string };

const W = 1000, H = 330, CW = 226, CH = 66;
const NODES: NodeDef[] = [
  { id: "local", label: "Local SEO Research", sub: "Audits any business", href: "/local-seo", x: 20, y: 22, c: ["#0ea5e9", "#2563eb"],
    icon: "M12 21s-7-6.2-7-11.5a7 7 0 0 1 14 0C19 14.8 12 21 12 21zM12 7.5a2 2 0 1 0 0 4 2 2 0 0 0 0-4z" },
  { id: "hunter", label: "Client Hunter", sub: "Finds businesses", href: "/client-hunter", x: 20, y: 132, c: ["#f59e0b", "#ea580c"],
    icon: "M11 4a7 7 0 1 0 0 14 7 7 0 0 0 0-14zM20 20l-4-4M11 8v6M8 11h6" },
  { id: "wa", label: "WhatsApp replies", sub: "Opt-ins & STOP", href: "/client-hunter", x: 20, y: 242, c: ["#10b981", "#059669"],
    icon: "M21 12a8.5 8.5 0 0 1-12.6 7.4L3 21l1.6-5.2A8.5 8.5 0 1 1 21 12z" },
  { id: "leads", label: "Leads & CRM", sub: "Scores, stages, notes", href: "/leads", x: 387, y: 132, c: ["#8b5cf6", "#d946ef"],
    icon: "M16 21v-2a4 4 0 0 0-4-4H6a4 4 0 0 0-4 4v2M9 11a4 4 0 1 0 0-8 4 4 0 0 0 0 8zM19 8v6M22 11h-6" },
  { id: "keywords", label: "Keyword list", sub: "Keyword Research", href: "/keywords", x: 754, y: 22, c: ["#06b6d4", "#0d9488"],
    icon: "M11 4a7 7 0 1 0 0 14 7 7 0 0 0 0-14zM20 20l-4-4" },
  { id: "sites", label: "Client sites", sub: "Every module works on it", href: "/projects", x: 754, y: 132, c: ["#6366f1", "#3b82f6"],
    icon: "M4 4h7v9H4zM13 4h7v5h-7zM13 11h7v9h-7zM4 15h7v5H4z" },
  { id: "contacts", label: "Contacts", sub: "Consent & unsubscribes", href: "/projects", x: 754, y: 242, c: ["#f43f5e", "#ec4899"],
    icon: "M4 5h16v14H4zM4 7l8 6 8-6" },
];
const EDGES: EdgeDef[] = [
  { id: "e1", from: "local", to: "keywords", flow: "local_audit_keywords", label: "High-priority keywords" },
  { id: "e2", from: "local", to: "leads", flow: "local_audit_lead", label: "Audit result on the lead" },
  { id: "e3", from: "hunter", to: "leads", label: "New scored leads (after you approve a hunt)" },
  { id: "e4", from: "wa", to: "leads", flow: "lead_optout_contact", label: "Replies, interest and opt-outs" },
  { id: "e5", from: "leads", to: "sites", flow: "lead_won_project", label: "Won lead becomes a client site" },
  { id: "e6", from: "leads", to: "contacts", flow: "lead_optin_contact", label: "WhatsApp opt-in = consent" },
  { id: "e7", from: "leads", to: "contacts", flow: "lead_optout_contact", label: "Opt-out = unsubscribed" },
];

const byId = Object.fromEntries(NODES.map((n) => [n.id, n]));

function pathFor(e: EdgeDef, i: number): string {
  const a = byId[e.from], b = byId[e.to];
  const x1 = a.x + CW, y1 = a.y + CH / 2 + (e.id === "e7" ? 10 : e.id === "e6" ? -10 : 0);
  const x2 = b.x, y2 = b.y + CH / 2 + (e.id === "e7" ? 10 : e.id === "e6" ? -10 : 0) + (i === 1 && e.to === "leads" ? -14 : e.from === "wa" ? 14 : 0);
  const mid = (x1 + x2) / 2;
  return `M${x1},${y1} C${mid},${y1} ${mid},${y2} ${x2},${y2}`;
}

function ago(iso: string | null, now: number): string {
  if (!iso) return "not run yet";
  const s = (now - new Date(iso).getTime()) / 1000;
  return s < 90 ? "just now" : s < 3600 ? `${Math.round(s / 60)} min ago` : s < 86400 ? `${Math.round(s / 3600)} h ago` : `${Math.round(s / 86400)} d ago`;
}

export default function FlowDiagram({ compact = false }: { compact?: boolean }) {
  const [pid, setPid] = useState<number | null>(null);
  const [still, setStill] = useState(false);
  const [now, setNow] = useState(0);
  useEffect(() => {
    Promise.resolve().then(() => {  // browser-only values, after hydration
      setPid(getActiveProject());
      setStill(window.matchMedia("(prefers-reduced-motion: reduce)").matches);
      setNow(Date.now());
    });
    const onProject = () => setPid(getActiveProject());
    window.addEventListener("active-project", onProject);
    const t = setInterval(() => setNow(Date.now()), 60000);
    return () => { window.removeEventListener("active-project", onProject); clearInterval(t); };
  }, []);
  if (!pid) return <div className="skeleton" style={{ height: compact ? 220 : 300 }} />;
  return <Diagram key={pid} pid={pid} still={still} now={now} compact={compact} />;
}

function Diagram({ pid, still, now, compact }: { pid: number; still: boolean; now: number; compact: boolean }) {
  const router = useRouter();
  const res = useData<Flow[]>(`/api/projects/${pid}/connections`);
  const flows = useMemo(() => Object.fromEntries((res.data ?? []).map((f) => [f.id, f])), [res.data]);
  const [hover, setHover] = useState<string | null>(null);
  const recent = (f?: Flow) => !!(f?.last_run && now && now - new Date(f.last_run).getTime() < 86400000);
  const totalRuns = (res.data ?? []).reduce((s, f) => s + f.runs, 0);
  const liveNodes = new Set(EDGES.filter((e) => e.flow && recent(flows[e.flow])).flatMap((e) => [e.from, e.to]));
  const active = EDGES.find((e) => e.id === hover);
  const af = active?.flow ? flows[active.flow] : undefined;

  return (
    <div>
      <div className="overflow-hidden rounded-xl border border-slate-200 bg-gradient-to-br from-slate-50 via-white to-violet-50/60">
        <div className="overflow-x-auto">
        <svg viewBox={`0 0 ${W} ${H}`} className="block w-full min-w-[720px]" style={{ maxHeight: compact ? 260 : 340 }} role="img"
          aria-label="How data flows between the sections">
          <defs>
            {NODES.map((n) => (
              <linearGradient key={n.id} id={`fd-icon-${n.id}`} x1="0" y1="0" x2="1" y2="1"><stop offset="0" stopColor={n.c[0]} /><stop offset="1" stopColor={n.c[1]} /></linearGradient>))}
            {EDGES.map((e) => {
              const a = byId[e.from], b = byId[e.to];
              return <linearGradient key={e.id} id={`fd-g-${e.id}`} gradientUnits="userSpaceOnUse" x1={a.x + CW} x2={b.x} y1={0} y2={0}>
                <stop offset="0" stopColor={a.c[0]} /><stop offset="1" stopColor={b.c[0]} /></linearGradient>;
            })}
            <filter id="fd-glow" filterUnits="userSpaceOnUse" x="0" y="0" width={W} height={H}><feGaussianBlur stdDeviation="3" result="b" /><feMerge><feMergeNode in="b" /><feMergeNode in="SourceGraphic" /></feMerge></filter>
            <filter id="fd-shadow" x="-10%" y="-20%" width="120%" height="160%"><feDropShadow dx="0" dy="2" stdDeviation="3" floodColor="#0f172a" floodOpacity="0.08" /></filter>
            <pattern id="fd-grid" width="24" height="24" patternUnits="userSpaceOnUse"><circle cx="1" cy="1" r="1" fill="#cbd5e1" opacity="0.5" /></pattern>
            <style>{`
              .fd-node{transform-box:fill-box;transform-origin:center;animation:fd-pop .55s cubic-bezier(.42,0,.58,1) both}
              .fd-node:hover .fd-card{stroke:#7c3aed}
              @keyframes fd-pop{0%{opacity:0;transform:scale(.85)}70%{transform:scale(1.03)}100%{opacity:1;transform:scale(1)}}
              .fd-breathe{transform-box:fill-box;transform-origin:center;animation:fd-breathe 3.2s ease-in-out infinite}
              @keyframes fd-breathe{0%,100%{opacity:.25;transform:scale(1)}50%{opacity:.6;transform:scale(1.18)}}
              .fd-led{animation:fd-led 1.6s ease-in-out infinite}
              @keyframes fd-led{0%,100%{opacity:1}50%{opacity:.35}}
              .fd-pulse{transform-box:fill-box;transform-origin:center;animation:fd-ring 2.4s ease-out infinite}
              @keyframes fd-ring{0%{opacity:.7;transform:scale(1)}100%{opacity:0;transform:scale(2.6)}}
              @media (prefers-reduced-motion: reduce){.fd-node,.fd-pulse,.fd-breathe,.fd-led{animation:none}}
            `}</style>
          </defs>
          <rect width={W} height={H} fill="url(#fd-grid)" />

          {EDGES.map((e, i) => {
            const f = e.flow ? flows[e.flow] : undefined;
            const hot = recent(f);
            const d = pathFor(e, i);
            const dur = hot ? 3.2 : 6;
            const on = hover === e.id;
            return (
              <g key={e.id} onMouseEnter={() => setHover(e.id)} onMouseLeave={() => setHover(null)} style={{ cursor: "help" }}>
                <path d={d} fill="none" stroke="transparent" strokeWidth={16} />
                <path id={`fd-${e.id}`} d={d} fill="none" stroke={`url(#fd-g-${e.id})`} strokeWidth={on ? 3.5 : hot ? 3 : 2}
                  opacity={hot || on ? 1 : 0.45} strokeDasharray={f && !f.runs && !on ? "6 6" : undefined} filter={hot ? "url(#fd-glow)" : undefined} />
                {!still && [0, 1, 2].flatMap((k) => [0, 0.09, 0.18].map((lag, t) => (
                  <circle key={`${k}-${t}`} r={(hot ? 5 : 4) - t * 1.3} fill={byId[k % 2 ? e.to : e.from].c[0]} opacity={(hot ? 1 : 0.7) - t * 0.28}>
                    <animateMotion dur={`${dur}s`} begin={`${(k * dur) / 3 + i * 0.37 + lag}s`} repeatCount="indefinite" calcMode="spline"
                      keyTimes="0;1" keySplines="0.42 0 0.58 1"><mpath href={`#fd-${e.id}`} /></animateMotion>
                  </circle>
                )))}
              </g>
            );
          })}
          {NODES.map((n, i) => (
            <g key={n.id} className="fd-node" style={{ animationDelay: `${i * 70}ms`, cursor: "pointer" }} onClick={() => router.push(n.href)}
              role="link" aria-label={`Open ${n.label}`}>
              <rect className="fd-card" x={n.x} y={n.y} width={CW} height={CH} rx={14} fill="#fff" stroke="#e2e8f0" strokeWidth={1.5} filter="url(#fd-shadow)" />
              <rect x={n.x + 14} y={n.y + CH - 3} width={CW - 28} height={3} rx={1.5} fill={`url(#fd-icon-${n.id})`} opacity={0.85} />
              {!still && <rect className="fd-breathe" x={n.x + 8} y={n.y + 9} width={48} height={48} rx={13} fill={n.c[0]} style={{ animationDelay: `${i * 0.45}s` }} />}
              <rect x={n.x + 12} y={n.y + 13} width={40} height={40} rx={10} fill={`url(#fd-icon-${n.id})`} />
              {liveNodes.has(n.id) && <circle className="fd-led" cx={n.x + CW - 14} cy={n.y + 14} r={4} fill="#22c55e"><title>Data moved here in the last 24 hours</title></circle>}
              <g transform={`translate(${n.x + 20},${n.y + 21})`}>
                <path d={n.icon} fill="none" stroke="#fff" strokeWidth={1.9} strokeLinecap="round" strokeLinejoin="round" />
              </g>
              <text x={n.x + 64} y={n.y + 30} fontSize={15} fontWeight={700} fill="#0f172a">{n.label}</text>
              <text x={n.x + 64} y={n.y + 49} fontSize={12} fill="#64748b">{n.sub}</text>
              <title>{`${n.label}: click to open`}</title>
            </g>
          ))}
          {/* junction dots, as in the reference: one at each end of every line */}
          {EDGES.map((e, i) => {
            const m = pathFor(e, i).match(/M([\d.]+),([\d.]+).* ([\d.]+),([\d.]+)$/);
            if (!m) return null;
            const f = e.flow ? flows[e.flow] : undefined;
            return [[m[1], m[2]], [m[3], m[4]]].map(([x, y], k) => (
              <g key={`${e.id}-${k}`}>
                {recent(f) && k === 1 && !still && <circle className="fd-pulse" cx={x} cy={y} r={5} fill={byId[e.to].c[0]} />}
                <circle cx={x} cy={y} r={5} fill="#fff" stroke={byId[k ? e.to : e.from].c[0]} strokeWidth={2.5} />
              </g>
            ));
          })}

        </svg>
        </div>
        {!still && <BulbString count={compact ? 26 : 32} className="opacity-90" />}
      </div>
      <p className="mt-2 min-h-[1.25rem] text-xs text-slate-600" aria-live="polite">
        {active ? <><b>{byId[active.from].label} → {byId[active.to].label}:</b> {active.label}.{" "}
          {af ? (af.runs ? `Ran ${af.runs} time${af.runs > 1 ? "s" : ""}, last ${ago(af.last_run, now)}${af.last_detail ? ` (${af.last_detail})` : ""}.` : "Has not run yet for this client site.") : "Runs whenever a hunt you approved adds leads."}</>
          : <>Moving dots show where data flows. Glowing lines ran in the last 24 hours ({totalRuns} flow run{totalRuns === 1 ? "" : "s"} so far for this client site). Hover a line for details; click a card to open it.</>}
      </p>
    </div>
  );
}
