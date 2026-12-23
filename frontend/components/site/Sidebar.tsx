"use client";

import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { api, clearSession, getActiveProject, setActiveProject, type Project } from "@/lib/api";
import { Logo, useSession } from "./SiteHeader";

/** The platform's only navigation: a fixed left sidebar (drawer on small screens). */
export type NavItem = { href: string; label: string; icon: string; hint?: string };
/** The main modules (RankForge v2 brief), plus Client Hunter after Local SEO. */
export const NAV_ITEMS: NavItem[] = [
  { href: "/dashboard", label: "Dashboard", icon: "M4 4h7v9H4zM13 4h7v5h-7zM13 11h7v9h-7zM4 15h7v5H4z" },
  { href: "/content", label: "Content Writer", icon: "M4 20h4L19 9l-4-4L4 16zM13.5 6.5l4 4" },
  { href: "/keywords", label: "Keyword Research", icon: "M11 4a7 7 0 1 0 0 14 7 7 0 0 0 0-14zM20 20l-4-4" },
  { href: "/audit", label: "Website Audit", icon: "M9 12l2 2 4-4M12 3l8 3v6c0 4.5-3.4 8.3-8 9-4.6-.7-8-4.5-8-9V6z" },
  { href: "/geo", label: "AI Visibility Checker", icon: "M12 3l1.8 4.6L18.5 9l-4.7 1.4L12 15l-1.8-4.6L5.5 9l4.7-1.4zM19 15l.9 2.1L22 18l-2.1.9L19 21l-.9-2.1L16 18l2.1-.9z", hint: "LLMs & AI Overviews" },
  { href: "/local-seo", label: "Local SEO Research", icon: "M12 21s-7-6.2-7-11.5a7 7 0 0 1 14 0C19 14.8 12 21 12 21zM12 7.5a2 2 0 1 0 0 4 2 2 0 0 0 0-4z" },
  { href: "/client-hunter", label: "Client Hunter", icon: "M11 4a7 7 0 1 0 0 14 7 7 0 0 0 0-14zM20 20l-4-4M11 8v6M8 11h6", hint: "Maps leads + WhatsApp" },
  { href: "/gbp", label: "Google Business Profile", icon: "M3 9l1-5h16l1 5M3 9h18M3 9a3 3 0 0 0 6 0 3 3 0 0 0 6 0 3 3 0 0 0 6 0M5 12v8h14v-8M10 20v-5h4v5" },
  { href: "/design", label: "Website Design Suggester", icon: "M12 3a9 9 0 0 0 0 18c1 0 1.5-.7 1.5-1.5 0-.4-.2-.8-.4-1.1-.3-.3-.4-.7-.4-1.1 0-.8.7-1.5 1.5-1.5H16a5 5 0 0 0 5-5c0-4.4-4-8-9-8zM7.5 11a1 1 0 1 0 0-2 1 1 0 0 0 0 2zM10.5 7.5a1 1 0 1 0 0-2 1 1 0 0 0 0 2zM15 7.5a1 1 0 1 0 0-2 1 1 0 0 0 0 2z" },
  { href: "/library", label: "Research Library", icon: "M4 19.5A2.5 2.5 0 0 1 6.5 17H20M4 19.5A2.5 2.5 0 0 0 6.5 22H20V2H6.5A2.5 2.5 0 0 0 4 4.5v15zM9 7h7M9 11h5" },
  { href: "/settings", label: "Settings & Integrations", icon: "M12 15a3 3 0 1 0 0-6 3 3 0 0 0 0 6zM19.4 15a1.65 1.65 0 0 0 .33 1.82l.06.06a2 2 0 1 1-2.83 2.83l-.06-.06a1.65 1.65 0 0 0-1.82-.33 1.65 1.65 0 0 0-1 1.51V21a2 2 0 1 1-4 0v-.09A1.65 1.65 0 0 0 9 19.4a1.65 1.65 0 0 0-1.82.33l-.06.06a2 2 0 1 1-2.83-2.83l.06-.06A1.65 1.65 0 0 0 4.68 15a1.65 1.65 0 0 0-1.51-1H3a2 2 0 1 1 0-4h.09A1.65 1.65 0 0 0 4.6 9a1.65 1.65 0 0 0-.33-1.82l-.06-.06a2 2 0 1 1 2.83-2.83l.06.06A1.65 1.65 0 0 0 9 4.68 1.65 1.65 0 0 0 10 3.17V3a2 2 0 1 1 4 0v.09a1.65 1.65 0 0 0 1 1.51 1.65 1.65 0 0 0 1.82-.33l.06-.06a2 2 0 1 1 2.83 2.83l-.06.06A1.65 1.65 0 0 0 19.4 9a1.65 1.65 0 0 0 1.51 1H21a2 2 0 1 1 0 4h-.09a1.65 1.65 0 0 0-1.51 1z" },
];
/** Working tools that are not one of the 10 modules (kept, under "More tools"). */
export const MORE_ITEMS: NavItem[] = [
  { href: "/local-keywords", label: "Local Keyword Research", icon: "M12 21s-7-6.2-7-11.5a7 7 0 0 1 14 0C19 14.8 12 21 12 21zM12 7.5a2 2 0 1 0 0 4 2 2 0 0 0 0-4z" },
  { href: "/competitor-analysis", label: "Competitors Analysis", icon: "M9 8a3.5 3.5 0 1 0 0-.01M2.5 20a6.5 6.5 0 0 1 13 0M16 4.5a3.5 3.5 0 0 1 0 7M21.5 20a6.5 6.5 0 0 0-4-6" },
  { href: "/competitors", label: "Competitors Gap Checker", icon: "M4 19V9M10 19V5M16 19v-7M22 19H2" },
  { href: "/on-page", label: "On-page SEO", icon: "M4 5h16M4 10h10M4 15h16M4 20h7" },
  { href: "/page-optimizer", label: "Page Optimizer", icon: "M4 5h16M4 10h10M4 15h9M16 17l2 2 4-4" },
  { href: "/wordpress", label: "WordPress Auto-fix", icon: "M12 3a9 9 0 1 0 0 18 9 9 0 0 0 0-18zM4.5 9.5l4.5 11M9 6.5h7M10.5 6.5l4 11 3-8.5M7 6.5l4.5 12" },
  { href: "/leads", label: "Leads & CRM", icon: "M16 21v-2a4 4 0 0 0-4-4H6a4 4 0 0 0-4 4v2M9 11a4 4 0 1 0 0-8 4 4 0 0 0 0 8zM19 8v6M22 11h-6" },
  { href: "/backlinks", label: "Backlinks Suggestion", icon: "M10 14a4 4 0 0 0 5.7 0l3-3a4 4 0 0 0-5.7-5.7l-1 1M14 10a4 4 0 0 0-5.7 0l-3 3a4 4 0 0 0 5.7 5.7l1-1M19 19v-4M17 17h4" },
  { href: "/backlink-checker", label: "Backlink Checker", icon: "M10 14a4 4 0 0 0 5.7 0l3-3a4 4 0 0 0-5.7-5.7l-1 1M14 10a4 4 0 0 0-5.7 0l-3 3a4 4 0 0 0 5.7 5.7l1-1" },
  { href: "/reports", label: "Reports", icon: "M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8zM14 2v6h6M8 13h8M8 17h5" },
  { href: "/team", label: "Team & Workspaces", icon: "M16 19v-1a4 4 0 0 0-4-4H6a4 4 0 0 0-4 4v1M9 10a3 3 0 1 0 0-6 3 3 0 0 0 0 6zM22 19v-1a4 4 0 0 0-3-3.9M16 4.1a3 3 0 0 1 0 5.8" },
];
const CEO_ITEM: NavItem = { href: "/ceo", label: "AI SEO CEO", hint: "Command Center · alerts",
  icon: "M12 3l2.5 5 5.5.8-4 3.9.9 5.5L12 15.6 7.1 18.2 8 12.7 4 8.8l5.5-.8z" };
