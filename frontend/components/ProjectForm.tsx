"use client";

import { FormEvent, useState } from "react";
import { Project } from "@/lib/api";
import { Button, ErrorText, Field, inputCls } from "./ui";

export type ProjectInput = Omit<Project, "id" | "created_at">;

export const emptyProject: ProjectInput = {
  project_name: "", business_name: "", niche: "", target_country: "", main_keyword: "",
  services: [], audience: "", description: "", website_url: "",
};

export default function ProjectForm({
  initial, submitLabel, onSubmit,
}: { initial: ProjectInput; submitLabel: string; onSubmit: (p: ProjectInput) => Promise<void> }) {
  const [p, setP] = useState(initial);
  const [services, setServices] = useState(initial.services.join(", "));
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const set = (k: keyof ProjectInput) => (e: { target: { value: string } }) => setP({ ...p, [k]: e.target.value });

  async function submit(e: FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError("");
    try {
      await onSubmit({ ...p, services: services.split(",").map((s) => s.trim()).filter(Boolean) });
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not save");
    } finally {
      setBusy(false);
    }
  }

  return (
    <form onSubmit={submit} className="grid gap-4 md:grid-cols-2">
      <Field label="Project name *"><input className={inputCls} value={p.project_name} onChange={set("project_name")} required /></Field>
      <Field label="Business name"><input className={inputCls} value={p.business_name} onChange={set("business_name")} /></Field>
      <Field label="Niche / industry"><input className={inputCls} value={p.niche} onChange={set("niche")} placeholder="e.g. bakery" /></Field>
      <Field label="Target country"><input className={inputCls} value={p.target_country} onChange={set("target_country")} placeholder="e.g. Pakistan" /></Field>
      <Field label="Main keyword"><input className={inputCls} value={p.main_keyword} onChange={set("main_keyword")} placeholder="e.g. custom cakes lahore" /></Field>
      <Field label="Existing website URL" hint="Leave empty if you are creating a new website">
        <input className={inputCls} value={p.website_url} onChange={set("website_url")} placeholder="https://example.com" />
      </Field>
      <Field label="Services" hint="Comma-separated">
        <input className={inputCls} value={services} onChange={(e) => setServices(e.target.value)} />
      </Field>
      <Field label="Target audience"><input className={inputCls} value={p.audience} onChange={set("audience")} /></Field>
      <div className="md:col-span-2">
        <Field label="Business description" hint="Facts here are the only facts AI agents may use about the business.">
          <textarea className={inputCls} rows={4} value={p.description} onChange={set("description")} />
        </Field>
      </div>
      <div className="md:col-span-2 space-y-2">
        <ErrorText error={error} />
        <Button type="submit" disabled={busy}>{busy ? "Saving..." : submitLabel}</Button>
      </div>
    </form>
  );
}
