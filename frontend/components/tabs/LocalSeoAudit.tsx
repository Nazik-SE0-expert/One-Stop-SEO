"use client";

import { useState } from "react";
import { AgentResult, Project } from "@/lib/api";
import { Card, DataLabel, Empty, Field, inputCls, Pill } from "../ui";
import { fmtDate, lines, RunWorkflow, useData } from "./common";

type Issue = { severity: string; issue: string; fix: string };
type Audit = {
  pages_crawled: number; needs_audit: boolean; measured_at: string;
  nap: { phones: { phone: string; pages: number }[]; names: { name: string; pages: number }[]; addresses: { address: string; pages: number }[];
    profile_vs_site: { field: string; profile: string; site: string; match: boolean }[]; issues: Issue[]; pages_checked: number };
  schema: { pages_with_local_business: number; home_has_local_business: boolean; type: string;
    fields: { field: string; required: boolean; present: boolean; why: string }[] } | null;
  location_pages: { areas: { area: string; pages: number; url: string | null; words: number | null; status: string }[]; note: string } | null;
  schema_generator: { script: string; missing: string[] };
};
type Gbp = { score: number | null; checked: number; not_checked: number; score_note: string; mode: string;
  checks: { id: string; label: string; passed: boolean | null; evidence: string; fix: string }[] };
type Comp = { status: string; error?: string; keyword: string; radius_km: number; source: string; note?: string; fetched_at?: string;
  places: { name: string; category: string; website: string; is_you: boolean; phone: string; opening_hours: string; address: string;
    distance_km: number | null; osm_url: string; listing_completeness: number }[] };
type Sugg = { gbp_description: string; post_ideas?: { title: string; text: string }[]; review_replies?: { type: string; text: string }[];
  location_page_outlines?: { area: string; h1: string; sections: string[] }[]; local_keyword_ideas: string[]; note?: string };

const GBP_FIELDS: [string, string, string][] = [
  ["name", "Business name (exactly as on Google)", ""], ["primary_category", "Primary category", "e.g. Bakery"],
  ["secondary_categories", "Secondary categories", "comma separated"], ["phone", "Phone", ""], ["website", "Website link", ""],
  ["address", "Address", ""], ["hours", "Opening hours", "e.g. Mo-Sa 09:00-21:00"], ["services", "Services", "comma separated"],
  ["photos", "Number of photos", ""], ["reviews", "Number of reviews", ""], ["rating", "Average rating", "e.g. 4.6"],
  ["review_reply_rate", "% of reviews you replied to", ""], ["days_since_last_post", "Days since your last post", ""],
  ["qa_answered", "Answered questions (Q&A)", ""],
];

function Copy({ text }: { text: string }) {
  return <button className="text-xs text-blue-700" onClick={() => navigator.clipboard.writeText(text)}>Copy</button>;
}

