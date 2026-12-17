"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { api } from "@/lib/api";

/* ------------------------------------------------------------------ types */
type Status = "ok" | "no_data" | "unavailable" | "too_broad" | "suggested";
type Section = { status: Status; why?: string; source?: string; label?: string; score: number | null; score_note?: string };
type Finding = { level: "critical" | "warning" | "opportunity"; section: string; title: string; detail: string; fix: string; label: string;
  why?: string; target?: string; effort?: string };
type Plan = Finding & { priority: number; when: string };
type Task = { title: string; action: string; target: string; priority: "High" | "Medium" | "Low"; effort: string; status: string; outcome: string; section: string; label: string };
type Competitor = { name: string; distance_km: number | null; domain: string; website: string; category: string; osm_url: string; maps_url?: string;
  strengths?: string[]; weaknesses?: string[]; listing_completeness: number; sources?: string[]; rating?: number | null; reviews?: number | null;
  page?: { title: string; h1: string } | null };
type Area = { area: string; status: "ok" | "thin" | "missing"; url: string | null; words: number | null; competitors_within_3km?: number;
  competitor_names?: string[]; opportunity?: string;
  recommendation?: { url?: string; title?: string; h1?: string; sections?: string[]; note: string } };
type Suggested = { status: string; why?: string; source?: string; areas: { name: string; kind: string; distance_km: number | null }[] };
type GbpCheck = { id: string; label: string; passed: boolean | null; evidence: string; fix?: string; source?: string };
type Keyword = { keyword: string; intent: string; groups: string[]; relevance: number; target_location: string; volume: number | null;
  difficulty: number | null; landing_page: string | null; recommended_page: string; priority: "High" | "Medium" | "Low" };
type Issue = { type: string; label: string; severity: string; pages: number; example: string; urls: string[]; evidence: string; why: string; fix: string };
type Rec = { category: string; problem: string; evidence: string; why: string; action: string; priority: string; benefit: string; difficulty: string };
type Result = {
  audit?: { status: string; label: string; coverage: number; sections: Record<string, string>; missing_core: string[];
    items: { checked: number; unchecked: number; unavailable_sections: string[] }; counts: Record<string, number>; updated_at: string };
  overall: { score: number | null; used: string[]; left_out: string[]; note: string };
  website: Section & { url?: string; checks?: Record<string, number | boolean>; home_signals?: Record<string, boolean>; blocked?: boolean; how_to_allow?: string;
    top_issues?: Issue[]; seconds?: number; schema?: { pages_with_local_business: number }; coverage?: { pages_crawled: number; complete: boolean; note?: string } };
  pagespeed: Section & { scores?: Record<string, number | null>; lab?: Record<string, string>; field?: Record<string, { p75: number; category: string }> | null;
    field_note?: string; provider?: string; fallback_note?: string; caution?: string; opportunities?: { title: string; savings: string }[];
    desktop?: { scores: Record<string, number | null> } };
  location: Section & { place?: string; precision?: string };
  competitors: Section & { count?: number; radius_km?: number; radius_widened?: boolean; keyword?: string; you_on_map?: boolean; competitors?: Competitor[];
    reviews_note?: string; rankings_note?: string; sources?: { name: string; status: string; count: number; detail: string }[];
    signal_table?: Record<string, { you: boolean; competitors_with_it: number; compared: number }>;
    insights?: { strongest: { name: string; why: string } | null; closest: { name: string; distance_km: number }[]; rule: string } };
  gbp: Section & { checks?: GbpCheck[]; extra_checks?: GbpCheck[]; checked?: number; not_checked?: number; live_note?: string };
  areas: Section & { areas?: Area[]; suggested?: Suggested; suggested_coverage?: { area: string; status: string; url: string | null }[];
    opportunity_rule?: string; keyword_ideas?: { by_area: Record<string, string[]>; status: string; source: string } };
  keywords?: Section & { keywords?: Keyword[]; groups?: Record<string, string[]>; volume_note?: string; intent_note?: string; count?: number;
    gap?: { status: string; why?: string; note?: string; terms: { term: string; competitors: string[] }[] } };
  ai?: Section & { summary?: string; recommendations?: Rec[]; note?: string };
  findings: Record<"critical" | "warning" | "opportunity", Finding[]>;
  action_plan: Plan[];
  plan_90?: Record<"days_1_30" | "days_31_60" | "days_61_90", { title: string; tasks: Task[] }>;
  sources_used?: { name: string; status: string; detail: string; checked_at: string }[];
};
type Audit = { id: number; business_name: string; website: string; status: "queued" | "running" | "done" | "failed"; error: string;
  created_at: string; finished_at: string | null; overall: number | null; audit_status?: string | null; steps?: Record<string, string>;
  step_labels?: Record<string, string>; step_order?: string[]; result?: Result; inputs?: Form };
type Details = { description: string; services: string; hours: string; phone: string; photos: string; reviews: string; rating: string;
  review_reply_rate: string; days_since_last_post: string; qa_answered: string };
type Form = { gbp_name: string; website: string; primary_category: string; secondary_categories: string; location: string;
  address: string; gbp_url: string; areas: string[]; radius_km: number; details: Details };
type Provider = { id: string; name: string; category: string; cost: string; gives: string; key_setting: string; configured: boolean;
  last_ok: string | null; last_error: string | null; docs: string };

const EMPTY_DETAILS: Details = { description: "", services: "", hours: "", phone: "", photos: "", reviews: "", rating: "",
  review_reply_rate: "", days_since_last_post: "", qa_answered: "" };
const EMPTY: Form = { gbp_name: "", website: "", primary_category: "", secondary_categories: "", location: "", address: "",
  gbp_url: "", areas: [""], radius_km: 5, details: EMPTY_DETAILS };
const DRAFT_KEY = "onestop.localAudit.draft";
const SIGNALS: Record<string, string> = { https: "Secure (https)", title_mentions_city: "Title mentions the city",
  title_mentions_service: "Title or H1 names the service", local_business_schema: "LocalBusiness schema",
  phone_on_page: "Phone number on the page", mobile_viewport: "Mobile viewport", meta_description: "Meta description", single_h1: "Exactly one H1" };
const SECTION_NAMES: Record<string, string> = { gbp: "Business Profile", website: "Website SEO", pagespeed: "Performance", competitors: "Competitors",
  keywords: "Keyword coverage", areas: "Target areas", location: "Map location", ai: "AI recommendations" };
const LABEL_TEXT: Record<string, string> = { measured: "Measured", provider: "Provider data", heuristic: "Rule-based", ai: "AI", owner: "Owner-provided" };
const STATUS_TONE: Record<string, string> = { complete: "bg-emerald-400/15 text-emerald-200 border-emerald-400/30", partial: "bg-amber-400/15 text-amber-100 border-amber-400/30",
  incomplete: "bg-orange-500/15 text-orange-200 border-orange-400/30", failed: "bg-rose-500/15 text-rose-200 border-rose-400/30" };
const RETRYABLE = ["pagespeed", "competitors", "areas", "keywords", "ai"];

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
    : label === "heuristic" ? "border-amber-400/30 text-amber-200" : label === "owner" ? "border-cyan-400/30 text-cyan-200" : "border-violet-400/30 text-violet-300";
  return <span className={`rounded-full border px-2 py-0.5 text-[10px] font-medium uppercase tracking-wide ${tone}`}>{LABEL_TEXT[label] || label}</span>;
}

function Pill({ v }: { v: string }) {
  const tone = v === "High" ? "bg-rose-500/20 text-rose-200" : v === "Medium" ? "bg-amber-500/20 text-amber-100" : "bg-sky-500/20 text-sky-200";
  return <span className={`rounded px-1.5 py-0.5 text-[10px] font-medium ${tone}`}>{v}</span>;
}

