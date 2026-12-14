"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { FormEvent, useState } from "react";
import { api, setSession } from "@/lib/api";
import { Button, ErrorText, Field, inputCls } from "./ui";
import Sidebar from "./site/Sidebar";

export default function AuthForm({ mode }: { mode: "login" | "register" }) {
  const router = useRouter();
  const [name, setName] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  async function submit(e: FormEvent) {
    e.preventDefault();
    setError("");
    setBusy(true);
    try {
      const res = mode === "login"
        ? await api.login(email, password)
        : await api.post<{ access_token: string; user: { name: string; email: string } }>(
            "/api/auth/register", { name, email, password });
      setSession(res.access_token, res.user);
      window.dispatchEvent(new Event("storage")); // let the header update to the signed-in state
      router.push("/dashboard");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Something went wrong");
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="circuit-bg flex min-h-screen flex-col lg:pl-64">
      <Sidebar />
      <div className="flex flex-1 items-center justify-center px-4 py-16">
      <form onSubmit={submit} className="w-full max-w-sm space-y-4 rounded-lg bg-white p-6 shadow-[0_0_50px_-12px_rgba(139,92,246,0.7)]">
        <div>
          <h1 className="text-xl font-bold text-slate-900">One-Stop SEO</h1>
          <p className="text-sm text-slate-600">{mode === "login" ? "Sign in to your account" : "Create an account"}</p>
        </div>
        {mode === "register" && (
          <Field label="Name"><input className={inputCls} value={name} onChange={(e) => setName(e.target.value)} required /></Field>
        )}
        <Field label="Email"><input className={inputCls} type="email" value={email} onChange={(e) => setEmail(e.target.value)} required /></Field>
        <Field label="Password" hint={mode === "register" ? "At least 8 characters" : undefined}>
          <input className={inputCls} type="password" value={password} minLength={mode === "register" ? 8 : undefined}
            onChange={(e) => setPassword(e.target.value)} required />
        </Field>
        <ErrorText error={error} />
        <Button type="submit" disabled={busy}>{busy ? "Please wait..." : mode === "login" ? "Sign in" : "Create account"}</Button>
        <p className="text-sm text-slate-600">
          {mode === "login"
            ? <>No account? <Link className="text-blue-700 underline" href="/register">Register</Link></>
            : <>Already registered? <Link className="text-blue-700 underline" href="/login">Sign in</Link></>}
        </p>
      </form>
      </div>
    </div>
  );
}
