"use client";

import Link from "next/link";
import { useState } from "react";
import { Project, keywordFrom } from "@/lib/api";
import { RunWorkflow, lines } from "../tabs/common";

export type Sources = { google_ads: boolean; search_console: boolean; bing: boolean; gemini: boolean; ai: boolean; dataforseo: boolean; serp_google: boolean; site_pages: boolean; semantic: boolean };

export const COUNTRIES = ["United States", "United Kingdom", "Canada", "Australia", "United Arab Emirates", "Pakistan", "India", "Saudi Arabia",
  "Qatar", "Kuwait", "Oman", "Bahrain", "Egypt", "Germany", "France", "Spain", "Italy", "Netherlands", "Ireland", "New Zealand", "Singapore",
  "South Africa", "Turkey", "Malaysia", "Bangladesh", "Nigeria", "Brazil", "Mexico", "Japan", "Sweden", "Switzerland", "Belgium", "Austria",
  "Poland", "Portugal", "Kenya", "Philippines", "Indonesia", "Thailand", "Vietnam"];
export const LANGUAGES = ["English", "Arabic", "Urdu", "Hindi", "German", "French", "Spanish", "Italian", "Portuguese", "Dutch", "Turkish", "Russian", "Japanese"];
const DEPTHS = [["quick", "Quick", "about 100 keywords"], ["standard", "Standard", "about 300 keywords"], ["deep", "Deep", "up to 800 keywords, slower"]] as const;

const sel = "w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm focus:border-violet-500 focus:outline-none focus:ring-2 focus:ring-violet-200";

