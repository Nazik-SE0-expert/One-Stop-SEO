"use client";

import Link from "next/link";
import { type ReactNode } from "react";
import SiteFooter from "@/components/site/SiteFooter";
import { useSession } from "@/components/site/SiteHeader";
import Sidebar from "@/components/site/Sidebar";
import { AGENTS } from "@/components/site/agents";

/* ---------- colour themes (full class strings so Tailwind can see them) ---------- */
const THEMES = {
  green: {
    card: "border-emerald-400/60 shadow-[0_0_45px_-12px_rgba(52,211,153,0.75)]",
    icon: "border-emerald-400/50 bg-emerald-400/10 text-emerald-300",
    status: "text-emerald-400",
    bar: "bg-emerald-400 shadow-[0_0_10px_rgba(52,211,153,0.9)]",
    accent: "text-emerald-300",
  },
  yellow: {
    card: "border-yellow-300/60 shadow-[0_0_45px_-12px_rgba(253,224,71,0.7)]",
    icon: "border-yellow-300/50 bg-yellow-300/10 text-yellow-200",
    status: "text-yellow-300",
    bar: "bg-yellow-300 shadow-[0_0_10px_rgba(253,224,71,0.9)]",
    accent: "text-yellow-200",
  },
  blue: {
    card: "border-sky-400/60 shadow-[0_0_45px_-12px_rgba(56,189,248,0.75)]",
    icon: "border-sky-400/50 bg-sky-400/10 text-sky-300",
    status: "text-sky-400",
    bar: "bg-sky-400 shadow-[0_0_10px_rgba(56,189,248,0.9)]",
    accent: "text-sky-300",
  },
  orange: {
    card: "border-orange-400/60 shadow-[0_0_45px_-12px_rgba(251,146,60,0.75)]",
    icon: "border-orange-400/50 bg-orange-400/10 text-orange-300",
    status: "text-orange-400",
    bar: "bg-orange-400 shadow-[0_0_10px_rgba(251,146,60,0.9)]",
    accent: "text-orange-300",
  },
} as const;
type Theme = keyof typeof THEMES;

/* ---------- tiny inline icons ---------- */
const PATHS: Record<string, string> = {
  gear: "M12 15a3 3 0 1 0 0-6 3 3 0 0 0 0 6Zm7.4-3a7.4 7.4 0 0 0-.1-1.2l2-1.6-2-3.4-2.4 1a7.6 7.6 0 0 0-2-1.2L14.5 3h-5l-.4 2.6a7.6 7.6 0 0 0-2 1.2l-2.4-1-2 3.4 2 1.6a7.4 7.4 0 0 0 0 2.4l-2 1.6 2 3.4 2.4-1a7.6 7.6 0 0 0 2 1.2l.4 2.6h5l.4-2.6a7.6 7.6 0 0 0 2-1.2l2.4 1 2-3.4-2-1.6c.1-.4.1-.8.1-1.2Z",
  chart: "M12 3v9l7.8 4.5A9 9 0 1 1 12 3Zm2 0a9 9 0 0 1 7 13l-7-4Z",
  pen: "m4 20 4.5-1 10-10a2.1 2.1 0 0 0-3-3l-10 10L4 20Zm10-13 3 3",
  check: "M9 11.5 11.5 14 16 9.5M4 4h16v16H4z",
  robots: "M8 4h8M12 4v3M6 7h12v11H6zM9.5 12h.01M14.5 12h.01M9.5 15.5h5",
  link: "M10 14a4 4 0 0 0 5.7 0l3-3a4 4 0 0 0-5.7-5.7l-1 1M14 10a4 4 0 0 0-5.7 0l-3 3a4 4 0 0 0 5.7 5.7l1-1",
  globe: "M12 21a9 9 0 1 0 0-18 9 9 0 0 0 0 18Zm-9-9h18M12 3c2.5 2.5 3.5 5.5 3.5 9s-1 6.5-3.5 9c-2.5-2.5-3.5-5.5-3.5-9s1-6.5 3.5-9Z",
  doc: "M7 3h7l4 4v14H7zM14 3v4h4M10 12h5M10 16h5",
  grid: "M4 4h7v7H4zM13 4h7v7h-7zM4 13h7v7H4zM13 13h7v7h-7z",
  folder: "M3 6h6l2 2h10v11H3z",
  agents: "M12 7a2.5 2.5 0 1 0 0-5 2.5 2.5 0 0 0 0 5ZM5 21a2.5 2.5 0 1 0 0-5 2.5 2.5 0 0 0 0 5Zm14 0a2.5 2.5 0 1 0 0-5 2.5 2.5 0 0 0 0 5ZM12 7v4m0 0-6 5.5M12 11l6 5.5",
  shield: "M12 3 5 6v6c0 4.5 3 7.5 7 9 4-1.5 7-4.5 7-9V6z",
  tick: "m5 12 4.5 4.5L19 7",
};
function Icon({ name, className = "h-5 w-5" }: { name: string; className?: string }) {
  return (
    <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth={1.7} strokeLinecap="round"
      strokeLinejoin="round" className={className} aria-hidden>
      <path d={PATHS[name]} />
    </svg>
  );
}

