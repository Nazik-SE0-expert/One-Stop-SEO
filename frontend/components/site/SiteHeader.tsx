"use client";

import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useEffect, useId, useRef, useState, useSyncExternalStore } from "react";
import { clearSession, getToken } from "@/lib/api";
import { AGENTS } from "./agents";
import { TOOLS, TOOL_GROUPS } from "./tools";

function subscribe(onChange: () => void) {
  window.addEventListener("storage", onChange);
  return () => window.removeEventListener("storage", onChange);
}

/** Saved login (token + name) without a hydration mismatch: the server render is always signed out. */
export function useSession() {
  const token = useSyncExternalStore(subscribe, () => getToken(), () => null);
  const userRaw = useSyncExternalStore(subscribe, () => localStorage.getItem("user"), () => null);
  let name = "";
  try { name = userRaw ? JSON.parse(userRaw).name ?? "" : ""; } catch { name = ""; }
  return { signedIn: Boolean(token), name };
}

export function Logo({ className = "h-8 w-8" }: { className?: string }) {
  // the brand mark (public/brand/logo-mark.svg): magnifier + rising bars + growth arrow on a white tile
  const id = `logo-g-${useId().replace(/:/g, "")}`;  // unique per copy: a hidden copy must not own the gradient
  return (
    <svg viewBox="0 0 64 64" className={className} aria-hidden>
      <defs>
        <linearGradient id={`${id}-lens`} x1="0" y1="0" x2="1" y2="1">
          <stop offset="0" stopColor="#2563eb" />
          <stop offset="1" stopColor="#1e3a8a" />
        </linearGradient>
        <linearGradient id={`${id}-arrow`} x1="0" y1="1" x2="1" y2="0">
          <stop offset="0" stopColor="#fbbf24" />
          <stop offset="1" stopColor="#f97316" />
        </linearGradient>
      </defs>
      <rect width="64" height="64" rx="14" fill="#ffffff" />
      <path d="M20.5 39.5 L11 50" stroke="#1e3a8a" strokeWidth="7.5" strokeLinecap="round" />
      <circle cx="31" cy="28" r="14.5" fill="#eff6ff" stroke={`url(#${id}-lens)`} strokeWidth="5" />
      <rect x="22.6" y="28" width="4.4" height="9.5" rx="1.2" fill="#2563eb" />
      <rect x="28.8" y="23" width="4.4" height="14.5" rx="1.2" fill="#0ea5e9" />
      <rect x="35" y="17.5" width="4.4" height="20" rx="1.2" fill="#22c55e" />
      <path d="M8 38 Q30 33 48.5 14.5" fill="none" stroke={`url(#${id}-arrow)`} strokeWidth="4.2" strokeLinecap="round" />
      <path d="M56 7 L44.2 11.4 L51.8 19 Z" fill="#f97316" stroke="#f97316" strokeWidth="1.5" strokeLinejoin="round" />
    </svg>
  );
}

const NAV = [
  { href: "/keywords", label: "Keyword Research" },
  { href: "/competitors", label: "Competitor Analysis" },
  { href: "TOOLS", label: "SEO Tools" },
  { href: "/reports", label: "Reports" },
  { href: "/dashboard", label: "Dashboard" },
];

const GROUP_ICON: Record<string, string> = {
  Research: "M11 4a7 7 0 1 0 0 14 7 7 0 0 0 0-14zm9 16-4-4",
  Local: "M12 21s-7-6.2-7-11.5a7 7 0 0 1 14 0C19 14.8 12 21 12 21z",
  Content: "M5 4h10l4 4v12H5zM9 12h6M9 16h6",
  Technical: "M4 6h16M4 12h16M4 18h10",
  Growth: "M4 18 10 12l4 4 6-8",
};

function Chevron({ open }: { open: boolean }) {
  return <svg viewBox="0 0 20 20" className={`h-4 w-4 transition ${open ? "rotate-180" : ""}`} aria-hidden><path d="M5.5 7.5 10 12l4.5-4.5" stroke="currentColor" strokeWidth="1.6" fill="none" /></svg>;
}

