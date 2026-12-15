"use client";

import { useState } from "react";
import { AgentResult, Project } from "@/lib/api";
import { Card, DataLabel, Empty, Field, inputCls } from "../ui";
import { fmtDate, RunWorkflow, useData } from "./common";

type Guide = { palette: { name: string; hex: string }[]; contrast: { pair: string; ratio: number }[];
  typography: { heading_font: string; body_font: string; scale: Record<string, string> }; spacing: string; components: string[]; contrast_rule: string };
type Concept = { name: string; idea: string; why_it_fits: string; palette: Record<string, string>; palette_notes: string[];
  fonts: { heading: string; body: string }; sections: string[]; style_guide: Guide; html: string };
type Ref = { brand_colors?: string[]; neutral_colors?: string[]; fonts?: string[]; nav_items?: string[]; sections?: { kind: string; heading: string }[];
  cta_texts?: string[]; images?: number; css_files_read?: number; error?: string };
type Out = { reference_url: string; reference_style: Ref | null; concepts: Concept[]; note: string };

const collapse = (xs: string[]) => xs.reduce<[string, number][]>((acc, x) => {
  const last = acc[acc.length - 1];
  if (last && last[0] === x) last[1]++; else acc.push([x, 1]);
  return acc;
}, []).map(([x, n]) => (n > 1 ? `${x} ×${n}` : x)).join(" → ");

const Swatch = ({ hex, label }: { hex: string; label?: string }) => (
  <span className="inline-flex items-center gap-1 text-xs"><span className="inline-block h-4 w-4 rounded border border-black/10" style={{ background: hex }} />{label ?? hex}</span>);