function validate(f: { seed: string; website: string; country: string; city: string }) {
  const e: Record<string, string> = {};
  const s = f.seed.trim();
  if (s.length < 2) e.seed = "Enter a keyword (at least 2 characters).";
  else if (s.length > 80) e.seed = "Keep the keyword under 80 characters.";
  else if (/^https?:\/\//i.test(s) || /\.[a-z]{2,}\//i.test(s)) e.seed = "This looks like a web address: put it in Website URL.";
  if (f.website.trim() && !/^(https?:\/\/)?([a-z0-9-]+\.)+[a-z]{2,}(\/\S*)?$/i.test(f.website.trim())) e.website = "Enter a web address like example.com.";
  if (!COUNTRIES.includes(f.country)) e.country = "Choose a country from the list.";
  if (f.city && /[0-9<>{}]/.test(f.city)) e.city = "City names should not contain numbers or symbols.";
  return e;
}

/** Search configuration. Nothing runs until "Research keywords"; the selected location is shown before running. */
export default function SearchForm({ project, sources, onDone, compact }: { project: Project; sources: Sources | null; onDone: () => void; compact: boolean }) {
  const [seed, setSeed] = useState(keywordFrom(project.main_keyword));
  const [website, setWebsite] = useState(project.website_url || "");
  const [country, setCountry] = useState(COUNTRIES.find((c) => c.toLowerCase() === (project.target_country || "").toLowerCase()) ?? "United States");
  const [city, setCity] = useState("");
  const [language, setLanguage] = useState("English");
  const [engine, setEngine] = useState("google");
  const [device, setDevice] = useState("all");
  const [depth, setDepth] = useState("standard");
  const [terms, setTerms] = useState("");
  const [open, setOpen] = useState(!compact);
  const [wasCompact, setWasCompact] = useState(compact);
  if (compact !== wasCompact) { setWasCompact(compact); if (compact) setOpen(false); }  // results arrived: fold the form
  const [touched, setTouched] = useState(false);
  const errors = validate({ seed, website, country, city });
  const ok = Object.keys(errors).length === 0;
  const where = [lines(city).join(", "), country].filter(Boolean).join(", ");
  const err = (k: string) => touched && errors[k] ? <p className="mt-1 text-xs text-red-700">{errors[k]}</p> : null;

  if (!open) return (
    <div className="flex flex-wrap items-center justify-between gap-3 rounded-2xl border border-slate-200 bg-white px-5 py-3 shadow-sm">
      <p className="text-sm text-slate-600">{seed.trim() ? <>New research for <b className="text-slate-900">“{seed}”</b> in <b className="text-slate-900">{where}</b></> : "Research another keyword, country or city"}</p>
      <button onClick={() => setOpen(true)} className="rounded-lg border border-slate-300 px-3 py-1.5 text-sm font-medium hover:bg-slate-50">{seed.trim() ? "Change search" : "New research"}</button>
    </div>);

  return (
    <section className="rounded-2xl border border-slate-200 bg-white shadow-sm">
      <div className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-100 px-5 py-3">
        <h2 className="font-semibold text-slate-900">Search configuration</h2>
        {compact && <button onClick={() => setOpen(false)} className="text-sm text-slate-500 hover:text-slate-800">Hide</button>}
      </div>
      <div className="grid gap-4 p-5 md:grid-cols-2 xl:grid-cols-4" onBlur={() => setTouched(true)}>
        <label className="block xl:col-span-2"><span className="text-xs font-semibold text-slate-700">Main keyword *</span>
          <input className={sel + " mt-1"} value={seed} onChange={(e) => setSeed(e.target.value)} placeholder="desert safari dubai" aria-invalid={Boolean(touched && errors.seed)} />{err("seed")}</label>
        <label className="block xl:col-span-2"><span className="text-xs font-semibold text-slate-700">Website URL <span className="font-normal text-slate-500">(optional: your rankings, Search Console data, page mapping)</span></span>
          <input className={sel + " mt-1"} value={website} onChange={(e) => setWebsite(e.target.value)} placeholder="example.com" />{err("website")}</label>
        <label className="block"><span className="text-xs font-semibold text-slate-700">Target country *</span>
          <select className={sel + " mt-1"} value={country} onChange={(e) => setCountry(e.target.value)}>{COUNTRIES.map((c) => <option key={c}>{c}</option>)}</select>{err("country")}</label>
        <label className="block"><span className="text-xs font-semibold text-slate-700">City / area <span className="font-normal text-slate-500">(optional)</span></span>
          <input className={sel + " mt-1"} value={city} onChange={(e) => setCity(e.target.value)} placeholder="Dubai, Abu Dhabi" />{err("city")}</label>
        <label className="block"><span className="text-xs font-semibold text-slate-700">Language</span>
          <select className={sel + " mt-1"} value={language} onChange={(e) => setLanguage(e.target.value)}>{LANGUAGES.map((l) => <option key={l}>{l}</option>)}</select></label>
        <label className="block"><span className="text-xs font-semibold text-slate-700">Search engine</span>
          <select className={sel + " mt-1"} value={engine} onChange={(e) => setEngine(e.target.value)}>
            <option value="google">Google</option><option value="bing">Bing</option></select></label>
        <label className="block"><span className="text-xs font-semibold text-slate-700">Device</span>
          <select className={sel + " mt-1"} value={device} onChange={(e) => setDevice(e.target.value)}>
            <option value="all">All devices</option><option value="desktop">Desktop</option><option value="mobile">Mobile</option></select>
          <span className="mt-1 block text-[11px] text-slate-500">Filters your own Search Console data. Search volumes cover all devices.</span></label>
        <fieldset className="md:col-span-2 xl:col-span-2"><legend className="text-xs font-semibold text-slate-700">Search depth</legend>
          <div className="mt-1 grid grid-cols-3 gap-2">
            {DEPTHS.map(([v, l, d]) => (
              <button key={v} type="button" onClick={() => setDepth(v)} aria-pressed={depth === v}
                className={`rounded-lg border px-2 py-2 text-left text-sm ${depth === v ? "border-violet-500 bg-violet-50 ring-2 ring-violet-200" : "border-slate-300 hover:border-slate-400"}`}>
                <b className="block">{l}</b><span className="text-[11px] text-slate-500">{d}</span></button>))}
          </div></fieldset>
        <label className="block xl:col-span-2"><span className="text-xs font-semibold text-slate-700">Business terms <span className="font-normal text-slate-500">(optional: words that describe what you sell; used for business relevance)</span></span>
          <input className={sel + " mt-1"} value={terms} onChange={(e) => setTerms(e.target.value)} placeholder="safari, dune bashing, camel ride" /></label>
      </div>
      <div className="flex flex-col gap-3 border-t border-slate-100 px-5 py-4 lg:flex-row lg:items-center lg:justify-between">
        <div className="text-sm text-slate-600">
          <span className="mr-1 inline-flex items-center gap-1 rounded-full bg-violet-50 px-2.5 py-1 font-medium text-violet-800">📍 {where}</span>
          · {language} · {engine === "bing" ? "Bing" : "Google"}{device !== "all" ? ` · ${device}` : ""}
          <SourceLine sources={sources} engine={engine} website={website} />
        </div>
        <div className="w-full lg:w-64">
          <RunWorkflow projectId={project.id} workflow="keyword_explorer" label="Research keywords" big disabled={!ok}
            inputs={() => ({ seed: seed.trim(), country, language, locations: lines(city), domain: website.trim(), search_engine: engine, device, depth, business_terms: lines(terms) })}
            onDone={() => { setOpen(false); onDone(); }} />
          {!ok && <p className={`mt-1 text-xs ${seed || website || city ? "text-red-700" : "text-slate-500"}`}>{Object.values(errors)[0]}</p>}
        </div>
      </div>
    </section>
  );
}

function SourceLine({ sources, engine, website }: { sources: Sources | null; engine: string; website: string }) {
  if (!sources) return null;
  const vol = sources.google_ads ? "Google Ads (verified volumes)" : sources.dataforseo ? "DataForSEO" : null;
  return (
    <div className="mt-1 flex flex-wrap gap-x-3 gap-y-1 text-xs">
      <span className={vol ? "text-green-700" : "text-amber-700"}>{vol ? `✓ Search volume: ${vol}` : "Search volume: not connected (shows as unavailable)"}</span>
      {website.trim() && <span className={sources.search_console ? "text-green-700" : "text-slate-500"}>{sources.search_console ? "✓ Search Console" : "Search Console: not connected"}</span>}
      {engine === "bing" && website.trim() && <span className={sources.bing ? "text-green-700" : "text-slate-500"}>{sources.bing ? "✓ Bing Webmaster" : "Bing Webmaster: not connected"}</span>}
      <span className={sources.ai ? "text-green-700" : "text-slate-500"}>{sources.ai ? "✓ AI suggestions" : "AI suggestions: not connected"}</span>
      {(!vol || !sources.ai) && <Link href="/settings#connections" className="font-medium text-violet-700 underline">Connect free sources</Link>}
    </div>);
}