/* ---------- agent card ---------- */
function AgentCard({ theme, icon, title, status, task, label, children }: {
  theme: Theme; icon: string; title: string; status: string; task: string; label: string; children: ReactNode;
}) {
  const t = THEMES[theme];
  return (
    <article className={`relative z-10 flex flex-col rounded-2xl border bg-slate-900/80 p-4 backdrop-blur ${t.card}`}>
      <header className="flex items-center gap-3">
        <span className={`grid h-10 w-10 place-items-center rounded-xl border ${t.icon}`}>
          <Icon name={icon} />
        </span>
        <div className="min-w-0 flex-1">
          <h3 className="truncate text-sm font-bold tracking-wide text-white uppercase">{title}</h3>
          <p className={`flex items-center gap-1.5 text-xs ${t.status}`}>
            <span className={`h-1.5 w-1.5 animate-pulse rounded-full ${t.bar}`} />
            {status}
          </p>
        </div>
        <span className="text-slate-500">•••</span>
      </header>

      <div className="mt-4 rounded-xl border border-white/10 bg-white/[0.03] px-3 py-2.5">
        <p className="text-xs font-semibold tracking-wider text-slate-200 uppercase">{task}</p>
        <div className="mt-2 h-1.5 overflow-hidden rounded-full bg-white/10">
          <div className={`anim-fill h-full rounded-full ${t.bar}`} />
        </div>
      </div>

      <div className="mt-3 flex flex-1 flex-col gap-3">{children}</div>

      <p className={`mt-3 border-t border-white/10 pt-2 text-[11px] ${t.accent}`}>{label}</p>
    </article>
  );
}

function Panel({ children, className = "" }: { children: ReactNode; className?: string }) {
  return <div className={`rounded-xl border border-white/10 bg-black/20 p-3 ${className}`}>{children}</div>;
}

/* ---------- glowing connectors between cards (desktop only) ---------- */
function Connector({ side, left, from, to }: { side: "top" | "bottom"; left: string; from: string; to: string }) {
  const top = side === "top";
  return (
    <div
      aria-hidden
      className={`pointer-events-none absolute hidden h-14 lg:block ${top ? "top-6 rounded-t-[28px] border-x-[3px] border-t-[3px]" : "bottom-6 rounded-b-[28px] border-x-[3px] border-b-[3px]"}`}
      style={{
        left,
        width: "calc(25% + 0.5rem)",
        borderLeftColor: from,
        borderRightColor: to,
        borderTopColor: top ? "#a78bfa" : "transparent",
        borderBottomColor: top ? "transparent" : "#a78bfa",
        filter: `drop-shadow(0 0 3px ${from}) drop-shadow(0 0 8px #a78bfa) drop-shadow(0 0 16px #8b5cf6)`,
      }}
    >
      {/* travelling data packet */}
      <span
        className={`anim-travel absolute h-2 w-2 -translate-x-1/2 rounded-sm bg-sky-300 shadow-[0_0_10px_#7dd3fc] ${top ? "-top-[5px]" : "-bottom-[5px]"}`}
      />
      {/* arrowhead into the next card */}
      <span
        className={`absolute -right-[7px] h-3 w-3 border-r-2 border-b-2 ${top ? "-bottom-1 rotate-45" : "-top-1 -rotate-[135deg]"}`}
        style={{ borderColor: to }}
      />
    </div>
  );
}

