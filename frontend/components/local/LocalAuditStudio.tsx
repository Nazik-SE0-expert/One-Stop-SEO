"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { api } from "@/lib/api";

/* ------------------------------------------------------------------ types */
type Section = { status: "ok" | "no_data" | "unavailable"; why?: string; source?: string; label?: string; score: number | null; score_note?: string };
type Finding = { level: "critical" | "warning" | "opportunity"; section: string; title: string; detail: string; fix: string; label: string };
type Plan = Finding & { priority: number; when: string };
type Competitor = { name: string; distance_km: number | null; domain: string; website: string; category: string; osm_url: string;
  strengths?: string[]; weaknesses?: string[]; listing_completeness: number };
type Area = { area: string; status: "ok" | "thin" | "missing"; url: string | null; words: number | null;
  recommendation?: { url?: string; title?: string; h1?: string; sections?: string[]; note: string } };
type GbpCheck = { id: string; label: string; passed: boolean | null; evidence: string; fix: string };
type Result = {
  overall: { score: number | null; used: string[]; left_out: string[]; note: string };
  website: Section & { url?: string; checks?: Record<string, number | boolean>; home_signals?: Record<string, boolean>;
    top_issues?: { label: string; severity: string; pages: number }[]; seconds?: number; schema?: { pages_with_local_business: number } };
  pagespeed: Section & { scores?: Record<string, number | null>; lab?: Record<string, string>; field?: Record<string, { p75: number; category: string }> | null; field_note?: string };
  location: Section & { place?: string };
  competitors: Section & { count?: number; radius_km?: number; keyword?: string; you_on_map?: boolean; competitors?: Competitor[];
    reviews_note?: string; signal_table?: Record<string, { you: boolean; competitors_with_it: number; compared: number }> };
  gbp: Section & { checks?: GbpCheck[]; checked?: number; live_note?: string };
  areas: Section & { areas?: Area[]; keyword_ideas?: { by_area: Record<string, string[]>; status: string; source: string } };
  findings: Record<"critical" | "warning" | "opportunity", Finding[]>;
  action_plan: Plan[];
};
type Audit = { id: number; business_name: string; website: string; status: "queued" | "running" | "done" | "failed"; error: string;
  created_at: string; finished_at: string | null; overall: number | null; steps?: Record<string, string>;
  step_labels?: Record<string, string>; step_order?: string[]; result?: Result; inputs?: Form };
type Details = { description: string; services: string; hours: string; phone: string; photos: string; reviews: string; rating: string;
  review_reply_rate: string; days_since_last_post: string; qa_answered: string };
type Form = { gbp_name: string; website: string; primary_category: string; secondary_categories: string; location: string;
  address: string; gbp_url: string; areas: string[]; radius_km: number; details: Details };

const EMPTY_DETAILS: Details = { description: "", services: "", hours: "", phone: "", photos: "", reviews: "", rating: "",
  review_reply_rate: "", days_since_last_post: "", qa_answered: "" };
const EMPTY: Form = { gbp_name: "", website: "", primary_category: "", secondary_categories: "", location: "", address: "",
  gbp_url: "", areas: [""], radius_km: 5, details: EMPTY_DETAILS };
const DRAFT_KEY = "onestop.localAudit.draft";
const SIGNALS: Record<string, string> = { https: "Secure (https)", title_mentions_city: "Title mentions the city",
  title_mentions_service: "Title or H1 names the service", local_business_schema: "LocalBusiness schema",
  phone_on_page: "Phone number on the page", mobile_viewport: "Mobile viewport", meta_description: "Meta description", single_h1: "Exactly one H1" };
const SECTION_NAMES: Record<string, string> = { gbp: "Business Profile", website: "Website SEO", competitors: "Competitor positioning", areas: "Target area coverage" };
const LABEL_TEXT: Record<string, string> = { measured: "Measured", provider: "Provider data", heuristic: "Rule-based", ai: "AI" };

/* ------------------------------------------------------------------ small pieces */
function band(score: number | null) {
  if (score === null) return { word: "No data", ring: "#64748b", text: "text-slate-400" };
  if (score >= 80) return { word: "Good", ring: "#34d399", text: "text-emerald-300" };
  if (score >= 50) return { word: "Needs work", ring: "#fbbf24", text: "text-amber-300" };
  return { word: "Poor", ring: "#f87171", text: "text-rose-300" };
}

function useCountUp(target: number | null, ms = 1100) {
  const [v, setV] = useState(0);
  useEffect(() => {
    if (target === null) return;
    let raf = 0;
    const t0 = performance.now();
    const tick = (t: number) => {
      const k = Math.min(1, (t - t0) / ms);
      setV(Math.round(target * (1 - Math.pow(1 - k, 3))));
      if (k < 1) raf = requestAnimationFrame(tick);
    };
    raf = requestAnimationFrame(tick);
    return () => cancelAnimationFrame(raf);
  }, [target, ms]);
  return target === null ? null : v;
}

function Ring({ score, size = 120, label, note }: { score: number | null; size?: number; label: string; note?: string }) {
  const shown = useCountUp(score);
  const b = band(score);
  const r = size / 2 - 9, c = 2 * Math.PI * r;
  const frac = score === null ? 0 : (shown ?? 0) / 100;
  return (
    <div className="group relative flex flex-col items-center gap-2" title={note || ""}>
      <div className="relative" style={{ width: size, height: size }}>
        <svg width={size} height={size} className="-rotate-90" role="img" aria-label={`${label}: ${score === null ? "no data" : `${score} out of 100`}`}>
          <circle cx={size / 2} cy={size / 2} r={r} stroke="rgba(148,163,184,.18)" strokeWidth={8} fill="none" />
          <circle cx={size / 2} cy={size / 2} r={r} stroke={b.ring} strokeWidth={8} fill="none" strokeLinecap="round"
            strokeDasharray={`${c * frac} ${c}`} style={{ filter: `drop-shadow(0 0 6px ${b.ring}66)` }} />
        </svg>
        <div className="absolute inset-0 flex flex-col items-center justify-center">
          <span className={`font-semibold tabular-nums text-white ${size > 130 ? "text-4xl" : "text-2xl"}`}>{shown === null ? "–" : shown}</span>
          <span className={`text-[10px] font-medium uppercase tracking-wider ${b.text}`}>{b.word}</span>
        </div>
      </div>
      <span className="text-center text-xs font-medium text-slate-300">{label}</span>
      {note && <div className="pointer-events-none absolute top-full z-20 mt-1 hidden w-60 rounded-lg border border-white/10 bg-slate-900/95 p-2 text-[11px] leading-snug text-slate-300 shadow-xl group-hover:block">{note}</div>}
    </div>
  );
}