export default function LocalSeoAudit({ project, mode = "local" }: { project: Project; mode?: "local" | "gbp" }) {
  const base = `/api/projects/${project.id}/results?result_type=`;
  const audit = useData<AgentResult<Audit>[]>(base + "local_seo_audit");
  const gbpRes = useData<AgentResult<Gbp>[]>(base + "gbp_audit");
  const comp = useData<AgentResult<Comp>[]>(base + "local_competitors");
  const sugg = useData<AgentResult<Sugg>[]>(base + "local_seo");
  const [location, setLocation] = useState("");
  const [areas, setAreas] = useState("");
  const [category, setCategory] = useState(project.niche || "");
  const [radius, setRadius] = useState(5);
  const [findComp, setFindComp] = useState(true);
  const [gbp, setGbp] = useState<Record<string, string>>({});
  const [showGbp, setShowGbp] = useState(mode === "gbp");
  const reload = () => { audit.reload(); gbpRes.reload(); comp.reload(); sugg.reload(); };
  const a = audit.data?.[0];
  const g = gbpRes.data?.[0]?.output;
  const c = comp.data?.[0]?.output;
  const s = sugg.data?.[0]?.output;
  const gbpInput = () => {
    const out: Record<string, unknown> = {};
    for (const [k, v] of Object.entries(gbp)) if (v.trim()) out[k] = ["secondary_categories", "services"].includes(k) ? v.split(",").map((x) => x.trim()).filter(Boolean) : v.trim();
    return out;
  };

  return (
    <div className="space-y-4">
      <Card title={mode === "gbp" ? "Business Profile audit (public / entered details)" : "Local SEO research (NAP, schema, location pages, nearby competitors)"}>
        <div className="grid gap-3 md:grid-cols-3">
          <Field label="City or area"><input className={inputCls} value={location} onChange={(e) => setLocation(e.target.value)} placeholder="e.g. Lahore" /></Field>
          <Field label="Business category" hint="Used to find nearby competitors on OpenStreetMap."><input className={inputCls} value={category} onChange={(e) => setCategory(e.target.value)} placeholder="e.g. bakery" /></Field>
          <Field label="Competitor radius (km)"><input type="number" min={1} max={25} className={inputCls} value={radius} onChange={(e) => setRadius(Number(e.target.value))} /></Field>
        </div>
        <div className="mt-3"><Field label="Areas you serve (optional)" hint="One per line. Checks that each has its own page.">
          <textarea className={inputCls} rows={2} value={areas} onChange={(e) => setAreas(e.target.value)} placeholder={"DHA\nGulberg"} /></Field></div>
        <label className="mt-2 flex items-center gap-2 text-sm"><input type="checkbox" checked={findComp} onChange={(e) => setFindComp(e.target.checked)} /> Find nearby competitors (OpenStreetMap, free)</label>
        <button className="mt-3 text-sm text-blue-700" onClick={() => setShowGbp(!showGbp)}>{showGbp ? "Hide" : "Add"} your Google Business Profile details (optional)</button>
        {showGbp && (
          <div className="mt-2 rounded-md border border-slate-200 p-3">
            <p className="mb-2 text-xs text-slate-500">Copy these from your profile. We never ask for your Google password and nothing is changed on Google: you get a checklist and suggestions to paste in yourself.</p>
            <div className="grid gap-2 md:grid-cols-2">{GBP_FIELDS.map(([k, label, ph]) => (
              <Field key={k} label={label}><input className={inputCls} value={gbp[k] ?? ""} placeholder={ph} onChange={(e) => setGbp({ ...gbp, [k]: e.target.value })} /></Field>))}
              <div className="md:col-span-2"><Field label="Profile description"><textarea className={inputCls} rows={3} value={gbp.description ?? ""} onChange={(e) => setGbp({ ...gbp, description: e.target.value })} /></Field></div>
            </div>
          </div>
        )}
        <div className="mt-3"><RunWorkflow projectId={project.id} workflow="local_seo" label="Run local SEO audit" onDone={reload}
          inputs={() => ({ location, areas: lines(areas), category, radius_km: radius, find_competitors: findComp, gbp: gbpInput() })} /></div>
        <p className="mt-2 text-xs text-slate-500">NAP, schema and location pages are measured from your latest site audit crawl. Run the Website Audit first for full results.</p>
      </Card>

      {a && <>
        {a.output.needs_audit && <p className="rounded-md bg-amber-50 p-3 text-sm text-amber-800">The stored crawl has no phone/schema data yet. Run the Website Audit again, then this check.</p>}
        <div className="grid gap-4 lg:grid-cols-2">
          <Card title={<span>Name, address, phone (NAP) <DataLabel label="measured" /></span>}>
            <p className="text-xs text-slate-500">{a.output.nap.pages_checked} pages checked · {fmtDate(a.output.measured_at)}</p>
            <table className="mt-2 w-full text-sm"><tbody>
              <tr className="border-b border-slate-100 align-top"><td className="py-1 pr-2 text-slate-500">Phones</td><td>{a.output.nap.phones.map((p) => `${p.phone} (${p.pages} pages)`).join(" · ") || "none found"}</td></tr>
              <tr className="border-b border-slate-100 align-top"><td className="py-1 pr-2 text-slate-500">Addresses</td><td>{a.output.nap.addresses.map((p) => `${p.address} (${p.pages})`).join(" · ") || "none in schema"}</td></tr>
              <tr className="align-top"><td className="py-1 pr-2 text-slate-500">Names</td><td>{a.output.nap.names.map((p) => `${p.name} (${p.pages})`).join(" · ") || "none in schema"}</td></tr>
            </tbody></table>
            {a.output.nap.profile_vs_site.length > 0 && <table className="mt-3 w-full text-xs"><thead><tr className="text-left text-slate-500"><th>Field</th><th>Business Profile</th><th>Website</th><th /></tr></thead>
              <tbody>{a.output.nap.profile_vs_site.map((r) => <tr key={r.field} className="border-t border-slate-100"><td className="py-1">{r.field}</td><td>{r.profile}</td><td>{r.site}</td><td><Pill value={r.match ? "pass" : "fail"} /></td></tr>)}</tbody></table>}
            {a.output.nap.issues.length ? <ul className="mt-3 space-y-1 text-sm">{a.output.nap.issues.map((i, k) => <li key={k}><Pill value={i.severity} /> {i.issue}<p className="text-xs text-slate-500">Fix: {i.fix}</p></li>)}</ul>
              : <p className="mt-3 text-sm text-green-700">NAP is consistent across the pages checked.</p>}
          </Card>
          <Card title={<span>LocalBusiness schema <DataLabel label="measured" /></span>}>
            {a.output.schema ? <>
              <p className="text-sm">{a.output.schema.pages_with_local_business} pages with LocalBusiness data{a.output.schema.type && ` (${a.output.schema.type})`} · home page: {a.output.schema.home_has_local_business ? "yes" : "no"}</p>
              <ul className="mt-2 grid gap-1 text-sm sm:grid-cols-2">{a.output.schema.fields.map((f) => <li key={f.field} title={f.why}><Pill value={f.present ? "pass" : f.required ? "fail" : "warn"} /> {f.field}</li>)}</ul>
            </> : <Empty>No crawl yet.</Empty>}
            <div className="mt-3 rounded-md border border-slate-200 p-2">
              <div className="flex items-center justify-between"><b className="text-sm">Generated JSON-LD</b><Copy text={a.output.schema_generator.script} /></div>
              <pre className="mt-1 max-h-56 overflow-auto text-xs">{a.output.schema_generator.script}</pre>
              {a.output.schema_generator.missing.length > 0 && <p className="mt-1 text-xs text-amber-700">Add yourself (not invented): {a.output.schema_generator.missing.join(", ")}</p>}
            </div>
          </Card>
        </div>
        {a.output.location_pages && <Card title={<span>Location pages <DataLabel label="measured" /></span>}>
          <table className="w-full text-sm"><thead><tr className="text-left text-xs text-slate-500"><th className="py-1">Area</th><th>Status</th><th>Best page</th><th>Words</th></tr></thead>
            <tbody>{a.output.location_pages.areas.map((r) => <tr key={r.area} className="border-t border-slate-100"><td className="py-1">{r.area}</td><td><Pill value={r.status === "ok" ? "pass" : r.status === "thin" ? "warn" : "fail"} /> {r.status}</td>
              <td className="text-xs">{r.url ? <a className="text-blue-700" href={r.url} target="_blank" rel="noreferrer">{r.url}</a> : "–"}</td><td>{r.words ?? "–"}</td></tr>)}</tbody></table>
          <p className="mt-1 text-xs text-slate-400">{a.output.location_pages.note}</p>
        </Card>}
      </>}

      {c && <Card title={<span>Nearby competitors <DataLabel label="provider" /></span>}>
        <p className="mb-2 text-xs text-slate-500">&quot;{c.keyword}&quot; within {c.radius_km} km · {c.source} · {fmtDate(c.fetched_at)}. {c.note}</p>
        {c.status === "error" ? <p className="text-sm text-red-700">OpenStreetMap could not be reached: {c.error}</p> : c.places.length ? (
          <div className="overflow-x-auto"><table className="w-full text-sm"><thead><tr className="text-left text-xs text-slate-500"><th className="py-1">Business</th><th>Category</th><th>Distance</th><th>Listing data</th><th>Website</th></tr></thead>
            <tbody>{c.places.map((p) => <tr key={p.osm_url} className={`border-t border-slate-100 ${p.is_you ? "bg-violet-50" : ""}`}>
              <td className="py-1"><a className="text-blue-700" href={p.osm_url} target="_blank" rel="noreferrer">{p.name}</a>{p.is_you && " (you)"}</td><td className="text-xs">{p.category}</td>
              <td>{p.distance_km != null ? `${p.distance_km} km` : "–"}</td><td title="Share of website, phone, hours and address filled in on OpenStreetMap">{p.listing_completeness}%</td>
              <td className="text-xs">{p.website ? <a className="text-blue-700" href={p.website} target="_blank" rel="noreferrer">{p.website.replace(/^https?:\/\//, "")}</a> : "–"}</td></tr>)}</tbody></table></div>
        ) : <p className="text-sm text-slate-500">No matching businesses are mapped on OpenStreetMap here. That says nothing about Google Maps.</p>}
      </Card>}

      {g && <Card title={<span>Business Profile checklist <DataLabel label="heuristic" /></span>}>
        <div className="flex items-baseline gap-3"><span className="text-3xl font-bold">{g.score ?? "n/a"}</span><span className="text-sm text-slate-500">/100 · {g.checked} checked, {g.not_checked} not entered</span></div>
        <p className="text-xs text-slate-500">{g.score_note} {g.mode}</p>
        <ul className="mt-2 space-y-1 text-sm">{g.checks.map((k) => <li key={k.id}><Pill value={k.passed === null ? "n/a" : k.passed ? "pass" : "fail"} /> {k.label} <span className="text-xs text-slate-400">{k.evidence}</span>
          {k.fix && <p className="ml-12 text-xs text-slate-500">Fix: {k.fix}</p>}</li>)}</ul>
      </Card>}

      {s && <Card title={<span>Suggestions to copy into your profile and site <DataLabel label="ai" /></span>}>
        <p className="mb-2 text-xs text-amber-700">{s.note ?? "AI-drafted suggestions. Review before use."}</p>
        <div className="space-y-3">
          {s.gbp_description && <div className="rounded-md border border-slate-200 p-3"><div className="flex justify-between"><b className="text-sm">Profile description ({s.gbp_description.length}/750)</b><Copy text={s.gbp_description} /></div><p className="text-sm">{s.gbp_description}</p></div>}
          {s.post_ideas?.length ? <div><b className="text-sm">Post ideas</b><ul className="mt-1 grid gap-2 md:grid-cols-2">{s.post_ideas.map((p, i) => <li key={i} className="rounded border border-slate-200 p-2 text-sm"><div className="flex justify-between"><b>{p.title}</b><Copy text={`${p.title}\n${p.text}`} /></div>{p.text}</li>)}</ul></div> : null}
          {s.review_replies?.length ? <div><b className="text-sm">Review reply templates</b><ul className="mt-1 space-y-2">{s.review_replies.map((p, i) => <li key={i} className="rounded border border-slate-200 p-2 text-sm"><div className="flex justify-between"><b>{p.type}</b><Copy text={p.text} /></div>{p.text}</li>)}</ul></div> : null}
          {s.location_page_outlines?.length ? <div><b className="text-sm">Location page outlines</b><ul className="mt-1 space-y-1 text-sm">{s.location_page_outlines.map((o, i) => <li key={i}><b>{o.area}</b>: {o.h1} <span className="text-xs text-slate-500">({o.sections.join(" · ")})</span></li>)}</ul></div> : null}
          {s.local_keyword_ideas?.length ? <p className="text-sm"><b>Local keyword ideas</b> (no volume data): {s.local_keyword_ideas.join(", ")}</p> : null}
        </div>
      </Card>}
      {!a && audit.data && <Empty>No local SEO audit yet.</Empty>}
    </div>
  );
}
