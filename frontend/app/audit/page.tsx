"use client";

import { Icons, ToolPage } from "@/components/insights/shared";
import { AuditTab } from "@/components/tabs/ResearchTabs";

export default function AuditPage() {
  return (
    <ToolPage title="Website Audit" icon={Icons.report}
      subtitle="66 checks across crawling and indexing, content, links, images, speed, security, mobile and structured data.">
      {(p) => <AuditTab project={p} />}
    </ToolPage>
  );
}