function Tag({ label }: { label?: string }) {
  if (!label) return null;
  const tone = label === "measured" ? "border-emerald-400/30 text-emerald-300" : label === "provider" ? "border-sky-400/30 text-sky-300"
    : label === "heuristic" ? "border-amber-400/30 text-amber-200" : "border-violet-400/30 text-violet-300";
  return <span className={`rounded-full border px-2 py-0.5 text-[10px] font-medium uppercase tracking-wide ${tone}`}>{LABEL_TEXT[label] || label}</span>;
}

function Glass({ children, className = "" }: { children: React.ReactNode; className?: string }) {
  return <div className={`rounded-2xl border border-white/10 bg-white/[.04] p-5 shadow-[0_8px_40px_-12px_rgba(59,130,246,.25)] backdrop-blur-xl ${className}`}>{children}</div>;
}

function Unavailable({ s }: { s: Section }) {
  return (
    <div className="rounded-xl border border-dashed border-slate-500/40 bg-slate-900/40 p-3 text-sm text-slate-300">
      <span className="mr-2 rounded bg-slate-700/60 px-1.5 py-0.5 text-[10px] font-semibold uppercase tracking-wide text-slate-200">Unavailable</span>
      {s.why}{s.source ? <span className="text-slate-500"> · Source: {s.source}</span> : null}
    </div>
  );
}

function SectionHead({ title, s }: { title: string; s?: Section }) {
  return (
    <div className="mb-3 flex flex-wrap items-center gap-2">
      <h3 className="text-base font-semibold text-white">{title}</h3>
      {s?.status === "ok" && <Tag label={s.label} />}
      {s?.source && s.status !== "unavailable" && <span className="text-[11px] text-slate-500">Source: {s.source}</span>}
    </div>
  );
}

const inCls = "w-full rounded-xl border border-white/10 bg-slate-950/60 px-3 py-2.5 text-sm text-white placeholder:text-slate-500 outline-none transition focus:border-sky-400/60 focus:ring-2 focus:ring-sky-400/20";

function F({ label, hint, error, children, req }: { label: string; hint?: string; error?: string; children: React.ReactNode; req?: boolean }) {
  return (
    <label className="block">
      <span className="mb-1 block text-xs font-medium text-slate-300">{label}{req && <span className="text-sky-300"> *</span>}</span>
      {children}
      {error ? <span className="mt-1 block text-[11px] text-rose-300">{error}</span> : hint ? <span className="mt-1 block text-[11px] text-slate-500">{hint}</span> : null}
    </label>
  );
}

/* ------------------------------------------------------------------ form */
function validate(f: Form): Record<string, string> {
  const e: Record<string, string> = {};
  if (f.gbp_name.trim().length < 2) e.gbp_name = "Enter the business name as on Google.";
  if (!/^(https?:\/\/)?[a-z0-9.-]+\.[a-z]{2,}(:\d+)?(\/.*)?$/i.test(f.website.trim())) e.website = "Enter a website like https://example.com";
  if (f.primary_category.trim().length < 2) e.primary_category = "Enter the main category, e.g. Plumber.";
  if (f.location.trim().length < 2) e.location = "Enter the city and country, e.g. Lahore, Pakistan.";
  if (f.gbp_url.trim() && !f.gbp_url.trim().startsWith("https://")) e.gbp_url = "Paste the full link starting with https://";
  if (f.areas.filter((a) => a.trim()).length > 15) e.areas = "Up to 15 areas per audit.";
  const n = (k: keyof Details, lo: number, hi: number) => { const v = f.details[k]; if (v && (isNaN(+v) || +v < lo || +v > hi)) e[k] = `Enter a number from ${lo} to ${hi}.`; };
  n("photos", 0, 100000); n("reviews", 0, 1000000); n("rating", 1, 5); n("review_reply_rate", 0, 100); n("days_since_last_post", 0, 10000); n("qa_answered", 0, 100000);
  return e;
}

function toPayload(f: Form) {
  const d = f.details, num = (v: string) => (v.trim() === "" ? undefined : Number(v));
  const details = { description: d.description.trim(), services: d.services.split(",").map((s) => s.trim()).filter(Boolean),
    hours: d.hours.trim(), phone: d.phone.trim(), photos: num(d.photos), reviews: num(d.reviews), rating: num(d.rating),
    review_reply_rate: num(d.review_reply_rate), days_since_last_post: num(d.days_since_last_post), qa_answered: num(d.qa_answered) };
  const any = Object.values(details).some((v) => (Array.isArray(v) ? v.length : v !== undefined && v !== ""));
  const country = f.location.split(",").slice(-1)[0]?.trim() || "";
  return { gbp_name: f.gbp_name.trim(), website: f.website.trim(), primary_category: f.primary_category.trim(),
    secondary_categories: f.secondary_categories.split(",").map((s) => s.trim()).filter(Boolean), location: f.location.trim(),
    country, address: f.address.trim(), gbp_url: f.gbp_url.trim(), areas: f.areas.map((a) => a.trim()).filter(Boolean),
    radius_km: f.radius_km, ...(any ? { gbp_details: details } : {}) };
}

