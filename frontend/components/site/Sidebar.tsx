"use client";

import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { clearSession } from "@/lib/api";
import { Logo, useSession } from "./SiteHeader";

/** The platform's only navigation: a fixed left sidebar (drawer on small screens). */
export const NAV_ITEMS: { href: string; label: string; icon: string }[] = [
  { href: "/dashboard", label: "Dashboard", icon: "M4 4h7v9H4zM13 4h7v5h-7zM13 11h7v9h-7zM4 15h7v5H4z" },
  { href: "/login", label: "Login", icon: "M15 3h4a2 2 0 0 1 2 2v14a2 2 0 0 1-2 2h-4M10 17l5-5-5-5M15 12H3" },
  { href: "/keywords", label: "Keyword Research", icon: "M11 4a7 7 0 1 0 0 14 7 7 0 0 0 0-14zM20 20l-4-4" },
  { href: "/local-keywords", label: "Local Keyword Research", icon: "M12 21s-7-6.2-7-11.5a7 7 0 0 1 14 0C19 14.8 12 21 12 21zM12 7.5a2 2 0 1 0 0 4 2 2 0 0 0 0-4z" },
  { href: "/local-seo", label: "Local SEO & Business Profile", icon: "M3 9l1-5h16l1 5M3 9h18M3 9a3 3 0 0 0 6 0 3 3 0 0 0 6 0 3 3 0 0 0 6 0M5 12v8h14v-8M10 20v-5h4v5" },
  { href: "/competitor-analysis", label: "Competitors Analysis", icon: "M9 8a3.5 3.5 0 1 0 0-.01M2.5 20a6.5 6.5 0 0 1 13 0M16 4.5a3.5 3.5 0 0 1 0 7M21.5 20a6.5 6.5 0 0 0-4-6" },
  { href: "/competitors", label: "Competitors Gap Checker", icon: "M4 19V9M10 19V5M16 19v-7M22 19H2" },
  { href: "/geo", label: "GEO / AI Research", icon: "M12 3l1.8 4.6L18.5 9l-4.7 1.4L12 15l-1.8-4.6L5.5 9l4.7-1.4zM19 15l.9 2.1L22 18l-2.1.9L19 21l-.9-2.1L16 18l2.1-.9z" },
  { href: "/audit", label: "Website Audit", icon: "M9 12l2 2 4-4M12 3l8 3v6c0 4.5-3.4 8.3-8 9-4.6-.7-8-4.5-8-9V6z" },
  { href: "/on-page", label: "On-page SEO", icon: "M4 5h16M4 10h10M4 15h16M4 20h7" },
  { href: "/wordpress", label: "WordPress Auto-fix", icon: "M12 3a9 9 0 1 0 0 18 9 9 0 0 0 0-18zM4.5 9.5l4.5 11M9 6.5h7M10.5 6.5l4 11 3-8.5M7 6.5l4.5 12" },
  { href: "/design", label: "Design Suggester", icon: "M12 3a9 9 0 0 0 0 18c1 0 1.5-.7 1.5-1.5 0-.4-.2-.8-.4-1.1-.3-.3-.4-.7-.4-1.1 0-.8.7-1.5 1.5-1.5H16a5 5 0 0 0 5-5c0-4.4-4-8-9-8zM7.5 11a1 1 0 1 0 0-2 1 1 0 0 0 0 2zM10.5 7.5a1 1 0 1 0 0-2 1 1 0 0 0 0 2zM15 7.5a1 1 0 1 0 0-2 1 1 0 0 0 0 2z" },
  { href: "/leads", label: "Leads & CRM", icon: "M16 21v-2a4 4 0 0 0-4-4H6a4 4 0 0 0-4 4v2M9 11a4 4 0 1 0 0-8 4 4 0 0 0 0 8zM19 8v6M22 11h-6" },
  { href: "/content", label: "Content Writing", icon: "M4 20h4L19 9l-4-4L4 16zM13.5 6.5l4 4" },
  { href: "/backlinks", label: "Backlinks Suggestion", icon: "M10 14a4 4 0 0 0 5.7 0l3-3a4 4 0 0 0-5.7-5.7l-1 1M14 10a4 4 0 0 0-5.7 0l-3 3a4 4 0 0 0 5.7 5.7l1-1M19 19v-4M17 17h4" },
  { href: "/backlink-checker", label: "Backlink Checker", icon: "M10 14a4 4 0 0 0 5.7 0l3-3a4 4 0 0 0-5.7-5.7l-1 1M14 10a4 4 0 0 0-5.7 0l-3 3a4 4 0 0 0 5.7 5.7l1-1" },
  { href: "/team", label: "Team & Workspaces", icon: "M16 19v-1a4 4 0 0 0-4-4H6a4 4 0 0 0-4 4v1M9 10a3 3 0 1 0 0-6 3 3 0 0 0 0 6zM22 19v-1a4 4 0 0 0-3-3.9M16 4.1a3 3 0 0 1 0 5.8" },
];

