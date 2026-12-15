"use client";

import { Icons, ToolPage } from "@/components/insights/shared";
import { GeoTab } from "@/components/tabs/AgentTabs";
import { AiFilesGenerator } from "@/components/tabs/Extras";

export default function GeoPage() {
  return (
    <ToolPage title="AI Visibility Checker" module="ai_visibility" icon={Icons.search}
      subtitle="How ready your site is for AI search (ChatGPT, Gemini, AI Overviews) and whether AI answers mention your business.">
      {(p) => <div className="space-y-4"><GeoTab project={p} /><AiFilesGenerator project={p} /></div>}
    </ToolPage>
  );
}