function AuditForm({ onStarted, compact }: { onStarted: (a: Audit) => void; compact?: boolean }) {
  const [f, setF] = useState<Form>(EMPTY);
  const [errors, setErrors] = useState<Record<string, string>>({});
  const [busy, setBusy] = useState(false);
  const [msg, setMsg] = useState("");
  const [hasDraft, setHasDraft] = useState(false);
  useEffect(() => { Promise.resolve().then(() => setHasDraft(!!localStorage.getItem(DRAFT_KEY))); }, []);
  const set = <K extends keyof Form>(k: K, v: Form[K]) => setF((x) => ({ ...x, [k]: v }));
  const setD = (k: keyof Details, v: string) => setF((x) => ({ ...x, details: { ...x.details, [k]: v } }));

  async function run() {
    const e = validate(f); setErrors(e); setMsg("");
    if (Object.keys(e).length) { setMsg("Please fix the highlighted fields."); return; }
    setBusy(true);
    try { onStarted(await api.post<Audit>("/api/local-audits", toPayload(f))); setF(EMPTY); setErrors({}); }
    catch (err) { setMsg(err instanceof Error ? err.message : "Could not start the audit."); }
    finally { setBusy(false); }
  }
  function save() { localStorage.setItem(DRAFT_KEY, JSON.stringify(f)); setHasDraft(true); setMsg("Details saved on this device."); }
  function load() { try { const d = JSON.parse(localStorage.getItem(DRAFT_KEY) || ""); setF({ ...EMPTY, ...d, details: { ...EMPTY_DETAILS, ...(d.details || {}) } }); setMsg("Saved details loaded."); } catch { setMsg("No saved details."); } }

  const areas = f.areas;
  return (
    <Glass className="anim-in">
      <div className="mb-5 flex flex-wrap items-center justify-between gap-2">
        <div>
          <h2 className="text-lg font-semibold text-white">{compact ? "Audit another business" : "New live audit"}</h2>
          <p className="text-xs text-slate-400">Fields marked * are required. Everything else makes the audit more complete.</p>
        </div>
        {hasDraft && <button onClick={load} className="rounded-lg border border-white/10 px-3 py-1.5 text-xs text-slate-300 transition hover:border-sky-400/40 hover:text-white">Load saved details</button>}
      </div>

      <p className="mb-3 text-[11px] font-semibold uppercase tracking-[.18em] text-sky-300/80">01 · Business information</p>
      <div className="grid gap-4 md:grid-cols-2">
        <F label="Google Business Profile name" req error={errors.gbp_name}><input className={inCls} value={f.gbp_name} onChange={(e) => set("gbp_name", e.target.value)} placeholder="e.g. Desert Elite Safaris" /></F>
        <F label="Business website" req error={errors.website}><input className={inCls} value={f.website} onChange={(e) => set("website", e.target.value)} placeholder="https://example.com" inputMode="url" /></F>
        <F label="Primary category" req error={errors.primary_category} hint="As on your Business Profile, e.g. Dentist"><input className={inCls} value={f.primary_category} onChange={(e) => set("primary_category", e.target.value)} placeholder="e.g. Tour operator" /></F>
        <F label="Secondary categories" hint="Comma separated"><input className={inCls} value={f.secondary_categories} onChange={(e) => set("secondary_categories", e.target.value)} placeholder="e.g. Travel agency, Boat tour agency" /></F>
        <F label="Business location (city, country)" req error={errors.location}><input className={inCls} value={f.location} onChange={(e) => set("location", e.target.value)} placeholder="e.g. Dubai, United Arab Emirates" /></F>
        <F label="Business address" hint="Street address: places competitors around the exact spot"><input className={inCls} value={f.address} onChange={(e) => set("address", e.target.value)} placeholder="e.g. Al Quoz 3, Dubai" /></F>
        <div className="md:col-span-2"><F label="Google Business Profile link" error={errors.gbp_url} hint="Share link from Google Maps"><input className={inCls} value={f.gbp_url} onChange={(e) => set("gbp_url", e.target.value)} placeholder="https://maps.app.goo.gl/…" /></F></div>
      </div>

      <p className="mb-3 mt-7 text-[11px] font-semibold uppercase tracking-[.18em] text-sky-300/80">02 · Target service areas</p>
      <div className="space-y-2">
        {areas.map((a, i) => (
          <div key={i} className="flex gap-2">
            <input className={inCls} value={a} onChange={(e) => set("areas", areas.map((x, j) => (j === i ? e.target.value : x)))}
              onKeyDown={(e) => { if (e.key === "Enter") { e.preventDefault(); if (areas.length < 15) set("areas", [...areas, ""]); } }}
              placeholder={i === 0 ? "e.g. Dubai Marina" : "Another area"} aria-label={`Target area ${i + 1}`} />
            <button onClick={() => set("areas", areas.length > 1 ? areas.filter((_, j) => j !== i) : [""])} aria-label="Remove area"
              className="rounded-xl border border-white/10 px-3 text-slate-400 transition hover:border-rose-400/40 hover:text-rose-300">✕</button>
          </div>
        ))}
        {errors.areas && <p className="text-[11px] text-rose-300">{errors.areas}</p>}
        <button disabled={areas.length >= 15} onClick={() => set("areas", [...areas, ""])} className="text-xs font-medium text-sky-300 hover:text-sky-200 disabled:opacity-40">+ Add area</button>
        <p className="text-[11px] text-slate-500">Each area is checked for its own landing page on your site and for local keyword ideas.</p>
      </div>

      <p className="mb-2 mt-6 text-xs font-medium text-slate-300">Competitor search radius</p>
      <div className="flex flex-wrap gap-2">
        {[2, 5, 10, 20, 50].map((r) => (
          <button key={r} onClick={() => set("radius_km", r)} className={`rounded-xl px-4 py-2 text-sm transition ${f.radius_km === r
            ? "bg-gradient-to-r from-sky-500 to-violet-500 text-white shadow-[0_0_20px_-4px_rgba(56,189,248,.6)]" : "border border-white/10 text-slate-300 hover:border-sky-400/40"}`}>{r} km</button>
        ))}
      </div>

      <details className="group mt-7 rounded-xl border border-white/10 bg-slate-950/30 p-4">
        <summary className="cursor-pointer list-none text-sm font-medium text-slate-200">
          <span className="text-[11px] font-semibold uppercase tracking-[.18em] text-sky-300/80">03 · Business Profile details</span>
          <span className="ml-2 text-xs font-normal text-slate-500">optional · copy them from your profile dashboard to score it</span>
        </summary>
        <p className="mt-2 text-[11px] text-slate-500">Google&apos;s Business Profile API is not connected, so profile facts can&apos;t be read automatically. What you leave empty is shown as &quot;not checked&quot;, never as a failure.</p>
        <div className="mt-3 grid gap-3 md:grid-cols-3">
          <div className="md:col-span-3"><F label="Profile description"><textarea className={inCls} rows={3} value={f.details.description} onChange={(e) => setD("description", e.target.value)} /></F></div>
          <F label="Services (comma separated)"><input className={inCls} value={f.details.services} onChange={(e) => setD("services", e.target.value)} /></F>
          <F label="Opening hours"><input className={inCls} value={f.details.hours} onChange={(e) => setD("hours", e.target.value)} placeholder="Mo-Su 09:00-21:00" /></F>
          <F label="Phone on profile"><input className={inCls} value={f.details.phone} onChange={(e) => setD("phone", e.target.value)} /></F>
          {([["photos", "Photos"], ["reviews", "Reviews"], ["rating", "Average rating (1-5)"], ["review_reply_rate", "Reviews replied to (%)"],
            ["days_since_last_post", "Days since last post"], ["qa_answered", "Q&A answered"]] as [keyof Details, string][]).map(([k, l]) => (
            <F key={k} label={l} error={errors[k]}><input className={inCls} inputMode="decimal" value={f.details[k]} onChange={(e) => setD(k, e.target.value)} /></F>
          ))}
        </div>
      </details>

      <div className="mt-7 flex flex-col gap-3 sm:flex-row sm:items-center">
        <button onClick={run} disabled={busy}
          className="la-cta relative inline-flex items-center justify-center gap-2 overflow-hidden rounded-xl px-6 py-3 text-sm font-semibold uppercase tracking-wider text-white transition disabled:opacity-60">
          <span className="relative">{busy ? "Starting…" : "▶  Run live audit"}</span>
        </button>
        <button onClick={save} className="rounded-xl border border-white/10 px-4 py-3 text-sm text-slate-200 transition hover:border-sky-400/40">Save details</button>
        <button onClick={() => { setF(EMPTY); setErrors({}); setMsg(""); }} className="rounded-xl px-4 py-3 text-sm text-slate-400 transition hover:text-white">Clear form</button>
      </div>
      {msg && <p className="mt-3 text-sm text-slate-300" role="status">{msg}</p>}
    </Glass>
  );
}

