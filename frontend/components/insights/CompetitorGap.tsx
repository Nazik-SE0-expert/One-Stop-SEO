"use client";

import { useMemo, useState } from "react";
import { AgentResult, Project, SystemStatus } from "@/lib/api";
import { Button, Card, DataLabel, Empty, ErrorText, Field, Pill, inputCls } from "../ui";
import { RunWorkflow, fmtDate, lines, useData } from "../tabs/common";
import { Bar, Chip, IntentTag, KdBadge, Kpi, NoProviderNote, SearchBox, downloadCsv, fmtNum, useSorted } from "./shared";

type Gap = "missing" | "weak" | "shared" | "strength" | "unique";
type GapRow = {
  keyword: string; volume: number | null; difficulty: number | null; cpc: number | null; intent: string; intent_label: string;
  my_position: number | null; my_url: string | null; competitor_positions: Record<string, number>; competitor_urls: Record<string, string | null>;
  best_competitor_position: number | null; competitors_ranking: number; gap: Gap; opportunity: number | null;
};
type DomainStats = { domain: string; keywords_ranked: number; top3: number; top10: number; traffic_estimate: number | null };
type CompStats = DomainStats & { missing_for_you: number; outranks_you: number; avg_position: number | null; shared_keywords: number | null };
type Page = { url: string; traffic_estimate: number | null; keywords: number | null; top3: number; top10: number | null };
type Struct = { url: string; error?: string; title?: string; word_count?: number; h2_count?: number; h3_count?: number; h2?: string[]; schema?: string[]; faq_questions?: number; lists_tables?: number; has_author?: boolean; has_date?: boolean; content_type?: string };
type Rec = { priority: "high" | "medium" | "low"; type: string; title: string; detail: string; keywords: string[]; rule: string };
type GapResult = {
  domain: string; country: string; language: string; generated_at: string; mode: string; provider: string; errors: string[];
  me: DomainStats; competitors: CompStats[]; discovered: { domain: string; avg_position: number | null; shared_keywords: number | null; organic_keywords: number | null }[];
  rows: GapRow[]; summary: Record<Gap | "keywords" | "missing_volume", number>;
  top_pages: Record<string, Page[]>; structure: Record<string, Struct[]>; recommendations: Rec[]; labels: Record<string, string>;
};

const GAPS: { key: Gap; label: string; help: string; cls: string }[] = [
  { key: "missing", label: "Missing", help: "They rank top 20, you don't rank", cls: "border-red-300 bg-red-50 text-red-800" },
  { key: "weak", label: "Weak", help: "They rank 5+ places higher", cls: "border-amber-300 bg-amber-50 text-amber-800" },
  { key: "shared", label: "Shared", help: "Within 5 places of each other", cls: "border-slate-300 bg-slate-50 text-slate-800" },
  { key: "strength", label: "Strength", help: "You outrank every competitor", cls: "border-green-300 bg-green-50 text-green-800" },
  { key: "unique", label: "Unique", help: "Only you rank", cls: "border-blue-300 bg-blue-50 text-blue-800" },
];

