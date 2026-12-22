"use client";

import { DataLabel } from "../ui";
import { INTENT_BAR, fmtNum } from "../insights/shared";
import { Explorer, Overview as Ov } from "./types";

function Card({ label, value, sub, tone = "text-slate-900", badge }: { label: string; value: React.ReactNode; sub?: React.ReactNode; tone?: string; badge?: React.ReactNode }) {
  return (
    <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
      <div className="flex items-start justify-between gap-2"><span className="text-xs font-semibold uppercase tracking-wide text-slate-500">{label}</span>{badge}</div>
      <div className={`mt-1.5 text-2xl font-bold tabular-nums ${tone}`}>{value ?? <span className="text-base font-medium italic text-slate-400">Unavailable</span>}</div>
      {sub && <div className="mt-1 text-xs leading-snug text-slate-500">{sub}</div>}
    </div>);
}

/** Overview cards: only figures computed from collected data; anything without data says unavailable and why. */
export default function Overview({ o, onOpen }: { o: Explorer; onOpen: (tab: string) => void }) {
  const ov: Ov = o.overview ?? {
    keywords: o.summary.keywords, total_volume: o.summary.total_volume, with_volume: o.summary.with_metrics, volume_source: o.provider,
    avg_difficulty: o.summary.avg_difficulty, difficulty_kind: o.summary.avg_difficulty === null ? null : "vendor", difficulty_count: 0,
    avg_cpc: null, cpc_kind: null, opportunities: { high: 0, medium: 0, low: 0, unscored: o.rows.length }, intents: o.summary.intents,
    types: {}, questions: o.summary.questions, long_tail: o.summary.long_tail, local: o.summary.local, clusters: o.summary.clusters, trend: null, sources: {},
  };
  const intentTotal = Object.values(ov.intents).reduce((a, b) => a + b, 0) || 1;
  const opp = ov.opportunities;
  return (
    <div className="space-y-4">
      <div className="grid grid-cols-2 gap-3 md:grid-cols-3 xl:grid-cols-5">
        <Card label="Keywords found" value={ov.keywords.toLocaleString()} sub={`${ov.clusters} clusters · ${ov.questions} questions · ${ov.long_tail} long-tail`} />
        <Card label="Total search volume" value={fmtNum(ov.total_volume)} tone="text-blue-700"
          badge={ov.total_volume !== null && <DataLabel label="provider" />}
          sub={ov.total_volume !== null ? `Monthly, ${ov.with_volume} of ${ov.keywords} keywords · ${ov.volume_source ?? ""}` : "Needs Google Ads or another volume source"} />
        <Card label="Avg keyword difficulty" value={ov.avg_difficulty} tone={ov.avg_difficulty === null ? "" : ov.avg_difficulty < 40 ? "text-green-700" : ov.avg_difficulty < 65 ? "text-amber-600" : "text-red-700"}
          badge={ov.difficulty_kind && <DataLabel label="heuristic" />}
          sub={ov.difficulty_kind === "vendor" ? "Vendor difficulty model (an estimate)" : ov.difficulty_kind === "estimate" ? `Our estimate from live results, ${ov.difficulty_count} keywords` : "No difficulty source"} />
        <Card label="Avg CPC" value={ov.avg_cpc !== null ? ov.avg_cpc.toFixed(2) : null}
          badge={ov.avg_cpc !== null && <DataLabel label="provider" />}
          sub={ov.cpc_kind === "bid_range_mid" ? "Middle of Google Ads top-of-page bid range (account currency)" : ov.cpc_kind === "cpc" ? "Reported CPC" : "Needs Google Ads"} />
        <Card label="Opportunities" value={opp.high + opp.medium + opp.low ? <span><span className="text-green-700">{opp.high}</span><span className="text-base text-slate-400"> / </span><span className="text-amber-600">{opp.medium}</span><span className="text-base text-slate-400"> / </span><span className="text-slate-500">{opp.low}</span></span> : null}
          sub={<>High / medium / low{opp.unscored ? ` · ${opp.unscored} not scored (no volume or difficulty)` : ""} · <button className="text-violet-700 underline" onClick={() => onOpen("opportunity")}>how it&apos;s scored</button></>} />
      </div>

      <div className="grid grid-cols-[minmax(0,1fr)] gap-4 lg:grid-cols-[minmax(0,1fr)_minmax(0,1.3fr)]">
        <section className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
          <h3 className="text-sm font-semibold text-slate-900">Search intent</h3>
          <div className="mt-3 flex h-3 overflow-hidden rounded-full bg-slate-100">
            {Object.entries(ov.intents).map(([k, v]) => <div key={k} className={INTENT_BAR[k] ?? "bg-slate-300"} style={{ width: `${(v / intentTotal) * 100}%` }} title={`${k}: ${v}`} />)}
          </div>
          <ul className="mt-3 grid grid-cols-2 gap-2 text-sm">
            {Object.entries(ov.intents).sort((a, b) => b[1] - a[1]).map(([k, v]) => (
              <li key={k} className="flex items-center justify-between rounded-lg bg-slate-50 px-3 py-2"><span className="flex items-center gap-2 capitalize"><span className={`h-2.5 w-2.5 rounded-full ${INTENT_BAR[k]}`} />{k}</span>
                <span className="tabular-nums text-slate-600">{v} · {Math.round((v / intentTotal) * 100)}%</span></li>))}
          </ul>
          <p className="mt-2 text-[11px] text-slate-500">Intent comes from the data source where available, otherwise from the keyword&apos;s wording (marked *).</p>
          {Object.keys(ov.types).length > 0 && (<>
            <h3 className="mt-4 text-sm font-semibold text-slate-900">Keyword types</h3>
            <div className="mt-2 flex flex-wrap gap-2">{Object.entries(ov.types).sort((a, b) => b[1] - a[1]).map(([k, v]) => <span key={k} className="rounded-full bg-slate-100 px-2.5 py-1 text-xs text-slate-700">{k} <b>{v}</b></span>)}</div></>)}
        </section>
        <TrendCard t={ov.trend} hasTrends={o.free_sources?.trends?.status === "ok"} />
      </div>

      {o.sources_used && o.sources_used.length > 0 && (
        <section className="rounded-xl border border-slate-200 bg-white p-4 text-sm shadow-sm">
          <h3 className="font-semibold text-slate-900">Where this data came from</h3>
          <ul className="mt-2 grid gap-1.5 md:grid-cols-2">
            {o.sources_used.map((s) => (
              <li key={s.name} className="flex items-start gap-2"><span className={`mt-1.5 h-2 w-2 shrink-0 rounded-full ${s.status === "ok" ? "bg-green-500" : "bg-red-500"}`} />
                <span><b>{s.name}</b>{s.status === "ok" ? ` · ${s.rows ?? 0} keywords` : <span className="text-red-700"> · failed: {s.error}</span>}</span></li>))}
            {o.gsc && <li className="flex items-start gap-2"><span className="mt-1.5 h-2 w-2 shrink-0 rounded-full bg-green-500" /><span><b>Your Search Console</b> · {o.gsc.site}, {o.gsc.start} to {o.gsc.end}</span></li>}
          </ul>
          <p className="mt-2 text-xs text-slate-500">Collected {new Date(o.generated_at).toLocaleString()} for {o.locations.length ? `${o.locations.join(", ")}, ` : ""}{o.country} · {o.language}.</p>
        </section>)}
    </div>
  );
}