/* ------------------------------------------------------------------ progress */
function Progress({ a }: { a: Audit }) {
  const order = a.step_order || [];
  const done = order.filter((s) => !["waiting", "running"].includes(a.steps?.[s] || "waiting")).length;
  return (
    <Glass className="anim-in">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <p className="text-[11px] font-semibold uppercase tracking-[.18em] text-sky-300/80">Live audit running</p>
          <h2 className="text-lg font-semibold text-white">{a.business_name}</h2>
          <p className="text-xs text-slate-400">{a.website} · usually 1–3 minutes · you can start another audit meanwhile</p>
        </div>
        <div className="text-right text-sm tabular-nums text-slate-300">{done}/{order.length} steps</div>
      </div>
      <div className="mt-4 h-1.5 overflow-hidden rounded-full bg-white/10">
        <div className="h-full rounded-full bg-gradient-to-r from-sky-400 via-violet-400 to-cyan-300 transition-all duration-700" style={{ width: `${Math.max(4, (100 * done) / Math.max(1, order.length))}%` }} />
      </div>
      <ol className="mt-5 grid gap-2 sm:grid-cols-2">
        {order.map((s) => {
          const st = a.steps?.[s] || "waiting";
          return (
            <li key={s} className={`flex items-center gap-3 rounded-xl border px-3 py-2.5 text-sm transition ${st === "running" ? "border-sky-400/40 bg-sky-400/10 text-white" : "border-white/5 text-slate-400"}`}>
              <span className={`flex h-6 w-6 shrink-0 items-center justify-center rounded-full text-[11px] ${st === "ok" ? "bg-emerald-400/20 text-emerald-300"
                : st === "running" ? "la-spin border-2 border-sky-300/30 border-t-sky-300" : st === "waiting" ? "bg-white/5" : "bg-slate-500/30 text-slate-200"}`}>
                {st === "ok" ? "✓" : st === "waiting" || st === "running" ? "" : "–"}</span>
              <span className="flex-1">{a.step_labels?.[s] || s}</span>
              {st !== "ok" && st !== "waiting" && st !== "running" && <span className="text-[10px] uppercase tracking-wide text-slate-400">{st === "no_data" ? "no data" : st}</span>}
            </li>
          );
        })}
      </ol>
    </Glass>
  );
}

/* ------------------------------------------------------------------ results */
function FindingList({ items, tone }: { items: Finding[]; tone: string }) {
  if (!items.length) return <p className="text-sm text-slate-500">None found in the sections that could be checked.</p>;
  return (
    <ul className="space-y-2">
      {items.map((x, i) => (
        <li key={i} className="rounded-xl border border-white/5 bg-slate-950/40 p-3">
          <div className="flex flex-wrap items-center gap-2"><span className={`h-2 w-2 rounded-full ${tone}`} /><span className="text-sm font-medium text-white">{x.title}</span>
            <span className="text-[10px] uppercase tracking-wide text-slate-500">{SECTION_NAMES[x.section] || x.section}</span><Tag label={x.label} /></div>
          {x.detail && <p className="mt-1 text-xs text-slate-400">{x.detail}</p>}
          {x.fix && <p className="mt-1 text-xs text-sky-200/90">Fix: {x.fix}</p>}
        </li>
      ))}
    </ul>
  );
}

