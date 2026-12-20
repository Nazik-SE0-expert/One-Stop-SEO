"use client";

import { useRouter } from "next/navigation";
import { ReactNode, useEffect } from "react";
import { getToken } from "@/lib/api";
import LiveSync from "./site/LiveSync";
import Sidebar from "./site/Sidebar";
import { StatusBar } from "./site/SiteFooter";

const LABELS: Record<string, { text: string; cls: string; title: string }> = {
  measured: { text: "Measured", cls: "bg-green-100 text-green-800", title: "Collected directly by the platform" },
  provider: { text: "Provider", cls: "bg-blue-100 text-blue-800", title: "Returned by an external data service" },
  ai: { text: "AI-generated", cls: "bg-purple-100 text-purple-800", title: "Written by an AI model from supplied data" },
  heuristic: { text: "Rule-based", cls: "bg-amber-100 text-amber-800", title: "Deterministic project heuristic" },
  user: { text: "User input", cls: "bg-gray-200 text-gray-700", title: "Entered by the user" },
};

export function DataLabel({ label }: { label: string }) {
  const l = LABELS[label] ?? { text: label, cls: "bg-gray-100 text-gray-700", title: "" };
  return (
    <span title={l.title} className={`inline-block rounded px-1.5 py-0.5 text-[11px] font-semibold whitespace-nowrap ${l.cls}`}>
      {l.text}
    </span>
  );
}

const STATUS: Record<string, string> = {
  queued: "bg-gray-100 text-gray-700",
  running: "bg-blue-100 text-blue-800",
  awaiting_approval: "bg-amber-100 text-amber-800",
  completed: "bg-green-100 text-green-800",
  failed: "bg-red-100 text-red-800",
  pending: "bg-amber-100 text-amber-800",
  approved: "bg-green-100 text-green-800",
  rejected: "bg-gray-200 text-gray-700",
  applied: "bg-green-100 text-green-800",
  rolled_back: "bg-gray-200 text-gray-700",
  manual_required: "bg-amber-100 text-amber-800",
  high: "bg-red-100 text-red-800",
  medium: "bg-amber-100 text-amber-800",
  low: "bg-gray-100 text-gray-700",
  pass: "bg-green-100 text-green-800",
  warn: "bg-amber-100 text-amber-800",
  fail: "bg-red-100 text-red-800",
  ok: "bg-green-100 text-green-800",
  error: "bg-red-100 text-red-800",
  not_configured: "bg-gray-100 text-gray-500",
  manual: "bg-blue-100 text-blue-800",
  present: "bg-green-100 text-green-800",
  "not triggered": "bg-gray-100 text-gray-600",
};

export function Pill({ value }: { value: string }) {
  if (!value) return null;
  return (
    <span className={`inline-block rounded-full px-2 py-0.5 text-xs font-medium whitespace-nowrap ${STATUS[value] ?? "bg-gray-100 text-gray-700"}`}>
      {value.replace(/_/g, " ")}
    </span>
  );
}

export function Card({ title, children, actions }: { title?: ReactNode; children: ReactNode; actions?: ReactNode }) {
  return (
    <section className="rounded-lg border border-slate-200 bg-white p-4 shadow-sm">
      {(title || actions) && (
        <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
          {title && <h2 className="text-base font-semibold text-slate-900">{title}</h2>}
          {actions && <div className="flex flex-wrap gap-2">{actions}</div>}
        </div>
      )}
      {children}
    </section>
  );
}

export function Button({
  children, onClick, disabled, variant = "primary", type = "button",
}: {
  children: ReactNode; onClick?: () => void; disabled?: boolean;
  variant?: "primary" | "secondary" | "danger"; type?: "button" | "submit";
}) {
  const cls = {
    primary: "bg-blue-700 text-white hover:bg-blue-800",
    secondary: "border border-slate-300 bg-white text-slate-800 hover:bg-slate-50",
    danger: "bg-red-600 text-white hover:bg-red-700",
  }[variant];
  return (
    <button type={type} onClick={onClick} disabled={disabled}
      className={`rounded-md px-3 py-1.5 text-sm font-medium disabled:cursor-not-allowed disabled:opacity-50 ${cls}`}>
      {children}
    </button>
  );
}

export function Field({ label, hint, children }: { label: string; hint?: string; children: ReactNode }) {
  return (
    <label className="block text-sm">
      <span className="mb-1 block font-medium text-slate-700">{label}</span>
      {children}
      {hint && <span className="mt-1 block text-xs text-slate-500">{hint}</span>}
    </label>
  );
}

export const inputCls =
  "w-full rounded-md border border-slate-300 px-3 py-2 text-sm focus:border-blue-600 focus:outline-none focus:ring-1 focus:ring-blue-600";

export function Empty({ children }: { children: ReactNode }) {
  return <p className="rounded-md bg-slate-50 p-4 text-sm text-slate-600">{children}</p>;
}

export function ErrorText({ error }: { error: string }) {
  if (!error) return null;
  return <p className="rounded-md bg-red-50 p-3 text-sm text-red-700">{error}</p>;
}

export function Shell({ children }: { children: ReactNode }) {
  const router = useRouter();
  useEffect(() => {
    if (!getToken()) router.replace("/login");
  }, [router]);
  return (
    <div className="relative flex min-h-screen flex-col bg-slate-50 lg:pl-64">
      <div className="app-bg" aria-hidden />
      <Sidebar />
      <LiveSync />
      <main className="anim-page relative z-10 mx-auto w-full max-w-7xl flex-1 px-4 pb-6 pt-16 sm:px-6 lg:pt-6">{children}</main>
      <footer className="relative z-10 border-t border-slate-200 bg-white px-4 py-3 sm:px-6"><StatusBar light /></footer>
    </div>
  );
}