export default function DesignSuggester({ project }: { project: Project }) {
  const res = useData<AgentResult<Out>[]>(`/api/projects/${project.id}/results?result_type=design_suggestions`);
  const [ref, setRef] = useState("");
  const [goal, setGoal] = useState("");
  const [count, setCount] = useState(3);
  const [active, setActive] = useState(0);
  const [wide, setWide] = useState(true);
  const r = res.data?.[0];
  const o = r?.output;
  const c = o?.concepts[Math.min(active, (o?.concepts.length ?? 1) - 1)];

  function download(x: Concept) {
    const url = URL.createObjectURL(new Blob([x.html], { type: "text/html" }));
    const a = document.createElement("a");
    a.href = url; a.download = `${x.name.toLowerCase().replace(/[^a-z0-9]+/g, "-")}.html`; a.click();
    URL.revokeObjectURL(url);
  }

  return (
    <div className="space-y-4">
      <Card title="Design Suggester">
        <div className="grid gap-3 md:grid-cols-3">
          <Field label="Reference website (optional)" hint="A site whose style you like. Leave empty to use your own site."><input className={inputCls} value={ref} onChange={(e) => setRef(e.target.value)} placeholder="https://example.com" /></Field>
          <Field label="Goal (optional)"><input className={inputCls} value={goal} onChange={(e) => setGoal(e.target.value)} placeholder="e.g. more bookings from tourists" /></Field>
          <Field label="Concepts"><select className={inputCls} value={count} onChange={(e) => setCount(Number(e.target.value))}><option value={2}>2</option><option value={3}>3</option></select></Field>
        </div>
        <div className="mt-3"><RunWorkflow projectId={project.id} workflow="design_suggestions" label="Suggest designs" inputs={() => ({ reference_url: ref, goal, count })} onDone={() => { res.reload(); setActive(0); }} /></div>
        <p className="mt-2 text-xs text-slate-500">The reference is used for inspiration only (layout and mood). Its text is never copied and colours too close to its brand colour are changed. Respects robots.txt.</p>
      </Card>

      {o && <>
        {o.reference_style && <Card title={<span>Reference style <DataLabel label="measured" /></span>}>
          {o.reference_style.error ? <p className="text-sm text-amber-700">Could not read {o.reference_url}: {o.reference_style.error}</p> : (
            <div className="grid gap-2 text-sm md:grid-cols-2">
              <p>Brand colours: <span className="inline-flex flex-wrap gap-2">{o.reference_style.brand_colors?.map((h) => <Swatch key={h} hex={h} />)}</span></p>
              <p>Fonts: {o.reference_style.fonts?.join(", ") || "not detected"}</p>
              <p>Sections: {collapse(o.reference_style.sections?.map((s) => s.kind) ?? []) || "–"}</p>
              <p>Buttons: {o.reference_style.cta_texts?.join(", ") || "–"} · {o.reference_style.images} images · {o.reference_style.css_files_read} CSS files read</p>
            </div>)}
          <p className="mt-1 text-xs text-slate-400">{o.reference_url} · {fmtDate(r?.created_at)}</p>
        </Card>}
        <div className="flex flex-wrap gap-2">{o.concepts.map((x, i) => (
          <button key={i} onClick={() => setActive(i)} className={`rounded-lg border px-4 py-2 text-sm ${i === active ? "border-violet-500 bg-violet-50 font-semibold" : "border-slate-200 bg-white"}`}>{x.name}</button>))}</div>
        {c && <div className="grid gap-4 xl:grid-cols-3">
          <div className="xl:col-span-2">
            <Card title={<span>{c.name} <DataLabel label="ai" /></span>} actions={<div className="flex gap-3 text-sm">
              <button className="text-blue-700" onClick={() => setWide(!wide)}>{wide ? "Mobile view" : "Desktop view"}</button>
              <button className="text-blue-700" onClick={() => download(c)}>Download HTML</button></div>}>
              <p className="text-sm">{c.idea} <span className="text-slate-500">{c.why_it_fits}</span></p>
              <div className="mt-3 flex justify-center rounded-lg bg-slate-100 p-2">
                <iframe title={c.name} srcDoc={c.html} sandbox="allow-scripts" className="h-[720px] rounded bg-white shadow" style={{ width: wide ? "100%" : 390 }} />
              </div>
              <p className="mt-2 text-xs text-amber-700">{o.note}</p>
            </Card>
          </div>
          <Card title="Style guide">
            <div className="flex flex-wrap gap-3">{c.style_guide.palette.map((p) => <Swatch key={p.name} hex={p.hex} label={`${p.name} ${p.hex}`} />)}</div>
            {c.palette_notes.length > 0 && <ul className="mt-2 ml-4 list-disc text-xs text-slate-500">{c.palette_notes.map((n) => <li key={n}>{n}</li>)}</ul>}
            <h4 className="mt-4 text-sm font-semibold">Contrast <DataLabel label="measured" /></h4>
            <table className="w-full text-sm"><tbody>{c.style_guide.contrast.map((k) => (
              <tr key={k.pair} className="border-b border-slate-100"><td className="py-1">{k.pair}</td><td className={k.ratio >= 4.5 ? "text-green-700" : k.ratio >= 3 ? "text-amber-700" : "text-red-700"}>{k.ratio}:1</td></tr>))}</tbody></table>
            <p className="text-xs text-slate-400">{c.style_guide.contrast_rule}</p>
            <h4 className="mt-4 text-sm font-semibold">Typography</h4>
            <p className="text-sm">Headings <b>{c.fonts.heading}</b>, body <b>{c.fonts.body}</b></p>
            <p className="text-xs text-slate-500">{Object.entries(c.style_guide.typography.scale).map(([k, v]) => `${k} ${v}`).join(" · ")}</p>
            <h4 className="mt-4 text-sm font-semibold">Spacing and components</h4>
            <p className="text-xs text-slate-600">{c.style_guide.spacing}</p>
            <ul className="ml-4 list-disc text-xs text-slate-600">{c.style_guide.components.map((x) => <li key={x}>{x}</li>)}</ul>
            <p className="mt-3 text-xs text-slate-500">Sections: {c.sections.join(" → ")}</p>
          </Card>
        </div>}
      </>}
      {!o && res.data && <Empty>No design suggestions yet.</Empty>}
    </div>
  );
}