function TrendCard({ t, hasTrends }: { t: Ov["trend"]; hasTrends: boolean }) {
  if (!t) return (
    <section className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
      <h3 className="text-sm font-semibold text-slate-900">Keyword trend overview</h3>
      <div className="mt-6 grid place-items-center rounded-lg bg-slate-50 px-4 py-8 text-center text-sm text-slate-500">
        Monthly search history is unavailable without Google Ads.{hasTrends && " Relative Google Trends interest for the top keywords is shown in the keyword table."}</div>
    </section>);
  const W = 560, H = 160, max = Math.max(...t.values, 1);
  const x = (i: number) => 30 + (i / Math.max(1, t.values.length - 1)) * (W - 40);
  const y = (v: number) => H - 24 - (v / max) * (H - 40);
  const pts = t.values.map((v, i) => `${x(i)},${y(v)}`).join(" ");
  return (
    <section className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
      <div className="flex flex-wrap items-start justify-between gap-2">
        <div><h3 className="text-sm font-semibold text-slate-900">Keyword trend overview <DataLabel label="provider" /></h3>
          <p className="text-xs text-slate-500">Total monthly searches of {t.keywords} keywords with history · {t.source}</p></div>
        {t.change_pct !== null && <span className={`rounded-full px-2.5 py-1 text-xs font-semibold ${t.change_pct >= 0 ? "bg-green-50 text-green-700" : "bg-red-50 text-red-700"}`}>{t.change_pct > 0 ? "+" : ""}{t.change_pct}% over the period</span>}
      </div>
      <svg viewBox={`0 0 ${W} ${H}`} className="mt-2 h-auto w-full" role="img" aria-label="Monthly searches">
        {[0, 0.5, 1].map((f) => <line key={f} x1={30} x2={W - 10} y1={y(max * f)} y2={y(max * f)} stroke="#e2e8f0" />)}
        <polyline points={`${x(0)},${y(0)} ${pts} ${x(t.values.length - 1)},${y(0)}`} fill="#ede9fe" stroke="none" />
        <polyline points={pts} fill="none" stroke="#7c3aed" strokeWidth="2" />
        {t.values.map((v, i) => <circle key={i} cx={x(i)} cy={y(v)} r="3.5" fill="#7c3aed"><title>{t.months[i]}: {v.toLocaleString()} searches</title></circle>)}
        {t.months.map((m, i) => (i % 2 === 0 || t.months.length < 8) && <text key={m} x={x(i)} y={H - 6} textAnchor="middle" fontSize="10" fill="#64748b">{new Date(m + "-01").toLocaleDateString(undefined, { month: "short" })}</text>)}
      </svg>
      {t.peak_month && <p className="text-xs text-slate-500">Peak month: {new Date(t.peak_month + "-01").toLocaleDateString(undefined, { month: "long", year: "numeric" })}</p>}
    </section>);
}
