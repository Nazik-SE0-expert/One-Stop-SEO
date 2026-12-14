"use client";

import { useState } from "react";
import { AgentResult, Project } from "@/lib/api";
import { Card, DataLabel, Empty, Field, inputCls, Pill } from "../ui";
import { fmtDate, lines, RunWorkflow, Unavailable, useData } from "./common";
import { PageSpeedCard } from "./AgentTabs";
import KeywordExplorer from "../insights/KeywordExplorer";

type AuditData = {
  categories: Record<string, string>;
  checks: Record<string, { severity: string; category: string; description: string }>;
  issues: { id: number; url: string; issue_type: string; severity: string; category: string; detail: string }[];
  pages: { url: string; status_code: number | null; title: string | null; word_count: number; response_ms: number }[];
};
type AuditSummary = {
  pages_crawled: number; issues_total: number; health_score: number | null; health_score_note: string;
  issues_by_severity: Record<string, number>; robots_txt_found: boolean; sitemap_found: boolean; crawled_at: string;
  blocked_by_robots: number; checks_run?: number; avg_response_ms?: number | null; ssl_days_left?: number | null;
  sitemap_urls?: number; external_links_checked?: number; images_checked?: number; crawl_complete?: boolean;
};

export function AuditTab({ project }: { project: Project }) {
  const audit = useData<AuditData>(`/api/projects/${project.id}/audit`);
  const summary = useData<AgentResult<AuditSummary>[]>(`/api/projects/${project.id}/results?result_type=audit_summary`);
  const [maxPages, setMaxPages] = useState("50");
  const [psi, setPsi] = useState(false);
  const [sev, setSev] = useState("all");
  const [cat, setCat] = useState("all");
  const [psiKey, setPsiKey] = useState(0);
  const s = summary.data?.[0]?.output;
  const all = audit.data?.issues ?? [];
  const issues = all.filter((i) => (sev === "all" || i.severity === sev) && (cat === "all" || i.category === cat));
  const cats = audit.data?.categories ?? {};
  const reload = () => { audit.reload(); summary.reload(); setPsiKey((k) => k + 1); };

  return (
    <div className="space-y-4">
      <Card title={`Website Audit Agent${audit.data ? ` (${Object.keys(audit.data.checks).length} checks)` : ""}`}>
        {!project.website_url ? <Empty>Add a website URL in the Overview tab to run an audit.</Empty> : (
          <div className="flex flex-wrap items-end gap-4">
            <Field label="Max pages"><input className={`${inputCls} w-24`} value={maxPages} onChange={(e) => setMaxPages(e.target.value)} /></Field>
            <label className="flex items-center gap-2 pb-2 text-sm"><input type="checkbox" checked={psi} onChange={(e) => setPsi(e.target.checked)} />
              Also run Google PageSpeed (Core Web Vitals)</label>
            <RunWorkflow projectId={project.id} workflow="site_audit" label={`Crawl ${project.website_url}`}
              inputs={() => ({ max_pages: Number(maxPages) || 50, pagespeed: psi })} onDone={reload} />
          </div>
        )}
        <p className="mt-2 text-xs text-slate-500">Checks crawlability and indexing, content, links, images, speed, security, mobile and accessibility, structured data and international settings.
          The crawler respects robots.txt, waits between requests, and only visits pages on this site. PageSpeed sends your start URL to Google.</p>
      </Card>
      {s && (
        <div className="grid gap-4 sm:grid-cols-4">
          {[["Health score", s.health_score ?? "n/a"], ["Pages crawled", s.pages_crawled], ["Issues", s.issues_total],
            ["High severity", s.issues_by_severity.high ?? 0]].map(([k, v]) => (
            <div key={k as string} className="rounded-lg border border-slate-200 bg-white p-4">
              <div className="text-xs text-slate-500">{k}</div><div className="text-2xl font-bold">{v}</div>
            </div>
          ))}
          <p className="text-xs text-slate-500 sm:col-span-4">
            <DataLabel label="measured" /> Crawled {fmtDate(s.crawled_at)}{s.crawl_complete === false && " (page limit reached: partial crawl)"}. robots.txt {s.robots_txt_found ? "found" : "missing"},
            sitemap {s.sitemap_found ? `found (${s.sitemap_urls ?? 0} URLs)` : "missing"}, {s.blocked_by_robots} URL(s) skipped by robots.txt
            {s.avg_response_ms != null && `, average response ${s.avg_response_ms} ms`}{s.ssl_days_left != null && `, SSL valid for ${s.ssl_days_left} more days`}
            {s.external_links_checked != null && `, ${s.external_links_checked} external links and ${s.images_checked} images checked`}. {s.health_score_note}
          </p>
        </div>
      )}
      {audit.data && all.length > 0 && (
        <div className="flex flex-wrap gap-2">
          <button onClick={() => setCat("all")} className={`rounded-full border px-3 py-1 text-xs ${cat === "all" ? "border-blue-700 bg-blue-50 text-blue-800" : "border-slate-200 bg-white"}`}>All ({all.length})</button>
          {Object.entries(cats).map(([k, label]) => {
            const n = all.filter((i) => i.category === k).length;
            return n ? <button key={k} onClick={() => setCat(k)} className={`rounded-full border px-3 py-1 text-xs ${cat === k ? "border-blue-700 bg-blue-50 text-blue-800" : "border-slate-200 bg-white"}`}>{label} ({n})</button> : null;
          })}
        </div>
      )}
      <PageSpeedCard key={psiKey} projectId={project.id} />
      {audit.data && all.length > 0 && (
        <Card title={`Issues (${issues.length})`} actions={
          <select className={inputCls} value={sev} onChange={(e) => setSev(e.target.value)}>
            <option value="all">All severities</option><option value="high">High</option>
            <option value="medium">Medium</option><option value="low">Low</option>
          </select>}>
          <div className="overflow-x-auto">
            <table className="w-full text-sm">
              <thead><tr className="border-b text-left text-slate-500"><th className="py-2">Severity</th><th>Issue</th><th>URL</th><th>Detail</th></tr></thead>
              <tbody>{issues.map((i) => (
                <tr key={i.id} className="border-b border-slate-100 align-top">
                  <td className="py-1.5"><Pill value={i.severity} /></td>
                  <td className="pr-3" title={audit.data?.checks[i.issue_type]?.description}>
                    <div className="whitespace-nowrap">{i.issue_type.replace(/_/g, " ")}</div>
                    <div className="text-[11px] text-slate-400">{cats[i.category]}</div></td>
                  <td className="max-w-xs truncate pr-3"><a className="text-blue-700" href={i.url} target="_blank" rel="noreferrer">{i.url}</a></td>
                  <td className="text-slate-600">{i.detail}</td>
                </tr>))}</tbody>
            </table>
          </div>
          <div className="mt-4 border-t pt-4">
            <p className="mb-2 text-sm text-slate-600">Ask the On-Page SEO Agent to propose fixes for title, description and H1 issues. Nothing changes until you approve.</p>
            <RunWorkflow projectId={project.id} workflow="onpage_optimization" label="Propose on-page fixes"
              inputs={() => ({ target: "external" })} />
          </div>
        </Card>
      )}
    </div>
  );
}

