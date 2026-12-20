"use client";

import { usePathname } from "next/navigation";
import { useEffect, useRef, useSyncExternalStore } from "react";
import { api, getActiveProject, getToken } from "@/lib/api";
import { DATA_EVENT, getSyncState, serverChanged, subscribeSyncState } from "@/lib/sync";

/**
 * Invisible helpers mounted once in the app shell (no visual change):
 * 1. Server-change watcher: while the page is visible, asks the backend for a cheap change stamp every 8 s; when it
 *    changes (an audit or campaign finished, a WhatsApp reply arrived, a teammate edited data) every open view reloads.
 * 2. Form memory: whatever you type in a section's fields is kept for this browser session, so switching sections
 *    and coming back does not lose unfinished work. Passwords, tokens and file fields are never stored.
 */
export default function LiveSync() {
  const path = usePathname() ?? "";
  useServerWatcher();
  useFormMemory(path);
  return null;
}

function useServerWatcher() {
  const last = useRef<string | null>(null);
  useEffect(() => {
    let stop = false;
    const tick = async () => {
      if (stop || document.visibilityState !== "visible" || !getToken()) return;
      const pid = getActiveProject();
      try {
        const { stamp } = await api.get<{ stamp: string }>(`/api/sync/stamp${pid ? `?project_id=${pid}` : ""}`);
        if (last.current !== null && stamp !== last.current) serverChanged();
        last.current = stamp;
      } catch { /* offline: the footer already says so */ }
    };
    const onProject = () => { last.current = null; tick(); };
    Promise.resolve().then(tick);
    const t = setInterval(tick, 8000);
    window.addEventListener("active-project", onProject);
    return () => { stop = true; clearInterval(t); window.removeEventListener("active-project", onProject); };
  }, []);
}

type Field = HTMLInputElement | HTMLTextAreaElement | HTMLSelectElement;
const SKIP_TYPES = new Set(["password", "file", "hidden", "submit", "button", "checkbox", "radio", "range", "color"]);
const SECRET = /token|secret|password|api[\s_-]?key|otp|pin\b/i;

function fieldKey(el: Field, index: number): string | null {
  if (el instanceof HTMLInputElement && SKIP_TYPES.has(el.type)) return null;
  if (el.autocomplete === "off" && el instanceof HTMLInputElement && el.type === "password") return null;
  const label = el.getAttribute("aria-label") || el.getAttribute("name") || el.getAttribute("placeholder") || el.id || "";
  if (SECRET.test(label) || el.closest("[data-no-memory]")) return null;
  return `${el.tagName}:${label || `#${index}`}`;
}

function setNative(el: Field, value: string) {
  const proto = el instanceof HTMLTextAreaElement ? HTMLTextAreaElement.prototype
    : el instanceof HTMLSelectElement ? HTMLSelectElement.prototype : HTMLInputElement.prototype;
  Object.getOwnPropertyDescriptor(proto, "value")?.set?.call(el, value);
  el.dispatchEvent(new Event(el instanceof HTMLSelectElement ? "change" : "input", { bubbles: true }));
}

function useFormMemory(path: string) {
  useEffect(() => {
    if (!path || path.startsWith("/login") || path.startsWith("/register")) return;
    const store = `form-memory:${path}${location.search}`;
    let saved: Record<string, string> = {};
    try { saved = JSON.parse(sessionStorage.getItem(store) || "{}"); } catch { saved = {}; }
    const restored = new WeakSet<Element>();
    const touched = new WeakSet<Element>();
    const fields = () => [...document.querySelectorAll<Field>("main input, main textarea, main select")];

    const restore = () => {
      fields().forEach((el, i) => {
        if (restored.has(el) || touched.has(el)) return;
        const k = fieldKey(el, i);
        if (!k) return;
        restored.add(el);
        const v = saved[k];
        if (v !== undefined && v !== el.value) {
          if (el instanceof HTMLSelectElement && ![...el.options].some((o) => o.value === v)) return;
          setNative(el, v);
        }
      });
    };
    const onInput = (e: Event) => {
      const el = e.target as Field;
      if (!el.closest || !el.closest("main")) return;
      touched.add(el);
      const k = fieldKey(el, fields().indexOf(el));
      if (!k) return;
      if (el.value === "") delete saved[k]; else saved[k] = el.value.slice(0, 5000);
      try { sessionStorage.setItem(store, JSON.stringify(saved)); } catch { /* storage full: skip */ }
    };
    // After you save / submit something here, keep only what is still in the fields (a submitted form that the
    // section cleared must not come back on the next visit).
    let snapT: ReturnType<typeof setTimeout> | null = null;
    const onSaved = (e: Event) => {
      const d = (e as CustomEvent).detail || {};
      if (d.server || d.remote) return;
      if (snapT) clearTimeout(snapT);
      snapT = setTimeout(() => {
        const next: Record<string, string> = {};
        fields().forEach((el, i) => { const k = fieldKey(el, i); if (k && el.value) next[k] = el.value.slice(0, 5000); });
        saved = next;
        try { sessionStorage.setItem(store, JSON.stringify(saved)); } catch { /* skip */ }
      }, 600);
    };
    window.addEventListener(DATA_EVENT, onSaved);
    const obs = new MutationObserver(() => restore());
    obs.observe(document.body, { childList: true, subtree: true });
    Promise.resolve().then(restore);
    document.addEventListener("input", onInput, true);
    document.addEventListener("change", onInput, true);
    return () => {
      obs.disconnect(); if (snapT) clearTimeout(snapT); window.removeEventListener(DATA_EVENT, onSaved);
      document.removeEventListener("input", onInput, true); document.removeEventListener("change", onInput, true);
    };
  }, [path]);
}

/** Footer item: Saving… / Up to date / last error. */
export function SyncIndicator() {
  const s = useSyncExternalStore(subscribeSyncState, getSyncState, getSyncState);
  const at = (t: number) => new Date(t).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit", second: "2-digit" });
  const [dot, text] = s.pending > 0 ? ["bg-sky-400 animate-pulse", "Sync: saving…"]
    : s.lastError ? ["bg-red-500", `Sync: last change failed (${s.lastError.slice(0, 60)})`]
    : ["bg-emerald-400 shadow-[0_0_8px_#34d399]", `Sync: live${s.lastSaved || s.lastServerChange ? ` · updated ${at(Math.max(s.lastSaved ?? 0, s.lastServerChange ?? 0))}` : ""}`];
  return <span className="flex items-center gap-1.5" title="Changes in any section refresh the others automatically"><span className={`h-2 w-2 rounded-full ${dot}`} />{text}</span>;
}
