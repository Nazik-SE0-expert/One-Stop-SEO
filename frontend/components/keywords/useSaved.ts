"use client";

import { useCallback, useEffect, useState } from "react";
import { api } from "@/lib/api";
import { KwRow, kdOf } from "./types";

export type Saved = {
  id: number; keyword: string; volume: number | null; difficulty: number | null; intent: string; opportunity: number | null;
  target_url: string; note: string; list_id: number | null; role: "" | "primary" | "secondary"; cpc: number | null;
  meta: Record<string, unknown> | null; added_at: string;
};
export type KList = { id: number | null; name: string; count: number; created_at: string | null };

const q = (listId: number | null) => (listId === null ? "" : `?list_id=${listId}`);

/** The project's keyword lists and the keywords of the open list (server-side, per project). */
export function useSaved(projectId: number) {
  const base = `/api/projects/${projectId}`;
  const [lists, setLists] = useState<KList[]>([]);
  const [listId, setListId] = useState<number | null>(null);
  const [items, setItems] = useState<Saved[]>([]);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  const loadLists = useCallback(() => api.get<KList[]>(`${base}/keyword-lists`).then(setLists).catch((e) => setError((e as Error).message)), [base]);
  const loadItems = useCallback((id: number | null) => api.get<Saved[]>(`${base}/saved-keywords${q(id)}`).then(setItems).catch((e) => setError((e as Error).message)), [base]);
  useEffect(() => {
    let live = true;
    (async () => {
      try {
        // keywords collected in this browser before lists existed are moved to the default list once
        const legacyKey = `kw-selected-${projectId}`;
        const legacy = JSON.parse(localStorage.getItem(legacyKey) ?? "[]") as { keyword: string }[];
        if (legacy.length) { await api.post(`${base}/saved-keywords`, legacy); localStorage.removeItem(legacyKey); }
        const [l, it] = await Promise.all([api.get<KList[]>(`${base}/keyword-lists`), api.get<Saved[]>(`${base}/saved-keywords`)]);
        if (live) { setLists(l); setItems(it); }
      } catch (e) { if (live) setError((e as Error).message); }
    })();
    return () => { live = false; };
  }, [base, projectId]);

  async function run<T>(f: () => Promise<T>): Promise<T | undefined> {
    setError(""); setBusy(true);
    try { return await f(); } catch (e) { setError((e as Error).message); return undefined; } finally { setBusy(false); }
  }
  const payload = (r: KwRow) => ({
    keyword: r.keyword, volume: r.volume, difficulty: kdOf(r).value, intent: r.intent, opportunity: r.opportunity, cpc: r.cpc,
    meta: r.meta ? { volume: r.meta.volume ?? null, difficulty: r.meta.difficulty ?? null, saved_from: "keyword research" } : null,
  });
  const find = (k: string) => items.find((x) => x.keyword.toLowerCase() === k.toLowerCase());

  return {
    lists, listId, items, error, busy, has: (k: string) => Boolean(find(k)),
    openList: (id: number | null) => { setListId(id); return loadItems(id); },
    /** Save rows to a list (default: the open one), optionally as primary / secondary keywords. */
    save: (rows: KwRow[], target: number | null = listId, role: "" | "primary" | "secondary" = "") => run(async () => {
      const list = await api.post<Saved[]>(`${base}/saved-keywords${q(target)}`, rows.map((r) => ({ ...payload(r), role })));
      if (target === listId) setItems(list);
      await loadLists();
    }),
    toggle: (r: KwRow) => run(async () => {
      const hit = find(r.keyword);
      if (hit) { await api.del(`${base}/saved-keywords/${hit.id}`); setItems((x) => x.filter((y) => y.id !== hit.id)); }
      else setItems(await api.post<Saved[]>(`${base}/saved-keywords${q(listId)}`, [payload(r)]));
      await loadLists();
    }),
    remove: (id: number) => run(async () => { await api.del(`${base}/saved-keywords/${id}`); setItems((x) => x.filter((y) => y.id !== id)); await loadLists(); }),
    patch: (id: number, body: Partial<{ target_url: string; note: string; role: string; list_id: number | null; move: boolean }>) => run(async () => {
      const k = await api.patch<Saved>(`${base}/saved-keywords/${id}`, body);
      setItems((x) => (body.move && k.list_id !== listId ? x.filter((y) => y.id !== id) : x.map((y) => (y.id === id ? k : y))));
      if (body.move) await loadLists();
    }),
    clear: () => run(async () => { await api.del(`${base}/saved-keywords${q(listId)}`); setItems([]); await loadLists(); }),
    createList: (name: string) => run(async () => { const l = await api.post<KList>(`${base}/keyword-lists`, { name }); await loadLists(); return l; }),
    renameList: (id: number, name: string) => run(async () => { await api.patch(`${base}/keyword-lists/${id}`, { name }); await loadLists(); }),
    deleteList: (id: number) => run(async () => {
      await api.del(`${base}/keyword-lists/${id}`); await loadLists();
      if (listId === id) { setListId(null); await loadItems(null); }
    }),
  };
}
export type SavedApi = ReturnType<typeof useSaved>;