export default function CompetitorGap({ project }: { project: Project }) {
  const results = useData<AgentResult<GapResult>[]>(`/api/projects/${project.id}/results?result_type=competitor_gap`);
  const status = useData<SystemStatus>("/api/status");
  const [domain, setDomain] = useState(project.website_url || "");
  const [comps, setComps] = useState("");
  const [country, setCountry] = useState(project.target_country || "");
  const [maxC, setMaxC] = useState(3);
  const [pick, setPick] = useState<number | null>(null);
  const list = results.data ?? [];
  const current = list.find((r) => r.id === pick) ?? list[0];
  const noProvider = status.data && !status.data.seo_provider.enabled;

  return (
    <div className="space-y-5">
      <Card title="Analyse competitors">
        <div className="grid gap-3 md:grid-cols-12">
          <div className="md:col-span-3"><Field label="Your domain"><input className={inputCls} value={domain} onChange={(e) => setDomain(e.target.value)} placeholder="example.com" /></Field></div>
          <div className="md:col-span-5"><Field label="Competitors (optional)" hint="Comma-separated. Leave empty to discover who competes with you in search."><input className={inputCls} value={comps} onChange={(e) => setComps(e.target.value)} placeholder="rival1.com, rival2.com" /></Field></div>
          <div className="md:col-span-2"><Field label="Country"><input className={inputCls} value={country} onChange={(e) => setCountry(e.target.value)} /></Field></div>
          <div className="md:col-span-2"><Field label="Compare with"><select className={inputCls} value={maxC} onChange={(e) => setMaxC(Number(e.target.value))}>{[1, 2, 3, 4, 5].map((n) => <option key={n} value={n}>{n} competitor{n > 1 ? "s" : ""}</option>)}</select></Field></div>
        </div>
        {noProvider && <div className="mt-3"><NoProviderNote what="Competitor keyword rankings" /></div>}
        <div className="mt-4">
          <RunWorkflow projectId={project.id} workflow="competitor_gap" label="Run competitor analysis" disabled={!domain.trim() && !comps.trim()}
            inputs={() => ({ domain: domain.trim(), competitors: lines(comps), country, max_competitors: maxC })}
            onDone={() => { setPick(null); results.reload(); }} />
        </div>
      </Card>
      <ErrorText error={results.error} />
      {list.length > 1 && (
        <div className="flex flex-wrap items-center gap-2 text-sm text-slate-600">History:
          <select className="rounded-md border border-slate-300 bg-white px-2 py-1" value={current?.id} onChange={(e) => setPick(Number(e.target.value))}>
            {list.map((r) => <option key={r.id} value={r.id}>{r.output.domain || "—"} vs {r.output.competitors.map((c) => c.domain).join(", ")} · {fmtDate(r.created_at)}</option>)}
          </select>
        </div>
      )}
      {!current ? (results.data && <Empty>No competitor analysis yet.{noProvider ? " It needs search data (see above)." : " Click Run competitor analysis."}</Empty>)
        : <GapView key={current.id} r={current} />}
    </div>
  );
}

