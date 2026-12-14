"use client";

import Link from "next/link";
import LocalKeywordTool from "../insights/LocalKeywordTool";

import { Fragment, useEffect, useState } from "react";
import { AgentResult, api, Project } from "@/lib/api";
import { Button, Card, DataLabel, Empty, ErrorText, Field, inputCls } from "../ui";
import { fmtDate, lines, RunWorkflow, useData } from "./common";
import { BacklinkCheckResults, ValidationReport } from "./AgentTabs";
import { DraftReview, ResearchView, ResearchWriteCard } from "./ContentPipeline";

type Page = { id: number; slug: string; nav_label: string; title: string; meta_description: string; h1: string;
  target_keyword: string; sections: { heading: string; body: string }[]; faqs: { question: string; answer: string }[] };

async function download(path: string, filename: string) {
  const blob = await api.blob(path);
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = filename;
  a.click();
  URL.revokeObjectURL(url);
}

export function WebsiteTab({ project }: { project: Project }) {
  const pages = useData<Page[]>(`/api/projects/${project.id}/site/pages`);
  const [slug, setSlug] = useState<string | null>(null);
  const [html, setHtml] = useState("");
  const [edit, setEdit] = useState<Page | null>(null);
  const [error, setError] = useState("");
  const current = pages.data?.find((p) => p.slug === slug) ?? pages.data?.[0];

  useEffect(() => {
    if (!current) return;
    api.text(`/api/projects/${project.id}/site/preview/${current.slug}`).then(setHtml).catch(() => setHtml(""));
  }, [current, project.id]);

  async function save() {
    if (!edit) return;
    try {
      await api.put(`/api/projects/${project.id}/site/pages/${edit.id}`, {
        title: edit.title, meta_description: edit.meta_description, h1: edit.h1, nav_label: edit.nav_label,
        sections: edit.sections, faqs: edit.faqs });
      setEdit(null);
      pages.reload();
    } catch (e) { setError(e instanceof Error ? e.message : "Save failed"); }
  }

  return (
    <div className="space-y-4">
      <Card title="Website Design & Development Agent">
        <p className="mb-3 text-sm text-slate-600">Keyword Research → Website Design & Development → Human-Written Content → Validation. Agents plan a site map, build
          responsive pages with structured data, and write each page using only the business facts in your project. Generating again replaces the current draft.</p>
        <RunWorkflow projectId={project.id} workflow="new_website" label={pages.data?.length ? "Regenerate website" : "Generate website"} onDone={pages.reload} />
      </Card>
      {pages.data && pages.data.length === 0 && <Empty>No website generated yet.</Empty>}
      {current && (
        <div className="grid gap-4 lg:grid-cols-[260px_1fr]">
          <Card title="Pages">
            <ul className="space-y-1">{pages.data!.map((p) => (
              <li key={p.id}>
                <button onClick={() => { setSlug(p.slug); setEdit(null); }}
                  className={`w-full rounded px-2 py-1 text-left text-sm ${p.slug === current.slug ? "bg-blue-50 font-semibold text-blue-800" : "hover:bg-slate-50"}`}>
                  {p.nav_label || p.slug} <span className="text-xs text-slate-400">/{p.slug}</span>
                </button>
              </li>))}</ul>
            <div className="mt-4 space-y-2 border-t pt-4">
              <Button variant="secondary" onClick={() => setEdit({ ...current })}>Edit this page</Button>
              <Button variant="secondary" onClick={() => download(`/api/projects/${project.id}/site/export`, `site-${project.id}.zip`)}>Export as HTML (.zip)</Button>
              <RunWorkflow projectId={project.id} workflow="onpage_optimization" label="Propose SEO improvements" inputs={() => ({ target: "generated" })} />
            </div>
          </Card>
          <div className="space-y-4">
            {edit ? (
              <Card title={`Edit /${edit.slug}`} actions={<><Button onClick={save}>Save</Button><Button variant="secondary" onClick={() => setEdit(null)}>Cancel</Button></>}>
                <div className="space-y-3">
                  <Field label={`Title (${edit.title.length} chars, aim for 60 or fewer)`}><input className={inputCls} value={edit.title} onChange={(e) => setEdit({ ...edit, title: e.target.value })} /></Field>
                  <Field label={`Meta description (${edit.meta_description.length} chars, aim for 50-160)`}><textarea className={inputCls} rows={2} value={edit.meta_description} onChange={(e) => setEdit({ ...edit, meta_description: e.target.value })} /></Field>
                  <Field label="H1"><input className={inputCls} value={edit.h1} onChange={(e) => setEdit({ ...edit, h1: e.target.value })} /></Field>
                  {edit.sections.map((s, i) => (
                    <div key={i} className="rounded border border-slate-200 p-3">
                      <input className={`${inputCls} mb-2 font-semibold`} value={s.heading} onChange={(e) => {
                        const sections = [...edit.sections]; sections[i] = { ...s, heading: e.target.value }; setEdit({ ...edit, sections }); }} />
                      <textarea className={inputCls} rows={4} value={s.body} onChange={(e) => {
                        const sections = [...edit.sections]; sections[i] = { ...s, body: e.target.value }; setEdit({ ...edit, sections }); }} />
                    </div>))}
                  <ErrorText error={error} />
                </div>
              </Card>
            ) : (
              <Card title={<span>Preview: /{current.slug} <DataLabel label="ai" /></span>}>
                <div className="mb-3 grid gap-1 text-xs text-slate-600">
                  <div><b>Title:</b> {current.title} ({current.title.length})</div>
                  <div><b>Description:</b> {current.meta_description} ({current.meta_description.length})</div>
                  <div><b>Target keyword:</b> {current.target_keyword || "none"}</div>
                </div>
                <iframe title="Page preview" srcDoc={html} sandbox="" className="h-[600px] w-full rounded border border-slate-200" />
              </Card>
            )}
          </div>
        </div>
      )}
      {current && <ValidationReport key={pages.data?.map((p) => p.id).join(",")} projectId={project.id} />}
    </div>
  );
}