export default function SiteHeader() {
  const router = useRouter();
  const path = usePathname();
  const { signedIn, name } = useSession();
  const [menu, setMenu] = useState(false);       // SEO Tools mega menu
  const [account, setAccount] = useState(false); // account dropdown
  const [drawer, setDrawer] = useState(false);   // tablet / mobile drawer
  const [toolsOpen, setToolsOpen] = useState(false);
  const [scrolled, setScrolled] = useState(false);
  const menuRef = useRef<HTMLDivElement>(null);
  const accountRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    const onClick = (e: MouseEvent) => {
      if (menuRef.current && !menuRef.current.contains(e.target as Node)) setMenu(false);
      if (accountRef.current && !accountRef.current.contains(e.target as Node)) setAccount(false);
    };
    const onKey = (e: KeyboardEvent) => { if (e.key === "Escape") { setMenu(false); setAccount(false); setDrawer(false); } };
    const onScroll = () => setScrolled(window.scrollY > 8);
    document.addEventListener("mousedown", onClick);
    document.addEventListener("keydown", onKey);
    window.addEventListener("scroll", onScroll, { passive: true });
    return () => {
      document.removeEventListener("mousedown", onClick);
      document.removeEventListener("keydown", onKey);
      window.removeEventListener("scroll", onScroll);
    };
  }, []);

  // lock page scroll while the drawer is open
  useEffect(() => {
    document.body.style.overflow = drawer ? "hidden" : "";
    return () => { document.body.style.overflow = ""; };
  }, [drawer]);

  function signOut() {
    clearSession();
    window.dispatchEvent(new Event("storage"));
    setAccount(false); setDrawer(false);
    router.push("/login");
  }
  const close = () => { setMenu(false); setDrawer(false); setAccount(false); };
  const active = (href: string) => href === "TOOLS"
    ? ["/tools", "/local-grid", "/content"].some((p) => path?.startsWith(p))
    : path?.startsWith(href);
  const cta = signedIn ? { href: "/projects/new", label: "New analysis" } : { href: "/register", label: "Start free" };
  const linkCls = (on: boolean) =>
    `relative rounded-lg px-3 py-2 transition hover:bg-white/5 hover:text-white ${on ? "text-white after:absolute after:inset-x-3 after:-bottom-[13px] after:h-0.5 after:rounded after:bg-gradient-to-r after:from-violet-400 after:to-sky-400" : "text-slate-300"}`;

  return (
    <>
    <header className={`sticky top-0 z-40 border-b text-slate-200 backdrop-blur transition ${scrolled ? "border-white/10 bg-slate-950/95 shadow-lg shadow-black/20" : "border-white/5 bg-slate-950/85"}`}>
      <div className="mx-auto flex h-16 max-w-7xl items-center gap-3 px-4 sm:px-6">
        <Link href="/" className="flex shrink-0 items-center gap-2.5" onClick={close} aria-label="One-Stop SEO home">
          <Logo />
          <span className="text-base font-extrabold tracking-wide text-white sm:text-lg">ONE-STOP <span className="bg-gradient-to-r from-sky-300 to-blue-500 bg-clip-text text-transparent">SEO</span></span>
        </Link>

        {/* desktop navigation (lg+) */}
        <nav className="ml-6 hidden items-center gap-0.5 text-sm font-medium lg:flex" aria-label="Main">
          {NAV.map((n) => n.href === "TOOLS" ? (
            <div key="tools" ref={menuRef} className="relative">
              <button onClick={() => setMenu(!menu)} aria-expanded={menu} aria-haspopup="true" className={`flex items-center gap-1 ${linkCls(Boolean(active("TOOLS")) || menu)}`}>
                SEO Tools <Chevron open={menu} />
              </button>
              {menu && (
                <div className="absolute left-1/2 top-full mt-3 w-[min(920px,92vw)] -translate-x-1/2 rounded-2xl border border-white/10 bg-slate-900/98 p-5 shadow-[0_24px_70px_-15px_rgba(56,189,248,0.35)] backdrop-blur">
                  <div className="grid grid-cols-[1fr_1fr_1fr_220px] gap-x-5 gap-y-4">
                    {TOOL_GROUPS.map((g) => (
                      <div key={g}>
                        <p className="mb-1.5 flex items-center gap-1.5 text-[11px] font-bold tracking-widest text-slate-500 uppercase">
                          <svg viewBox="0 0 24 24" className="h-3.5 w-3.5" fill="none" stroke="currentColor" strokeWidth="2"><path d={GROUP_ICON[g]} /></svg>{g}</p>
                        <ul>{TOOLS.filter((t) => t.group === g).map((t) => (
                          <li key={t.name}>
                            <Link href={t.href ?? "/tools"} onClick={close} className="block rounded-lg px-2 py-1.5 hover:bg-white/5">
                              <span className="flex items-center gap-1.5 text-sm font-semibold text-white">{t.name}
                                {t.badge && <span className="rounded bg-violet-500/25 px-1 text-[10px] text-violet-200">{t.badge}</span>}</span>
                              <span className="block text-xs leading-snug text-slate-400">{t.desc}</span>
                            </Link>
                          </li>))}
                        </ul>
                      </div>
                    ))}
                    <div className="col-start-4 row-span-2 row-start-1 rounded-xl bg-gradient-to-br from-violet-500/15 to-sky-500/15 p-4">
                      <p className="text-sm font-semibold text-white">{AGENTS.length - 1} specialist agents</p>
                      <p className="mt-1 text-xs text-slate-300">Ask in plain words: the orchestrator plans which agents run. You approve every change.</p>
                      <Link href="/tools" onClick={close} className="mt-3 inline-block rounded-lg bg-white/10 px-3 py-1.5 text-xs font-semibold text-white hover:bg-white/20">All tools →</Link>
                      <Link href="/#pipeline" onClick={close} className="mt-2 block text-xs text-sky-300 hover:text-white">How the agents work</Link>
                    </div>
                  </div>
                  <p className="mt-4 border-t border-white/10 pt-3 text-xs text-slate-500">Every figure is labelled Checked live, Market data, AI-written or Estimate. Missing data is shown as unavailable, never made up.</p>
                </div>
              )}
            </div>
          ) : (
            <Link key={n.href} href={n.href} onClick={close} className={linkCls(Boolean(active(n.href)))} aria-current={active(n.href) ? "page" : undefined}>{n.label}</Link>
          ))}
        </nav>

        {/* right side */}
        <div className="ml-auto flex items-center gap-2 text-sm">
          {signedIn ? (
            <div ref={accountRef} className="relative hidden md:block">
              <button onClick={() => setAccount(!account)} aria-expanded={account} className="flex items-center gap-2 rounded-lg px-2 py-1.5 text-slate-300 hover:bg-white/5 hover:text-white">
                <span className="grid h-8 w-8 place-items-center rounded-full bg-gradient-to-br from-violet-500 to-sky-500 text-xs font-bold text-white">{(name || "U").slice(0, 1).toUpperCase()}</span>
                <span className="hidden max-w-28 truncate xl:inline">{name}</span><Chevron open={account} />
              </button>
              {account && (
                <div className="absolute right-0 top-full mt-2 w-52 rounded-xl border border-white/10 bg-slate-900 p-1.5 shadow-xl">
                  <Link href="/dashboard" onClick={close} className="block rounded-lg px-3 py-2 hover:bg-white/5">Dashboard</Link>
                  <Link href="/projects/new" onClick={close} className="block rounded-lg px-3 py-2 hover:bg-white/5">New project</Link>
                  <Link href="/reports" onClick={close} className="block rounded-lg px-3 py-2 hover:bg-white/5">Reports</Link>
                  <button onClick={signOut} className="block w-full rounded-lg px-3 py-2 text-left text-slate-400 hover:bg-white/5 hover:text-white">Sign out</button>
                </div>
              )}
            </div>
          ) : (
            <>
              <Link href="/login" className="hidden rounded-lg px-3 py-2 font-medium text-slate-300 hover:text-white md:inline-block">Log in</Link>
              <Link href="/register" className="hidden rounded-lg border border-white/20 px-3 py-2 font-medium text-white hover:border-white/40 xl:inline-block">Sign up</Link>
            </>
          )}
          <Link href={cta.href} onClick={close} className="hidden items-center gap-1.5 rounded-lg bg-gradient-to-r from-violet-500 to-sky-500 px-4 py-2 font-semibold text-white shadow-[0_0_22px_-4px_rgba(139,92,246,0.85)] transition hover:brightness-110 sm:inline-flex">
            {cta.label}<svg viewBox="0 0 20 20" className="h-4 w-4" fill="none" stroke="currentColor" strokeWidth="2"><path d="M4 10h11M11 5l5 5-5 5" /></svg>
          </Link>
          <button className="rounded-lg p-2 text-slate-300 hover:bg-white/5 lg:hidden" onClick={() => setDrawer(!drawer)} aria-label="Open menu" aria-expanded={drawer}>
            <svg viewBox="0 0 24 24" className="h-6 w-6" fill="none" stroke="currentColor" strokeWidth="1.8" aria-hidden>
              {drawer ? <path d="M6 6l12 12M18 6 6 18" /> : <path d="M4 7h16M4 12h16M4 17h16" />}
            </svg>
          </button>
        </div>
      </div>

    </header>
      {/* tablet / mobile drawer */}
      {drawer && (
        <div className="fixed inset-0 top-16 z-50 text-slate-200 lg:hidden">
          <button className="absolute inset-0 bg-black/50" aria-label="Close menu" onClick={() => setDrawer(false)} />
          <nav className="absolute right-0 top-0 flex h-full w-full max-w-sm flex-col overflow-y-auto border-l border-white/10 bg-slate-950 px-4 pb-6 pt-3 text-sm" aria-label="Mobile">
            {signedIn && name && <p className="mb-2 flex items-center gap-2 px-3 py-2 text-slate-300"><span className="grid h-8 w-8 place-items-center rounded-full bg-gradient-to-br from-violet-500 to-sky-500 text-xs font-bold text-white">{name.slice(0, 1).toUpperCase()}</span>{name}</p>}
            {NAV.map((n) => n.href === "TOOLS" ? (
              <div key="tools">
                <button onClick={() => setToolsOpen(!toolsOpen)} aria-expanded={toolsOpen} className={`flex w-full items-center justify-between rounded-lg px-3 py-2.5 text-base hover:bg-white/5 ${active("TOOLS") ? "text-white" : "text-slate-300"}`}>SEO Tools <Chevron open={toolsOpen} /></button>
                {toolsOpen && <div className="mb-2 ml-3 border-l border-white/10 pl-2">
                  {TOOL_GROUPS.map((g) => <div key={g} className="mt-2">
                    <p className="px-3 text-[10px] font-bold tracking-widest text-slate-500 uppercase">{g}</p>
                    {TOOLS.filter((t) => t.group === g).map((t) => <Link key={t.name} href={t.href ?? "/tools"} onClick={close} className="block rounded-lg px-3 py-1.5 text-slate-300 hover:bg-white/5 hover:text-white">{t.name}</Link>)}
                  </div>)}
                  <Link href="/tools" onClick={close} className="mt-2 block px-3 py-1.5 text-sky-300">All tools →</Link>
                </div>}
              </div>
            ) : (
              <Link key={n.href} href={n.href} onClick={close} className={`rounded-lg px-3 py-2.5 text-base hover:bg-white/5 ${active(n.href) ? "bg-white/5 text-white" : "text-slate-300"}`}>{n.label}</Link>
            ))}
            <div className="mt-auto grid gap-2 border-t border-white/10 pt-4">
              <Link href={cta.href} onClick={close} className="rounded-lg bg-gradient-to-r from-violet-500 to-sky-500 px-4 py-2.5 text-center font-semibold text-white">{cta.label}</Link>
              {signedIn ? <button onClick={signOut} className="rounded-lg border border-white/15 px-4 py-2.5">Sign out</button> : (
                <div className="grid grid-cols-2 gap-2">
                  <Link href="/login" onClick={close} className="rounded-lg border border-white/15 px-4 py-2.5 text-center">Log in</Link>
                  <Link href="/register" onClick={close} className="rounded-lg border border-white/15 px-4 py-2.5 text-center">Sign up</Link>
                </div>)}
            </div>
          </nav>
        </div>
      )}
    </>
  );
}