function GapView({ r }: { r: AgentResult<GapResult> }) {
  const o = r.output;
  const [gaps, setGaps] = useState<Gap[]>(["missing"]);
  const [tab, setTab] = useState<"gaps" | "pages" | "structure" | "recs">("recs");
  const all = [o.me, ...o.competitors];
  const maxKw = Math.max(1, ...all.map((d) => d.keywords_ranked));
  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center gap-2 text-sm text-slate-600">
        <b className="text-slate-900">{o.domain || "(no domain)"}</b> vs {o.competitors.map((c) => c.domain).join(", ") || "none"} · {o.country} · {fmtDate(o.generated_at)} <DataLabel label="provider" /> <span className="text-xs">source: {o.provider}</span>
      </div>
      {o.errors.length > 0 && <details className="rounded-md bg-red-50 p-3 text-sm text-red-700"><summary>{o.errors.length} data source error(s)</summary><ul className="mt-1 list-disc pl-5">{o.errors.map((e, i) => <li key={i}>{e}</li>)}</ul></details>}

      <Card title="You vs competitors">
        <div className="overflow-x-auto"><table className="w-full min-w-[720px] text-sm">
          <thead className="border-b text-left text-xs uppercase text-slate-500"><tr>
            <th className="px-2 py-2">Domain</th><th className="px-2 py-2">Ranked keywords</th><th className="px-2 py-2 text-right">Top 3</th><th className="px-2 py-2 text-right">Top 10</th>
            <th className="px-2 py-2 text-right" title="Provider estimate, not real visits">Traffic est.</th><th className="px-2 py-2 text-right">You&apos;re missing</th><th className="px-2 py-2 text-right">Outranks you</th></tr></thead>
          <tbody>{all.map((d, i) => {
            const c = i > 0 ? (d as CompStats) : null;
            return (
              <tr key={d.domain + i} className={`border-b border-slate-100 ${i === 0 ? "bg-blue-50/60 font-medium" : ""}`}>
                <td className="px-2 py-2">{d.domain || "you"}{i === 0 && <span className="ml-2 rounded bg-blue-600 px-1.5 text-[10px] text-white">YOU</span>}</td>
                <td className="w-56 px-2 py-2"><div className="flex items-center gap-2"><Bar value={d.keywords_ranked} max={maxKw} color={i === 0 ? "bg-blue-600" : "bg-slate-400"} /><span className="w-12 text-right tabular-nums">{d.keywords_ranked.toLocaleString()}</span></div></td>
                <td className="px-2 py-2 text-right tabular-nums">{d.top3.toLocaleString()}</td>
                <td className="px-2 py-2 text-right tabular-nums">{d.top10.toLocaleString()}</td>
                <td className="px-2 py-2 text-right tabular-nums">{fmtNum(d.traffic_estimate) ?? <span className="text-xs italic text-slate-400">n/a</span>}</td>
                <td className="px-2 py-2 text-right tabular-nums text-red-700">{c ? c.missing_for_you.toLocaleString() : "—"}</td>
                <td className="px-2 py-2 text-right tabular-nums text-amber-700">{c ? c.outranks_you.toLocaleString() : "—"}</td>
              </tr>);
          })}</tbody>
        </table></div>
        {o.discovered.length > 0 && <p className="mt-2 text-xs text-slate-500">Other search competitors found: {o.discovered.filter((d) => !o.competitors.some((c) => c.domain === d.domain)).slice(0, 8).map((d) => `${d.domain} (${d.shared_keywords ?? "?"} shared)`).join(", ") || "none"}</p>}
      </Card>

      <div className="grid grid-cols-2 gap-3 md:grid-cols-3 lg:grid-cols-6">
        {GAPS.map((g) => (
          <button key={g.key} onClick={() => { setGaps(gaps.length === 1 && gaps[0] === g.key ? [] : [g.key]); setTab("gaps"); }}
            className={`rounded-xl border p-3 text-left shadow-sm transition ${g.cls} ${gaps.includes(g.key) && tab === "gaps" ? "ring-2 ring-blue-500" : ""}`} title={g.help}>
            <div className="text-xs font-semibold uppercase">{g.label}</div>
            <div className="text-2xl font-bold">{(o.summary[g.key] ?? 0).toLocaleString()}</div>
            <div className="text-[11px] opacity-80">{g.help}</div>
          </button>
        ))}
        <Kpi label="Missing volume / mo" value={fmtNum(o.summary.missing_volume)} tone="red" hint="searches you don't capture" />
      </div>

      <div className="flex flex-wrap gap-1 border-b border-slate-200">
        {([["recs", `Recommendations (${o.recommendations.length})`], ["gaps", `Keyword gaps (${o.rows.length})`], ["pages", "Top pages"], ["structure", "Content structure"]] as const).map(([k, l]) => (
          <button key={k} onClick={() => setTab(k)} className={`-mb-px border-b-2 px-3 py-2 text-sm font-medium ${tab === k ? "border-blue-600 text-blue-700" : "border-transparent text-slate-600 hover:text-slate-900"}`}>{l}</button>
        ))}
      </div>
      {tab === "recs" && <Recommendations recs={o.recommendations} />}
      {tab === "gaps" && <GapTable o={o} gaps={gaps} setGaps={setGaps} />}
      {tab === "pages" && <TopPages o={o} />}
      {tab === "structure" && <Structure o={o} />}
      <details className="text-xs text-slate-500"><summary>How each figure is produced</summary>
        <ul className="mt-1 list-disc pl-5">{Object.entries(o.labels).map(([k, v]) => <li key={k}><b>{k}</b>: {v}</li>)}</ul></details>
    </div>
  );
}

