"use client";

import { useMemo, useState } from "react";
import { AgentResult, Project, SystemStatus, api } from "@/lib/api";
import { Button, Card, DataLabel, Empty, ErrorText, Field, inputCls } from "../ui";
import { RunWorkflow, fmtDate, useData } from "../tabs/common";
import GridMap, { MapPoint, rankColor } from "./GridMap";
import { Kpi, NoProviderNote, SearchBox, downloadCsv, useSorted } from "./shared";

type Point = { row: number; col: number; lat: number; lng: number; distance_km: number; rank: number | null; error: string; top3: string[] };
type Metrics = { avg_rank_found: number | null; avg_rank_all: number; top3_share: number; found_share: number; reach_km: number };
type Biz = Metrics & { key: string; title: string; domain: string | null; category: string | null; address: string | null; rating: number | null; reviews: number | null; is_target: boolean; ranks: (number | null)[]; position: number };
type Grid = {
  keyword: string; center: { lat: number; lng: number }; size: number; radius_km: number; zoom: number; language: string;
  target: { name: string; place_id: string; cid: string; domain: string }; scanned_at: string; provider: string;
  points: Point[]; metrics: Metrics & { top_competitor_top3_share: number; competitors_seen: number; target_found: boolean };
  leaderboard: Biz[]; errors: string[]; points_failed: number; labels: Record<string, string>;
};

/** Same geometry as the backend (rank_grid.grid_points), used to preview the grid before paying for a scan. */
function previewPoints(lat: number, lng: number, size: number, radiusKm: number) {
  const step = (2 * radiusKm) / (size - 1), half = Math.floor(size / 2), pts: MapPoint[] = [];
  for (let r = 0; r < size; r++) for (let c = 0; c < size; c++) {
    pts.push({ lat: lat + ((half - r) * step) / 110.574, lng: lng + ((c - half) * step) / (111.32 * Math.cos((lat * Math.PI) / 180)), rank: undefined });
  }
  return pts;
}