type Brief = { topic: string; title: string; meta_description?: string; intent?: string; target_keyword?: string;
  related_keywords?: string[]; outline: string[]; questions?: string[]; internal_links?: string[]; draft_markdown: string };

export function ContentTab({ project }: { project: Project }) {
  const res = useData<AgentResult<Brief>[]>(`/api/projects/${project.id}/results?result_type=content_brief`);
  const [topic, setTopic] = useState(project.main_keyword);
  const [instructions, setInstructions] = useState("");
  const [open, setOpen] = useState<number | null>(null);
  const [runs, setRuns] = useState(0);
  const [focus, setFocus] = useState<number | null>(null);
  return (
    <div className="space-y-4">
      <ResearchWriteCard project={project} onDone={() => setRuns((n) => n + 1)}
        onOpen={(id) => { setFocus(id); setRuns((n) => n + 1); setTimeout(() => document.getElementById("drafts")?.scrollIntoView({ behavior: "smooth" }), 300); }} />
      <div id="drafts" className="scroll-mt-4"><h2 className="mb-2 text-lg font-bold text-slate-900">Your drafts</h2>
        <DraftReview key={`d${runs}`} projectId={project.id} focusId={focus} /></div>
      <details className="rounded-lg border border-slate-200 bg-white p-3">
        <summary className="cursor-pointer text-sm font-semibold text-slate-700">Research behind the latest content (sources, sub-questions, competitors)</summary>
        <div className="mt-3"><ResearchView key={`r${runs}`} projectId={project.id} /></div>
      </details>
      <details className="rounded-lg border border-slate-200 bg-white p-3">
      <summary className="cursor-pointer text-sm font-semibold text-slate-700">Quick brief (older tool, no research)</summary>
      <div className="mt-3 space-y-4">
      <Card title="Quick brief and draft (no external research)">
        <div className="grid gap-3 md:grid-cols-2">
          <Field label="Topic or target keyword"><input className={inputCls} value={topic} onChange={(e) => setTopic(e.target.value)} /></Field>
          <Field label="Instructions (optional)"><input className={inputCls} value={instructions} onChange={(e) => setInstructions(e.target.value)} placeholder="e.g. friendly tone, 800 words" /></Field>
        </div>
        <div className="mt-3"><RunWorkflow projectId={project.id} workflow="content_brief" label="Create brief and draft"
          inputs={() => ({ topic, instructions })} onDone={res.reload} disabled={!topic} /></div>
        <p className="mt-2 text-xs text-slate-500">Written in a plain, natural style; stock AI phrases are edited out and the Validation Agent checks for invented facts.
          Facts the business must confirm are marked [CONFIRM]. Review all AI content before publishing.</p>
      </Card>
      <ValidationReport key={res.data?.[0]?.id ?? 0} projectId={project.id} />
      {res.data?.map((r) => (
        <Card key={r.id} title={<span>{r.output.title} <DataLabel label="ai" /></span>}
          actions={<Button variant="secondary" onClick={() => setOpen(open === r.id ? null : r.id)}>{open === r.id ? "Hide" : "Show"}</Button>}>
          <p className="text-xs text-slate-500">Topic: {r.output.topic} · intent: {r.output.intent ?? "n/a"} · {fmtDate(r.created_at)}</p>
          {open === r.id && (
            <div className="mt-3 grid gap-4 lg:grid-cols-2">
              <div className="space-y-2 text-sm">
                <p><b>Meta description:</b> {r.output.meta_description}</p>
                <p><b>Related keywords:</b> {r.output.related_keywords?.join(", ")}</p>
                <div><b>Outline</b><ol className="ml-5 list-decimal">{r.output.outline.map((o, i) => <li key={i}>{o}</li>)}</ol></div>
                <div><b>Questions to answer</b><ul className="ml-5 list-disc">{r.output.questions?.map((o, i) => <li key={i}>{o}</li>)}</ul></div>
                <div><b>Internal links</b><ul className="ml-5 list-disc">{r.output.internal_links?.map((o, i) => <li key={i}>{o}</li>)}</ul></div>
              </div>
              <div>
                <div className="mb-1 flex justify-between text-sm"><b>Draft</b>
                  <button className="text-blue-700" onClick={() => navigator.clipboard.writeText(r.output.draft_markdown)}>Copy</button></div>
                <pre className="max-h-[500px] overflow-auto whitespace-pre-wrap rounded bg-slate-50 p-3 text-sm">{r.output.draft_markdown}</pre>
              </div>
            </div>
          )}
        </Card>
      ))}
      </div>
      </details>
    </div>
  );
}

