"use client";

import CompetitorGap from "@/components/insights/CompetitorGap";
import { Icons, ToolPage } from "@/components/insights/shared";

export default function CompetitorsPage() {
  return (
    <ToolPage title="Competitors Gap Checker" module="competitors" icon={Icons.users}
      subtitle="Who outranks you, the keywords they rank for that you don't, their top pages and content structure, and what to do about it.">
      {(p) => <CompetitorGap project={p} />}
    </ToolPage>
  );
}