export default function RankGrid({ project }: { project: Project }) {
  const results = useData<AgentResult<Grid>[]>(`/api/projects/${project.id}/results?result_type=rank_grid`);
  const status = useData<SystemStatus>("/api/status");
  const [keyword, setKeyword] = useState(() => new URLSearchParams(window.location.search).get("keyword") || project.main_keyword || "");
  const [biz, setBiz] = useState(project.business_name || "");
  const [placeId, setPlaceId] = useState("");
  const [address, setAddress] = useState("");
  const [lat, setLat] = useState(""), [lng, setLng] = useState("");
  const [size, setSize] = useState(5), [radius, setRadius] = useState(3);
  const [found, setFound] = useState<{ name: string; lat: number; lng: number }[]>([]);
  const [geoErr, setGeoErr] = useState(""), [geoBusy, setGeoBusy] = useState(false);
  const [pick, setPick] = useState<number | null>(null);
  const [mode, setMode] = useState<"result" | "preview">("result");

  const list = results.data ?? [];
  const current = list.find((r) => r.id === pick) ?? list[0];
  const noProvider = status.data && !status.data.seo_provider.enabled;
  const latN = Number(lat), lngN = Number(lng);
  const hasCenter = lat !== "" && lng !== "" && Number.isFinite(latN) && Number.isFinite(lngN) && Math.abs(latN) <= 90 && Math.abs(lngN) <= 180;
  const preview = useMemo(() => (hasCenter ? previewPoints(latN, lngN, size, radius) : []), [hasCenter, latN, lngN, size, radius]);

  const find = async () => {
    setGeoErr(""); setGeoBusy(true);
    try {
      const r = await api.get<{ name: string; lat: number; lng: number }[]>(`/api/geocode?q=${encodeURIComponent(address)}`);
      setFound(r);
      if (!r.length) setGeoErr("No place found. Try a fuller address, or paste coordinates.");
      else { setLat(r[0].lat.toFixed(6)); setLng(r[0].lng.toFixed(6)); setMode("preview"); }
    } catch (e) { setGeoErr(e instanceof Error ? e.message : "Geocoding failed"); }
    setGeoBusy(false);
  };

  return (
    <div className="space-y-5">
      <Card title="Set up a scan">
        <div className="grid gap-3 md:grid-cols-12">
          <div className="md:col-span-4"><Field label="Keyword"><input className={inputCls} value={keyword} onChange={(e) => setKeyword(e.target.value)} placeholder="e.g. dentist" /></Field></div>
          <div className="md:col-span-4"><Field label="Business name (as on Google Maps)"><input className={inputCls} value={biz} onChange={(e) => setBiz(e.target.value)} /></Field></div>
          <div className="md:col-span-4"><Field label="Place ID (optional, most exact)"><input className={inputCls} value={placeId} onChange={(e) => setPlaceId(e.target.value)} placeholder="ChIJ..." /></Field></div>
          <div className="md:col-span-6"><Field label="Centre: address or place">
            <div className="flex gap-2"><input className={inputCls} value={address} onChange={(e) => setAddress(e.target.value)} onKeyDown={(e) => e.key === "Enter" && address.trim().length >= 3 && find()} placeholder="Business address" />
              <Button variant="secondary" disabled={geoBusy || address.trim().length < 3} onClick={find}>{geoBusy ? "..." : "Find"}</Button></div>
          </Field></div>
          <div className="md:col-span-3"><Field label="Latitude"><input className={inputCls} value={lat} onChange={(e) => { setLat(e.target.value); setMode("preview"); }} /></Field></div>
          <div className="md:col-span-3"><Field label="Longitude"><input className={inputCls} value={lng} onChange={(e) => { setLng(e.target.value); setMode("preview"); }} /></Field></div>
          {found.length > 1 && <div className="md:col-span-12"><select className={inputCls} onChange={(e) => { const f = found[Number(e.target.value)]; setLat(f.lat.toFixed(6)); setLng(f.lng.toFixed(6)); }}>
            {found.map((f, i) => <option key={i} value={i}>{f.name}</option>)}</select></div>}
          <div className="md:col-span-12"><ErrorText error={geoErr} /></div>
          <div className="md:col-span-4"><Field label="Grid size"><div className="flex gap-1">{[3, 5, 7, 9].map((n) => (
            <button key={n} onClick={() => { setSize(n); setMode("preview"); }} className={`flex-1 rounded-md border px-2 py-2 text-sm ${size === n ? "border-blue-600 bg-blue-600 text-white" : "border-slate-300 bg-white"}`}>{n}×{n}</button>))}</div></Field></div>
          <div className="md:col-span-4"><Field label={`Radius: ${radius} km`} hint="Distance from the centre to the outer ring"><input type="range" min={0.5} max={25} step={0.5} value={radius} onChange={(e) => { setRadius(Number(e.target.value)); setMode("preview"); }} className="w-full" /></Field></div>
          <div className="md:col-span-4 rounded-md bg-slate-50 p-3 text-sm text-slate-700">
            <b>{size * size} grid points</b> = {size * size} live Google Maps searches. Points are {((2 * radius) / (size - 1)).toFixed(2)} km apart.
          </div>
        </div>
        {noProvider && <div className="mt-3"><NoProviderNote what="The rank grid" /></div>}
        <div className="mt-4 flex flex-wrap items-center gap-3">
          {hasCenter && <Button variant="secondary" onClick={() => setMode("preview")}>Preview grid on map</Button>}
          <RunWorkflow projectId={project.id} workflow="rank_grid" label={`Scan ${size * size} points`}
            disabled={!hasCenter || !keyword.trim() || (!biz.trim() && !placeId.trim()) || Boolean(noProvider)}
            inputs={() => ({ keyword: keyword.trim(), business_name: biz.trim(), place_id: placeId.trim(), lat: latN, lng: lngN, size, radius_km: radius })}
            onDone={() => { setPick(null); setMode("result"); results.reload(); }} />
        </div>
      </Card>

      {mode === "preview" && hasCenter && (
        <Card title="Grid preview (not scanned yet)">
          <GridMap center={{ lat: latN, lng: lngN }} points={preview} scanned={false} />
          {current && <button className="mt-2 text-sm text-blue-700 hover:underline" onClick={() => setMode("result")}>← Back to last scan</button>}
        </Card>
      )}
      <ErrorText error={results.error} />
      {mode === "result" && list.length > 1 && (
        <div className="flex flex-wrap items-center gap-2 text-sm text-slate-600">History:
          <select className="rounded-md border border-slate-300 bg-white px-2 py-1" value={current?.id} onChange={(e) => setPick(Number(e.target.value))}>
            {list.map((r) => <option key={r.id} value={r.id}>{r.output.keyword} · {r.output.size}×{r.output.size} · {r.output.metrics.top3_share}% top-3 · {fmtDate(r.created_at)}</option>)}
          </select>
        </div>
      )}
      {mode === "result" && (!current ? (results.data && <Empty>No scans yet. Find your business location, preview the grid, then scan.</Empty>)
        : <GridView key={current.id} r={current} prev={list[list.indexOf(current) + 1]} />)}
    </div>
  );
}