type Prospect = { id: number; domain: string; score: number | null; outreach_draft: string;
  evidence: { explanation: string; factors: Record<string, number | null>; measurements: Record<string, unknown> } };
const FACTORS: Record<string, string> = { R: "Relevance", C: "Country", T: "Traffic", Q: "Quality", O: "Outbound", I: "Indexable" };

export function BacklinksTab({ project, mode = "both" }: { project: Project; mode?: "both" | "check" | "suggest" }) {
  const res = useData<Prospect[]>(`/api/projects/${project.id}/backlinks`);
  const [domains, setDomains] = useState("");
  const [linkPages, setLinkPages] = useState("");
  const [open, setOpen] = useState<number | null>(null);
  const [checkKey, setCheckKey] = useState(0);
  const check = mode !== "suggest", suggest = mode !== "check";
  return (
    <div className="space-y-4">
      <Card title={mode === "check" ? "Check your existing backlinks" : mode === "suggest" ? "Find and score new backlink opportunities" : "Backlink Checker & Suggestion Agent"}>
        <div className={`grid gap-3 ${mode === "both" ? "md:grid-cols-2" : ""}`}>
          {check && <Field label="Pages that link to your site" hint="One per line (max 30). We open each page and check the link is live, follow/nofollow, its anchor text and whether the page can be indexed. Empty: uses the SEO data provider's backlink list, if configured.">
            <textarea className={inputCls} rows={mode === "check" ? 6 : 3} value={linkPages} onChange={(e) => setLinkPages(e.target.value)} placeholder="https://directory.com/your-listing" />
          </Field>}
          {suggest && <Field label="Websites that could link to you" hint="One per line (max 20). Each is scored for relevance, country, traffic, quality, outbound links and indexability, with an outreach draft. Empty: discovered via the SEO data provider, if configured.">
            <textarea className={inputCls} rows={mode === "suggest" ? 6 : 3} value={domains} onChange={(e) => setDomains(e.target.value)} placeholder="localblog.com" />
          </Field>}
        </div>
        <div className="mt-3"><RunWorkflow projectId={project.id} workflow="backlink_research"
          label={mode === "check" ? "Check backlinks" : mode === "suggest" ? "Find backlink opportunities" : "Check and research backlinks"}
          inputs={() => ({ task: mode, prospects: suggest ? lines(domains) : [], backlink_urls: check ? lines(linkPages) : [] })}
          onDone={() => { res.reload(); setCheckKey((k) => k + 1); }} /></div>
        {suggest && <p className="mt-2 text-xs text-slate-500">Score = 0.30 Relevance + 0.20 Country + 0.15 Traffic + 0.15 Quality + 0.10 Outbound + 0.10 Indexability (0-100).
          This is a project-defined heuristic. Unavailable factors are left out and the remaining weights rescaled. The platform never sends outreach or buys links.</p>}
      </Card>
      {check && <BacklinkCheckResults key={checkKey} projectId={project.id} />}
      {suggest && res.data && res.data.length > 0 && (
        <Card title={<span>Prospects <DataLabel label="measured" /></span>}>
          <table className="w-full text-sm">
            <thead><tr className="border-b text-left text-slate-500"><th className="py-2">Domain</th><th>Score</th>
              {Object.values(FACTORS).map((f) => <th key={f}>{f}</th>)}<th></th></tr></thead>
            <tbody>{res.data.map((p) => (
              <Fragment key={p.id}>
                <tr className="border-b border-slate-100">
                  <td className="py-1.5 font-medium">{p.domain}</td>
                  <td className="font-bold">{p.score ?? "n/a"}</td>
                  {Object.keys(FACTORS).map((k) => <td key={k}>{p.evidence.factors?.[k] ?? <span className="text-xs italic text-slate-400">n/a</span>}</td>)}
                  <td><button className="text-blue-700" onClick={() => setOpen(open === p.id ? null : p.id)}>{open === p.id ? "Hide" : "Details"}</button></td>
                </tr>
                {open === p.id && (
                  <tr><td colSpan={9} className="bg-slate-50 p-3 text-xs">
                    <p className="mb-2">{p.evidence.explanation}</p>
                    <pre className="mb-2 whitespace-pre-wrap">{JSON.stringify(p.evidence.measurements, null, 2)}</pre>
                    {p.outreach_draft && <><b>Outreach draft <DataLabel label="ai" /></b>
                      <pre className="mt-1 whitespace-pre-wrap rounded bg-white p-2">{p.outreach_draft}</pre></>}
                  </td></tr>
                )}
              </Fragment>
            ))}</tbody>
          </table>
        </Card>
      )}
    </div>
  );
}

