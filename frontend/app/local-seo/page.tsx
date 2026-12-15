"use client";

import LocalSeoAudit from "@/components/tabs/LocalSeoAudit";
import { Icons, ToolPage } from "@/components/insights/shared";

export default function LocalSeoPage() {
  return (
    <ToolPage title="Local SEO Research" module="local_seo" icon={Icons.grid}
      subtitle="NAP consistency, LocalBusiness schema, location pages, nearby competitors from OpenStreetMap and a Google Business Profile checklist with suggestions you copy in yourself.">
      {(p) => <LocalSeoAudit project={p} />}
    </ToolPage>
  );
}
