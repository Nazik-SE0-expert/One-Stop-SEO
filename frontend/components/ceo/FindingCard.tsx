"use client";

import { useState } from "react";
import { api } from "@/lib/api";
import { BASIS, CATEGORY, PRIORITY, ago, day, type Finding, type Priority } from "./types";

export function PriorityBadge({ p }: { p: Priority }) {
  const x = PRIORITY[p];
  return (
    <span className={`inline-flex items-center gap-1 rounded-full px-2 py-0.5 text-[11px] font-semibold ring-1 ${x.cls}`}>
      <span aria-hidden>{x.icon}</span>{p} · {x.label}
    </span>
  );
}

function Row({ label, children }: { label: string; children: React.ReactNode }) {
  if (!children) return null;
  return (
    <div className="grid gap-1 sm:grid-cols-[150px_minmax(0,1fr)]">
      <dt className="text-xs font-semibold uppercase tracking-wide text-slate-500">{label}</dt>
      <dd className="text-sm text-slate-800 [overflow-wrap:anywhere]">{children}</dd>
    </div>
  );
}

function Evidence({ ev }: { ev: Record<string, unknown> }) {
  const keys = Object.keys(ev || {});
  if (!keys.length) return null;
  return (
    <details className="rounded-md bg-slate-50 p-2 text-xs">
      <summary className="cursor-pointer font-medium text-slate-700">Evidence ({keys.join(", ")})</summary>
      <pre className="mt-2 max-h-72 overflow-auto whitespace-pre-wrap break-words text-[11px] text-slate-700">{JSON.stringify(ev, null, 2)}</pre>
    </details>
  );
}

/** One finding with its evidence, recommendation and the owner's controls. The controls only change CEO records. */
const EVENT: Record<string, string> = { found: "found", resolved: "resolved (re-checked: gone)", reopened: "re-opened (seen again)",
  escalated: "raised the priority", status: "changed status", decision: "decision", note: "note" };

