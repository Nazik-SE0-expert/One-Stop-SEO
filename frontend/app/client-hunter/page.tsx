"use client";

import ClientHunter from "@/components/hunter/ClientHunter";
import { Icons, ToolPage } from "@/components/insights/shared";

export default function ClientHunterPage() {
  return (
    <ToolPage title="Client Hunter" module="leads" icon={Icons.users}
      subtitle="Tell it in plain words who to find. It plans, waits for your approval, finds businesses on the map, checks their websites, scores them and prepares WhatsApp outreach you approve.">
      {(p) => <ClientHunter project={p} />}
    </ToolPage>
  );
}
