"use client";

import { Icons, ToolPage } from "@/components/insights/shared";
import LocalSeoAudit from "@/components/tabs/LocalSeoAudit";

export default function GbpPage() {
  return (
    <ToolPage title="Google Business Profile" module="local_seo" icon={Icons.grid}
      subtitle="Audit your profile's completeness against Google's own guidance, compare with nearby competitors and get text to paste in.">
      {(p) => <LocalSeoAudit project={p} mode="gbp" />}
    </ToolPage>
  );
}
