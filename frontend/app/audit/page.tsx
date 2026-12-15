"use client";

import { Icons, ToolPage } from "@/components/insights/shared";
import { AuditTab } from "@/components/tabs/ResearchTabs";

export default function AuditPage() {
  return (
    <ToolPage title="Website Audit" module="audit" icon={Icons.report}
      subtitle="70+ checks across crawling, content, links, images, speed, security, mobile and structured data, plus keyword cannibalisation, near-duplicates, keyword stuffing, internal-link suggestions and AI-crawler access.">
      {(p) => <AuditTab project={p} />}
    </ToolPage>
  );
}