export function FindingCard({ f, onChange, defaultOpen = false }: { f: Finding; onChange?: (f: Finding) => void; defaultOpen?: boolean }) {
  const [open, setOpen] = useState(defaultOpen);
  const [busy, setBusy] = useState(false);
  const [note, setNote] = useState(f.decision_note);
  const [err, setErr] = useState("");

  async function patch(body: Partial<Pick<Finding, "status" | "decision" | "decision_note">>) {
    setBusy(true); setErr("");
    try { onChange?.(await api.patch<Finding>(`/api/ceo/findings/${f.id}`, body)); }
    catch (e) { setErr((e as Error).message); }
    finally { setBusy(false); }
  }

  const btn = "rounded-md border px-2.5 py-1 text-xs font-medium disabled:opacity-50";
  return (
    <article className={`rounded-xl border bg-white p-4 shadow-sm ${f.status === "dismissed" || f.status === "resolved" ? "opacity-70" : ""} ${f.priority === "P0" ? "border-red-300" : "border-slate-200"}`}>
      <div className="flex flex-wrap items-center gap-2 text-xs text-slate-500">
        <PriorityBadge p={f.priority} />
        <span className="rounded-full bg-violet-50 px-2 py-0.5 font-medium text-violet-700">{CATEGORY[f.category] ?? f.category}</span>
        {f.module && f.module !== (CATEGORY[f.category] ?? f.category) && <span className="min-w-0 truncate">{f.module}</span>}
        <span className="ml-auto whitespace-nowrap" title={f.first_seen}>{ago(f.first_seen)}{f.occurrences > 1 ? ` · seen ${f.occurrences}×` : ""}</span>
      </div>
      <button onClick={() => setOpen(!open)} aria-expanded={open} className="mt-2 block w-full text-left">
        <h3 className="text-[15px] font-semibold text-slate-900 [overflow-wrap:anywhere]">{f.title}</h3>
        <p className="mt-1 text-sm text-slate-600 [overflow-wrap:anywhere]">{f.recommendation || f.finding}</p>
      </button>
      <div className="mt-2 flex flex-wrap items-center gap-2 text-xs text-slate-500">
        <span title={f.confidence_note}>Confidence {f.confidence}%</span>
        <span>·</span><span title={BASIS[f.basis]}>{BASIS[f.basis]?.split(":")[0] ?? f.basis}</span>
        {f.status === "resolved" ? <span className="rounded-full bg-emerald-50 px-2 py-0.5 font-medium text-emerald-700" title="The CEO re-checked and the problem is gone">Resolved ✓</span>
          : f.status !== "new" && <><span>·</span><span className="font-medium text-slate-700">{f.status}</span></>}
        {f.decision && <span className="rounded-full bg-emerald-50 px-2 py-0.5 font-medium text-emerald-700">You: {f.decision}</span>}
        <button onClick={() => setOpen(!open)} className="ml-auto font-medium text-violet-700 hover:underline">{open ? "Less" : "Details"}</button>
      </div>
      {open && (
        <div className="mt-3 space-y-3 border-t border-slate-100 pt-3">
          <dl className="space-y-2">
            <Row label="Finding">{f.finding}</Row>
            <Row label="Problem">{f.problem}</Row>
            <Row label="Impact">{f.impact}</Row>
            <Row label="Recommendation">{f.recommendation}</Row>
            <Row label="How to do it">{f.guidance}</Row>
            <Row label="Expected benefit">{f.expected_benefit}</Row>
            <Row label="Verify by">{f.verification}</Row>
            <Row label="Difficulty">{f.difficulty}</Row>
            <Row label="Confidence">{`${f.confidence}% — ${f.confidence_note}`}</Row>
            <Row label="Sources">{f.sources?.length ? (
              <ul className="space-y-1">{f.sources.map((s, i) => (
                <li key={i}><a href={s.url} target="_blank" rel="noreferrer noopener" className="text-violet-700 hover:underline">{s.title || s.url}</a>
                  {s.published && <span className="text-slate-500"> · {day(s.published)}</span>}</li>))}</ul>) : null}</Row>
          </dl>
          <Evidence ev={f.evidence} />
          {f.history?.length > 0 && (
            <details className="rounded-lg border border-slate-200 p-3 text-xs">
              <summary className="cursor-pointer font-semibold text-slate-700">History ({f.history.length})</summary>
              <ol className="mt-2 space-y-1">{[...f.history].reverse().map((h, i) => (
                <li key={i} className="flex flex-wrap gap-x-2 text-slate-600">
                  <time dateTime={h.at} className="whitespace-nowrap text-slate-500">{new Date(h.at).toLocaleString()}</time>
                  <span className={`font-medium ${h.by === "owner" ? "text-violet-700" : "text-slate-800"}`}>{h.by === "owner" ? "You" : "CEO"}: {EVENT[h.event] ?? h.event}</span>
                  {h.note && <span className="[overflow-wrap:anywhere]">— {h.note}</span>}
                </li>))}</ol>
            </details>)}
          <div className="rounded-lg bg-slate-50 p-3">
            <p className="text-xs text-slate-600">Your decision is recorded here only. The CEO never makes the change: you decide and implement it.</p>
            <div className="mt-2 flex flex-wrap gap-2">
              {(["accepted", "deferred", "rejected"] as const).map((d) => (
                <button key={d} disabled={busy} onClick={() => patch({ decision: f.decision === d ? "" : d, decision_note: note })}
                  className={`${btn} ${f.decision === d ? "border-emerald-600 bg-emerald-600 text-white" : "border-slate-300 bg-white text-slate-700 hover:bg-slate-100"}`}>
                  {d === "accepted" ? "Accept" : d === "deferred" ? "Defer" : "Reject"}
                </button>))}
              <span className="mx-1 hidden h-6 w-px bg-slate-200 sm:block" />
              {f.status !== "reviewed" && <button disabled={busy} onClick={() => patch({ status: "reviewed" })} className={`${btn} border-slate-300 bg-white text-slate-700`}>Mark reviewed</button>}
              {f.status !== "saved" && <button disabled={busy} onClick={() => patch({ status: "saved" })} className={`${btn} border-slate-300 bg-white text-slate-700`}>Save</button>}
              {f.status !== "dismissed" ? <button disabled={busy} onClick={() => patch({ status: "dismissed" })} className={`${btn} border-slate-300 bg-white text-slate-500`}>Dismiss</button>
                : <button disabled={busy} onClick={() => patch({ status: "new" })} className={`${btn} border-slate-300 bg-white text-slate-700`}>Restore</button>}
            </div>
            <textarea value={note} onChange={(e) => setNote(e.target.value)} onBlur={() => note !== f.decision_note && patch({ decision_note: note })}
              placeholder="Note for yourself (why you accepted or rejected it)" rows={2}
              className="mt-2 w-full rounded-md border border-slate-300 px-2 py-1.5 text-sm" />
            {err && <p className="mt-1 text-xs text-red-700">{err}</p>}
          </div>
        </div>
      )}
    </article>
  );
}
