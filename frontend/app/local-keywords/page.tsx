"use client";

import LocalKeywordTool from "@/components/insights/LocalKeywordTool";
import { Icons, ToolPage } from "@/components/insights/shared";

export default function LocalKeywordsPage() {
  return (
    <ToolPage title="Local Keyword Research" module="keywords" icon={Icons.grid}
      subtitle="Local, near-me and AI-search keywords for your business and city, with competitor gaps, NLP terms, a transparent score and a final report.">
      {(p) => <LocalKeywordTool project={p} />}
    </ToolPage>
  );
}