type Kw = { id: number; phrase: string; cluster: string; intent: string; intent_label: string; idea_label: string;
  volume: number | null; cpc: number | null; difficulty: number | null; provider: string; retrieved_at: string };

export function KeywordsTab({ project }: { project: Project }) {
  const kws = useData<Kw[]>(`/api/projects/${project.id}/keywords`);
  const [seed, setSeed] = useState(project.main_keyword || project.niche);
  const [country, setCountry] = useState(project.target_country);
  const [cluster, setCluster] = useState("all");
  const clusters = [...new Set((kws.data ?? []).map((k) => k.cluster))].sort();
  const rows = (kws.data ?? []).filter((k) => cluster === "all" || k.cluster === cluster);

  return (
    <div className="space-y-6">
      <KeywordExplorer project={project} />
      <details className="rounded-xl border border-slate-200 bg-white p-4">
      <summary className="cursor-pointer text-sm font-medium text-slate-700">Keywords saved by full SEO workflows ({kws.data?.length ?? 0})</summary>
      <div className="mt-3 space-y-4">
      <Card title="Basic keyword research (used by the complete SEO analysis)">
        <div className="flex flex-wrap items-end gap-4">
          <Field label="Seed keyword"><input className={inputCls} value={seed} onChange={(e) => setSeed(e.target.value)} /></Field>
          <Field label="Country"><input className={inputCls} value={country} onChange={(e) => setCountry(e.target.value)} /></Field>
          <RunWorkflow projectId={project.id} workflow="keyword_research" label="Research keywords"
            inputs={() => ({ seed_keyword: seed, country })} onDone={kws.reload} disabled={!seed} />
        </div>
        <p className="mt-2 text-xs text-slate-500">Volume, CPC and difficulty come only from the SEO data provider. Without one, they show as unavailable.</p>
      </Card>
      {rows.length > 0 ? (
        <Card title={`${kws.data!.length} keywords`} actions={
          <select className={inputCls} value={cluster} onChange={(e) => setCluster(e.target.value)}>
            <option value="all">All clusters</option>{clusters.map((c) => <option key={c}>{c}</option>)}
          </select>}>
          <div className="overflow-x-auto">
            <table className="w-full text-sm">
              <thead><tr className="border-b text-left text-slate-500">
                <th className="py-2">Keyword</th><th>Cluster</th><th>Intent</th><th>Volume</th><th>CPC</th><th>Difficulty</th><th>Source</th></tr></thead>
              <tbody>{rows.map((k) => (
                <tr key={k.id} className="border-b border-slate-100">
                  <td className="py-1.5 pr-3 font-medium">{k.phrase}</td>
                  <td className="pr-3">{k.cluster}</td>
                  <td className="pr-3 whitespace-nowrap">{k.intent} <DataLabel label={k.intent_label} /></td>
                  <td>{k.volume ?? <Unavailable />}</td><td>{k.cpc ?? <Unavailable />}</td><td>{k.difficulty ?? <Unavailable />}</td>
                  <td className="whitespace-nowrap text-xs text-slate-500"><DataLabel label={k.idea_label} /> {k.provider} · {new Date(k.retrieved_at).toLocaleDateString()}</td>
                </tr>))}</tbody>
            </table>
          </div>
        </Card>
      ) : kws.data && <Empty>No keywords saved by workflows yet.</Empty>}
      </div>
      </details>
    </div>
  );
}

