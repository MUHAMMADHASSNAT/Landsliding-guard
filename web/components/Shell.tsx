"use client";
import { useEffect, useState } from "react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { clearSession } from "@/lib/api";
import { usePrefs } from "@/lib/prefs";
import type { Key } from "@/lib/i18n";

const LINKS: { href: string; key: Key; roles?: string[] }[] = [
  { href: "/", key: "nav_map" },
  { href: "/route", key: "nav_route" },
  { href: "/report", key: "nav_report" },
  { href: "/alerts", key: "nav_alerts" },
  { href: "/label", key: "nav_label", roles: ["labeller", "admin"] },
  { href: "/admin", key: "nav_admin", roles: ["admin"] },
  { href: "/about", key: "nav_about" },
];

export default function Shell({ children }: { children: React.ReactNode }) {
  const { t, lang, setLang, lowBw, setLowBw, user } = usePrefs();
  const path = usePathname();
  const [tempDb, setTempDb] = useState(false);
  useEffect(() => {
    fetch("/api/status")
      .then((r) => (r.ok ? r.json() : null))
      .then((s) => setTempDb(Boolean(s?.temporary_database)))
      .catch(() => {});
  }, []);
  return (
    <div className="flex min-h-screen flex-col">
      <div role="note" className="bg-amber-100 px-3 py-1 text-center text-xs text-amber-900 border-b border-amber-300">
        {t("disclaimer")}
      </div>
      {tempDb && (
        <div role="alert" className="border-b border-red-300 bg-red-100 px-3 py-1 text-center text-xs font-semibold text-red-900">
          {t("temp_db")}
        </div>
      )}
      <header className="flex flex-wrap items-center gap-2 border-b border-slate-200 bg-white px-3 py-2">
        <Link href="/" className="me-2 font-semibold">
          {t("app")}
        </Link>
        <nav className="flex flex-wrap gap-1 text-sm">
          {LINKS.filter((l) => !l.roles || (user && l.roles.includes(user.role))).map((l) => (
            <Link
              key={l.href}
              href={l.href}
              className={`rounded px-2 py-1 ${path === l.href ? "bg-slate-800 text-white" : "hover:bg-slate-100"}`}
            >
              {t(l.key)}
            </Link>
          ))}
        </nav>
        <div className="ms-auto flex items-center gap-2 text-sm">
          <label className="flex items-center gap-1" title="Low bandwidth: no background map, main roads only">
            <input type="checkbox" checked={lowBw} onChange={(e) => setLowBw(e.target.checked)} />
            {t("low_bw")}
          </label>
          <button className="btn" onClick={() => setLang(lang === "en" ? "ur" : "en")}>
            {t("lang_toggle")}
          </button>
          {user ? (
            <>
              <span className="hidden text-slate-500 sm:inline">
                {user.name} ({user.role})
              </span>
              <button className="btn" onClick={() => clearSession()}>
                {t("logout")}
              </button>
            </>
          ) : (
            <Link className="btn" href="/login">
              {t("nav_login")}
            </Link>
          )}
        </div>
      </header>
      <main className="flex flex-1 flex-col">{children}</main>
    </div>
  );
}
