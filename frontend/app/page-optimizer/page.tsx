"use client";

import { Icons, ToolPage } from "@/components/insights/shared";
import PageOptimizer from "@/components/tabs/PageOptimizer";

export default function PageOptimizerPage() {
  return (
    <ToolPage title="Page Optimizer" icon={Icons.report}
      subtitle="Research, rewrite and independently validate one existing page. Nothing is published without your approval.">
      {(p) => <PageOptimizer project={p} />}
    </ToolPage>
  );
}