const LOGIN_ICON = "M15 3h4a2 2 0 0 1 2 2v14a2 2 0 0 1-2 2h-4M10 17l5-5-5-5M15 12H3";


function Icon({ d }: { d: string }) {
  return <svg viewBox="0 0 24 24" className="h-[18px] w-[18px] shrink-0" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" aria-hidden><path d={d} /></svg>;
}

export default function Sidebar() {
  const path = usePathname() ?? "";
  const router = useRouter();
  const { signedIn, name } = useSession();
  const [open, setOpen] = useState(false);
  const [ceo, setCeo] = useState<{ allowed: boolean; unread?: number } | null>(null);

  useEffect(() => {  // the AI CEO entry is shown to the platform owner only
    if (!signedIn) return;
    api.get<{ allowed: boolean; unread?: number }>("/api/ceo/access").then(setCeo).catch(() => setCeo(null));
  }, [signedIn, path]);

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
  const inMore = MORE_ITEMS.some((n) => active(n.href));
  const [moreOpen, setMoreOpen] = useState(false);
  const showMore = moreOpen || inMore;
  const item = (n: NavItem, small = false) => {
    const on = active(n.href);
    return (
      <Link key={n.href} href={n.href} onClick={() => setOpen(false)} aria-current={on ? "page" : undefined}
        className={`nav-item group flex items-center gap-3 rounded-lg px-3 ${small ? "py-1.5 text-[13px]" : "py-2 text-sm"} transition ${on ? "bg-gradient-to-r from-violet-500/25 to-sky-500/10 font-semibold text-white shadow-[inset_3px_0_0_#a78bfa]" : "text-slate-300 hover:bg-white/5 hover:text-white"}`}>
        <span className="transition-transform duration-200 group-hover:scale-110"><Icon d={n.icon} /></span>
        <span className="min-w-0 flex-1"><span className="block truncate">{n.label}</span>
          {n.hint && <span className="block truncate text-[11px] font-normal text-slate-400">{n.hint}</span>}</span>
      </Link>);
  };
  const account = signedIn ? (
    <button key="logout" onClick={signOut} className="group flex w-full items-center gap-3 rounded-lg px-3 py-2 text-left text-sm text-slate-300 hover:bg-white/5 hover:text-white">
      <span className="grid h-[18px] w-[18px] place-items-center rounded-full bg-gradient-to-br from-violet-500 to-sky-500 text-[10px] font-bold text-white">{(name || "U").slice(0, 1).toUpperCase()}</span>
      <span className="min-w-0 flex-1 truncate">{name || "Account"}</span><span className="text-xs text-slate-500 group-hover:text-slate-300">Sign out</span>
    </button>) : item({ href: "/login", label: "Login", icon: LOGIN_ICON });

  const panel = (
    <nav aria-label="Main" className="flex h-full flex-col bg-slate-950 text-slate-200">
      <Link href="/" onClick={() => setOpen(false)} className="flex items-center gap-2.5 border-b border-white/10 px-5 py-4">
        <Logo />
        <span className="text-base font-extrabold tracking-wide text-white">ONE-STOP <span className="bg-gradient-to-r from-violet-300 to-sky-300 bg-clip-text text-transparent">SEO</span></span>
      </Link>
      <div className="flex-1 space-y-0.5 overflow-y-auto px-3 py-3">
        {account}
        <div className="my-2 border-t border-white/5" />
        {NAV_ITEMS.map((n) => item(n))}
        {signedIn && ceo?.allowed && (
          <div className="relative">
            {item(CEO_ITEM)}
            {!!ceo.unread && <span className="pointer-events-none absolute right-2 top-1/2 -translate-y-1/2 rounded-full bg-red-600 px-1.5 text-[11px] font-semibold text-white" aria-label={`${ceo.unread} new critical or high findings`}>{ceo.unread > 99 ? "99+" : ceo.unread}</span>}
          </div>)}
        <button onClick={() => setMoreOpen(!showMore)} aria-expanded={showMore}
          className="mt-3 flex w-full items-center justify-between rounded-lg px-3 py-1.5 text-[11px] font-semibold uppercase tracking-wider text-slate-500 hover:text-slate-300">
          More tools <span className={`transition-transform ${showMore ? "rotate-90" : ""}`}>›</span>
        </button>
        {showMore && <div className="space-y-0.5">{MORE_ITEMS.map((n) => item(n, true))}</div>}
      </div>
      {signedIn && <ActiveProject onDone={() => setOpen(false)} />}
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

/** The site / client the modules work on. Modules never ask for it: it defaults to the latest one (created on first use). */
function ActiveProject({ onDone }: { onDone: () => void }) {
  const [projects, setProjects] = useState<Project[]>([]);
  const [id, setId] = useState<number | null>(null);
  useEffect(() => {
    api.get<Project[]>("/api/projects").then((ps) => { setProjects(ps); setId(getActiveProject() ?? ps[0]?.id ?? null); }).catch(() => {});
    const on = () => setId(getActiveProject());
    window.addEventListener("active-project", on);
    return () => window.removeEventListener("active-project", on);
  }, []);
  if (projects.length < 2) return (
    <div className="border-t border-white/10 p-3">
      <Link href="/projects/new" onClick={onDone} className="block rounded-lg border border-white/10 px-3 py-2 text-center text-xs text-slate-300 hover:bg-white/5">+ Add a client / site</Link>
    </div>);
  return (
    <div className="border-t border-white/10 p-3">
      <label className="block text-[11px] font-semibold uppercase tracking-wider text-slate-500">Working on
        <select value={id ?? ""} onChange={(e) => { setActiveProject(Number(e.target.value)); window.location.reload(); }}
          className="mt-1 w-full rounded-md border border-white/10 bg-slate-900 px-2 py-1.5 text-xs normal-case tracking-normal text-slate-200">
          {projects.map((p) => <option key={p.id} value={p.id}>{p.project_name}</option>)}
        </select>
      </label>
      <Link href="/projects/new" onClick={onDone} className="mt-2 block text-center text-[11px] text-slate-400 hover:text-white">+ Add a client / site</Link>
    </div>);
}
