"use client";

import Leads from "@/components/tabs/Leads";
import { Icons, ToolPage } from "@/components/insights/shared";

export default function LeadsPage() {
  return (
    <ToolPage title="Leads & CRM" module="leads" icon={Icons.grid}
      subtitle="Find local businesses, audit their websites with transparent checks, draft honest outreach for approval and track your pipeline.">
      {(p) => <Leads project={p} />}
    </ToolPage>
  );
}