type Local = { local_keyword_ideas: string[]; location_pages?: { page: string; why: string }[];
  business_profile_checklist: string[]; citation_types?: string[]; onsite_checks?: string[] };

export function LocalTab({ project }: { project: Project }) {
  const res = useData<AgentResult<Local>[]>(`/api/projects/${project.id}/results?result_type=local_seo`);
  const [location, setLocation] = useState("");
  const r = res.data?.[0]?.output;
  const list = (title: string, items?: string[]) => items?.length ? (
    <Card title={title}><ul className="ml-5 list-disc space-y-1 text-sm">{items.map((x, i) => <li key={i}>{x}</li>)}</ul></Card>) : null;
  return (
    <div className="space-y-6">
      <div>
        <h2 className="mb-1 text-xl font-bold text-slate-900">Local Keyword Research</h2>
        <p className="mb-4 text-sm text-slate-600">Business analysis, Google suggestions, city / area / near-me keywords, AI-search questions, competitor gaps, NLP terms and a scored final report. Click <b>+</b> to collect keywords, then check your Google Maps rankings in the <Link className="text-blue-700 hover:underline" href={`/local-grid?project=${project.id}`}>Local Rank Grid</Link>.</p>
        <LocalKeywordTool project={project} />
      </div>
      <Card title="Local SEO analysis (Business Profile, location pages, citations)">
        <Field label="City or area (optional)"><input className={inputCls} value={location} onChange={(e) => setLocation(e.target.value)} placeholder="e.g. Lahore" /></Field>
        <div className="mt-3"><RunWorkflow projectId={project.id} workflow="local_seo" label="Analyse local SEO" inputs={() => ({ location })} onDone={res.reload} /></div>
      </Card>
      {r && (
        <div className="grid gap-4 md:grid-cols-2">
          {list("Local keyword ideas (no volume data)", r.local_keyword_ideas)}
          {list("Business profile checklist", r.business_profile_checklist)}
          {r.location_pages?.length ? <Card title="Location pages"><ul className="space-y-1 text-sm">{r.location_pages.map((p, i) => <li key={i}><b>{p.page}</b>: {p.why}</li>)}</ul></Card> : null}
          {list("Citation / directory types", r.citation_types)}
          {list("On-site checks", r.onsite_checks)}
          <p className="text-xs text-slate-500 md:col-span-2"><DataLabel label="ai" /> Recommendations only. Business profile data is not read from Google.</p>
        </div>
      )}
      {!r && res.data && <Empty>No local analysis yet.</Empty>}
    </div>
  );
}
