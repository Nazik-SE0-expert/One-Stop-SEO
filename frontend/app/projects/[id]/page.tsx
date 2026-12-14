"use client";

import { useParams, useRouter, useSearchParams } from "next/navigation";
import { Suspense, useCallback, useEffect, useState } from "react";
import { api, Project } from "@/lib/api";
import { Button, Card, Shell } from "@/components/ui";
import ProjectForm from "@/components/ProjectForm";
import { RunWorkflow } from "@/components/tabs/common";
import { AuditTab, CompetitorsTab, KeywordsTab, RoadmapTab } from "@/components/tabs/ResearchTabs";
import { BacklinksTab, ContentTab, LocalTab, WebsiteTab } from "@/components/tabs/BuildTabs";
import { ApprovalsTab, MarketingTab, TasksTab } from "@/components/tabs/ControlTabs";
import { AgentsTab, GeoTab, MonitoringTab, OrchestratorCard } from "@/components/tabs/AgentTabs";

const TABS = ["Overview", "Agents", "Website", "Audit", "Keywords", "Competitors", "Content", "Backlinks",
  "Local SEO", "GEO", "Strategy", "Monitoring", "Marketing", "Approvals", "Tasks"] as const;
type Tab = (typeof TABS)[number];

function Overview({ project, onSaved }: { project: Project; onSaved: (p: Project) => void }) {
  const router = useRouter();
  const [saved, setSaved] = useState(false);

  async function openReport() {
    const html = await api.text(`/api/projects/${project.id}/report`);
    const url = URL.createObjectURL(new Blob([html], { type: "text/html" }));
    window.open(url, "_blank");
  }
  async function remove() {
    if (!confirm(`Delete "${project.project_name}" and all its data? This cannot be undone.`)) return;
    await api.del(`/api/projects/${project.id}`);
    router.push("/dashboard");
  }

  return (
    <div className="grid gap-4 lg:grid-cols-3">
      <div className="space-y-4 lg:col-span-2">
        <OrchestratorCard project={project} />
        <Card title="Project details">
          <ProjectForm key={project.id} initial={project} submitLabel={saved ? "Saved" : "Save changes"} onSubmit={async (p) => {
            onSaved(await api.put<Project>(`/api/projects/${project.id}`, p));
            setSaved(true);
            setTimeout(() => setSaved(false), 2000);
          }} />
        </Card>
      </div>
      <div className="space-y-4">
        <Card title="Run a complete workflow">
          <div className="space-y-4 text-sm">
            <div>
              <p className="mb-2 text-slate-600"><b>Existing website:</b> Website Audit → Keyword Research → Competitor Analysis → Local SEO →
                GEO → Backlink Checker → Full SEO Strategy.</p>
              <RunWorkflow projectId={project.id} workflow="existing_site_seo" label="Complete SEO analysis" disabled={!project.website_url} />
              {!project.website_url && <p className="mt-1 text-xs text-slate-500">Add a website URL first.</p>}
            </div>
            <div className="border-t pt-4">
              <p className="mb-2 text-slate-600"><b>New website:</b> Keyword Research → Website Design & Development → Human-Written Content → Validation.</p>
              <RunWorkflow projectId={project.id} workflow="new_website" label="Create website" />
            </div>
          </div>
        </Card>
        <Card title="Report">
          <p className="mb-2 text-sm text-slate-600">A printable report of every result, with data labels and sources.</p>
          <Button variant="secondary" onClick={openReport}>Open report</Button>
        </Card>
        <Card title="Danger zone"><Button variant="danger" onClick={remove}>Delete project</Button></Card>
      </div>
    </div>
  );
}

export default function ProjectPage() {
  return (
    <Suspense fallback={null}>
      <ProjectWorkspace />
    </Suspense>
  );
}

function ProjectWorkspace() {
  const { id } = useParams<{ id: string }>();
  const [project, setProject] = useState<Project | null>(null);
  const search = useSearchParams();  // deep links from SEO Tools / Reports: /projects/3?tab=Audit
  const [tab, setTab] = useState<Tab>(() =>
    TABS.find((x) => x.toLowerCase() === (search.get("tab") ?? "").toLowerCase()) ?? "Overview");
  const [error, setError] = useState("");

  const load = useCallback(() => {
    api.get<Project>(`/api/projects/${id}`).then(setProject).catch((e) => setError(e.message));
  }, [id]);
  useEffect(() => { load(); }, [load]);

  return (
    <Shell>
      {error && <p className="text-red-700">{error}</p>}
      {project && (
        <>
          <div className="mb-4">
            <h1 className="text-2xl font-bold">{project.project_name}</h1>
            <p className="text-sm text-slate-600">{[project.niche, project.target_country, project.website_url].filter(Boolean).join(" · ")}</p>
          </div>
          <nav className="mb-5 flex flex-wrap gap-1 border-b border-slate-200">
            {TABS.map((t) => (
              <button key={t} onClick={() => setTab(t)}
                className={`-mb-px border-b-2 px-3 py-2 text-sm ${tab === t ? "border-blue-700 font-semibold text-blue-800" : "border-transparent text-slate-600 hover:text-slate-900"}`}>
                {t}
              </button>
            ))}
          </nav>
          {tab === "Overview" && <Overview project={project} onSaved={setProject} />}
          {tab === "Agents" && <AgentsTab />}
          {tab === "Website" && <WebsiteTab project={project} />}
          {tab === "Audit" && <AuditTab project={project} />}
          {tab === "Keywords" && <KeywordsTab project={project} />}
          {tab === "Competitors" && <CompetitorsTab project={project} />}
          {tab === "Strategy" && <RoadmapTab project={project} />}
          {tab === "Content" && <ContentTab project={project} />}
          {tab === "Backlinks" && <BacklinksTab project={project} />}
          {tab === "Local SEO" && <LocalTab project={project} />}
          {tab === "GEO" && <GeoTab project={project} />}
          {tab === "Monitoring" && <MonitoringTab project={project} />}
          {tab === "Marketing" && <MarketingTab project={project} />}
          {tab === "Approvals" && <ApprovalsTab project={project} />}
          {tab === "Tasks" && <TasksTab project={project} />}
        </>
      )}
    </Shell>
  );
}