function Glass({ children, className = "" }: { children: React.ReactNode; className?: string }) {
  return <div className={`rounded-2xl border border-white/10 bg-white/[.04] p-5 shadow-[0_8px_40px_-12px_rgba(59,130,246,.25)] backdrop-blur-xl ${className}`}>{children}</div>;
}

function Unavailable({ s, retry }: { s: Section; retry?: () => void }) {
  return (
    <div className="rounded-xl border border-dashed border-slate-500/40 bg-slate-900/40 p-3 text-sm text-slate-300">
      <span className="mr-2 rounded bg-slate-700/60 px-1.5 py-0.5 text-[10px] font-semibold uppercase tracking-wide text-slate-200">
        {s.status === "too_broad" ? "Location too broad" : s.status === "suggested" ? "Not scored" : "Unavailable"}</span>
      {s.why}{s.source ? <span className="text-slate-500"> · Source: {s.source}</span> : null}
      {retry && <button onClick={retry} className="ml-2 rounded-lg border border-sky-400/40 px-2 py-0.5 text-xs text-sky-200 transition hover:bg-sky-400/10">↻ Try again</button>}
    </div>
  );
}

function SectionHead({ title, s, retry }: { title: string; s?: Section; retry?: () => void }) {
  return (
    <div className="mb-3 flex flex-wrap items-center gap-2">
      <h3 className="text-base font-semibold text-white">{title}</h3>
      {s?.status === "ok" && <Tag label={s.label} />}
      {s?.source && s.status === "ok" && <span className="text-[11px] text-slate-500">Source: {s.source}</span>}
      {retry && s?.status === "ok" && <button onClick={retry} className="ml-auto text-[11px] text-slate-400 hover:text-sky-200">↻ Run again</button>}
    </div>
  );
}

function Stat({ v, l, bad }: { v: number | string; l: string; bad?: boolean }) {
  return <div className="rounded-xl border border-white/5 bg-slate-950/40 p-3"><div className={`text-xl font-semibold tabular-nums ${bad ? "text-amber-200" : "text-white"}`}>{v}</div><div className="text-[11px] text-slate-400">{l}</div></div>;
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
  if (f.location.trim().length < 2) e.location = "Enter the city and country, e.g. Marrakech, Morocco.";
  else if (!f.location.includes(",") && !f.address.trim()) e.location = "Add the city too (e.g. Marrakech, Morocco): a whole country is too broad to find competitors.";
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

function fromInputs(i: Record<string, unknown>): Form {
  const d = (i.gbp_details || {}) as Record<string, unknown>;
  const str = (v: unknown) => (v === undefined || v === null ? "" : Array.isArray(v) ? v.join(", ") : String(v));
  const areas = (i.areas as string[]) || [];
  return { gbp_name: str(i.gbp_name), website: str(i.website), primary_category: str(i.primary_category),
    secondary_categories: str(i.secondary_categories), location: str(i.location), address: str(i.address), gbp_url: str(i.gbp_url),
    areas: areas.length ? areas : [""], radius_km: Number(i.radius_km) || 5,
    details: Object.fromEntries(Object.keys(EMPTY_DETAILS).map((k) => [k, str(d[k])])) as Details };
}

function AuditForm({ onStarted, compact, prefill }: { onStarted: (a: Audit) => void; compact?: boolean; prefill?: { form: Form; n: number } | null }) {
  const [f, setF] = useState<Form>(EMPTY);
  const [errors, setErrors] = useState<Record<string, string>>({});
  const [busy, setBusy] = useState(false);
  const [msg, setMsg] = useState("");
  const [hasDraft, setHasDraft] = useState(false);
  const [sugg, setSugg] = useState<{ busy: boolean; list: string[]; note: string }>({ busy: false, list: [], note: "" });
  const formRef = useRef<HTMLDivElement>(null);
  useEffect(() => { Promise.resolve().then(() => setHasDraft(!!localStorage.getItem(DRAFT_KEY))); }, []);
  useEffect(() => {
    if (!prefill) return;
    Promise.resolve().then(() => { setF(prefill.form); setMsg("Details copied from the audit: change what you need and run it again."); formRef.current?.scrollIntoView({ behavior: "smooth" }); });
  }, [prefill]);
  const set = <K extends keyof Form>(k: K, v: Form[K]) => setF((x) => ({ ...x, [k]: v }));
  const setD = (k: keyof Details, v: string) => setF((x) => ({ ...x, details: { ...x.details, [k]: v } }));

  async function run() {
    const e = validate(f); setErrors(e); setMsg("");
    if (Object.keys(e).length) { setMsg("Please fix the highlighted fields."); return; }
    setBusy(true);
    try { onStarted(await api.post<Audit>("/api/local-audits", toPayload(f))); setF(EMPTY); setErrors({}); setSugg({ busy: false, list: [], note: "" }); }
    catch (err) { setMsg(err instanceof Error ? err.message : "Could not start the audit."); }
    finally { setBusy(false); }
  }
  async function suggest() {
    if (f.location.trim().length < 2) { setErrors((x) => ({ ...x, location: "Enter the city first." })); return; }
    setSugg({ busy: true, list: [], note: "" });
    try {
      const country = f.location.split(",").slice(-1)[0]?.trim() || "";
      const r = await api.get<{ areas: { name: string }[]; source?: string; why?: string; place: string }>(
        `/api/local-audit-areas?location=${encodeURIComponent(f.location)}&country=${encodeURIComponent(country)}&radius_km=${f.radius_km}`);
      const have = new Set(f.areas.map((a) => a.trim().toLowerCase()));
      setSugg({ busy: false, list: r.areas.map((a) => a.name).filter((n) => !have.has(n.toLowerCase())),
        note: r.areas.length ? `Near ${r.place.split(",")[0]} · ${r.source}` : r.why || "No areas found." });
    } catch (e) { setSugg({ busy: false, list: [], note: e instanceof Error ? e.message : "Could not suggest areas." }); }
  }
  function addArea(name: string) {
    const cur = f.areas.filter((a) => a.trim());
    if (cur.length >= 15) return;
    set("areas", [...cur, name]);
    setSugg((s) => ({ ...s, list: s.list.filter((x) => x !== name) }));
  }
  function save() { localStorage.setItem(DRAFT_KEY, JSON.stringify(f)); setHasDraft(true); setMsg("Details saved on this device."); }
  function load() { try { const d = JSON.parse(localStorage.getItem(DRAFT_KEY) || ""); setF({ ...EMPTY, ...d, details: { ...EMPTY_DETAILS, ...(d.details || {}) } }); setMsg("Saved details loaded."); } catch { setMsg("No saved details."); } }

  const areas = f.areas;
  return (
    <div ref={formRef}><Glass className="anim-in">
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
        <F label="Business location (city, country)" req error={errors.location} hint="The city or town, not only the country"><input className={inCls} value={f.location} onChange={(e) => set("location", e.target.value)} placeholder="e.g. Marrakech, Morocco" /></F>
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
        <div className="flex flex-wrap gap-4">
          <button disabled={areas.length >= 15} onClick={() => set("areas", [...areas, ""])} className="text-xs font-medium text-sky-300 hover:text-sky-200 disabled:opacity-40">+ Add area</button>
          <button onClick={suggest} disabled={sugg.busy} className="text-xs font-medium text-violet-300 hover:text-violet-200 disabled:opacity-50">{sugg.busy ? "Looking at the map…" : "✦ Suggest areas near this location"}</button>
        </div>
        {sugg.list.length > 0 && <div className="flex flex-wrap gap-1.5">{sugg.list.map((n) => (
          <button key={n} onClick={() => addArea(n)} className="rounded-full border border-violet-400/30 bg-violet-400/10 px-2.5 py-1 text-[11px] text-violet-100 transition hover:bg-violet-400/20">+ {n}</button>))}</div>}
        {sugg.note && <p className="text-[11px] text-slate-500">{sugg.note}</p>}
        <p className="text-[11px] text-slate-500">Each area is checked for its own landing page, nearby competitors and local keyword ideas. Add only areas you really serve.</p>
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
        <button onClick={() => { setF(EMPTY); setErrors({}); setMsg(""); setSugg({ busy: false, list: [], note: "" }); }} className="rounded-xl px-4 py-3 text-sm text-slate-400 transition hover:text-white">Clear form</button>
      </div>
      {msg && <p className="mt-3 text-sm text-slate-300" role="status">{msg}</p>}
    </Glass></div>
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
          <p className="text-xs text-slate-400">{a.website} · usually 2–5 minutes · you can start another audit meanwhile</p>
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
              {st !== "ok" && st !== "waiting" && st !== "running" && <span className="text-[10px] uppercase tracking-wide text-slate-400">{st.replace("_", " ")}</span>}
            </li>
          );
        })}
      </ol>
    </Glass>
  );
}

