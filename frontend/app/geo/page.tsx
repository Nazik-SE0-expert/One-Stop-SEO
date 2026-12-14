"use client";

import { Icons, ToolPage } from "@/components/insights/shared";
import { GeoTab } from "@/components/tabs/AgentTabs";

export default function GeoPage() {
  return (
    <ToolPage title="GEO / AI Research" icon={Icons.search}
      subtitle="How ready your site is for AI search (ChatGPT, Gemini, AI Overviews) and whether AI answers mention your business.">
      {(p) => <GeoTab project={p} />}
    </ToolPage>
  );
}
