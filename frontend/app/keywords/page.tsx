"use client";

import KeywordExplorer from "@/components/insights/KeywordExplorer";
import { Icons, ToolPage } from "@/components/insights/shared";

export default function KeywordsPage() {
  return (
    <ToolPage title="Keyword Research" module="keywords" icon={Icons.search}
      subtitle="Volume, difficulty, intent, trends, local and long-tail keywords, clusters and a topical map: every figure labelled with its source.">
      {(p) => <KeywordExplorer project={p} />}
    </ToolPage>
  );
}