/* ------------------------------------------------------------------ result tabs */
function FindingList({ items, tone }: { items: Finding[]; tone: string }) {
  if (!items.length) return <p className="text-sm text-slate-500">None found in the sections that could be checked.</p>;
  return (
    <ul className="space-y-2">
      {items.map((x, i) => (
        <li key={i} className="rounded-xl border border-white/5 bg-slate-950/40 p-3">
          <div className="flex flex-wrap items-center gap-2"><span className={`h-2 w-2 rounded-full ${tone}`} /><span className="text-sm font-medium text-white">{x.title}</span>
            <span className="text-[10px] uppercase tracking-wide text-slate-500">{SECTION_NAMES[x.section] || x.section}</span><Tag label={x.label} />
            {x.effort && <span className="text-[10px] text-slate-500">effort: {x.effort.toLowerCase()}</span>}</div>
          {x.detail && <p className="mt-1 text-xs text-slate-400">{x.detail}</p>}
          {x.why && <p className="mt-1 text-xs text-slate-400"><b className="text-slate-300">Why it matters:</b> {x.why}</p>}
          {x.fix && <p className="mt-1 text-xs text-sky-200/90">Fix: {x.fix}</p>}
          {x.target && <p className="mt-0.5 truncate text-[11px] text-slate-500">Where: {x.target}</p>}
        </li>
      ))}
    </ul>
  );
}

function Overview({ a, r, retry }: { a: Audit; r: Result; retry: (s: string) => void }) {
  const [tab, setTab] = useState<"plan" | "critical" | "warning" | "opportunity">("plan");
  const counts = { critical: r.findings.critical.length, warning: r.findings.warning.length, opportunity: r.findings.opportunity.length };
  const st = r.audit;
  return (
    <div className="space-y-5">
      {st && st.status !== "complete" && (
        <Glass className="border-amber-400/20">
          <p className="text-sm text-amber-100"><b>{st.label}:</b> {st.missing_core.length ? `no data for ${st.missing_core.join(", ")}.` : "some sources had no data."} The scores below only use the sections that worked.</p>
          <div className="mt-2 flex flex-wrap gap-2">{Object.entries(st.sections).filter(([k, v]) => v !== "ok" && RETRYABLE.includes(k)).map(([k]) => (
            <button key={k} onClick={() => retry(k)} className="rounded-lg border border-sky-400/40 px-2.5 py-1 text-xs text-sky-200 transition hover:bg-sky-400/10">↻ Try {SECTION_NAMES[k]} again</button>))}</div>
        </Glass>)}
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
        ) : <p className="text-sm text-slate-400">Nothing to fix in the sections that could be checked{st && st.status !== "complete" ? ", and several sections had no data, so this is not a clean bill of health" : ""}.</p>)
          : <FindingList items={r.findings[tab]} tone={tab === "critical" ? "bg-rose-400" : tab === "warning" ? "bg-amber-300" : "bg-sky-300"} />}
      </Glass>
      {r.ai?.status === "ok" && r.ai.summary && <Glass><SectionHead title="Why this business may be underperforming" s={r.ai} /><p className="text-sm text-slate-300">{r.ai.summary}</p><p className="mt-2 text-[11px] text-slate-500">{r.ai.note}</p></Glass>}
      <p className="text-[11px] text-slate-500">Audit #{a.id} · last updated {st ? new Date(st.updated_at).toLocaleString() : ""}</p>
    </div>
  );
}

function WebsiteTab({ r }: { r: Result }) {
  const w = r.website;
  if (w.status !== "ok") return (<Glass><SectionHead title="Website audit" s={w} /><Unavailable s={w} />
    {w.how_to_allow && <p className="mt-3 rounded-lg bg-slate-950/50 p-3 text-xs text-slate-300"><b className="text-sky-200">How to allow the audit:</b> {w.how_to_allow}</p>}
    <p className="mt-3 text-[11px] text-slate-500">Coverage: 0 pages. Nothing on this tab is estimated.</p></Glass>);
  const c = w.checks || {};
  return (
    <div className="space-y-5">
      <Glass>
        <SectionHead title="Website audit" s={w} />
        <p className="mb-3 text-xs text-slate-400">Coverage: {w.coverage?.pages_crawled} pages crawled · {w.coverage?.complete ? "the whole site found" : w.coverage?.note} · {w.seconds}s</p>
        <div className="grid grid-cols-2 gap-2 sm:grid-cols-4">
          {([["titles_missing", "Missing titles"], ["titles_duplicate", "Duplicate titles"], ["meta_missing", "No meta description"], ["meta_duplicate", "Duplicate descriptions"],
            ["h1_missing", "No H1"], ["h1_multiple", "Several H1s"], ["canonical_missing", "No canonical"], ["noindex_pages", "noindex pages"],
            ["broken_links", "Broken links (unique)"], ["images_missing_alt", "Images without alt"], ["thin_pages", "Pages under 300 words"], ["weak_internal_links", "Weak internal links"],
            ["mobile_viewport_missing", "No mobile viewport"], ["pages_mentioning_city", "Pages naming the city"]] as const).map(([k, l]) => (
            <Stat key={k} v={Number(c[k] ?? 0)} l={l} bad={k !== "pages_mentioning_city" && Number(c[k] ?? 0) > 0} />))}
        </div>
        <p className="mb-2 mt-4 text-xs font-medium text-slate-300">Home page local signals</p>
        <ul className="grid gap-1.5 sm:grid-cols-2">{Object.entries(w.home_signals || {}).map(([k, v]) => (
          <li key={k} className="flex items-center gap-2 text-xs text-slate-300"><span className={v ? "text-emerald-300" : "text-rose-300"}>{v ? "✓" : "✕"}</span>{SIGNALS[k]}<span className="sr-only">{v ? "yes" : "no"}</span></li>))}</ul>
        <p className="mt-3 text-[11px] text-slate-500">robots.txt {c.robots_txt ? "found" : "missing"} · sitemap {c.sitemap ? "found" : "missing"} · {c.https ? "https" : "no https"} · LocalBusiness schema on {w.schema?.pages_with_local_business ?? 0} pages</p>
      </Glass>
      <Glass>
        <h3 className="mb-3 text-base font-semibold text-white">Issues found <span className="text-xs font-normal text-slate-500">· affected URLs, evidence, why it matters and the fix</span></h3>
        {!(w.top_issues || []).length ? <p className="text-sm text-slate-400">No issues found on the crawled pages.</p> :
          <ul className="space-y-2">{(w.top_issues || []).map((i) => (
            <li key={i.type}><details className="rounded-xl border border-white/5 bg-slate-950/40 p-3">
              <summary className="flex cursor-pointer list-none flex-wrap items-center gap-2 text-sm">
                <span className={`rounded px-1.5 py-0.5 text-[10px] font-semibold uppercase ${i.severity === "high" ? "bg-rose-500/20 text-rose-200" : i.severity === "medium" ? "bg-amber-500/20 text-amber-100" : "bg-slate-500/30 text-slate-200"}`}>{i.severity}</span>
                <span className="font-medium text-white">{i.label}</span><span className="text-xs text-slate-500">{i.pages} page{i.pages !== 1 ? "s" : ""}</span></summary>
              <div className="mt-2 space-y-1 text-xs">
                {i.evidence && <p className="text-slate-400"><b className="text-slate-300">Evidence:</b> {i.evidence}</p>}
                {i.why && <p className="text-slate-400"><b className="text-slate-300">Why it matters:</b> {i.why}</p>}
                {i.fix && <p className="text-sky-200/90"><b>Fix:</b> {i.fix}</p>}
                <ul className="mt-1 space-y-0.5">{i.urls.map((u) => <li key={u} className="truncate"><a href={u} target="_blank" rel="noreferrer" className="text-slate-400 hover:text-sky-200">{u}</a></li>)}</ul>
              </div></details></li>))}</ul>}
      </Glass>
    </div>
  );
}