function Icon({ d }: { d: string }) {
  return <svg viewBox="0 0 24 24" className="h-[18px] w-[18px] shrink-0" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" aria-hidden><path d={d} /></svg>;
}

export default function Sidebar() {
  const path = usePathname() ?? "";
  const router = useRouter();
  const { signedIn, name } = useSession();
  const [open, setOpen] = useState(false);

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => { if (e.key === "Escape") setOpen(false); };
    document.addEventListener("keydown", onKey);
    return () => document.removeEventListener("keydown", onKey);
  }, []);

  function signOut() {
    clearSession();
    window.dispatchEvent(new Event("storage"));
    setOpen(false);
    router.push("/login");
  }

  const active = (href: string) => path === href || (href !== "/" && path.startsWith(`${href}/`)) || (href === "/dashboard" && path.startsWith("/projects"));
  const item = (n: (typeof NAV_ITEMS)[number]) => {
    if (n.href === "/login" && signedIn) {
      return (
        <button key="logout" onClick={signOut} className="group flex w-full items-center gap-3 rounded-lg px-3 py-2 text-left text-sm text-slate-300 hover:bg-white/5 hover:text-white">
          <span className="grid h-[18px] w-[18px] place-items-center rounded-full bg-gradient-to-br from-violet-500 to-sky-500 text-[10px] font-bold text-white">{(name || "U").slice(0, 1).toUpperCase()}</span>
          <span className="min-w-0 flex-1 truncate">{name || "Account"}</span><span className="text-xs text-slate-500 group-hover:text-slate-300">Sign out</span>
        </button>);
    }
    const on = active(n.href);
    return (
      <Link key={n.href} href={n.href} onClick={() => setOpen(false)} aria-current={on ? "page" : undefined}
        className={`flex items-center gap-3 rounded-lg px-3 py-2 text-sm transition ${on ? "bg-gradient-to-r from-violet-500/25 to-sky-500/10 font-semibold text-white shadow-[inset_3px_0_0_#a78bfa]" : "text-slate-300 hover:bg-white/5 hover:text-white"}`}>
        <Icon d={n.icon} /><span className="truncate">{n.label}</span>
      </Link>);
  };

  const panel = (
    <nav aria-label="Main" className="flex h-full flex-col bg-slate-950 text-slate-200">
      <Link href="/" onClick={() => setOpen(false)} className="flex items-center gap-2.5 border-b border-white/10 px-5 py-4">
        <Logo />
        <span className="text-base font-extrabold tracking-wide text-white">ONE-STOP <span className="bg-gradient-to-r from-violet-300 to-sky-300 bg-clip-text text-transparent">SEO</span></span>
      </Link>
      <div className="flex-1 space-y-0.5 overflow-y-auto px-3 py-4">{NAV_ITEMS.map(item)}</div>
      {signedIn && (
        <div className="border-t border-white/10 p-3">
          <Link href="/projects/new" onClick={() => setOpen(false)} className="block rounded-lg bg-gradient-to-r from-violet-500 to-sky-500 px-3 py-2 text-center text-sm font-semibold text-white hover:brightness-110">+ New project</Link>
        </div>)}
    </nav>
  );

  return (
    <>
      <aside className="fixed inset-y-0 left-0 z-40 hidden w-64 border-r border-white/10 lg:block">{panel}</aside>
      {/* small screens: floating menu button + drawer (no top header bar) */}
      <button onClick={() => setOpen(true)} aria-label="Open menu" aria-expanded={open}
        className="fixed left-3 top-3 z-40 grid h-10 w-10 place-items-center rounded-full bg-slate-950 text-white shadow-lg lg:hidden">
        <svg viewBox="0 0 24 24" className="h-5 w-5" fill="none" stroke="currentColor" strokeWidth="2" aria-hidden><path d="M4 7h16M4 12h16M4 17h16" /></svg>
      </button>
      {open && (
        <div className="fixed inset-0 z-50 lg:hidden">
          <button className="absolute inset-0 bg-black/50" aria-label="Close menu" onClick={() => setOpen(false)} />
          <aside className="absolute inset-y-0 left-0 w-72 max-w-[85vw] shadow-2xl">
            {panel}
            <button onClick={() => setOpen(false)} aria-label="Close menu" className="absolute right-3 top-4 rounded-md p-1 text-slate-400 hover:text-white">
              <svg viewBox="0 0 24 24" className="h-5 w-5" fill="none" stroke="currentColor" strokeWidth="2" aria-hidden><path d="M6 6l12 12M18 6 6 18" /></svg>
            </button>
          </aside>
        </div>)}
    </>
  );
}
