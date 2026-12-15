"use client";

import Link from "next/link";
import { useMemo, useState } from "react";
import { AgentResult, Project, api } from "@/lib/api";
import { Button, Card, DataLabel, Empty, ErrorText } from "@/components/ui";
import { fmtDate, useData } from "@/components/tabs/common";
import { Chip, Icons, Kpi, SearchBox, ToolPage, downloadCsv, useSorted } from "@/components/insights/shared";
import { RESULT_HOME } from "@/components/site/tools";

type Row = { id: number; type: string; agent: string; label: string; source: string; created_at: string; summary: string };

/** One-line headline for a saved result, from the fields each agent stores. */
function headline(r: AgentResult): string {
  const o = r.output as Record<string, unknown> & { summary?: Record<string, unknown>; metrics?: Record<string, unknown> };
  switch (r.result_type) {
    case "keyword_explorer": return `“${o.seed}”: ${o.summary?.keywords} keywords, ${o.summary?.clusters} clusters`;
    case "competitor_gap": return `${o.domain}: ${o.summary?.missing} missing, ${o.summary?.weak} weak keywords`;
    case "rank_grid": return `“${o.keyword}”: ${o.metrics?.top3_share}% top-3 share, avg rank ${o.metrics?.avg_rank_all}`;
    case "audit_summary": return `Health score ${o.health_score ?? "n/a"}, ${o.issues_total ?? "?"} issues`;
    default: {
      const k = Object.keys(o).slice(0, 4).join(", ");
      return k ? `fields: ${k}` : "";
    }
  }
}

