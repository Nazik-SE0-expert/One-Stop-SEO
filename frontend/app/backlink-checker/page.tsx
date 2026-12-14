"use client";

import { Icons, ToolPage } from "@/components/insights/shared";
import { BacklinksTab } from "@/components/tabs/BuildTabs";

export default function BacklinkCheckerPage() {
  return (
    <ToolPage title="Backlink Checker" icon={Icons.tools}
      subtitle="Check that the links pointing to your site are still live, follow or nofollow, use the right anchor text and sit on indexable pages.">
      {(p) => <BacklinksTab project={p} mode="check" />}
    </ToolPage>
  );
}