function SpeedTab({ r, retry }: { r: Result; retry: (s: string) => void }) {
  const ps = r.pagespeed;
  return (
    <Glass>
      <SectionHead title="Speed & Core Web Vitals (mobile)" s={ps} retry={() => retry("pagespeed")} />
      {ps.status !== "ok" ? <Unavailable s={ps} retry={() => retry("pagespeed")} /> : (<>
        {ps.fallback_note && <p className="mb-3 rounded-lg bg-slate-950/50 p-2 text-[11px] text-slate-400">Measured with a local Lighthouse run because: {ps.fallback_note}</p>}
        {ps.caution && <p className="mb-3 rounded-lg bg-amber-500/10 p-2 text-[11px] text-amber-100">{ps.caution}</p>}
        <div className="space-y-2.5">{Object.entries(ps.scores || {}).map(([k, v]) => (
          <div key={k}><div className="mb-1 flex justify-between text-xs text-slate-300"><span className="capitalize">{k.replace(/-/g, " ")}</span><span className="tabular-nums">{v ?? "–"}/100 · {band(v ?? null).word}{ps.desktop?.scores?.[k] != null ? ` · desktop ${ps.desktop.scores[k]}` : ""}</span></div>
            <div className="h-2 overflow-hidden rounded-full bg-white/10"><div className="h-full rounded-full transition-all duration-1000" style={{ width: `${v ?? 0}%`, background: band(v ?? null).ring }} /></div></div>))}</div>
        <div className="mt-4 grid grid-cols-2 gap-2 sm:grid-cols-3">{Object.entries(ps.lab || {}).map(([k, v]) => <div key={k} className="rounded-lg bg-slate-950/40 p-2"><div className="text-sm font-semibold text-white">{v}</div><div className="text-[11px] text-slate-400">{k}</div></div>)}</div>
        <p className="mt-3 text-[11px] text-slate-400">Real-user data: {ps.field ? Object.entries(ps.field).map(([k, v]) => `${k} ${v.p75} (${v.category.toLowerCase()})`).join(" · ") : ps.field_note}</p>
        {(ps.opportunities || []).length > 0 && <><p className="mb-1 mt-4 text-xs font-medium text-slate-300">Biggest speed opportunities</p>
          <ul className="space-y-1 text-xs text-slate-400">{ps.opportunities!.map((o) => <li key={o.title}>• {o.title} <span className="text-slate-500">{o.savings}</span></li>)}</ul></>}
        <p className="mt-3 text-[11px] text-slate-500">Source: {ps.provider}</p>
      </>)}
    </Glass>
  );
}

function GbpTab({ r }: { r: Result }) {
  const g = r.gbp;
  const row = (x: GbpCheck) => (
    <li key={x.id} className="flex items-start gap-2 text-xs">
      <span className={`mt-0.5 w-4 shrink-0 text-center ${x.passed === true ? "text-emerald-300" : x.passed === false ? "text-rose-300" : "text-slate-500"}`}>{x.passed === true ? "✓" : x.passed === false ? "✕" : "○"}</span>
      <span className="flex-1 text-slate-200">{x.label}<span className="text-slate-500"> · {x.passed === null ? "not checked" : x.evidence}</span>
        {x.passed === false && x.fix && <span className="block text-sky-200/80">Fix: {x.fix}</span>}</span>
      <span className="text-[10px] uppercase text-slate-500">{x.source === "owner" ? "you entered" : x.source === "measured" ? "measured" : "no data"}</span>
    </li>);
  return (
    <Glass>
      <SectionHead title="Google Business Profile audit" s={g} />
      <p className="mb-3 text-[11px] text-slate-400">{g.live_note}</p>
      {g.score === null && g.why && <p className="mb-3 rounded-lg bg-slate-950/50 p-2 text-xs text-amber-200/90">{g.why}</p>}
      <p className="mb-2 text-xs text-slate-400">{g.checked} checked · {g.not_checked} not checked (never counted as passed)</p>
      <ul className="space-y-1.5">{(g.checks || []).map(row)}{(g.extra_checks || []).map(row)}</ul>
    </Glass>
  );
}

