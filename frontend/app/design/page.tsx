"use client";

import DesignSuggester from "@/components/tabs/DesignSuggester";
import { Icons, ToolPage } from "@/components/insights/shared";

export default function DesignPage() {
  return (
    <ToolPage title="Website Design Suggester" module="design" icon={Icons.grid}
      subtitle="Learn from a reference site's colours, fonts and layout, then get 2-3 original page designs (HTML + Tailwind) with a style guide and contrast checks.">
      {(p) => <DesignSuggester project={p} />}
    </ToolPage>
  );
}
