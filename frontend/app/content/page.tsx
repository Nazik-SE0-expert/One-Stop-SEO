"use client";

import { Icons, ToolPage } from "@/components/insights/shared";
import { ContentTab } from "@/components/tabs/BuildTabs";
import { ContentPlanner } from "@/components/tabs/Extras";

/** Content Writer: research the live competitors, review the outline, write, then optimise in the editor. */
export default function ContentWriterPage() {
  return (
    <ToolPage title="Content Writer" module="content" icon={Icons.report}
      subtitle="Researches the real top results for your keyword, builds a brief from them, writes the article and scores it live.">
      {(p) => <div className="space-y-4"><ContentTab project={p} /><ContentPlanner project={p} /></div>}
    </ToolPage>
  );
}
