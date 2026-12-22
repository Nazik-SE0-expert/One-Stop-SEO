import { isDataMutation, mutationFinished, mutationStarted } from "./sync";

// Same origin by default: next.config.ts passes /api/* to the backend, so any device that can open the site can use it.
export const API_URL = process.env.NEXT_PUBLIC_API_URL ?? "";

export type Project = {
  id: number;
  project_name: string;
  business_name: string;
  niche: string;
  target_country: string;
  main_keyword: string;
  services: string[];
  audience: string;
  description: string;
  website_url: string;
  created_at: string;
};

export type Task = {
  id: number;
  project_id: number;
  parent_id: number | null;
  task_type: string;
  agent_name: string;
  status: "queued" | "running" | "awaiting_approval" | "completed" | "failed";
  input: Record<string, unknown>;
  error: string;
  created_at: string;
  started_at: string | null;
  finished_at: string | null;
  /** what a running workflow is doing right now, as its agent reports it (null when not running) */
  live?: { stage: string; done: number; total: number; step?: string; plan?: { key: string; label: string }[] } | null;
};

export type Approval = {
  id: number;
  task_id: number;
  action_type: string;
  target: string;
  field: string;
  current_value: string;
  proposed_value: string;
  reason: string;
  payload: Record<string, unknown>;
  decision: "pending" | "approved" | "rejected";
  decision_date: string | null;
  execution_status: string;
  execution_detail: string;
};

export type AgentResult<T = Record<string, unknown>> = {
  id: number;
  task_id: number;
  agent_name: string;
  result_type: string;
  data_label: string;
  source: string;
  output: T;
  created_at: string;
};

export type SystemStatus = {
  llm: { enabled: boolean; model: string };
  seo_provider: { enabled: boolean; name: string };
  email_sending: { enabled: boolean };
  whatsapp_sending: { enabled: boolean; note: string };
  cms_publishing: { enabled: boolean; note: string };
  workflows: Record<string, string>;
};

export function getToken(): string | null {
  return typeof window === "undefined" ? null : localStorage.getItem("token");
}

export function setSession(token: string, user: { name: string; email: string }) {
  localStorage.setItem("token", token);
  localStorage.setItem("user", JSON.stringify(user));
}

export function clearSession() {
  localStorage.removeItem("token");
  localStorage.removeItem("user");
  localStorage.removeItem("org");
  localStorage.removeItem("project");
}

/** The workspace (organisation) the user is working in; none = their own first workspace. */
export function getOrg(): number | null {
  if (typeof window === "undefined") return null;
  const v = Number(localStorage.getItem("org"));
  return Number.isFinite(v) && v > 0 ? v : null;
}

export function setOrg(id: number | null) {
  if (id) localStorage.setItem("org", String(id));
  else localStorage.removeItem("org");
}

/** The project (site / client) module pages work on. Kept in the browser; the server creates one on first use. */
export function getActiveProject(): number | null {
  if (typeof window === "undefined") return null;
  const v = Number(localStorage.getItem("project"));
  return Number.isFinite(v) && v > 0 ? v : null;
}

export function setActiveProject(id: number | null) {
  if (id) localStorage.setItem("project", String(id));
  else localStorage.removeItem("project");
  if (typeof window !== "undefined") window.dispatchEvent(new Event("active-project"));
}

export type LibraryItem = {
  id: number; project_id: number; project_name: string; module: string; task_type: string; title: string; auto_title: boolean;
  target: string; location: string; status: string; error: string; kept: boolean; created_at: string; started_at: string | null;
  finished_at: string | null; updated_at: string; results: number; result_types: string[];
  progress: { stage: string; step: number; steps: number; updated_at: string; completed?: number; failed?: string[] } | null;
  live: { stage: string; done: number; total: number; at: string } | null;
};

export type Org = { id: number; name: string; role: "owner" | "admin" | "member" | "client_viewer"; members: number; projects: number; created_at: string };
export type Member = { user_id: number; name: string; email: string; role: Org["role"]; since: string };

export class ApiError extends Error {
  constructor(public status: number, message: string) {
    super(message);
  }
}

async function request(path: string, init: RequestInit = {}): Promise<Response> {
  const method = (init.method ?? "GET").toUpperCase();
  const tracked = typeof window !== "undefined" && isDataMutation(path, method);
  if (!tracked) return requestRaw(path, init);
  mutationStarted();
  try {
    const res = await requestRaw(path, init);
    mutationFinished(true, "", path, method);
    return res;
  } catch (e) {
    mutationFinished(false, e instanceof Error ? e.message : "Request failed", path, method);
    throw e;
  }
}

async function requestRaw(path: string, init: RequestInit = {}): Promise<Response> {
  const headers = new Headers(init.headers);
  const token = getToken();
  if (token) headers.set("Authorization", `Bearer ${token}`);
  const org = getOrg();
  if (org && !headers.has("X-Org-Id")) headers.set("X-Org-Id", String(org));
  if (init.body && typeof init.body === "string") headers.set("Content-Type", "application/json");
  const res = await fetch(`${API_URL}${path}`, { ...init, headers });
  if (res.status === 401 && typeof window !== "undefined" && !path.startsWith("/api/auth/")) {
    clearSession();
    window.location.href = "/login";
  }
  if (!res.ok) {
    let msg = res.statusText;
    try {
      const body = await res.json();
      msg = typeof body.detail === "string" ? body.detail : JSON.stringify(body.detail ?? body);
    } catch {}
    throw new ApiError(res.status, msg);
  }
  return res;
}

export const api = {
  get: async <T,>(path: string): Promise<T> => (await request(path)).json(),
  text: async (path: string): Promise<string> => (await request(path)).text(),
  blob: async (path: string): Promise<Blob> => (await request(path)).blob(),
  post: async <T,>(path: string, body?: unknown): Promise<T> => {
    const res = await request(path, { method: "POST", body: body === undefined ? undefined : JSON.stringify(body) });
    return res.status === 204 ? (undefined as T) : res.json();
  },
  put: async <T,>(path: string, body: unknown): Promise<T> =>
    (await request(path, { method: "PUT", body: JSON.stringify(body) })).json(),
  patch: async <T,>(path: string, body: unknown): Promise<T> =>
    (await request(path, { method: "PATCH", body: JSON.stringify(body) })).json(),
  del: async (path: string): Promise<void> => {
    await request(path, { method: "DELETE" });
  },
  upload: async <T,>(path: string, file: File): Promise<T> => {
    const form = new FormData();
    form.append("file", file);
    return (await request(path, { method: "POST", body: form })).json();
  },
  login: async (email: string, password: string) => {
    const form = new URLSearchParams({ username: email, password });
    return (await request("/api/auth/login", { method: "POST", body: form })).json();
  },
};

/** A keyword typed as a URL slug ("group-desert-safari-dubai") becomes words ("group desert safari dubai"). */
export function keywordFrom(text: string | null | undefined): string {
  const t = (text || "").trim();
  return /^[^\s]+[-_][^\s]+$/.test(t) ? t.replace(/[-_]+/g, " ") : t;
}
