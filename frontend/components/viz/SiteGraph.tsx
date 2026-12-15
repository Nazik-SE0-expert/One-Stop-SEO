"use client";

import { useEffect, useRef, useState } from "react";

export type GraphNode = { path: string; status: number | null; depth?: number | null; orphan?: boolean; issues?: number;
  inlinks?: number; title?: string; url?: string };

type Pt = { x: number; y: number; vx: number; vy: number };

const color = (s: number | null) => (s === null ? "#dc2626" : s >= 400 ? "#dc2626" : s >= 300 ? "#d97706" : "#16a34a");

/**
 * Site graph drawn from real crawl data: one dot per crawled page, one line per internal link between them.
 * Green = 200, amber = redirect, red = error; a red ring marks an orphan (no other crawled page links to it).
 * Nodes keep their positions when new ones arrive, so a live crawl grows in place. Reduced motion: laid out once.
 */
export function SiteGraph({ nodes, edges, height = 420 }: { nodes: GraphNode[]; edges: [number, number][]; height?: number }) {
  const wrap = useRef<HTMLDivElement>(null);
  const canvas = useRef<HTMLCanvasElement>(null);
  const pts = useRef<Pt[]>([]);
  const view = useRef({ k: 1, ox: 0, oy: 0 });  // fit-to-view transform: screen = layout * k + offset
  const [hover, setHover] = useState<{ n: GraphNode; x: number; y: number } | null>(null);

  useEffect(() => {
    const cv = canvas.current, box = wrap.current;
    if (!cv || !box) return;
    const W = box.clientWidth, H = height, dpr = window.devicePixelRatio || 1;
    cv.width = W * dpr; cv.height = H * dpr; cv.style.width = `${W}px`; cv.style.height = `${H}px`;
    const ctx = cv.getContext("2d")!;
    // keep old positions; new nodes start next to a page that links to them (or the centre)
    const P = pts.current;
    for (let i = P.length; i < nodes.length; i++) {
      const parent = edges.find(([a, b]) => b === i && a < i)?.[0];
      const base = parent !== undefined && P[parent] ? P[parent] : { x: W / 2, y: H / 2 };
      P.push({ x: base.x + (Math.random() - 0.5) * 30, y: base.y + (Math.random() - 0.5) * 30, vx: 0, vy: 0 });
    }
    P.length = nodes.length;
    const links = Array.from(new Set(edges.map(([a, b]) => (a < b ? `${a}-${b}` : `${b}-${a}`)))).map((k) => k.split("-").map(Number));
    const radius = (n: GraphNode, i: number) => (i === 0 ? 8 : 3 + Math.min(5, Math.sqrt(n.inlinks ?? 0)));

    const step = () => {
      const n = P.length;
      for (let i = 0; i < n; i++) {
        for (let j = i + 1; j < n; j++) {
          const dx = P[j].x - P[i].x, dy = P[j].y - P[i].y;
          const d2 = Math.max(dx * dx + dy * dy, 25), f = 700 / d2, d = Math.sqrt(d2);
          P[i].vx -= (dx / d) * f; P[i].vy -= (dy / d) * f; P[j].vx += (dx / d) * f; P[j].vy += (dy / d) * f;
        }
      }
      for (const [a, b] of links) {
        if (!P[a] || !P[b]) continue;
        const dx = P[b].x - P[a].x, dy = P[b].y - P[a].y, d = Math.sqrt(dx * dx + dy * dy) || 1, f = (d - 45) * 0.02;
        P[a].vx += (dx / d) * f; P[a].vy += (dy / d) * f; P[b].vx -= (dx / d) * f; P[b].vy -= (dy / d) * f;
      }
      let energy = 0;
      for (const p of P) {
        p.vx += (W / 2 - p.x) * 0.004; p.vy += (H / 2 - p.y) * 0.004;
        p.vx *= 0.82; p.vy *= 0.82;
        p.x = Math.min(W - 10, Math.max(10, p.x + p.vx)); p.y = Math.min(H - 10, Math.max(10, p.y + p.vy));
        energy += Math.abs(p.vx) + Math.abs(p.vy);
      }
      return energy / Math.max(1, n);
    };
    const draw = () => {
      // fit the whole layout into the canvas (zoom in on small sites, never beyond 2.5x)
      let x0 = Infinity, y0 = Infinity, x1 = -Infinity, y1 = -Infinity;
      for (const p of P) { x0 = Math.min(x0, p.x); y0 = Math.min(y0, p.y); x1 = Math.max(x1, p.x); y1 = Math.max(y1, p.y); }
      const pad = 34, k = Math.min(2.5, (W - 2 * pad) / Math.max(1, x1 - x0), (H - 2 * pad) / Math.max(1, y1 - y0));
      const v = { k, ox: (W - (x1 - x0) * k) / 2 - x0 * k, oy: (H - (y1 - y0) * k) / 2 - y0 * k };
      view.current = v;
      const X = (p: Pt) => p.x * v.k + v.ox, Y = (p: Pt) => p.y * v.k + v.oy;
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
      ctx.clearRect(0, 0, W, H);
      ctx.strokeStyle = "rgba(100,116,139,0.22)"; ctx.lineWidth = 1;
      ctx.beginPath();
      for (const [a, b] of links) { if (P[a] && P[b]) { ctx.moveTo(X(P[a]), Y(P[a])); ctx.lineTo(X(P[b]), Y(P[b])); } }
      ctx.stroke();
      nodes.forEach((nd, i) => {
        const p = P[i]; if (!p) return;
        const x = X(p), y = Y(p);
        ctx.beginPath(); ctx.arc(x, y, radius(nd, i), 0, Math.PI * 2);
        ctx.fillStyle = color(nd.status); ctx.fill();
        if (nd.orphan) { ctx.lineWidth = 2.5; ctx.strokeStyle = "#dc2626"; ctx.beginPath(); ctx.arc(x, y, radius(nd, i) + 3.5, 0, Math.PI * 2); ctx.stroke(); }
        if (i === 0) { ctx.fillStyle = "#0f172a"; ctx.font = "600 11px system-ui"; ctx.fillText("Home", x + 11, y + 4); }
      });
    };
    const reduce = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    let raf = 0, ticks = 0;
    if (reduce) { for (let k = 0; k < 250; k++) step(); draw(); return; }
    const loop = () => {
      const e = step(); draw(); ticks++;
      if (e > 0.05 && ticks < 900) raf = requestAnimationFrame(loop);
    };
    raf = requestAnimationFrame(loop);
    return () => cancelAnimationFrame(raf);
  }, [nodes, edges, height]);

  function onMove(e: React.MouseEvent) {
    const r = canvas.current!.getBoundingClientRect(), x = e.clientX - r.left, y = e.clientY - r.top;
    let best = -1, bd = 144;
    const v = view.current;
    pts.current.forEach((p, i) => { const d = (p.x * v.k + v.ox - x) ** 2 + (p.y * v.k + v.oy - y) ** 2; if (d < bd) { bd = d; best = i; } });
    setHover(best >= 0 && nodes[best] ? { n: nodes[best], x: Math.min(x + 12, r.width - 240), y } : null);
  }

  return (
    <div ref={wrap} className="relative w-full overflow-hidden rounded-lg border border-slate-200 bg-slate-50/60">
      <canvas ref={canvas} onMouseMove={onMove} onMouseLeave={() => setHover(null)} role="img"
        aria-label={`Site graph: ${nodes.length} pages, ${edges.length} internal links, ${nodes.filter((n) => n.orphan).length} orphan pages`} />
      {hover && (
        <div className="pointer-events-none absolute z-10 max-w-xs rounded-md bg-slate-900 px-2.5 py-1.5 text-xs text-white shadow-lg"
          style={{ left: Math.max(0, hover.x), top: hover.y + 12 }}>
          <div className="truncate font-semibold">{hover.n.path}</div>
          {hover.n.title && <div className="truncate text-slate-300">{hover.n.title}</div>}
          <div>HTTP {hover.n.status ?? "failed"}{hover.n.depth != null ? ` · ${hover.n.depth} clicks from home` : " · found via sitemap"}
            {hover.n.inlinks !== undefined && ` · ${hover.n.inlinks} links in`}{hover.n.issues ? ` · ${hover.n.issues} issues` : ""}</div>
          {hover.n.orphan && <div className="font-semibold text-red-300">Orphan: no crawled page links here</div>}
        </div>)}
      <div className="flex flex-wrap gap-3 border-t border-slate-200 bg-white px-3 py-1.5 text-[11px] text-slate-600">
        <span className="flex items-center gap-1"><span className="h-2 w-2 rounded-full bg-green-600" />200 OK</span>
        <span className="flex items-center gap-1"><span className="h-2 w-2 rounded-full bg-amber-600" />redirect</span>
        <span className="flex items-center gap-1"><span className="h-2 w-2 rounded-full bg-red-600" />error</span>
        <span className="flex items-center gap-1"><span className="h-2.5 w-2.5 rounded-full border-2 border-red-600" />orphan</span>
        <span className="ml-auto">{nodes.length} pages · {edges.length} links · bigger dot = more links in</span>
      </div>
    </div>
  );
}
