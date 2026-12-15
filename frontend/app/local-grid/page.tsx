"use client";

import RankGrid from "@/components/insights/RankGrid";
import { Icons, ToolPage } from "@/components/insights/shared";

export default function LocalGridPage() {
  return (
    <ToolPage title="Local Rank Grid" module="local_seo" icon={Icons.grid}
      subtitle="See where you rank on Google Maps across your whole service area, and who beats you at each point.">
      {(p) => <RankGrid project={p} />}
    </ToolPage>
  );
}
