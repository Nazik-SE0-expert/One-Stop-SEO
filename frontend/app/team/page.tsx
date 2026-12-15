"use client";

import { useState } from "react";
import { Member, Org, api, getOrg, setOrg } from "@/lib/api";
import { Button, Card, Empty, ErrorText, Field, Pill, Shell, inputCls } from "@/components/ui";
import { fmtDate, useData } from "@/components/tabs/common";

const ROLE_INFO: Record<Org["role"], string> = {
  owner: "Everything, including other owners",
  admin: "Projects and team members",
  member: "Works on projects (runs tools, writes content)",
  client_viewer: "Read-only: sees projects and reports, changes nothing",
};
const ROLES = Object.keys(ROLE_INFO) as Org["role"][];
const label = (r: string) => r.replace("_", " ");

function Members({ org, onChanged }: { org: Org; onChanged: () => void }) {
  const members = useData<Member[]>(`/api/orgs/${org.id}/members`);
  const manage = org.role === "owner" || org.role === "admin";
  const [email, setEmail] = useState("");
  const [role, setRole] = useState<Org["role"]>("member");
  const [msg, setMsg] = useState("");
  const [err, setErr] = useState("");

  const run = async (fn: () => Promise<unknown>, ok: string) => {
    setErr(""); setMsg("");
    try { await fn(); setMsg(ok); members.reload(); onChanged(); }
    catch (e) { setErr(e instanceof Error ? e.message : "Something went wrong"); }
  };

  return (
    <Card title={`Members of “${org.name}”`}>
      <ErrorText error={members.error || err} />
      {msg && <p className="mb-3 rounded-md bg-green-50 p-3 text-sm text-green-800">{msg}</p>}
      {!members.data ? <p className="text-sm text-slate-500">Loading…</p> : (
        <div className="overflow-x-auto">
          <table className="w-full text-sm">
            <thead><tr className="border-b text-left text-xs uppercase tracking-wide text-slate-500">
              <th className="py-2 pr-3">Name</th><th className="py-2 pr-3">Email</th><th className="py-2 pr-3">Role</th>
              <th className="py-2 pr-3">Member since</th>{manage && <th className="py-2" />}
            </tr></thead>
            <tbody>
              {members.data.map((m) => (
                <tr key={m.user_id} className="border-b last:border-0">
                  <td className="py-2 pr-3 font-medium text-slate-900">{m.name}</td>
                  <td className="py-2 pr-3 text-slate-600">{m.email}</td>
                  <td className="py-2 pr-3">
                    {manage ? (
                      <select aria-label={`Role of ${m.name}`} className="rounded-md border border-slate-300 px-2 py-1 text-sm" value={m.role}
                        onChange={(e) => run(() => api.patch(`/api/orgs/${org.id}/members/${m.user_id}`, { role: e.target.value }), `${m.name} is now ${label(e.target.value)}.`)}>
                        {ROLES.map((r) => <option key={r} value={r}>{label(r)}</option>)}
                      </select>
                    ) : <Pill value={label(m.role)} />}
                  </td>
                  <td className="py-2 pr-3 text-slate-500">{fmtDate(m.since)}</td>
                  {manage && (
                    <td className="py-2 text-right">
                      <Button variant="secondary" onClick={() => {
                        if (confirm(`Remove ${m.name} from ${org.name}? They lose access to its projects.`))
                          run(() => api.del(`/api/orgs/${org.id}/members/${m.user_id}`), `${m.name} was removed.`);
                      }}>Remove</Button>
                    </td>
                  )}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      {manage ? (
        <form className="mt-4 grid gap-3 border-t pt-4 sm:grid-cols-[1fr_200px_auto] sm:items-end"
          onSubmit={(e) => { e.preventDefault(); run(async () => { await api.post(`/api/orgs/${org.id}/members`, { email, role }); setEmail(""); }, `${email} was added as ${label(role)}.`); }}>
          <Field label="Add a member by email" hint="They need an account first (Register page). No email is sent.">
            <input className={inputCls} type="email" required value={email} onChange={(e) => setEmail(e.target.value)} placeholder="teammate@agency.com" />
          </Field>
          <Field label="Role" hint={ROLE_INFO[role]}>
            <select className={inputCls} value={role} onChange={(e) => setRole(e.target.value as Org["role"])}>
              {ROLES.map((r) => <option key={r} value={r}>{label(r)}</option>)}
            </select>
          </Field>
          <div className="pb-5"><Button type="submit" disabled={!email}>Add member</Button></div>
        </form>
      ) : <p className="mt-3 text-xs text-slate-500">Only owners and admins can change members.</p>}
    </Card>
  );
}

export default function TeamPage() {
  const orgs = useData<Org[]>("/api/orgs");
  const [chosen, setChosen] = useState<number | null>(() => getOrg());
  const [name, setName] = useState("");
  const [rename, setRename] = useState("");
  const [err, setErr] = useState("");

  const list = orgs.data ?? [];
  const active = list.find((o) => o.id === chosen) ?? list[0];
  const switchTo = (id: number) => { setOrg(id); setChosen(id); };

  const create = async () => {
    setErr("");
    try { const o = await api.post<Org>("/api/orgs", { name }); setName(""); switchTo(o.id); orgs.reload(); }
    catch (e) { setErr(e instanceof Error ? e.message : "Could not create the workspace"); }
  };
  const doRename = async () => {
    if (!active) return;
    setErr("");
    try { await api.patch(`/api/orgs/${active.id}`, { name: rename }); setRename(""); orgs.reload(); }
    catch (e) { setErr(e instanceof Error ? e.message : "Could not rename"); }
  };

  return (
    <Shell>
      <div className="mb-5">
        <h1 className="text-2xl font-bold text-slate-900">Team &amp; Workspaces</h1>
        <p className="text-sm text-slate-600">A workspace holds projects. Add teammates or clients and choose what each person may do. Projects of one workspace are never visible to another.</p>
      </div>
      <ErrorText error={orgs.error || err} />
      {!orgs.data ? <p className="text-sm text-slate-500">Loading…</p> : (
        <div className="space-y-5">
          <Card title="Your workspaces">
            {!list.length ? <Empty>No workspace yet. Create one below.</Empty> : (
              <ul className="divide-y">
                {list.map((o) => (
                  <li key={o.id} className="flex flex-wrap items-center justify-between gap-3 py-2.5">
                    <div>
                      <div className="font-medium text-slate-900">{o.name} {active?.id === o.id && <span className="ml-1 rounded bg-blue-50 px-1.5 py-0.5 text-xs font-semibold text-blue-700">Active</span>}</div>
                      <div className="text-xs text-slate-500">You are {label(o.role)} · {o.projects} project{o.projects === 1 ? "" : "s"} · {o.members} member{o.members === 1 ? "" : "s"}</div>
                    </div>
                    {active?.id !== o.id && <Button variant="secondary" onClick={() => switchTo(o.id)}>Switch to this workspace</Button>}
                  </li>
                ))}
              </ul>
            )}
            <p className="mt-2 text-xs text-slate-500">The Dashboard and project lists show the active workspace.</p>
            <div className="mt-4 grid gap-3 border-t pt-4 sm:grid-cols-2">
              <div className="flex items-end gap-2">
                <Field label="New workspace (e.g. a client or your agency)"><input className={inputCls} value={name} onChange={(e) => setName(e.target.value)} placeholder="Acme Agency" /></Field>
                <div className="pb-0.5"><Button onClick={create} disabled={name.trim().length < 2}>Create</Button></div>
              </div>
              {active && (active.role === "owner" || active.role === "admin") && (
                <div className="flex items-end gap-2">
                  <Field label={`Rename “${active.name}”`}><input className={inputCls} value={rename} onChange={(e) => setRename(e.target.value)} placeholder="New name" /></Field>
                  <div className="pb-0.5"><Button variant="secondary" onClick={doRename} disabled={rename.trim().length < 2}>Rename</Button></div>
                </div>
              )}
            </div>
          </Card>
          {active && <Members key={active.id} org={active} onChanged={orgs.reload} />}
          <Card title="What each role can do">
            <ul className="grid gap-2 text-sm sm:grid-cols-2">
              {ROLES.map((r) => <li key={r}><span className="font-semibold capitalize text-slate-900">{label(r)}:</span> <span className="text-slate-600">{ROLE_INFO[r]}</span></li>)}
            </ul>
          </Card>
        </div>
      )}
    </Shell>
  );
}