function GridView({ r, prev }: { r: AgentResult<Grid>; prev?: AgentResult<Grid> }) {
  const o = r.output;
  const [show, setShow] = useState<string | null>(null);   // leaderboard key whose grid is shown; null = target
  const [sel, setSel] = useState<number | null>(null);
  const [q, setQ] = useState("");
  const shownBiz = show ? o.leaderboard.find((b) => b.key === show) : null;
  const points: MapPoint[] = useMemo(() => o.points.map((p, i) => ({
    lat: p.lat, lng: p.lng, rank: shownBiz ? shownBiz.ranks[i] : p.rank, error: p.error, label: `${p.distance_km} km`,
  })), [o.points, shownBiz]);
  const m = o.metrics;
  const comparable = prev && prev.output.keyword === o.keyword ? prev.output.metrics : null;
  const delta = (now: number | null, before: number | null | undefined, lowerBetter = false) => {
    if (now === null || before === null || before === undefined) return undefined;
    const d = Math.round((now - before) * 10) / 10;
    if (!d) return "no change vs previous scan";
    const good = lowerBetter ? d < 0 : d > 0;
    return <span className={good ? "text-green-700" : "text-red-600"}>{d > 0 ? "+" : ""}{d} vs previous scan</span>;
  };
  const board = o.leaderboard.filter((b) => !q || b.title.toLowerCase().includes(q.toLowerCase()) || (b.category ?? "").toLowerCase().includes(q.toLowerCase()));
  const { sorted, header } = useSorted(board, { key: "position", dir: "asc" });
  const point = sel !== null ? o.points[sel] : null;

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center gap-2 text-sm text-slate-600">
        <b className="text-slate-900">“{o.keyword}”</b> · {o.size}×{o.size} grid · {o.radius_km} km radius · target <b>{o.target.name || o.target.place_id || o.target.domain}</b> · {fmtDate(o.scanned_at)} <DataLabel label="provider" />
        <span className="text-xs">source: {o.provider}</span>
      </div>
      {!m.target_found && <div className="rounded-md border border-amber-300 bg-amber-50 p-3 text-sm text-amber-900">Your business was not found in the top 20 at any point. Check the business name matches Google Maps exactly, or use the Place ID.</div>}
      {o.points_failed > 0 && <details className="rounded-md bg-red-50 p-3 text-sm text-red-700"><summary>{o.points_failed} point(s) failed: shown with “!” and counted as not found</summary><ul className="list-disc pl-5">{o.errors.map((e, i) => <li key={i}>{e}</li>)}</ul></details>}

      <div className="grid grid-cols-2 gap-3 md:grid-cols-3 lg:grid-cols-5">
        <Kpi label="Top-3 share" value={`${m.top3_share}%`} tone={m.top3_share >= 50 ? "green" : m.top3_share >= 20 ? "amber" : "red"} hint={delta(m.top3_share, comparable?.top3_share) ?? "% of points in the map pack"} />
        <Kpi label="Avg rank (all points)" value={m.avg_rank_all} hint={delta(m.avg_rank_all, comparable?.avg_rank_all, true) ?? "not found counts as 21"} />
        <Kpi label="Avg rank (where found)" value={m.avg_rank_found} hint={`found at ${m.found_share}% of points`} />
        <Kpi label="Top-3 reach" value={`${m.reach_km} km`} hint="furthest point in the top 3" tone="blue" />
        <Kpi label="Best competitor" value={`${m.top_competitor_top3_share}%`} hint={`top-3 share · ${m.competitors_seen} businesses seen`} />
      </div>

      <div className="grid gap-4 lg:grid-cols-3">
        <div className="lg:col-span-2">
          <Card title={<span>Ranking map: {shownBiz ? shownBiz.title : "your business"}</span>}
            actions={shownBiz ? <Button variant="secondary" onClick={() => setShow(null)}>Show my grid</Button> : undefined}>
            <GridMap center={o.center} points={points} scanned selected={sel} onSelect={setSel} />
            <div className="mt-2 flex flex-wrap gap-3 text-xs text-slate-600">
              {[["1-3", 2], ["4-10", 5], ["11-20", 15], ["not in top 20", null]].map(([l, v]) => <span key={String(l)} className="flex items-center gap-1"><span className="h-3 w-3 rounded-full" style={{ background: rankColor(v as number | null) }} />{l}</span>)}
              <span className="text-slate-400">Click a point for its top 3.</span>
            </div>
          </Card>
        </div>
        <Card title="Point details">
          {!point ? <Empty>Click any point on the map.</Empty> : (
            <div className="space-y-2 text-sm">
              <div className="text-slate-600">Row {point.row + 1}, column {point.col + 1} · {point.distance_km} km from centre</div>
              <div className="text-slate-500">{point.lat.toFixed(5)}, {point.lng.toFixed(5)}</div>
              <div className="text-base">Your rank: <b style={{ color: rankColor(point.rank) }}>{point.rank ? `#${point.rank}` : "not in top 20"}</b></div>
              {point.error ? <ErrorText error={point.error} /> : (
                <ol className="list-decimal space-y-1 pl-5">{point.top3.map((t, i) => <li key={i} className={o.leaderboard.find((b) => b.title === t)?.is_target ? "font-semibold text-blue-700" : ""}>{t}</li>)}</ol>)}
            </div>)}
        </Card>
      </div>

      <Card title={`Competitor leaderboard (${o.leaderboard.length})`}
        actions={<><SearchBox value={q} onChange={setQ} placeholder="Filter by name or category" />
          <Button variant="secondary" onClick={() => downloadCsv(`rank-grid-${o.keyword}.csv`, sorted.map(({ ranks, key, ...b }) => ({ ...b, place_key: key, ranks: ranks.map((x) => x ?? "-").join(" ") })))}>Export CSV</Button></>}>
        <p className="mb-2 text-xs text-slate-500">Every business seen in the top 20 at any point, ordered by average rank over all points. Click a row to see its grid on the map.</p>
        <div className="overflow-x-auto"><table className="w-full min-w-[820px] text-sm">
          <thead className="border-b text-left text-xs uppercase text-slate-500"><tr>
            {header("position", "#")}{header("title", "Business")}{header("category", "Category")}{header("top3_share", "Top-3 share", "text-right")}
            {header("avg_rank_all", "Avg rank (all)", "text-right")}{header("avg_rank_found", "Avg rank (found)", "text-right")}{header("found_share", "Found at", "text-right")}
            {header("rating", "Rating", "text-right")}{header("reviews", "Reviews", "text-right")}
          </tr></thead>
          <tbody>{sorted.map((b) => (
            <tr key={b.key} onClick={() => setShow(b.is_target ? null : b.key)}
              className={`cursor-pointer border-b border-slate-100 hover:bg-slate-50 ${b.is_target ? "bg-blue-50 font-medium" : ""} ${show === b.key ? "ring-2 ring-inset ring-blue-500" : ""}`}>
              <td className="px-2 py-1.5">{b.position}</td>
              <td className="px-2 py-1.5">{b.title}{b.is_target && <span className="ml-2 rounded bg-blue-600 px-1.5 text-[10px] text-white">YOU</span>}<div className="text-[11px] text-slate-400">{b.address}</div></td>
              <td className="px-2 py-1.5 text-xs text-slate-600">{b.category ?? "—"}</td>
              <td className="px-2 py-1.5 text-right tabular-nums">{b.top3_share}%</td>
              <td className="px-2 py-1.5 text-right tabular-nums">{b.avg_rank_all}</td>
              <td className="px-2 py-1.5 text-right tabular-nums">{b.avg_rank_found ?? "—"}</td>
              <td className="px-2 py-1.5 text-right tabular-nums">{b.found_share}%</td>
              <td className="px-2 py-1.5 text-right tabular-nums">{b.rating ?? "—"}</td>
              <td className="px-2 py-1.5 text-right tabular-nums">{b.reviews?.toLocaleString() ?? "—"}</td>
            </tr>))}</tbody>
        </table></div>
      </Card>
      <details className="text-xs text-slate-500"><summary>How these metrics are calculated</summary>
        <ul className="mt-1 list-disc pl-5">
          <li><b>Top-3 share</b>: % of grid points where the business is in the Google Maps top 3 (the local pack).</li>
          <li><b>Avg rank (all)</b>: average position over every point; “not in top 20” counts as 21.</li>
          <li><b>Avg rank (found)</b>: average position only over the points where it appears in the top 20.</li>
          <li><b>Top-3 reach</b>: distance from the centre to the furthest point where it is in the top 3.</li>
          {Object.entries(o.labels).map(([k, v]) => <li key={k}><b>{k}</b>: {v}</li>)}
        </ul></details>
    </div>
  );
}
