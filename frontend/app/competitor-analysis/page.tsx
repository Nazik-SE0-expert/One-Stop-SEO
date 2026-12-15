"use client";

import { Icons, ToolPage } from "@/components/insights/shared";
import { CompetitorsTab } from "@/components/tabs/ResearchTabs";

export default function CompetitorAnalysisPage() {
  return (
    <ToolPage title="Competitors Analysis" module="competitors" icon={Icons.users}
      subtitle="Crawl competitor websites and compare their pages, topics, length and structured data with yours. Free: no data provider needed.">
      {(p) => <CompetitorsTab project={p} />}
    </ToolPage>
  );
}
