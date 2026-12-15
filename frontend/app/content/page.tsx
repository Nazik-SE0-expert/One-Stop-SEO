"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { api, Project } from "@/lib/api";
import { Empty, Shell, inputCls } from "@/components/ui";
import { ContentTab } from "@/components/tabs/BuildTabs";
import { ContentPlanner } from "@/components/tabs/Extras";


/** Content Studio: content creation for any project, one click from the header. */
export default function ContentStudio() {
  const [projects, setProjects] = useState<Project[] | null>(null);
  const [id, setId] = useState<number | null>(null);

  useEffect(() => {
    api.get<Project[]>("/api/projects").then((ps) => {
      setProjects(ps);
      const wanted = Number(new URLSearchParams(window.location.search).get("project"));
      setId(ps.find((p) => p.id === wanted)?.id ?? ps[0]?.id ?? null);
    }).catch(() => setProjects([]));
  }, []);

  const project = projects?.find((p) => p.id === id) ?? null;
  return (
    <Shell>
      <div className="mb-4 flex flex-wrap items-end justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold">Content Writing</h1>
          <p className="text-sm text-slate-600">Keyword in, researched content with internal links out. You review and approve every draft.</p>
        </div>
        {projects && projects.length > 0 && (
          <label className="text-sm">Project{" "}
            <select className={`${inputCls} inline-block w-auto`} value={id ?? ""} onChange={(e) => {
              setId(Number(e.target.value));
              history.replaceState(null, "", `/content?project=${e.target.value}`);
            }}>
              {projects.map((p) => <option key={p.id} value={p.id}>{p.project_name}</option>)}
            </select></label>
        )}
      </div>
      {projects === null ? <p className="text-sm text-slate-500">Loading...</p>
        : projects.length === 0 ? <Empty>Create a project first: content uses its business facts. <Link className="text-blue-700" href="/projects/new">New project</Link></Empty>
        : project && <div className="space-y-4"><ContentTab key={project.id} project={project} /><ContentPlanner key={`plan-${project.id}`} project={project} /></div>}
    </Shell>
  );
}