function Recommendations({ recs }: { recs: Rec[] }) {
  if (!recs.length) return <Empty>No recommendations: no gaps passed the rules.</Empty>;
  return (
    <div className="space-y-3">
      {recs.map((x, i) => (
        <Card key={i}>
          <div className="flex flex-wrap items-start justify-between gap-2">
            <div>
              <div className="flex items-center gap-2"><Pill value={x.priority} /><span className="text-xs uppercase text-slate-500">{x.type.replace(/_/g, " ")}</span></div>
              <h3 className="mt-1 font-semibold text-slate-900">{x.title}</h3>
              <p className="text-sm text-slate-700">{x.detail}</p>
              {x.keywords.length > 0 && <p className="mt-1 text-xs text-slate-500">Keywords: {x.keywords.join(", ")}</p>}
            </div>
            <DataLabel label="heuristic" />
          </div>
          <p className="mt-2 text-[11px] text-slate-400">Rule: {x.rule}</p>
        </Card>
      ))}
    </div>
  );
}

function GapTable({ o, gaps, setGaps }: { o: GapResult; gaps: Gap[]; setGaps: (g: Gap[]) => void }) {
  const [q, setQ] = useState("");
  const [minVol, setMinVol] = useState(""), [maxKd, setMaxKd] = useState("");
  const [intent, setIntent] = useState("");
  const [page, setPage] = useState(0);
  const comps = o.competitors.map((c) => c.domain);
  const rows = useMemo(() => o.rows.filter((r) =>
    (!gaps.length || gaps.includes(r.gap)) && (!q || r.keyword.includes(q.toLowerCase())) &&
    (!minVol || (r.volume ?? -1) >= Number(minVol)) && (!maxKd || (r.difficulty !== null && r.difficulty <= Number(maxKd))) &&
    (!intent || r.intent === intent)), [o.rows, gaps, q, minVol, maxKd, intent]);
  const { sorted, header } = useSorted(rows, { key: "opportunity", dir: "desc" });
  const per = 50, pages = Math.max(1, Math.ceil(sorted.length / per));
  const view = sorted.slice(page * per, page * per + per);
  const pos = (p: number | null | undefined, url?: string | null) => p
    ? <a href={url ?? undefined} target="_blank" rel="noreferrer" title={url ?? ""} className={`font-semibold ${p <= 3 ? "text-green-700" : p <= 10 ? "text-blue-700" : "text-amber-600"}`}>#{p}</a>
    : <span className="text-xs text-slate-300">—</span>;
  return (
    <Card>
      <div className="mb-3 flex flex-wrap items-center gap-2">
        {GAPS.map((g) => <Chip key={g.key} active={gaps.includes(g.key)} onClick={() => { setGaps(gaps.includes(g.key) ? gaps.filter((x) => x !== g.key) : [...gaps, g.key]); setPage(0); }}>{g.label} ({o.summary[g.key] ?? 0})</Chip>)}
      </div>
      <div className="mb-3 flex flex-wrap items-center gap-2">
        <SearchBox value={q} onChange={(v) => { setQ(v); setPage(0); }} placeholder="Filter keywords..." />
        <input className="w-28 rounded-md border border-slate-300 px-2 py-2 text-sm" type="number" placeholder="Min volume" value={minVol} onChange={(e) => { setMinVol(e.target.value); setPage(0); }} />
        <input className="w-24 rounded-md border border-slate-300 px-2 py-2 text-sm" type="number" placeholder="Max KD" value={maxKd} onChange={(e) => { setMaxKd(e.target.value); setPage(0); }} />
        <select className="rounded-md border border-slate-300 bg-white px-2 py-2 text-sm" value={intent} onChange={(e) => { setIntent(e.target.value); setPage(0); }}>
          <option value="">Any intent</option>{["informational", "commercial", "transactional", "navigational"].map((i) => <option key={i}>{i}</option>)}
        </select>
        <Button variant="secondary" onClick={() => downloadCsv(`keyword-gap-${o.domain}.csv`, sorted.map((r) => ({
          keyword: r.keyword, gap: r.gap, volume: r.volume, difficulty: r.difficulty, cpc: r.cpc, intent: r.intent, my_position: r.my_position, my_url: r.my_url,
          ...Object.fromEntries(comps.map((c) => [`${c}_position`, r.competitor_positions[c] ?? null])),
          ...Object.fromEntries(comps.map((c) => [`${c}_url`, r.competitor_urls[c] ?? null])), opportunity: r.opportunity })))}>Export CSV ({sorted.length})</Button>
      </div>
      <div className="overflow-x-auto"><table className="w-full min-w-[800px] text-sm">
        <thead className="border-b text-left text-xs uppercase text-slate-500"><tr>
          {header("keyword", "Keyword")}{header("gap", "Gap")}{header("volume", "Volume", "text-right")}{header("difficulty", "KD")}{header("intent", "Intent")}
          {header("my_position", "You")}{comps.map((c) => <th key={c} className="max-w-28 truncate px-2 py-2 font-medium" title={c}>{c}</th>)}{header("opportunity", "Opp.")}
        </tr></thead>
        <tbody>{view.map((r) => (
          <tr key={r.keyword} className="border-b border-slate-100 hover:bg-slate-50">
            <td className="px-2 py-1.5 font-medium text-slate-900">{r.keyword}</td>
            <td className="px-2 py-1.5"><span className={`rounded border px-1.5 py-0.5 text-[11px] font-medium ${GAPS.find((g) => g.key === r.gap)?.cls}`}>{r.gap}</span></td>
            <td className="px-2 py-1.5 text-right tabular-nums">{fmtNum(r.volume) ?? <span className="text-xs italic text-slate-400">n/a</span>}</td>
            <td className="px-2 py-1.5"><KdBadge kd={r.difficulty} /></td>
            <td className="px-2 py-1.5"><IntentTag intent={r.intent} label={r.intent_label} /></td>
            <td className="px-2 py-1.5">{pos(r.my_position, r.my_url)}</td>
            {comps.map((c) => <td key={c} className="px-2 py-1.5">{pos(r.competitor_positions[c], r.competitor_urls[c])}</td>)}
            <td className="px-2 py-1.5 tabular-nums">{r.opportunity === null ? <span className="text-xs italic text-slate-400">n/a</span> : Math.round(r.opportunity)}</td>
          </tr>))}</tbody>
      </table>{view.length === 0 && <Empty>No keywords match these filters.</Empty>}</div>
      <div className="mt-3 flex items-center justify-between text-sm text-slate-600">
        <span>{sorted.length} of {o.rows.length} keywords</span>
        <div className="flex items-center gap-2"><Button variant="secondary" disabled={page === 0} onClick={() => setPage(page - 1)}>Prev</Button><span>Page {page + 1} / {pages}</span><Button variant="secondary" disabled={page >= pages - 1} onClick={() => setPage(page + 1)}>Next</Button></div>
      </div>
    </Card>
  );
}