function Results({ a, onDelete }: { a: Audit; onDelete: () => void }) {
  const r = a.result!;
  const [tab, setTab] = useState<"plan" | "critical" | "warning" | "opportunity">("plan");
  const [pdfBusy, setPdfBusy] = useState(false);
  const [pdfErr, setPdfErr] = useState("");
  async function pdf() {
    setPdfBusy(true); setPdfErr("");
    try {
      const b = await api.blob(`/api/local-audits/${a.id}/report.pdf`);
      const url = URL.createObjectURL(b), el = document.createElement("a");
      el.href = url; el.download = `local-seo-audit-${a.business_name.toLowerCase().replace(/[^a-z0-9]+/g, "-")}.pdf`; el.click();
      setTimeout(() => URL.revokeObjectURL(url), 5000);
    } catch (e) { setPdfErr(e instanceof Error ? e.message : "Download failed"); }
    finally { setPdfBusy(false); }
  }
  const counts = { critical: r.findings.critical.length, warning: r.findings.warning.length, opportunity: r.findings.opportunity.length };
  const w = r.website, ps = r.pagespeed, g = r.gbp, c = r.competitors, ar = r.areas;
  return (
    <div className="space-y-5">
      <Glass className="anim-in relative overflow-hidden">
        <div className="pointer-events-none absolute -right-20 -top-24 h-64 w-64 rounded-full bg-violet-500/20 blur-3xl" />
        <div className="relative flex flex-col gap-6 lg:flex-row lg:items-center">
          <div className="flex flex-col items-center gap-1">
            <Ring score={r.overall.score} size={170} label="Overall Local SEO score" note={r.overall.note} />
            {r.overall.left_out.length > 0 && <p className="max-w-[220px] text-center text-[11px] text-slate-500">Not in the score (no data): {r.overall.left_out.map((k) => SECTION_NAMES[k]).join(", ")}</p>}
          </div>
          <div className="flex-1">
            <p className="text-[11px] font-semibold uppercase tracking-[.18em] text-sky-300/80">Audit complete</p>
            <h2 className="text-2xl font-semibold text-white">{a.business_name}</h2>
            <p className="text-sm text-slate-400">{a.website} · {a.finished_at ? new Date(a.finished_at).toLocaleString() : ""}{r.location.place ? ` · ${r.location.place.split(",").slice(0, 3).join(",")}` : ""}</p>
            <div className="mt-5 grid grid-cols-2 gap-4 sm:grid-cols-4">
              {(["gbp", "website", "competitors", "areas"] as const).map((k) => (
                <Ring key={k} score={r[k].score} size={96} label={SECTION_NAMES[k]} note={r[k].score === null ? r[k].why || "No data" : r[k].score_note} />
              ))}
            </div>
          </div>
        </div>
        <div className="relative mt-6 grid gap-3 sm:grid-cols-3">
          {([["critical", "Critical issues", "from-rose-500/20", "bg-rose-400"], ["warning", "Warnings", "from-amber-500/20", "bg-amber-300"],
            ["opportunity", "Opportunities", "from-sky-500/20", "bg-sky-300"]] as const).map(([k, l, grad, dot]) => (
            <button key={k} onClick={() => setTab(k)} className={`la-float rounded-xl border bg-gradient-to-br ${grad} to-transparent p-4 text-left transition hover:-translate-y-0.5 ${tab === k ? "border-white/30" : "border-white/10"}`}>
              <div className="flex items-center gap-2 text-xs text-slate-300"><span className={`h-2 w-2 rounded-full ${dot}`} />{l}</div>
              <div className="mt-1 text-3xl font-semibold tabular-nums text-white">{counts[k]}</div>
            </button>
          ))}
        </div>
      </Glass>

      <Glass>
        <div className="mb-4 flex flex-wrap gap-1 rounded-xl bg-slate-950/50 p-1">
          {([["plan", "Priority action plan"], ["critical", `Critical (${counts.critical})`], ["warning", `Warnings (${counts.warning})`], ["opportunity", `Opportunities (${counts.opportunity})`]] as const).map(([k, l]) => (
            <button key={k} onClick={() => setTab(k)} className={`rounded-lg px-3 py-1.5 text-xs font-medium transition ${tab === k ? "bg-white/10 text-white" : "text-slate-400 hover:text-white"}`}>{l}</button>
          ))}
        </div>
        {tab === "plan" ? (r.action_plan.length ? (
          <ol className="space-y-2">{r.action_plan.map((p) => (
            <li key={p.priority} className="flex gap-3 rounded-xl border border-white/5 bg-slate-950/40 p-3">
              <span className="flex h-7 w-7 shrink-0 items-center justify-center rounded-lg bg-gradient-to-br from-sky-500/40 to-violet-500/40 text-xs font-semibold text-white">{p.priority}</span>
              <div className="min-w-0 flex-1">
                <div className="flex flex-wrap items-center gap-2"><span className="text-sm font-medium text-white">{p.title}</span>
                  <span className={`rounded px-1.5 py-0.5 text-[10px] font-medium ${p.level === "critical" ? "bg-rose-500/20 text-rose-200" : p.level === "warning" ? "bg-amber-500/20 text-amber-200" : "bg-sky-500/20 text-sky-200"}`}>{p.when}</span>
                  <span className="text-[10px] uppercase tracking-wide text-slate-500">{SECTION_NAMES[p.section]}</span></div>
                <p className="mt-0.5 text-xs text-slate-300">{p.fix}</p>
              </div>
            </li>))}</ol>
        ) : <p className="text-sm text-slate-400">Nothing to fix in the sections that could be checked.</p>)
          : <FindingList items={r.findings[tab]} tone={tab === "critical" ? "bg-rose-400" : tab === "warning" ? "bg-amber-300" : "bg-sky-300"} />}
      </Glass>

      <div className="grid gap-5 xl:grid-cols-2">
        <Glass>
          <SectionHead title="Website SEO" s={w} />
          {w.status !== "ok" ? <Unavailable s={w} /> : (<>
            <div className="grid grid-cols-2 gap-2 sm:grid-cols-3">
              {([["pages_crawled", "Pages crawled"], ["titles_missing", "Missing titles"], ["titles_duplicate", "Duplicate titles"], ["meta_missing", "No meta description"],
                ["h1_missing", "No H1"], ["mobile_viewport_missing", "No mobile viewport"], ["noindex_pages", "noindex pages"], ["broken_links", "Broken links (unique)"], ["weak_internal_links", "Weak internal links"]] as const).map(([k, l]) => {
                const v = Number(w.checks?.[k] ?? 0), bad = k !== "pages_crawled" && v > 0;
                return <div key={k} className="rounded-xl border border-white/5 bg-slate-950/40 p-3"><div className={`text-xl font-semibold tabular-nums ${bad ? "text-amber-200" : "text-white"}`}>{v}</div><div className="text-[11px] text-slate-400">{l}</div></div>;
              })}
            </div>
            <p className="mb-2 mt-4 text-xs font-medium text-slate-300">Home page local signals</p>
            <ul className="grid gap-1.5 sm:grid-cols-2">{Object.entries(w.home_signals || {}).map(([k, v]) => (
              <li key={k} className="flex items-center gap-2 text-xs text-slate-300"><span className={v ? "text-emerald-300" : "text-rose-300"}>{v ? "✓" : "✕"}</span>{SIGNALS[k]}<span className="sr-only">{v ? "yes" : "no"}</span></li>))}</ul>
            <p className="mt-3 text-[11px] text-slate-500">robots.txt {w.checks?.robots_txt ? "found" : "missing"} · sitemap {w.checks?.sitemap ? "found" : "missing"} · {w.checks?.https ? "https" : "no https"} · crawl took {w.seconds}s</p>
          </>)}
        </Glass>

        <Glass>
          <SectionHead title="Speed & Core Web Vitals (mobile)" s={ps} />
          {ps.status !== "ok" ? <Unavailable s={ps} /> : (<>
            <div className="space-y-2.5">{Object.entries(ps.scores || {}).map(([k, v]) => (
              <div key={k}><div className="mb-1 flex justify-between text-xs text-slate-300"><span className="capitalize">{k.replace(/-/g, " ")}</span><span className="tabular-nums">{v ?? "–"}/100 · {band(v ?? null).word}</span></div>
                <div className="h-2 overflow-hidden rounded-full bg-white/10"><div className="h-full rounded-full transition-all duration-1000" style={{ width: `${v ?? 0}%`, background: band(v ?? null).ring }} /></div></div>))}</div>
            <div className="mt-4 grid grid-cols-2 gap-2">{Object.entries(ps.lab || {}).map(([k, v]) => <div key={k} className="rounded-lg bg-slate-950/40 p-2"><div className="text-sm font-semibold text-white">{v}</div><div className="text-[11px] text-slate-400">{k}</div></div>)}</div>
            <p className="mt-3 text-[11px] text-slate-400">Real-user data: {ps.field ? Object.entries(ps.field).map(([k, v]) => `${k} ${v.p75} (${v.category.toLowerCase()})`).join(" · ") : ps.field_note}</p>
          </>)}
        </Glass>

        <Glass>
          <SectionHead title="Google Business Profile" s={g} />
          <p className="mb-3 text-[11px] text-slate-400">{g.live_note}</p>
          {g.score === null && g.why && <p className="mb-3 rounded-lg bg-slate-950/50 p-2 text-xs text-amber-200/90">{g.why}</p>}
          <ul className="space-y-1.5">{(g.checks || []).map((x) => (
            <li key={x.id} className="flex items-start gap-2 text-xs">
              <span className={`mt-0.5 w-4 shrink-0 text-center ${x.passed === true ? "text-emerald-300" : x.passed === false ? "text-rose-300" : "text-slate-500"}`}>{x.passed === true ? "✓" : x.passed === false ? "✕" : "○"}</span>
              <span className="flex-1 text-slate-200">{x.label}<span className="text-slate-500"> · {x.passed === null ? "not checked" : x.evidence}</span></span>
            </li>))}</ul>
        </Glass>

        <Glass>
          <SectionHead title="Target area coverage" s={ar} />
          {ar.status !== "ok" ? <Unavailable s={ar} /> : (<>
            <div className="space-y-2">{(ar.areas || []).map((x) => (
              <div key={x.area} className="rounded-xl border border-white/5 bg-slate-950/40 p-3">
                <div className="flex items-center justify-between gap-2"><span className="text-sm font-medium text-white">{x.area}</span>
                  <span className={`rounded-full px-2 py-0.5 text-[10px] font-semibold uppercase tracking-wide ${x.status === "ok" ? "bg-emerald-400/15 text-emerald-300" : x.status === "thin" ? "bg-amber-400/15 text-amber-200" : "bg-rose-400/15 text-rose-200"}`}>
                    {x.status === "ok" ? "Has a page" : x.status === "thin" ? "Thin page" : "Missing page"}</span></div>
                {x.url && <p className="mt-1 truncate text-[11px] text-slate-400">{x.url} · {x.words} words</p>}
                {x.recommendation?.h1 && <div className="mt-2 text-[11px] text-slate-300"><b className="text-sky-200">Create:</b> {x.recommendation.url} · H1 “{x.recommendation.h1}”
                  <ul className="mt-1 list-disc pl-4 text-slate-400">{x.recommendation.sections?.map((s) => <li key={s}>{s}</li>)}</ul>
                  <p className="mt-1 text-slate-500">{x.recommendation.note}</p></div>}
                {x.status === "thin" && <p className="mt-1 text-[11px] text-slate-400">{x.recommendation?.note}</p>}
                {(ar.keyword_ideas?.by_area?.[x.area] || []).length > 0 && <div className="mt-2 flex flex-wrap gap-1">{ar.keyword_ideas!.by_area[x.area].map((k) => <span key={k} className="rounded-md bg-sky-400/10 px-1.5 py-0.5 text-[10px] text-sky-200">{k}</span>)}</div>}
              </div>))}</div>
            <p className="mt-3 text-[11px] text-slate-500">Keyword ideas: {ar.keyword_ideas?.source} {ar.keyword_ideas?.status !== "ok" ? "· unavailable this time" : ""}</p>
          </>)}
        </Glass>
      </div>

      <Glass>
        <SectionHead title="Local competitors" s={c} />
        {c.status === "unavailable" ? <Unavailable s={c} /> : (<>
          <p className="mb-3 text-xs text-slate-400">{c.count} “{c.keyword}” businesses within {c.radius_km} km on OpenStreetMap · your business on the map: <b className="text-slate-200">{c.you_on_map ? "yes" : "not found"}</b>. {c.reviews_note}</p>
          {c.score === null && c.why && <p className="mb-3 rounded-lg bg-slate-950/50 p-2 text-xs text-amber-200/90">{c.why}</p>}
          {c.signal_table && (
            <div className="mb-4 grid gap-2 md:grid-cols-2">{Object.entries(c.signal_table).map(([k, v]) => (
              <div key={k} className="rounded-lg bg-slate-950/40 p-2.5" title={`${v.competitors_with_it} of ${v.compared} competitor home pages have this`}>
                <div className="mb-1 flex justify-between text-[11px] text-slate-300"><span>{SIGNALS[k]}</span><span>You: <b className={v.you ? "text-emerald-300" : "text-rose-300"}>{v.you ? "yes" : "no"}</b> · rivals {v.competitors_with_it}/{v.compared}</span></div>
                <div className="h-1.5 overflow-hidden rounded-full bg-white/10"><div className="h-full rounded-full bg-sky-400" style={{ width: `${(100 * v.competitors_with_it) / Math.max(1, v.compared)}%` }} /></div>
              </div>))}</div>)}
          <div className="overflow-x-auto"><table className="w-full min-w-[640px] text-left text-xs">
            <thead className="text-[11px] uppercase tracking-wide text-slate-500"><tr><th className="py-2 pr-3">Competitor</th><th className="pr-3">Distance</th><th className="pr-3">Website</th><th className="pr-3">Strengths</th><th>Weaknesses</th></tr></thead>
            <tbody className="divide-y divide-white/5">{(c.competitors || []).map((x) => (
              <tr key={x.osm_url} className="align-top text-slate-300 transition hover:bg-white/[.03]">
                <td className="py-2 pr-3"><a href={x.osm_url} target="_blank" rel="noreferrer" className="font-medium text-white hover:text-sky-200">{x.name}</a><div className="text-[10px] text-slate-500">{x.category}</div></td>
                <td className="pr-3 tabular-nums">{x.distance_km ?? "–"} km</td>
                <td className="pr-3">{x.domain ? <a href={x.website} target="_blank" rel="noreferrer" className="text-sky-300 hover:underline">{x.domain}</a> : <span className="text-slate-500">none listed</span>}</td>
                <td className="pr-3 text-emerald-200/80">{(x.strengths || []).join(", ") || "–"}</td>
                <td className="text-rose-200/80">{(x.weaknesses || []).join(", ") || "–"}</td>
              </tr>))}</tbody></table></div>
        </>)}
      </Glass>

      <div className="relative overflow-hidden rounded-2xl border border-sky-400/20 bg-gradient-to-br from-slate-900 via-[#0c1430] to-[#1a1040] p-6">
        <div className="pointer-events-none absolute -left-10 bottom-0 h-40 w-40 rounded-full bg-sky-500/20 blur-3xl" />
        <div className="relative flex flex-col gap-4 md:flex-row md:items-center md:justify-between">
          <div>
            <p className="text-[11px] font-semibold uppercase tracking-[.18em] text-sky-300/80">Audit report center</p>
            <h3 className="text-lg font-semibold text-white">Professional PDF report</h3>
            <p className="text-xs text-slate-400">Business details, scores, findings, competitors, target areas, the action plan, the audit date and data-source notes.</p>
          </div>
          <div className="flex flex-wrap gap-2">
            <button onClick={pdf} disabled={pdfBusy} className="la-cta rounded-xl px-5 py-2.5 text-sm font-semibold text-white disabled:opacity-60">{pdfBusy ? "Generating…" : "⤓ Download PDF report"}</button>
            <button onClick={onDelete} className="rounded-xl border border-white/10 px-4 py-2.5 text-sm text-slate-300 transition hover:border-rose-400/40 hover:text-rose-200">Delete audit</button>
          </div>
        </div>
        {pdfErr && <p className="relative mt-2 text-sm text-rose-300">{pdfErr}</p>}
      </div>
    </div>
  );
}

