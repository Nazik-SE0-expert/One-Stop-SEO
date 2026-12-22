"use client";

/** "Show technical details": APIs, data services, methods and system status. Off by default; elements with the
 * `tech` class are hidden by CSS until it is turned on (Settings). Stored per browser. */
const KEY = "show-tech";

export function techShown(): boolean {
  try { return localStorage.getItem(KEY) === "1"; } catch { return false; }
}

export function setTechShown(on: boolean): void {
  try { if (on) localStorage.setItem(KEY, "1"); else localStorage.removeItem(KEY); } catch { /* private mode */ }
  document.documentElement.classList.toggle("show-tech", on);
}
