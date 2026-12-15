"use client";

import { Icons, ToolPage } from "@/components/insights/shared";
import { BacklinksTab } from "@/components/tabs/BuildTabs";

export default function BacklinkSuggestionPage() {
  return (
    <ToolPage title="Backlinks Suggestion" module="backlinks" icon={Icons.tools}
      subtitle="Score websites that could link to you and get an outreach draft for each. Nothing is ever sent for you.">
      {(p) => <BacklinksTab project={p} mode="suggest" />}
    </ToolPage>
  );
}
