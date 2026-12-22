"use client";

import { useMemo, useState } from "react";
import { DataLabel } from "../ui";
import { KdBadge, fmtNum } from "../insights/shared";
import { DEFAULT_WEIGHTS, Explorer, FACTOR_LABEL, Weights, band, kdOf, oppScore } from "./types";

const FACTOR_HELP: Record<keyof Weights, string> = {
  volume: "Monthly searches on a log scale (100,000 = full marks). Needs a volume source.",
  difficulty: "100 minus keyword difficulty: the vendor's figure, or our estimate from live results (marked est.).",
  intent: "Buying intent: transactional 1.0, commercial 0.85, informational 0.5, navigational 0.2.",
  relevance: "Share of your main keyword and business terms that the keyword contains.",
  competition: "Fewer advertisers bidding (Google Ads competition index). Optional.",
};

/** Opportunity: a transparent, adjustable estimate of how worthwhile a keyword is. Not a ranking probability. */
export default function Opportunity({ o, weights, setWeights, onOpenTable }: { o: Explorer; weights: Weights; setWeights: (w: Weights) => void; onOpenTable: (band: string) => void }) {
  const [b, setB] = useState<"high" | "medium" | "low">("high");
  const scored = useMemo(() => o.rows.map((r) => ({ r, ...oppScore(r.factors, weights) })).filter((x) => x.r.factors), [o.rows, weights]);
  const counts = { high: 0, medium: 0, low: 0, none: 0 };
  for (const x of scored) { const k = band(x.score); counts[k ?? "none"] += 1; }
  const list = scored.filter((x) => band(x.score) === b).sort((p, q) => (q.score ?? 0) - (p.score ?? 0)).slice(0, 50);
  const total = Object.values(weights).reduce((a, v) => a + v, 0) || 1;
  if (!o.rows.some((r) => r.factors)) return <p className="rounded-xl border border-slate-200 bg-white p-6 text-sm text-slate-600">This run was made before adjustable opportunity scores existed. Run the research again to use them.</p>;

  return (
    <div className="grid grid-cols-[minmax(0,1fr)] gap-4 xl:grid-cols-[22rem_minmax(0,1fr)]">
      <section className="space-y-4 rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
        <div><h3 className="font-semibold text-slate-900">How the score works <DataLabel label="heuristic" /></h3>
          <p className="mt-1 text-sm text-slate-600">Each factor gives 0–1. The score is the weighted average of the factors that have data, × 100. Factors without data are left out and listed as missing; a keyword needs search volume or difficulty to be scored at all.</p>
          <p className="mt-2 rounded-lg bg-amber-50 px-3 py-2 text-xs text-amber-900">It ranks keywords against each other. It is an estimate, <b>not</b> the chance of ranking.</p></div>
        {(Object.keys(DEFAULT_WEIGHTS) as (keyof Weights)[]).map((k) => (
          <label key={k} className="block text-sm">
            <span className="flex justify-between"><b className="text-slate-800">{FACTOR_LABEL[k]}</b><span className="tabular-nums text-slate-500">{weights[k]} · {Math.round((weights[k] / total) * 100)}%</span></span>
            <input type="range" min={0} max={50} step={5} value={weights[k]} onChange={(e) => setWeights({ ...weights, [k]: Number(e.target.value) })} className="mt-1 w-full accent-violet-600" aria-label={`${FACTOR_LABEL[k]} weight`} />
            <span className="block text-[11px] text-slate-500">{FACTOR_HELP[k]}</span>
          </label>))}
        <button onClick={() => setWeights(DEFAULT_WEIGHTS)} className="text-sm text-violet-700 underline">Reset to default weights</button>
      </section>

      <section className="rounded-xl border border-slate-200 bg-white shadow-sm">
        <div className="flex flex-wrap items-center gap-2 border-b border-slate-100 p-3">
          {(["high", "medium", "low"] as const).map((x) => (
            <button key={x} onClick={() => setB(x)} aria-pressed={b === x}
              className={`rounded-lg border px-3 py-2 text-sm font-medium capitalize ${b === x ? "border-violet-500 bg-violet-50 text-violet-900" : "border-slate-300 hover:bg-slate-50"}`}>
              <span className={`mr-1.5 inline-block h-2 w-2 rounded-full ${x === "high" ? "bg-green-500" : x === "medium" ? "bg-amber-400" : "bg-slate-400"}`} />{x} <b className="tabular-nums">{counts[x]}</b></button>))}
          <span className="text-xs text-slate-500">{counts.none} not scored</span>
          <button onClick={() => onOpenTable(b)} className="ml-auto text-sm text-violet-700 underline">Open in the keyword table</button>
        </div>
        {list.length === 0 ? <p className="p-8 text-center text-sm text-slate-500">No {b}-opportunity keywords with these weights.</p> : (
          <div className="overflow-x-auto"><table className="w-full min-w-[640px] text-sm">
            <thead className="bg-slate-50 text-left text-[11px] uppercase tracking-wide text-slate-500"><tr>
              <th className="px-3 py-2">Keyword</th><th className="px-3 py-2 text-right">Score</th><th className="px-3 py-2 text-right">Volume</th><th className="px-3 py-2">KD</th><th className="px-3 py-2">Factor breakdown</th></tr></thead>
            <tbody>{list.map(({ r, score, missing }) => {
              const kd = kdOf(r);
              return (
                <tr key={r.keyword} className="border-t border-slate-100">
                  <td className="px-3 py-2 font-medium">{r.keyword}</td>
                  <td className="px-3 py-2 text-right font-bold tabular-nums">{score !== null ? Math.round(score) : "—"}</td>
                  <td className="px-3 py-2 text-right tabular-nums">{fmtNum(r.volume) ?? <span className="text-xs italic text-slate-400">n/a</span>}</td>
                  <td className="px-3 py-2"><KdBadge kd={kd.value} />{kd.kind === "estimate" && <span className="ml-0.5 text-[10px] text-slate-400">est.</span>}</td>
                  <td className="px-3 py-2"><div className="flex gap-1">{(Object.keys(DEFAULT_WEIGHTS) as (keyof Weights)[]).map((k) => {
                    const v = r.factors?.[k] as number | null;
                    return <span key={k} title={`${FACTOR_LABEL[k]}: ${v === null || v === undefined ? "no data" : Math.round(v * 100) + "/100"}`}
                      className={`h-5 w-6 rounded ${v === null || v === undefined ? "border border-dashed border-slate-300" : ""}`} style={v === null || v === undefined ? {} : { background: `rgba(124,58,237,${0.15 + v * 0.85})` }} />;
                  })}</div>{missing.length > 0 && <div className="text-[10px] text-slate-400">no data: {missing.join(", ")}</div>}</td>
                </tr>);
            })}</tbody></table></div>)}
      </section>
    </div>
  );
}
