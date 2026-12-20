/**
 * Live data sync between sections (Sheetgo-style): one change anywhere refreshes every open view that shows data.
 *
 * - Every successful create / edit / delete through `api` announces a change (this tab + other tabs of the app).
 * - Background work on the server (audits, campaigns, agents, WhatsApp replies) is noticed by a cheap "change stamp"
 *   poll while the page is visible; a new stamp is announced the same way.
 * - Views built on `useData` (and Client Hunter's loader) reload when a change is announced, and when the tab gets
 *   focus again. The footer shows the sync state: saving, up to date, or the last error.
 */
export type SyncState = { pending: number; lastSaved: number | null; lastError: string; lastServerChange: number | null };

let state: SyncState = { pending: 0, lastSaved: null, lastError: "", lastServerChange: null };
const listeners = new Set<() => void>();
const EVENT = "onestop-data-changed";
let channel: BroadcastChannel | null = null;

function bc(): BroadcastChannel | null {
  if (typeof window === "undefined" || typeof BroadcastChannel === "undefined") return null;
  if (!channel) {
    channel = new BroadcastChannel("onestop-sync");
    channel.onmessage = (e) => window.dispatchEvent(new CustomEvent(EVENT, { detail: { ...e.data, remote: true } }));
  }
  return channel;
}

function emitState() {
  listeners.forEach((l) => l());
}

export function getSyncState(): SyncState {
  return state;
}

export function subscribeSyncState(fn: () => void): () => void {
  listeners.add(fn);
  return () => listeners.delete(fn);
}

/** Tell every open view (this tab and other tabs) that data changed. */
export function announceChange(detail: { path?: string; method?: string; server?: boolean } = {}) {
  if (typeof window === "undefined") return;
  window.dispatchEvent(new CustomEvent(EVENT, { detail }));
  if (!detail.server) bc()?.postMessage(detail);
}

/** Run `fn` (debounced) whenever data changes anywhere, or the tab becomes visible again. */
export function onDataChange(fn: () => void, debounceMs = 350): () => void {
  if (typeof window === "undefined") return () => {};
  bc();
  let t: ReturnType<typeof setTimeout> | null = null;
  const fire = () => {
    if (t) clearTimeout(t);
    t = setTimeout(fn, debounceMs);
  };
  const vis = () => { if (document.visibilityState === "visible") fire(); };
  window.addEventListener(EVENT, fire);
  document.addEventListener("visibilitychange", vis);
  return () => {
    if (t) clearTimeout(t);
    window.removeEventListener(EVENT, fire);
    document.removeEventListener("visibilitychange", vis);
  };
}

function set(patch: Partial<SyncState>) {
  state = { ...state, ...patch };  // a new snapshot, so subscribed views re-render
  emitState();
}

export function mutationStarted() {
  set({ pending: state.pending + 1 });
}

export function mutationFinished(ok: boolean, error = "", path = "", method = "") {
  if (ok) {
    set({ pending: Math.max(0, state.pending - 1), lastSaved: Date.now(), lastError: "" });
    announceChange({ path, method });
  } else {
    set({ pending: Math.max(0, state.pending - 1), lastError: error });
  }
}

export function serverChanged() {
  set({ lastServerChange: Date.now() });
  announceChange({ server: true });
}

export const DATA_EVENT = EVENT;

/** Mutations that are not data changes (log in, checks, previews) are not announced. */
export function isDataMutation(path: string, method: string): boolean {
  if (method === "GET" || method === "HEAD") return false;
  return !/^\/api\/auth\/|\/preview|\/check|\/test-connection|\/geocode|local-audit-areas/.test(path);
}