/* ------------------------------------------------------------------ page */
export default function LocalAuditStudio() {
  const [history, setHistory] = useState<Audit[]>([]);
  const [current, setCurrent] = useState<Audit | null>(null);
  const [err, setErr] = useState("");
  const top = useRef<HTMLDivElement>(null);

  const loadHistory = useCallback(() => api.get<Audit[]>("/api/local-audits").then(setHistory).catch(() => {}), []);
  useEffect(() => { loadHistory(); }, [loadHistory]);

  const open = useCallback(async (id: number) => {
    setErr("");
    try { setCurrent(await api.get<Audit>(`/api/local-audits/${id}`)); top.current?.scrollIntoView({ behavior: "smooth" }); }
    catch (e) { setErr(e instanceof Error ? e.message : "Could not open the audit."); }
  }, []);

  // follow a running audit
  useEffect(() => {
    if (!current || !["queued", "running"].includes(current.status)) return;
    const t = setInterval(() => {
      api.get<Audit>(`/api/local-audits/${current.id}`).then((a) => {
        setCurrent((c) => (c && c.id === a.id ? a : c));
        if (!["queued", "running"].includes(a.status)) loadHistory();
      }).catch(() => {});
    }, 2000);
    return () => clearInterval(t);
  }, [current, loadHistory]);

  async function remove(a: Audit) {
    if (!window.confirm(`Delete the audit of ${a.business_name}? This cannot be undone.`)) return;
    try { await api.del(`/api/local-audits/${a.id}`); if (current?.id === a.id) setCurrent(null); loadHistory(); }
    catch (e) { setErr(e instanceof Error ? e.message : "Could not delete."); }
  }

  const running = current && ["queued", "running"].includes(current.status);
  return (
    <div ref={top} className="la-root relative -m-2 overflow-hidden rounded-3xl bg-[#070b1a] p-4 text-slate-200 sm:p-6 md:-m-4 lg:p-8">
      <div className="pointer-events-none absolute inset-0 overflow-hidden">
        <div className="la-orb absolute -left-32 -top-32 h-96 w-96 rounded-full bg-sky-600/25 blur-3xl" />
        <div className="la-orb la-orb-2 absolute -right-24 top-40 h-[28rem] w-[28rem] rounded-full bg-violet-600/25 blur-3xl" />
        <div className="la-orb absolute bottom-0 left-1/3 h-80 w-80 rounded-full bg-cyan-500/10 blur-3xl" />
        <div className="absolute inset-0 bg-[radial-gradient(rgba(148,163,184,.08)_1px,transparent_1px)] [background-size:22px_22px]" />
      </div>

      <div className="relative">
        <header className="anim-in mb-6 flex flex-col gap-4 md:flex-row md:items-end md:justify-between">
          <div>
            <div className="mb-3 inline-flex items-center gap-2 rounded-full border border-sky-400/30 bg-sky-400/10 px-3 py-1 text-[11px] font-semibold uppercase tracking-[.2em] text-sky-200">
              <span className="relative flex h-2 w-2"><span className="absolute inline-flex h-full w-full animate-ping rounded-full bg-emerald-400 opacity-60" /><span className="relative inline-flex h-2 w-2 rounded-full bg-emerald-400" /></span>
              Live audit engine
            </div>
            <h1 className="la-title text-3xl font-semibold tracking-tight sm:text-4xl">Local SEO Research &amp; Audit</h1>
            <p className="mt-2 max-w-2xl text-sm text-slate-400">Audit any local business in a few minutes: its website, speed, Business Profile, nearby competitors and every target area. Real data only. Anything a source can&apos;t provide is marked unavailable.</p>
          </div>
          <div className="flex flex-wrap gap-2 text-[11px]">
            {["Website crawler", "Google PageSpeed", "OpenStreetMap", "Google suggestions"].map((s) => <span key={s} className="rounded-full border border-white/10 bg-white/5 px-2.5 py-1 text-slate-300">{s}</span>)}
          </div>
        </header>

        {err && <p className="mb-4 rounded-xl border border-rose-400/30 bg-rose-500/10 p-3 text-sm text-rose-200">{err}</p>}

        <div className="grid gap-6 xl:grid-cols-[1fr_300px]">
          <div className="min-w-0 space-y-6">
            {current && running && <Progress a={current} />}
            {current && current.status === "failed" && (
              <Glass><p className="text-sm text-rose-200">{current.error || "The audit failed."}</p>
                <button onClick={() => setCurrent(null)} className="mt-2 text-xs text-sky-300">Close</button></Glass>)}
            {current && current.status === "done" && current.result && <Results key={current.id} a={current} onDelete={() => remove(current)} />}
            <AuditForm compact={!!current} onStarted={(a) => { setCurrent(a); loadHistory(); top.current?.scrollIntoView({ behavior: "smooth" }); }} />
          </div>

          <aside className="space-y-3">
            <Glass className="p-4">
              <h3 className="mb-3 text-sm font-semibold text-white">Audit history</h3>
              {!history.length && <p className="text-xs text-slate-500">Your audits appear here. Each one is kept with its own report.</p>}
              <ul className="space-y-1.5">{history.map((h) => {
                const b = band(h.overall);
                return (
                  <li key={h.id} className={`group flex items-center gap-2 rounded-xl border px-2.5 py-2 transition ${current?.id === h.id ? "border-sky-400/40 bg-sky-400/10" : "border-white/5 hover:border-white/15"}`}>
                    <button onClick={() => open(h.id)} className="min-w-0 flex-1 text-left">
                      <div className="truncate text-sm text-white">{h.business_name}</div>
                      <div className="truncate text-[10px] text-slate-500">{new Date(h.created_at).toLocaleDateString()} · {h.status === "done" ? <span className={b.text}>{h.overall ?? "–"} · {b.word}</span> : h.status}</div>
                    </button>
                    <button onClick={() => remove(h)} aria-label={`Delete ${h.business_name}`} className="text-xs text-slate-600 opacity-0 transition hover:text-rose-300 group-hover:opacity-100 focus:opacity-100">✕</button>
                  </li>);
              })}</ul>
            </Glass>
            <Glass className="p-4 text-[11px] leading-relaxed text-slate-400">
              <h3 className="mb-1 text-sm font-semibold text-white">How to read the labels</h3>
              <p><Tag label="measured" /> read from the website by our crawler.</p>
              <p className="mt-1"><Tag label="provider" /> from Google PageSpeed, OpenStreetMap or Google suggestions.</p>
              <p className="mt-1"><Tag label="heuristic" /> our documented checklist scoring.</p>
              <p className="mt-2">Scores are One-Stop SEO&apos;s own, not Google metrics. Sections without data are left out of the overall score.</p>
            </Glass>
          </aside>
        </div>
      </div>
    </div>
  );
}