type Comp = { id: number; domain: string; data: { pages_ok: number; avg_word_count: number | null; top_topics: string[];
  topic_gaps_vs_your_site: string[]; gap_note: string; page_titles: string[]; uses_structured_data: boolean } };
type Opp = { opportunities: { title: string; why: string; evidence: string; priority: string }[]; summary: string };

export function CompetitorsTab({ project }: { project: Project }) {
  const comps = useData<Comp[]>(`/api/projects/${project.id}/competitors`);
  const opps = useData<AgentResult<Opp>[]>(`/api/projects/${project.id}/results?result_type=competitor_opportunities`);
  const [domains, setDomains] = useState("");
  const opp = opps.data?.[0];
  return (
    <div className="space-y-4">
      <Card title="Competitor analysis">
        <Field label="Competitor domains" hint="One per line or comma-separated (max 5). Leave empty to discover them via the SEO data provider, if configured.">
          <textarea className={inputCls} rows={3} value={domains} onChange={(e) => setDomains(e.target.value)} placeholder="competitor1.com&#10;competitor2.com" />
        </Field>
        <div className="mt-3">
          <RunWorkflow projectId={project.id} workflow="competitor_analysis" label="Analyse competitors"
            inputs={() => ({ competitors: lines(domains) })} onDone={() => { comps.reload(); opps.reload(); }} />
        </div>
      </Card>
      {comps.data?.map((c) => (
        <Card key={c.id} title={<span>{c.domain} <DataLabel label="measured" /></span>}>
          <p className="text-sm text-slate-600">{c.data.pages_ok} pages sampled · avg {c.data.avg_word_count ?? "n/a"} words ·
            structured data {c.data.uses_structured_data ? "used" : "not found"}</p>
          <p className="mt-2 text-sm"><b>Main topics:</b> {c.data.top_topics.slice(0, 12).join(", ")}</p>
          <p className="mt-1 text-sm"><b>Topics they cover that your site does not:</b>{" "}
            {c.data.topic_gaps_vs_your_site.length ? c.data.topic_gaps_vs_your_site.join(", ") : c.data.gap_note || "none found"}</p>
        </Card>
      ))}
      {opp && (
        <Card title={<span>Opportunities <DataLabel label="ai" /></span>}>
          <p className="mb-3 text-sm text-slate-700">{opp.output.summary}</p>
          <ul className="space-y-2">{opp.output.opportunities.map((o, i) => (
            <li key={i} className="text-sm"><Pill value={o.priority} /> <b>{o.title}</b>: {o.why} <span className="text-xs text-slate-500">[{o.evidence}]</span></li>
          ))}</ul>
        </Card>
      )}
    </div>
  );
}

type RoadmapItem = { task: string; why: string; priority: string; evidence: string };
type Roadmap = { summary?: string; days_30: RoadmapItem[]; days_60: RoadmapItem[]; days_90: RoadmapItem[] };

export function RoadmapTab({ project }: { project: Project }) {
  const res = useData<AgentResult<Roadmap>[]>(`/api/projects/${project.id}/results?result_type=roadmap`);
  const [goals, setGoals] = useState("");
  const r = res.data?.[0];
  return (
    <div className="space-y-4">
      <Card title="Full SEO Strategy Agent: 30/60/90-day roadmap">
        <Field label="Business goals (optional)"><input className={inputCls} value={goals} onChange={(e) => setGoals(e.target.value)} placeholder="e.g. more cake orders from Lahore" /></Field>
        <div className="mt-3">
          <RunWorkflow projectId={project.id} workflow="roadmap" label="Generate roadmap" inputs={() => ({ goals })} onDone={res.reload} />
        </div>
        <p className="mt-2 text-xs text-slate-500">Uses your latest audit, keyword, competitor, local SEO, GEO, backlink and monitoring results. Without an AI model, a rule-based plan is produced.</p>
      </Card>
      {r && (
        <>
          <p className="text-sm text-slate-600"><DataLabel label={r.data_label} /> {r.source} · {fmtDate(r.created_at)}{r.output.summary ? ` · ${r.output.summary}` : ""}</p>
          <div className="grid gap-4 lg:grid-cols-3">
            {([["days_30", "First 30 days"], ["days_60", "Days 31-60"], ["days_90", "Days 61-90"]] as const).map(([k, label]) => (
              <Card key={k} title={label}>
                <ul className="space-y-3">{(r.output[k] ?? []).map((t, i) => (
                  <li key={i} className="text-sm">
                    <div className="font-medium">{t.task} <Pill value={t.priority} /></div>
                    <div className="text-slate-600">{t.why}</div>
                    <div className="text-xs text-slate-400">{t.evidence}</div>
                  </li>))}</ul>
              </Card>
            ))}
          </div>
        </>
      )}
    </div>
  );
}
