"use client";

import WordPressFix from "@/components/tabs/WordPressFix";
import { Icons, ToolPage } from "@/components/insights/shared";

export default function WordPressPage() {
  return (
    <ToolPage title="WordPress Auto-fix" icon={Icons.grid}
      subtitle="Connect WordPress with an application password, review proposed fixes from your audit, approve them one by one, verify and roll back.">
      {(p) => <WordPressFix project={p} />}
    </ToolPage>
  );
}
