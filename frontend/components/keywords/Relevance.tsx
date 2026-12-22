"use client";

import { useState } from "react";
import { downloadCsv } from "../insights/shared";
import { Relevance } from "./types";

const KIND: Record<string, string> = { other_location: "Other places", off_topic: "Off-topic", limit: "Over the depth limit" };

/** Where the research was focused and what was left out, with the reason for every hidden keyword. */
export default function RelevancePanel({ rel, seed, onChangeSearch }: { rel: Relevance; seed: string; onChangeSearch?: () => void }) {
  const [open, setOpen] = useState(false);
  const [kind, setKind] = useState<string>("other_location");
  const a = rel.area;
  const byKind = rel.excluded.reduce<Record<string, typeof rel.excluded>>((m, e) => { (m[e.kind] ||= []).push(e); return m; }, {});
  const kinds = Object.keys(KIND).filter((k) => byKind[k]?.length);
  const shown = byKind[kind] ?? byKind[kinds[0]] ?? [];
  return (
    <section className="rounded-xl border border-violet-200 bg-violet-50/50 p-4 text-sm">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div className="min-w-0">
          <h3 className="font-semibold text-slate-900">
            {a.places.length ? <>Focused on your service area: {a.places.slice(0, 6).map((p) => p.label.split(",")[0]).join(", ")}{a.places.length > 6 ? ` +${a.places.length - 6}` : ""}</>
              : "No service area found: keywords are not filtered by location"}
          </h3>
          <p className="mt-0.5 text-slate-600">
            {a.places.length ? <>From {a.source}{rel.site_read.pages && a.source.includes("website") ? ` (${rel.site_read.pages} pages read)` : ""}. </> : null}
            Searchers in <b>{a.audience_country}</b>. Wrong area? Type your city in <b>City / area</b> and run again.
          </p>
          {a.notes.map((n) => <p key={n} className="mt-0.5 text-xs text-slate-500">{n}</p>)}
        </div>
        <div className="flex gap-2">
          {rel.excluded_total > 0 && <button onClick={() => setOpen(!open)} className="rounded-lg border border-violet-300 bg-white px-3 py-1.5 font-medium text-violet-800 hover:bg-violet-50">
            {open ? "Hide" : "Show"} {rel.excluded_total} left out</button>}
          {onChangeSearch && <button onClick={onChangeSearch} className="rounded-lg border border-slate-300 bg-white px-3 py-1.5 font-medium hover:bg-slate-50">Change area</button>}
        </div>
      </div>
      <p className="mt-2 text-xs text-slate-500">
        Kept: {rel.counts.in_area ?? 0} in your area · {rel.counts.none ?? 0} with no place · {rel.counts.nearby ?? 0} elsewhere in the same country (flagged).
        Left out: {rel.counts.other_location ?? 0} about other places · {rel.counts.off_topic ?? 0} off-topic{byKind.limit?.length ? ` · ${byKind.limit.length} over the depth limit` : ""}.
        Rules, not a model: {rel.method}.
      </p>
      {open && rel.excluded_total > 0 && (
        <div className="mt-3 rounded-lg border border-slate-200 bg-white">
          <div className="flex flex-wrap items-center gap-1 border-b border-slate-100 p-2">
            {kinds.map((k) => <button key={k} onClick={() => setKind(k)} className={`rounded-md px-2.5 py-1 text-xs font-medium ${(byKind[kind] ? kind : kinds[0]) === k ? "bg-slate-900 text-white" : "text-slate-600 hover:bg-slate-100"}`}>{KIND[k]} ({byKind[k].length})</button>)}
            <button onClick={() => downloadCsv(`left-out-${seed}.csv`, rel.excluded.map((e) => ({ keyword: e.keyword, reason: e.reason })))} className="ml-auto rounded-md border border-slate-300 px-2.5 py-1 text-xs font-medium hover:bg-slate-50">CSV</button>
          </div>
          <ul className="max-h-72 divide-y divide-slate-100 overflow-y-auto">
            {shown.map((e) => <li key={e.keyword} className="flex flex-wrap justify-between gap-2 px-3 py-1.5"><span>{e.keyword}</span><span className="text-xs text-slate-500">{e.reason}</span></li>)}
          </ul>
        </div>)}
    </section>);
}