function CompetitorsTab({ r, retry }: { r: Result; retry: (s: string) => void }) {
  const c = r.competitors;
  if (c.status === "unavailable") return <Glass><SectionHead title="Competitor analysis" s={c} /><Unavailable s={c} retry={() => retry("competitors")} /></Glass>;
  return (
    <div className="space-y-5">
      <Glass>
        <SectionHead title="Competitor analysis" s={c} retry={() => retry("competitors")} />
        <p className="mb-3 text-xs text-slate-400">{c.count} “{c.keyword}” businesses within {c.radius_km} km{c.radius_widened ? " (search widened: nothing in the first radius)" : ""} · your business on the map: <b className="text-slate-200">{c.you_on_map ? "yes" : "not found"}</b>.</p>
        <div className="mb-3 grid gap-2 sm:grid-cols-3">{(c.sources || []).map((s) => (
          <div key={s.name} className="rounded-lg border border-white/5 bg-slate-950/40 p-2.5 text-[11px]">
            <div className="flex items-center justify-between"><span className="font-medium text-slate-200">{s.name}</span>
              <span className={s.status === "ok" ? "text-emerald-300" : s.status === "not_configured" ? "text-slate-500" : "text-amber-200"}>{s.status === "ok" ? `${s.count} found` : s.status.replace("_", " ")}</span></div>
            {s.detail && <p className="mt-1 text-slate-500">{s.detail}</p>}</div>))}</div>
        {c.score === null && c.why && <p className="mb-3 rounded-lg bg-slate-950/50 p-2 text-xs text-amber-200/90">{c.why}</p>}
        {c.insights && (c.insights.strongest || c.insights.closest.length > 0) && <div className="mb-3 grid gap-2 sm:grid-cols-2">
          {c.insights.strongest && <div className="rounded-lg bg-violet-500/10 p-3 text-xs text-slate-300"><b className="text-violet-200">Strongest competitor:</b> {c.insights.strongest.name}<div className="text-slate-500">{c.insights.strongest.why}</div></div>}
          {c.insights.closest.length > 0 && <div className="rounded-lg bg-sky-500/10 p-3 text-xs text-slate-300"><b className="text-sky-200">Closest:</b> {c.insights.closest.map((x) => `${x.name} (${x.distance_km} km)`).join(", ")}</div>}
          <p className="text-[10px] text-slate-500 sm:col-span-2">{c.insights.rule}</p></div>}
        {c.signal_table && (
          <div className="mb-4 grid gap-2 md:grid-cols-2">{Object.entries(c.signal_table).map(([k, v]) => (
            <div key={k} className="rounded-lg bg-slate-950/40 p-2.5" title={`${v.competitors_with_it} of ${v.compared} competitor home pages have this`}>
              <div className="mb-1 flex justify-between text-[11px] text-slate-300"><span>{SIGNALS[k]}</span><span>You: <b className={v.you ? "text-emerald-300" : "text-rose-300"}>{v.you ? "yes" : "no"}</b> · rivals {v.competitors_with_it}/{v.compared}</span></div>
              <div className="h-1.5 overflow-hidden rounded-full bg-white/10"><div className="h-full rounded-full bg-sky-400" style={{ width: `${(100 * v.competitors_with_it) / Math.max(1, v.compared)}%` }} /></div>
            </div>))}</div>)}
        <div className="overflow-x-auto"><table className="w-full min-w-[760px] text-left text-xs">
          <thead className="text-[11px] uppercase tracking-wide text-slate-500"><tr><th className="py-2 pr-3">Competitor</th><th className="pr-3">Distance</th><th className="pr-3">Website</th><th className="pr-3">Reviews</th><th className="pr-3">Strengths</th><th>Weaknesses</th></tr></thead>
          <tbody className="divide-y divide-white/5">{(c.competitors || []).map((x, i) => (
            <tr key={`${x.name}-${i}`} className="align-top text-slate-300 transition hover:bg-white/[.03]">
              <td className="py-2 pr-3">{x.osm_url || x.maps_url ? <a href={x.maps_url || x.osm_url} target="_blank" rel="noreferrer" className="font-medium text-white hover:text-sky-200">{x.name}</a> : <span className="font-medium text-white">{x.name}</span>}
                <div className="text-[10px] text-slate-500">{x.category}{x.sources ? ` · ${x.sources.join(", ")}` : ""}</div>
                {x.page?.title && <div className="mt-0.5 max-w-[220px] truncate text-[10px] text-slate-500" title={x.page.title}>“{x.page.title}”</div>}</td>
              <td className="pr-3 tabular-nums">{x.distance_km ?? "–"} km</td>
              <td className="pr-3">{x.domain ? <a href={x.website} target="_blank" rel="noreferrer" className="text-sky-300 hover:underline">{x.domain}</a> : <span className="text-slate-500">none listed</span>}</td>
              <td className="pr-3 tabular-nums">{x.reviews != null ? `${x.reviews} · ${x.rating}★` : <span className="text-slate-500">no data</span>}</td>
              <td className="pr-3 text-emerald-200/80">{(x.strengths || []).join(", ") || "–"}</td>
              <td className="text-rose-200/80">{(x.weaknesses || []).join(", ") || "–"}</td>
            </tr>))}</tbody></table></div>
        <p className="mt-3 text-[11px] text-slate-500">{c.reviews_note} {c.rankings_note}</p>
      </Glass>
    </div>
  );
}

function KeywordsTab({ r, retry }: { r: Result; retry: (s: string) => void }) {
  const k = r.keywords;
  const [group, setGroup] = useState("all");
  if (!k || k.status !== "ok") return <Glass><SectionHead title="Local keyword research" s={k} />{k ? <Unavailable s={k} retry={() => retry("keywords")} /> : <p className="text-sm text-slate-500">Run a new audit to get keyword research.</p>}</Glass>;
  const groups = Object.entries(k.groups || {}).filter(([, v]) => v.length);
  const rows = (k.keywords || []).filter((x) => group === "all" || (k.groups?.[group] || []).includes(x.keyword));
  return (
    <div className="space-y-5">
      <Glass>
        <SectionHead title="Local keyword research" s={k} retry={() => retry("keywords")} />
        <p className="mb-3 text-[11px] text-slate-400">{k.volume_note} {k.intent_note}</p>
        <div className="mb-3 flex flex-wrap gap-1">{[["all", `All (${k.count})`], ...groups.map(([g, v]) => [g, `${g.replace("_", " ")} (${v.length})`])].map(([g, l]) => (
          <button key={g} onClick={() => setGroup(g)} className={`rounded-lg px-2.5 py-1 text-[11px] capitalize transition ${group === g ? "bg-white/10 text-white" : "text-slate-400 hover:text-white"}`}>{l}</button>))}</div>
        <div className="overflow-x-auto"><table className="w-full min-w-[760px] text-left text-xs">
          <thead className="text-[11px] uppercase tracking-wide text-slate-500"><tr><th className="py-2 pr-3">Keyword</th><th className="pr-3">Intent</th><th className="pr-3">Priority</th><th className="pr-3">Relevance</th><th className="pr-3">Volume / KD</th><th>Landing page</th></tr></thead>
          <tbody className="divide-y divide-white/5">{rows.map((x) => (
            <tr key={x.keyword} className="text-slate-300">
              <td className="py-1.5 pr-3 text-white">{x.keyword}{x.target_location && <span className="ml-1 text-[10px] text-slate-500">· {x.target_location}</span>}</td>
              <td className="pr-3 capitalize">{x.intent.replace("_", " ")}</td>
              <td className="pr-3"><Pill v={x.priority} /></td>
              <td className="pr-3 tabular-nums">{x.relevance}%</td>
              <td className="pr-3 text-slate-500">{x.volume != null ? `${x.volume} / ${x.difficulty ?? "–"}` : "not available"}</td>
              <td className="max-w-[260px] truncate">{x.landing_page ? <a href={x.landing_page} target="_blank" rel="noreferrer" className="text-emerald-200 hover:underline">{x.landing_page.replace(/^https?:\/\/[^/]+/, "") || "/"}</a>
                : <span className="text-amber-200">create {x.recommended_page}</span>}</td>
            </tr>))}</tbody></table></div>
      </Glass>
      <Glass>
        <h3 className="mb-2 text-base font-semibold text-white">Keyword gap vs competitors <Tag label="heuristic" /></h3>
        {k.gap?.status !== "ok" ? <p className="text-sm text-slate-400">{k.gap?.why}</p> : !k.gap.terms.length ? <p className="text-sm text-slate-400">No term used by 2+ competitors is missing from your site.</p> : (<>
          <p className="mb-2 text-[11px] text-slate-500">{k.gap.note}</p>
          <div className="flex flex-wrap gap-1.5">{k.gap.terms.map((t) => <span key={t.term} title={t.competitors.join(", ")} className="rounded-full bg-violet-400/10 px-2.5 py-1 text-[11px] text-violet-100">{t.term} <span className="text-violet-300/60">· {t.competitors.length}</span></span>)}</div></>)}
      </Glass>
    </div>
  );
}