function Reports({ project }: { project: Project }) {
  const results = useData<AgentResult[]>(`/api/projects/${project.id}/results`);
  const [types, setTypes] = useState<string[]>([]);
  const [q, setQ] = useState("");
  const [err, setErr] = useState("");
  const all = useMemo(() => results.data ?? [], [results.data]);
  const rows: Row[] = useMemo(() => all.map((r) => ({ id: r.id, type: r.result_type, agent: r.agent_name, label: r.data_label, source: r.source, created_at: r.created_at, summary: headline(r) })), [all]);
  const typeCounts = useMemo(() => rows.reduce<Record<string, number>>((a, r) => ({ ...a, [r.type]: (a[r.type] ?? 0) + 1 }), {}), [rows]);
  const filtered = rows.filter((r) => (!types.length || types.includes(r.type)) && (!q || `${r.type} ${r.agent} ${r.summary} ${r.source}`.toLowerCase().includes(q.toLowerCase())));
  const { sorted, header } = useSorted(filtered, { key: "created_at", dir: "desc" });

  const openReport = async () => {
    setErr("");
    try {
      const html = await api.text(`/api/projects/${project.id}/report`);
      window.open(URL.createObjectURL(new Blob([html], { type: "text/html" })), "_blank");
    } catch (e) { setErr(e instanceof Error ? e.message : "Could not build the report"); }
  };
  const downloadPdf = async () => {
    setErr("");
    try {
      const blob = await api.blob(`/api/projects/${project.id}/report.pdf`);
      const a = document.createElement("a");
      a.href = URL.createObjectURL(blob);
      a.download = `${project.project_name.replace(/\W+/g, "-")}-seo-report.pdf`;
      a.click();
    } catch (e) { setErr(e instanceof Error ? e.message : "Could not build the PDF"); }
  };
  const downloadReport = async () => {
    setErr("");
    try {
      const html = await api.text(`/api/projects/${project.id}/report`);
      const a = document.createElement("a");
      a.href = URL.createObjectURL(new Blob([html], { type: "text/html" }));
      a.download = `${project.project_name.replace(/\W+/g, "-")}-seo-report.html`;
      a.click();
    } catch (e) { setErr(e instanceof Error ? e.message : "Could not build the report"); }
  };
  const downloadJson = (id: number) => {
    const r = all.find((x) => x.id === id);
    if (!r) return;
    const a = document.createElement("a");
    a.href = URL.createObjectURL(new Blob([JSON.stringify(r, null, 2)], { type: "application/json" }));
    a.download = `${r.result_type}-${r.id}.json`;
    a.click();
  };
  const home = (type: string) => {
    const h = RESULT_HOME[type];
    if (!h) return { label: "Project", href: `/projects/${project.id}` };
    return { label: h.label, href: h.href ? `${h.href}?project=${project.id}` : `/projects/${project.id}?tab=${encodeURIComponent(h.tab ?? "")}` };
  };
  const latest = all[0];

  return (
    <div className="space-y-5">
      <div className="grid grid-cols-2 gap-3 md:grid-cols-4">
        <Kpi label="Saved results" value={all.length} hint="latest 50" />
        <Kpi label="Result types" value={Object.keys(typeCounts).length} />
        <Kpi label="Provider data" value={all.filter((r) => r.data_label === "provider").length} tone="blue" />
        <Kpi label="Last updated" value={latest ? <span className="text-base">{fmtDate(latest.created_at)}</span> : null} />
      </div>
      <Card title="Full project report" actions={<><Button onClick={openReport}>Open printable report</Button><Button variant="secondary" onClick={downloadReport}>Download HTML</Button><Button variant="secondary" onClick={downloadPdf}>Download PDF</Button></>}>
        <p className="text-sm text-slate-600">Every result for <b>{project.project_name}</b> with its data label, source and date. The PDF holds the same sections and labels.</p>
        <ErrorText error={err} />
      </Card>
      <Card title="All results" actions={<><SearchBox value={q} onChange={setQ} placeholder="Search results..." />
        <Button variant="secondary" onClick={() => downloadCsv(`${project.project_name}-results.csv`, sorted)}>Export list (CSV)</Button></>}>
        <ErrorText error={results.error} />
        <div className="mb-3 flex flex-wrap gap-2">
          {Object.entries(typeCounts).map(([t, n]) => <Chip key={t} active={types.includes(t)} onClick={() => setTypes(types.includes(t) ? types.filter((x) => x !== t) : [...types, t])}>{t.replace(/_/g, " ")} ({n})</Chip>)}
          {types.length > 0 && <button className="text-xs text-blue-700" onClick={() => setTypes([])}>clear</button>}
        </div>
        {!all.length ? (results.data && <Empty>No results yet. Run a tool from <Link className="text-blue-700" href={`/tools?project=${project.id}`}>SEO Tools</Link>.</Empty>) : (
          <div className="overflow-x-auto"><table className="w-full min-w-[760px] text-sm">
            <thead className="border-b text-left text-xs uppercase text-slate-500"><tr>
              {header("created_at", "Date")}{header("type", "Result")}{header("agent", "Agent")}{header("label", "Data")}<th className="px-2 py-2 font-medium">Summary</th><th className="px-2 py-2" />
            </tr></thead>
            <tbody>{sorted.map((r) => {
              const h = home(r.type);
              return (
                <tr key={r.id} className="border-b border-slate-100 hover:bg-slate-50">
                  <td className="whitespace-nowrap px-2 py-1.5 text-slate-600">{fmtDate(r.created_at)}</td>
                  <td className="px-2 py-1.5 font-medium">{r.type.replace(/_/g, " ")}</td>
                  <td className="px-2 py-1.5 text-slate-600">{r.agent}</td>
                  <td className="px-2 py-1.5"><DataLabel label={r.label} /></td>
                  <td className="max-w-md truncate px-2 py-1.5 text-slate-700" title={r.summary}>{r.summary}</td>
                  <td className="whitespace-nowrap px-2 py-1.5 text-right">
                    <Link className="mr-3 text-blue-700 hover:underline" href={h.href}>Open in {h.label}</Link>
                    <button className="text-slate-600 hover:underline" onClick={() => downloadJson(r.id)}>JSON</button>
                  </td>
                </tr>);
            })}</tbody>
          </table>{!sorted.length && <Empty>No results match.</Empty>}</div>)}
      </Card>
    </div>
  );
}

export default function ReportsPage() {
  return (
    <ToolPage title="Reports" icon={Icons.report} subtitle="Every analysis saved for a project: open it, export it, or build the full printable report.">
      {(p) => <Reports project={p} />}
    </ToolPage>
  );
}