function TopPages({ o }: { o: GapResult }) {
  const doms = Object.keys(o.top_pages);
  if (!doms.length) return <Empty>No top-page data returned.</Empty>;
  return (
    <div className="grid gap-4 lg:grid-cols-2">
      {doms.map((d) => {
        const pages = o.top_pages[d];
        const max = Math.max(1, ...pages.map((p) => p.traffic_estimate ?? 0));
        return (
          <Card key={d} title={<span>{d} {d === o.domain && <span className="ml-1 rounded bg-blue-600 px-1.5 text-[10px] text-white">YOU</span>}</span>}
            actions={<Button variant="secondary" onClick={() => downloadCsv(`top-pages-${d}.csv`, pages)}>CSV</Button>}>
            {!pages.length ? <Empty>No pages returned.</Empty> : (
              <table className="w-full text-sm"><thead className="text-left text-xs uppercase text-slate-500"><tr><th className="py-1">Page</th><th className="py-1 text-right">Keywords</th><th className="py-1 text-right">Top 3</th><th className="w-32 py-1">Traffic est.</th></tr></thead>
                <tbody>{pages.map((p) => (
                  <tr key={p.url} className="border-t border-slate-100">
                    <td className="max-w-xs truncate py-1.5 pr-2"><a className="text-blue-700 hover:underline" href={p.url} target="_blank" rel="noreferrer" title={p.url}>{p.url.replace(/^https?:\/\/(www\.)?/, "")}</a></td>
                    <td className="py-1.5 text-right tabular-nums">{fmtNum(p.keywords) ?? "n/a"}</td>
                    <td className="py-1.5 text-right tabular-nums">{p.top3}</td>
                    <td className="py-1.5 pl-2"><div className="flex items-center gap-1"><Bar value={p.traffic_estimate ?? 0} max={max} /><span className="w-12 text-right text-xs tabular-nums">{fmtNum(p.traffic_estimate !== null ? Math.round(p.traffic_estimate) : null) ?? "n/a"}</span></div></td>
                  </tr>))}</tbody></table>)}
          </Card>
        );
      })}
    </div>
  );
}