function AreasTab({ r, retry }: { r: Result; retry: (s: string) => void }) {
  const ar = r.areas;
  const sug = ar.suggested;
  return (
    <div className="space-y-5">
      <Glass>
        <SectionHead title="Target area analysis" s={ar} retry={() => retry("areas")} />
        {ar.status !== "ok" ? <Unavailable s={ar} retry={ar.status === "unavailable" ? () => retry("areas") : undefined} /> : (<>
          <div className="space-y-2">{(ar.areas || []).map((x) => (
            <div key={x.area} className="rounded-xl border border-white/5 bg-slate-950/40 p-3">
              <div className="flex flex-wrap items-center justify-between gap-2"><span className="text-sm font-medium text-white">{x.area}</span>
                <div className="flex items-center gap-2">{x.opportunity && <span className="text-[10px] text-slate-400">opportunity <Pill v={x.opportunity} /></span>}
                  <span className={`rounded-full px-2 py-0.5 text-[10px] font-semibold uppercase tracking-wide ${x.status === "ok" ? "bg-emerald-400/15 text-emerald-300" : x.status === "thin" ? "bg-amber-400/15 text-amber-200" : "bg-rose-400/15 text-rose-200"}`}>
                    {x.status === "ok" ? "Has a page" : x.status === "thin" ? "Thin page" : "Missing page"}</span></div></div>
              {x.url && <p className="mt-1 truncate text-[11px] text-slate-400">{x.url} · {x.words} words</p>}
              {x.competitors_within_3km !== undefined && <p className="mt-1 text-[11px] text-slate-400">{x.competitors_within_3km} mapped competitors within 3 km{x.competitor_names?.length ? `: ${x.competitor_names.join(", ")}` : ""}</p>}
              {x.recommendation?.h1 && <div className="mt-2 text-[11px] text-slate-300"><b className="text-sky-200">Create:</b> {x.recommendation.url} · H1 “{x.recommendation.h1}”
                <ul className="mt-1 list-disc pl-4 text-slate-400">{x.recommendation.sections?.map((s) => <li key={s}>{s}</li>)}</ul>
                <p className="mt-1 text-slate-500">{x.recommendation.note}</p></div>}
              {x.status === "thin" && <p className="mt-1 text-[11px] text-slate-400">{x.recommendation?.note}</p>}
              {(ar.keyword_ideas?.by_area?.[x.area] || []).length > 0 && <div className="mt-2 flex flex-wrap gap-1">{ar.keyword_ideas!.by_area[x.area].map((k) => <span key={k} className="rounded-md bg-sky-400/10 px-1.5 py-0.5 text-[10px] text-sky-200">{k}</span>)}</div>}
            </div>))}</div>
          <p className="mt-3 text-[11px] text-slate-500">{ar.opportunity_rule}</p></>)}
      </Glass>
      <Glass>
        <h3 className="mb-2 text-base font-semibold text-white">Suggested areas near the business <Tag label="provider" /></h3>
        {!sug || !sug.areas?.length ? <p className="text-sm text-slate-400">{sug?.why || "No suggestions (the business was not located on the map)."}</p> : (<>
          <div className="flex flex-wrap gap-1.5">{sug.areas.map((s) => {
            const cov = ar.suggested_coverage?.find((x) => x.area === s.name);
            return <span key={s.name} className="rounded-full border border-white/10 bg-white/5 px-2.5 py-1 text-[11px] text-slate-200">{s.name} <span className="text-slate-500">· {s.kind}{s.distance_km != null ? ` · ${s.distance_km} km` : ""}{cov ? ` · ${cov.status === "missing" ? "no page" : "page found"}` : ""}</span></span>;
          })}</div>
          <p className="mt-2 text-[11px] text-slate-500">Source: {sug.source}. Add the ones you really serve to the form (or use “Edit and run again”) to analyse each one.</p></>)}
      </Glass>
    </div>
  );
}

function ReviewsTab({ r }: { r: Result }) {
  const g = r.gbp, c = r.competitors;
  const pick = (id: string) => g.checks?.find((x) => x.id === id);
  const rated = (c.competitors || []).filter((x) => x.reviews != null);
  return (
    <div className="grid gap-5 lg:grid-cols-2">
      <Glass>
        <h3 className="mb-3 text-base font-semibold text-white">Reviews & reputation</h3>
        <ul className="space-y-1.5 text-xs">{["reviews", "rating", "review_replies"].map((id) => { const x = pick(id); return x ? (
          <li key={id} className="flex gap-2"><span className={x.passed === true ? "text-emerald-300" : x.passed === false ? "text-rose-300" : "text-slate-500"}>{x.passed === true ? "✓" : x.passed === false ? "✕" : "○"}</span>
            <span className="text-slate-200">{x.label} <span className="text-slate-500">· {x.passed === null ? "not checked (enter it in the form)" : x.evidence}</span></span></li>) : null; })}</ul>
        {rated.length ? <><p className="mb-1 mt-4 text-xs font-medium text-slate-300">Competitor reviews (Google Places)</p>
          <ul className="space-y-1 text-xs text-slate-400">{rated.slice(0, 8).map((x) => <li key={x.name}>{x.name}: {x.reviews} reviews · {x.rating}★</li>)}</ul></>
          : <p className="mt-4 text-[11px] text-slate-500">{c.reviews_note}</p>}
      </Glass>
      <Glass>
        <h3 className="mb-3 text-base font-semibold text-white">Backlinks & citations</h3>
        <ul className="space-y-1.5 text-xs text-slate-300">
          <li>{c.status === "ok" ? (c.you_on_map ? "✓ Listed on the open map sources (a citation)" : "✕ Not found on the open map sources") : "○ Map listing not checked (no location)"}</li>
          <li>○ Backlinks and referring domains: not measured here. Free options: Google Search Console (Links report) and Bing Webmaster Tools for a site you own; DataForSEO (paid) for any site.</li>
          <li>○ Directory citations (Bing Places, Apple Business Connect, Yelp, local directories): check them by hand; there is no free API that lists them.</li>
        </ul>
      </Glass>
      <Glass className="lg:col-span-2">
        <h3 className="mb-2 text-base font-semibold text-white">Local rank tracking</h3>
        <p className="text-xs text-slate-400">{c.rankings_note || "Google Maps positions are not measured in this audit."} Your top local searches are listed in the Keywords tab; track them monthly in the Local Rank Grid (needs DataForSEO) or in Search Console for your own site.</p>
      </Glass>
    </div>
  );
}

function AiTab({ r, retry }: { r: Result; retry: (s: string) => void }) {
  const ai = r.ai;
  if (!ai || ai.status !== "ok") return <Glass><SectionHead title="AI recommendations" s={ai} />{ai ? <Unavailable s={ai} retry={() => retry("ai")} /> : <p className="text-sm text-slate-500">Run a new audit to get AI recommendations.</p>}</Glass>;
  return (
    <Glass>
      <SectionHead title="AI recommendations" s={ai} retry={() => retry("ai")} />
      <p className="mb-3 text-sm text-slate-300">{ai.summary}</p>
      <ul className="space-y-2">{(ai.recommendations || []).map((x, i) => (
        <li key={i} className="rounded-xl border border-white/5 bg-slate-950/40 p-3 text-xs">
          <div className="flex flex-wrap items-center gap-2"><span className="text-sm font-medium text-white">{x.problem}</span><Pill v={x.priority} />
            <span className="text-[10px] uppercase tracking-wide text-slate-500">{x.category} · difficulty {x.difficulty.toLowerCase()}</span></div>
          <p className="mt-1 text-slate-400"><b className="text-slate-300">Evidence:</b> {x.evidence}</p>
          {x.why && <p className="mt-1 text-slate-400"><b className="text-slate-300">Why it matters:</b> {x.why}</p>}
          <p className="mt-1 text-sky-200/90"><b>Action:</b> {x.action}</p>
          {x.benefit && <p className="mt-1 text-slate-500">Expected benefit: {x.benefit}</p>}
        </li>))}</ul>
      <p className="mt-3 text-[11px] text-slate-500">{ai.note}</p>
    </Glass>
  );
}

function PlanTab({ r }: { r: Result }) {
  const p = r.plan_90;
  if (!p) return <Glass><p className="text-sm text-slate-500">Run a new audit to get the 30/60/90-day plan.</p></Glass>;
  return (
    <div className="grid gap-5 xl:grid-cols-3">{(["days_1_30", "days_31_60", "days_61_90"] as const).map((k) => (
      <Glass key={k}>
        <h3 className="mb-3 text-sm font-semibold text-white">{p[k].title}</h3>
        {!p[k].tasks.length ? <p className="text-xs text-slate-500">Nothing from this audit&apos;s evidence for this period.</p> :
          <ul className="space-y-2">{p[k].tasks.map((t, i) => (
            <li key={i} className="rounded-xl border border-white/5 bg-slate-950/40 p-3 text-xs">
              <div className="flex flex-wrap items-center gap-1.5"><span className="font-medium text-white">{t.title}</span><Pill v={t.priority} /></div>
              <p className="mt-1 text-slate-300">{t.action}</p>
              <p className="mt-1 truncate text-slate-500">Where: {t.target}</p>
              <p className="mt-0.5 text-slate-500">Effort: {t.effort} · Status: {t.status}{t.outcome ? ` · Outcome: ${t.outcome}` : ""}</p>
            </li>))}</ul>}
      </Glass>))}</div>
  );
}

