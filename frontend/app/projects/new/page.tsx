"use client";

import { useRouter } from "next/navigation";
import { api, Project } from "@/lib/api";
import { Card, Shell } from "@/components/ui";
import ProjectForm, { emptyProject } from "@/components/ProjectForm";

export default function NewProject() {
  const router = useRouter();
  return (
    <Shell>
      <h1 className="mb-4 text-2xl font-bold">New project</h1>
      <Card>
        <ProjectForm initial={emptyProject} submitLabel="Create project" onSubmit={async (p) => {
          const created = await api.post<Project>("/api/projects", p);
          router.push(`/projects/${created.id}`);
        }} />
      </Card>
    </Shell>
  );
}