/* ---------- page ---------- */
export default function Home() {
  const { signedIn } = useSession();

  return (
    <div className="circuit-bg flex min-h-screen flex-col text-slate-200 lg:pl-64">
      <Sidebar />
      <main className="flex-1">
        {/* hero */}
        <section className="mx-auto max-w-4xl px-6 pt-16 pb-6 text-center">
          <p className="inline-flex items-center gap-2 rounded-full border border-violet-400/30 bg-violet-400/10 px-3 py-1 text-xs text-violet-200">
            <span className="h-1.5 w-1.5 rounded-full bg-violet-300" /> Human-supervised multi-agent AI
          </p>
          <h1 className="mt-5 text-4xl font-extrabold tracking-tight text-white sm:text-5xl">
            Build, optimise and market your website{" "}
            <span className="bg-gradient-to-r from-emerald-300 via-sky-300 to-violet-300 bg-clip-text text-transparent">
              with a team of AI agents
            </span>
          </h1>
          <p className="mx-auto mt-5 max-w-2xl text-slate-400">
            Specialist agents audit your site, research keywords and competitors, plan a roadmap and write content.
            You approve every change and every message before anything happens.
          </p>
          <div className="mt-8 flex justify-center gap-3">
            <Link href={signedIn ? "/projects/new" : "/register"} className="rounded-xl bg-gradient-to-r from-violet-500 to-sky-500 px-5 py-3 font-semibold text-white shadow-[0_0_30px_-6px_rgba(139,92,246,0.9)]">
              Start a project
            </Link>
            <a href="#pipeline" className="rounded-xl border border-white/15 px-5 py-3 font-semibold text-slate-200 hover:bg-white/5">
              See how it works
            </a>
          </div>
        </section>

        {/* pipeline */}
        <section id="pipeline" className="mx-auto max-w-7xl scroll-mt-24 px-6 pb-16">
          <p className="mb-2 text-center text-xs text-slate-500">Example workflow (illustration, not live data)</p>
          <div className="relative grid gap-8 sm:grid-cols-2 lg:grid-cols-4 lg:py-20">
            <Connector side="top" left="calc(12.5% - 0.75rem)" from="#34d399" to="#fde047" />
            <Connector side="bottom" left="calc(37.5% - 0.25rem)" from="#fde047" to="#38bdf8" />
            <Connector side="top" left="calc(62.5% + 0.25rem)" from="#38bdf8" to="#fb923c" />

            <AgentCard theme="green" icon="gear" title="Research agents" status="Crawling" task="Auditing site"
              label="Labelled: Measured">
              <Panel>
                <div className="grid grid-cols-4 gap-2">
                  {["robots", "link", "globe", "doc"].map((n, i) => (
                    <span key={n} className={`grid aspect-square place-items-center rounded-lg border ${i === 0 ? "border-emerald-400/60 bg-emerald-400/10 text-emerald-300 shadow-[0_0_12px_-2px_rgba(52,211,153,0.8)]" : "border-white/10 text-slate-400"}`}>
                      <Icon name={n} />
                    </span>
                  ))}
                </div>
                <p className="mt-3 text-sm text-slate-300">Reads robots.txt and the sitemap, follows internal links and runs 66 checks.</p>
              </Panel>
              <Panel className="text-xs">
                {[["robots.txt", "allowed"], ["Pages crawled", "same site only"], ["Issues", "with evidence"]].map(([a, b], i) => (
                  <div key={a} className="flex items-center gap-2 py-1">
                    <Icon name="doc" className={`h-4 w-4 ${i === 0 ? "text-emerald-300" : "text-slate-500"}`} />
                    <span className="text-slate-200">{a}</span>
                    <span className="ml-auto text-slate-500">{b}</span>
                  </div>
                ))}
              </Panel>
            </AgentCard>

            <AgentCard theme="yellow" icon="chart" title="Strategy agent" status="Planning" task="Building roadmap"
              label="Labelled: AI-generated (rule-based fallback)">
              <Panel>
                <p className="text-xs font-semibold text-slate-200">Keyword clusters</p>
                {[["emergency plumber", "transactional"], ["boiler repair cost", "commercial"], ["how to fix a leak", "informational"]].map(([k, intent]) => (
                  <div key={k} className="mt-2 flex items-center justify-between gap-2 text-xs">
                    <span className="truncate text-slate-300">{k}</span>
                    <span className="shrink-0 rounded-full bg-yellow-300/15 px-2 py-0.5 text-[10px] text-yellow-200">{intent}</span>
                  </div>
                ))}
              </Panel>
              <Panel>
                <p className="text-xs font-semibold text-slate-200">30 / 60 / 90-day plan</p>
                <div className="mt-2 grid grid-cols-3 gap-2 text-[11px]">
                  {[["30", ["Fix missing H1s", "Rewrite titles"]], ["60", ["Service pages", "FAQ content"]], ["90", ["Local listings", "Link outreach"]]].map(([d, items]) => (
                    <div key={d as string}>
                      <p className="mb-1 font-bold text-yellow-300">Day {d as string}</p>
                      {(items as string[]).map((x) => (
                        <p key={x} className="mb-1 rounded bg-white/5 px-1.5 py-1 text-slate-300">{x}</p>
                      ))}
                    </div>
                  ))}
                </div>
              </Panel>
            </AgentCard>

            <AgentCard theme="blue" icon="pen" title="Content agent" status="Composing" task="Drafting page"
              label="Labelled: AI-generated, needs your review">
              <Panel className="flex flex-1 flex-col">
                <div className="flex items-center justify-between border-b border-white/10 pb-2 text-xs text-slate-400">
                  <span>Page draft</span><span>v2</span>
                </div>
                <dl className="mt-2 space-y-1.5 text-xs">
                  {[["Title", "Emergency Plumber | 24/7 Call-Out"], ["Meta", "Fast, local plumbing repairs…"], ["H1", "Emergency plumbing, day or night"]].map(([k, v]) => (
                    <div key={k} className="flex gap-2">
                      <dt className="w-10 shrink-0 text-sky-300">{k}</dt>
                      <dd className="truncate text-slate-300">{v}</dd>
                    </div>
                  ))}
                </dl>
                <p className="mt-3 text-sm leading-relaxed text-slate-300">
                  Burst pipe or no hot water? Our engineers cover the whole city and only use the
                  services and facts you supplied in your project
                  <span className="anim-caret ml-0.5 inline-block h-4 w-0.5 translate-y-0.5 bg-sky-300" />
                </p>
              </Panel>
            </AgentCard>

            <AgentCard theme="orange" icon="check" title="Human approval" status="Awaiting you" task="Reviewing change"
              label="Nothing is published or sent until you approve">
              <Panel className="text-xs">
                <p className="font-semibold text-slate-200">Meta description</p>
                <p className="mt-2 text-slate-500">Current</p>
                <p className="text-rose-300/80 line-through">(missing)</p>
                <p className="mt-1.5 text-slate-500">Proposed</p>
                <p className="text-orange-200">Fast, local plumbing repairs…</p>
              </Panel>
              <Panel className="text-xs">
                {["Backup saved", "Change validated", "Rollback available"].map((x) => (
                  <p key={x} className="flex items-center justify-between py-0.5 text-slate-300">
                    {x}<Icon name="tick" className="h-4 w-4 text-emerald-400" />
                  </p>
                ))}
              </Panel>
              <div className="grid gap-2 text-xs font-semibold">
                <span className="flex items-center gap-2 rounded-lg border border-emerald-400/40 bg-emerald-400/15 px-3 py-2 text-emerald-200">
                  <Icon name="tick" className="h-4 w-4" /> Approve
                </span>
                <span className="flex items-center gap-2 rounded-lg border border-orange-400/40 bg-orange-400/10 px-3 py-2 text-orange-200">
                  <span className="h-3 w-3 rounded-full border-2 border-orange-300" /> Edit or reject
                </span>
              </div>
            </AgentCard>
          </div>
        </section>

        {/* agents + safeguards */}
        <section id="agents" className="mx-auto max-w-7xl scroll-mt-24 px-6 pb-12">
          <h2 className="text-center text-2xl font-bold text-white">One orchestrator, {AGENTS.length - 1} specialist agents</h2>
          <div id="agent-orchestrator" className="mx-auto mt-6 max-w-3xl scroll-mt-24 rounded-2xl border border-violet-400/40 bg-violet-500/10 p-5 text-center shadow-[0_0_40px_-12px_rgba(139,92,246,0.8)] target:ring-2 target:ring-violet-400">
            <p className="text-sm font-bold tracking-widest text-violet-200 uppercase">Main AI Orchestrator</p>
            <p className="mt-1 text-sm text-slate-300">Understands your request in plain words, picks the agents, runs them in order and waits for your approval.</p>
          </div>
          <div className="mt-4 grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
            {AGENTS.filter((a) => a.slug !== "orchestrator").map((a) => (
              <div key={a.slug} id={`agent-${a.slug}`}
                className="scroll-mt-24 rounded-xl border border-white/10 bg-slate-900/60 p-4 transition target:border-violet-400/70 target:shadow-[0_0_30px_-8px_rgba(139,92,246,0.9)]">
                <p className={`text-sm font-semibold ${a.color}`}>{a.name}</p>
                <p className="mt-1 text-xs text-slate-400">{a.short}</p>
                <p className="mt-2 text-[11px] text-slate-500">{a.group} · results in the {a.tab} tab</p>
              </div>
            ))}
          </div>
        </section>

        <section id="safeguards" className="mx-auto grid max-w-7xl scroll-mt-24 gap-4 px-6 pb-16 md:grid-cols-3">
          {[
            ["shield", "You approve everything", "Agents only propose. Changes to your site and every campaign wait for your approval, with a backup and rollback."],
            ["doc", "Every number has a source", "Results are labelled Measured, Provider or AI-generated. If a metric isn't available, it says so instead of guessing."],
            ["agents", "Consent-first marketing", "Email and WhatsApp campaigns only reach contacts who opted in, and unsubscribes are respected at send time."],
          ].map(([icon, title, text]) => (
            <div key={title} className="rounded-2xl border border-white/10 bg-slate-900/60 p-5">
              <span className="grid h-10 w-10 place-items-center rounded-xl border border-violet-400/40 bg-violet-400/10 text-violet-300">
                <Icon name={icon} />
              </span>
              <h3 className="mt-3 font-semibold text-white">{title}</h3>
              <p className="mt-1 text-sm text-slate-400">{text}</p>
            </div>
          ))}
        </section>
      </main>

      <SiteFooter />
    </div>
  );
}