function SourcesTab({ r }: { r: Result }) {
  const [prov, setProv] = useState<Provider[] | null>(null);
  const [err, setErr] = useState("");
  useEffect(() => { api.get<{ providers: Provider[] }>("/api/local-audit-providers").then((x) => setProv(x.providers)).catch((e) => setErr(e instanceof Error ? e.message : "Could not load providers")); }, []);
  return (
    <div className="space-y-5">
      <Glass>
        <h3 className="mb-3 text-base font-semibold text-white">Data sources used in this audit</h3>
        <ul className="space-y-1.5 text-xs">{(r.sources_used || []).map((s, i) => (
          <li key={i} className="flex flex-wrap gap-2"><span className={`w-24 shrink-0 font-medium ${s.status === "ok" ? "text-emerald-300" : s.status === "not_configured" ? "text-slate-500" : "text-amber-200"}`}>{(s.status || "skipped").replace("_", " ")}</span>
            <span className="text-slate-200">{s.name}</span><span className="text-slate-500">{s.detail}</span></li>))}</ul>
        <p className="mt-3 text-[11px] text-slate-500">Cost of this audit: free sources only unless a paid key below is configured.</p>
      </Glass>
      <Glass>
        <h3 className="mb-1 text-base font-semibold text-white">API providers</h3>
        <p className="mb-3 text-[11px] text-slate-500">Keys live in backend/.env on the server and are never sent to the browser. A provider without a key is skipped and reported, never simulated.</p>
        {err && <p className="text-sm text-rose-300">{err}</p>}
        {prov && <div className="overflow-x-auto"><table className="w-full min-w-[760px] text-left text-xs">
          <thead className="text-[11px] uppercase tracking-wide text-slate-500"><tr><th className="py-2 pr-3">Provider</th><th className="pr-3">Used for</th><th className="pr-3">Cost</th><th className="pr-3">Status</th><th>Last result</th></tr></thead>
          <tbody className="divide-y divide-white/5">{prov.map((p) => (
            <tr key={p.id} className="align-top text-slate-300">
              <td className="py-2 pr-3"><span className="font-medium text-white">{p.name}</span>{p.key_setting && <div className="text-[10px] text-slate-500">{p.key_setting}</div>}</td>
              <td className="pr-3">{p.gives}</td><td className="pr-3">{p.cost}</td>
              <td className="pr-3">{p.configured ? <span className="text-emerald-300">ready</span> : <span className="text-slate-500">not configured</span>}</td>
              <td className="text-[11px]">{p.last_error && (!p.last_ok || p.last_error > p.last_ok) ? <span className="text-amber-200">error: {p.last_error.slice(0, 80)}</span> : p.last_ok ? <span className="text-slate-400">ok {new Date(p.last_ok).toLocaleTimeString()}</span> : <span className="text-slate-600">not used yet</span>}</td>
            </tr>))}</tbody></table></div>}
      </Glass>
    </div>
  );
}

const TABS = [["overview", "Overview"], ["website", "Website audit"], ["speed", "Speed"], ["gbp", "Business Profile"], ["competitors", "Competitors"],
  ["keywords", "Keywords"], ["areas", "Target areas"], ["reviews", "Reviews, citations & ranks"], ["ai", "AI recommendations"], ["plan", "30/60/90 plan"], ["sources", "Data sources"]] as const;
type TabId = (typeof TABS)[number][0];

