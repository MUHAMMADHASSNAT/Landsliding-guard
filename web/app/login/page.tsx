"use client";
import { useRouter } from "next/navigation";
import { useState } from "react";
import { api, setSession, type User } from "@/lib/api";
import { usePrefs } from "@/lib/prefs";

export default function LoginPage() {
  const { t } = usePrefs();
  const router = useRouter();
  const [mode, setMode] = useState<"login" | "register">("login");
  const [email, setEmail] = useState("");
  const [name, setName] = useState("");
  const [password, setPassword] = useState("");
  const [err, setErr] = useState<string | null>(null);

  const submit = async (e: React.FormEvent) => {
    e.preventDefault();
    setErr(null);
    try {
      const body = mode === "login" ? { email, password } : { email, password, name };
      const r = await api<{ token: string; user: User }>(`/api/auth/${mode}`, { method: "POST", body: JSON.stringify(body) });
      setSession(r.token, r.user);
      router.push(r.user.role === "admin" ? "/admin" : r.user.role === "labeller" ? "/label" : "/");
    } catch (e2) {
      setErr((e2 as Error).message);
    }
  };

  return (
    <form onSubmit={submit} className="card mx-auto mt-8 w-full max-w-sm space-y-3 text-sm">
      <h1 className="text-lg font-semibold">{mode === "login" ? t("login_title") : t("register_title")}</h1>
      <input className="input" type="email" required placeholder={t("email")} value={email} autoComplete="username"
        onChange={(e) => setEmail(e.target.value)} />
      {mode === "register" && (
        <input className="input" required minLength={2} placeholder={t("name")} value={name} onChange={(e) => setName(e.target.value)} />
      )}
      <input className="input" type="password" required minLength={mode === "register" ? 10 : 1} placeholder={t("password")}
        value={password} autoComplete={mode === "login" ? "current-password" : "new-password"}
        onChange={(e) => setPassword(e.target.value)} />
      <button className="btn-primary w-full">{mode === "login" ? t("login") : t("register")}</button>
      {err && <div className="text-red-700">{err}</div>}
      <button type="button" className="text-xs underline" onClick={() => setMode(mode === "login" ? "register" : "login")}>
        {mode === "login" ? t("register_title") : t("login_title")}
      </button>
    </form>
  );
}