function Structure({ o }: { o: GapResult }) {
  const rows = Object.entries(o.structure).flatMap(([d, ps]) => ps.map((p) => ({ domain: d, ...p })));
  if (!rows.length) return <Empty>No pages were crawled.</Empty>;
  const yes = (b?: boolean) => (b ? <span className="text-green-700">✓</span> : <span className="text-slate-300">✗</span>);
  return (
    <Card title={<span>Content structure of top pages <DataLabel label="measured" /></span>}
      actions={<Button variant="secondary" onClick={() => downloadCsv(`structure-${o.domain}.csv`, rows.map((r) => ({ ...r, h2: (r.h2 ?? []).join(" | "), schema: (r.schema ?? []).join(" ") })))}>CSV</Button>}>
      <p className="mb-2 text-xs text-slate-500">Up to three top pages per domain, crawled by our crawler (robots.txt respected). Click a row to see its H2 outline.</p>
      <div className="overflow-x-auto"><table className="w-full min-w-[820px] text-sm">
        <thead className="border-b text-left text-xs uppercase text-slate-500"><tr><th className="px-2 py-2">Page</th><th className="px-2 py-2 text-right">Words</th><th className="px-2 py-2 text-right">H2</th><th className="px-2 py-2 text-right">H3</th><th className="px-2 py-2 text-right">FAQ</th><th className="px-2 py-2 text-right">Lists/tables</th><th className="px-2 py-2">Author</th><th className="px-2 py-2">Date</th><th className="px-2 py-2">Schema</th></tr></thead>
        <tbody>{rows.map((r, i) => (
          <tr key={i} className={`border-b border-slate-100 align-top ${r.domain === o.domain ? "bg-blue-50/50" : ""}`}>
            <td className="max-w-sm px-2 py-1.5">
              <div className="text-[11px] text-slate-500">{r.domain}</div>
              {r.error ? <span className="text-xs text-red-600">{r.url}: {r.error}</span> : (
                <details><summary className="cursor-pointer truncate text-slate-900">{r.title || r.url}</summary>
                  <ol className="mt-1 list-decimal pl-5 text-xs text-slate-600">{(r.h2 ?? []).map((h, j) => <li key={j}>{h}</li>)}</ol></details>)}
            </td>
            <td className="px-2 py-1.5 text-right tabular-nums">{r.word_count?.toLocaleString() ?? "—"}</td>
            <td className="px-2 py-1.5 text-right">{r.h2_count ?? "—"}</td><td className="px-2 py-1.5 text-right">{r.h3_count ?? "—"}</td>
            <td className="px-2 py-1.5 text-right">{r.faq_questions ?? "—"}</td><td className="px-2 py-1.5 text-right">{r.lists_tables ?? "—"}</td>
            <td className="px-2 py-1.5">{r.error ? "" : yes(r.has_author)}</td><td className="px-2 py-1.5">{r.error ? "" : yes(r.has_date)}</td>
            <td className="px-2 py-1.5 text-xs">{(r.schema ?? []).join(", ") || "—"}</td>
          </tr>))}</tbody>
      </table></div>
    </Card>
  );
}