function Results({ a, onDelete, onRetry, onRerun }: { a: Audit; onDelete: () => void; onRetry: (s: string) => void; onRerun: () => void }) {
  const r = a.result!;
  const [tab, setTab] = useState<TabId>("overview");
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
  const st = r.audit;
  const rings = (["gbp", "website", "pagespeed", "competitors", "keywords", "areas"] as const).filter((k) => r[k]);
  return (
    <div className="space-y-5">
      <Glass className="anim-in relative overflow-hidden">
        <div className="pointer-events-none absolute -right-20 -top-24 h-64 w-64 rounded-full bg-violet-500/20 blur-3xl" />
        <div className="relative flex flex-col gap-6 lg:flex-row lg:items-center">
          <div className="flex flex-col items-center gap-1">
            <Ring score={r.overall.score} size={170} label="Overall Local SEO score" note={r.overall.note} />
            {r.overall.left_out.length > 0 && <p className="max-w-[220px] text-center text-[11px] text-slate-500">Not in the score (no data): {r.overall.left_out.map((k) => SECTION_NAMES[k]).join(", ")}</p>}
          </div>
          <div className="min-w-0 flex-1">
            <div className="flex flex-wrap items-center gap-2">
              {st ? <span className={`rounded-full border px-2.5 py-0.5 text-[11px] font-semibold uppercase tracking-wider ${STATUS_TONE[st.status]}`}>{st.label}</span>
                : <span className="rounded-full border border-white/10 px-2.5 py-0.5 text-[11px] uppercase text-slate-300">Finished</span>}
              {st && <span className="text-[11px] text-slate-400">Data coverage {st.coverage}% · {st.items.checked} items checked · {st.items.unchecked} not checked · {st.items.unavailable_sections.length} sections without data</span>}
            </div>
            <h2 className="mt-1 text-2xl font-semibold text-white">{a.business_name}</h2>
            <p className="text-sm text-slate-400">{a.website} · {a.finished_at ? new Date(a.finished_at).toLocaleString() : ""}{r.location.place ? ` · ${r.location.place.split(",").slice(0, 3).join(",")}` : ""}</p>
            <div className="mt-5 grid grid-cols-3 gap-4 sm:grid-cols-6">
              {rings.map((k) => <Ring key={k} score={r[k]!.score} size={84} label={SECTION_NAMES[k]} note={r[k]!.score === null ? r[k]!.why || "No data" : r[k]!.score_note} />)}
            </div>
          </div>
        </div>
        <div className="relative mt-6 grid gap-3 sm:grid-cols-3">
          {([["critical", "Critical issues", "from-rose-500/20", "bg-rose-400"], ["warning", "Warnings", "from-amber-500/20", "bg-amber-300"],
            ["opportunity", "Opportunities", "from-sky-500/20", "bg-sky-300"]] as const).map(([k, l, grad, dot]) => (
            <div key={k} className={`la-float rounded-xl border border-white/10 bg-gradient-to-br ${grad} to-transparent p-4`}>
              <div className="flex items-center gap-2 text-xs text-slate-300"><span className={`h-2 w-2 rounded-full ${dot}`} />{l}</div>
              <div className="mt-1 text-3xl font-semibold tabular-nums text-white">{r.findings[k].length}</div>
            </div>
          ))}
        </div>
      </Glass>

      <nav className="sticky top-0 z-10 -mx-1 overflow-x-auto rounded-xl border border-white/10 bg-[#0a1024]/90 p-1 backdrop-blur" aria-label="Audit sections">
        <div className="flex min-w-max gap-1">{TABS.map(([k, l]) => (
          <button key={k} onClick={() => setTab(k)} className={`rounded-lg px-3 py-1.5 text-xs font-medium transition ${tab === k ? "bg-gradient-to-r from-sky-500/40 to-violet-500/40 text-white" : "text-slate-400 hover:text-white"}`}>
            {l}{k !== "overview" && st?.sections && ({ website: "website", speed: "pagespeed", competitors: "competitors", keywords: "keywords", areas: "areas", ai: "ai" } as Record<string, string>)[k] &&
              st.sections[({ website: "website", speed: "pagespeed", competitors: "competitors", keywords: "keywords", areas: "areas", ai: "ai" } as Record<string, string>)[k]] !== "ok" ? <span className="ml-1 text-amber-300">•</span> : null}
          </button>))}</div>
      </nav>

      {tab === "overview" && <Overview a={a} r={r} retry={onRetry} />}
      {tab === "website" && <WebsiteTab r={r} />}
      {tab === "speed" && <SpeedTab r={r} retry={onRetry} />}
      {tab === "gbp" && <GbpTab r={r} />}
      {tab === "competitors" && <CompetitorsTab r={r} retry={onRetry} />}
      {tab === "keywords" && <KeywordsTab r={r} retry={onRetry} />}
      {tab === "areas" && <AreasTab r={r} retry={onRetry} />}
      {tab === "reviews" && <ReviewsTab r={r} />}
      {tab === "ai" && <AiTab r={r} retry={onRetry} />}
      {tab === "plan" && <PlanTab r={r} />}
      {tab === "sources" && <SourcesTab r={r} />}

      <div className="relative overflow-hidden rounded-2xl border border-sky-400/20 bg-gradient-to-br from-slate-900 via-[#0c1430] to-[#1a1040] p-6">
        <div className="pointer-events-none absolute -left-10 bottom-0 h-40 w-40 rounded-full bg-sky-500/20 blur-3xl" />
        <div className="relative flex flex-col gap-4 md:flex-row md:items-center md:justify-between">
          <div>
            <p className="text-[11px] font-semibold uppercase tracking-[.18em] text-sky-300/80">Audit report center</p>
            <h3 className="text-lg font-semibold text-white">Professional PDF report</h3>
            <p className="text-xs text-slate-400">Status and coverage, scores, findings, keywords, competitors, target areas, AI recommendations, the 30/60/90-day plan and every data source.</p>
          </div>
          <div className="flex flex-wrap gap-2">
            <button onClick={pdf} disabled={pdfBusy} className="la-cta rounded-xl px-5 py-2.5 text-sm font-semibold text-white disabled:opacity-60">{pdfBusy ? "Generating…" : "⤓ Download PDF report"}</button>
            <button onClick={onRerun} className="rounded-xl border border-white/10 px-4 py-2.5 text-sm text-slate-200 transition hover:border-sky-400/40">Edit and run again</button>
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
  const [prefill, setPrefill] = useState<{ form: Form; n: number } | null>(null);
  const top = useRef<HTMLDivElement>(null);

  const loadHistory = useCallback(() => api.get<Audit[]>("/api/local-audits").then(setHistory).catch(() => {}), []);
  useEffect(() => { loadHistory(); }, [loadHistory]);

  const open = useCallback(async (id: number) => {
    setErr("");
    try { setCurrent(await api.get<Audit>(`/api/local-audits/${id}`)); top.current?.scrollIntoView({ behavior: "smooth" }); }
    catch (e) { setErr(e instanceof Error ? e.message : "Could not open the audit."); }
  }, []);

  // follow a running audit (or a section being run again)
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
  async function retry(section: string) {
    if (!current) return;
    setErr("");
    try { setCurrent(await api.post<Audit>(`/api/local-audits/${current.id}/retry/${section}`, {})); }
    catch (e) { setErr(e instanceof Error ? e.message : "Could not run it again."); }
  }

  const running = current && ["queued", "running"].includes(current.status);
  const retrying = running && current?.result && Object.keys(current.result).length > 0;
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
              Live research engine
            </div>
            <h1 className="la-title text-3xl font-semibold tracking-tight sm:text-4xl">Local SEO Research &amp; Audit</h1>
            <p className="mt-2 max-w-2xl text-sm text-slate-400">Website, speed, Business Profile, nearby competitors, local keywords, target areas, AI recommendations and a 30/60/90-day plan. Real data only: anything a source can&apos;t provide is marked unavailable, and the audit says how complete it is.</p>
          </div>
          <div className="flex flex-wrap gap-2 text-[11px]">
            {["Website crawler", "PageSpeed + Lighthouse", "OpenStreetMap", "Google suggestions", "AI (evidence only)"].map((s) => <span key={s} className="rounded-full border border-white/10 bg-white/5 px-2.5 py-1 text-slate-300">{s}</span>)}
          </div>
        </header>

        {err && <p className="mb-4 rounded-xl border border-rose-400/30 bg-rose-500/10 p-3 text-sm text-rose-200">{err}</p>}

        <div className="grid gap-6 xl:grid-cols-[1fr_300px]">
          <div className="min-w-0 space-y-6">
            {current && running && !retrying && <Progress a={current} />}
            {current && retrying && <Glass><p className="flex items-center gap-2 text-sm text-sky-100"><span className="la-spin inline-block h-4 w-4 rounded-full border-2 border-sky-300/30 border-t-sky-300" />
              Running {Object.entries(current.steps || {}).filter(([, v]) => v === "running").map(([k]) => SECTION_NAMES[k] || k).join(", ")} again…</p></Glass>}
            {current && current.status === "failed" && (
              <Glass><p className="text-sm text-rose-200">{current.error || "The audit failed."}</p>
                <button onClick={() => setCurrent(null)} className="mt-2 text-xs text-sky-300">Close</button></Glass>)}
            {current && current.error && current.status === "done" && <p className="rounded-xl border border-amber-400/30 bg-amber-500/10 p-3 text-sm text-amber-100">{current.error}</p>}
            {current && current.result && Object.keys(current.result).length > 0 && (current.status === "done" || retrying) &&
              <Results key={current.id} a={current} onDelete={() => remove(current)} onRetry={retry}
                onRerun={() => current.inputs && setPrefill({ form: fromInputs(current.inputs as unknown as Record<string, unknown>), n: Date.now() })} />}
            <AuditForm compact={!!current} prefill={prefill} onStarted={(a) => { setCurrent(a); loadHistory(); top.current?.scrollIntoView({ behavior: "smooth" }); }} />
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
                      <div className="truncate text-[10px] text-slate-500">{new Date(h.created_at).toLocaleDateString()} · {h.status === "done" ? <span className={b.text}>{h.overall ?? "–"} · {h.audit_status || b.word}</span> : h.status}</div>
                    </button>
                    <button onClick={() => remove(h)} aria-label={`Delete ${h.business_name}`} className="text-xs text-slate-600 opacity-0 transition hover:text-rose-300 group-hover:opacity-100 focus:opacity-100">✕</button>
                  </li>);
              })}</ul>
            </Glass>
            <Glass className="p-4 text-[11px] leading-relaxed text-slate-400">
              <h3 className="mb-1 text-sm font-semibold text-white">How to read the labels</h3>
              <p><Tag label="measured" /> read or tested by One-Stop SEO itself.</p>
              <p className="mt-1"><Tag label="provider" /> from Google PageSpeed, OpenStreetMap, Google suggestions or another API.</p>
              <p className="mt-1"><Tag label="owner" /> details you typed in from your own profile.</p>
              <p className="mt-1"><Tag label="heuristic" /> our documented rules and checklist scoring.</p>
              <p className="mt-1"><Tag label="ai" /> written by an AI model from this audit&apos;s evidence only.</p>
              <p className="mt-2">Scores are One-Stop SEO&apos;s own, not Google metrics. Sections without data are left out of the overall score, and the status badge says how complete the audit is.</p>
            </Glass>
          </aside>
        </div>
      </div>
    </div>
  );
}
