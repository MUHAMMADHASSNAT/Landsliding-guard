"use client";
import { createContext, useCallback, useContext, useEffect, useState } from "react";
import { getUser, type User } from "./api";
import { tr, type Key, type Lang } from "./i18n";

type Prefs = {
  lang: Lang;
  setLang: (l: Lang) => void;
  lowBw: boolean;
  setLowBw: (b: boolean) => void;
  t: (k: Key, v?: Record<string, string | number>) => string;
  user: User | null;
};

const Ctx = createContext<Prefs | null>(null);

export function PrefsProvider({ children }: { children: React.ReactNode }) {
  const [lang, setLangS] = useState<Lang>("en");
  const [lowBw, setLowBwS] = useState(false);
  const [user, setUser] = useState<User | null>(null);

  useEffect(() => {
    const l = localStorage.getItem("lsg_lang") as Lang | null;
    if (l === "en" || l === "ur") setLangS(l);
    const conn = (navigator as unknown as { connection?: { saveData?: boolean; effectiveType?: string } }).connection;
    const saved = localStorage.getItem("lsg_lowbw");
    setLowBwS(saved ? saved === "1" : Boolean(conn?.saveData || /2g/.test(conn?.effectiveType || "")));
    setUser(getUser());
    const onAuth = () => setUser(getUser());
    window.addEventListener("lsg-auth", onAuth);
    return () => window.removeEventListener("lsg-auth", onAuth);
  }, []);

  useEffect(() => {
    document.documentElement.lang = lang;
    document.documentElement.dir = lang === "ur" ? "rtl" : "ltr";
  }, [lang]);

  const setLang = useCallback((l: Lang) => {
    localStorage.setItem("lsg_lang", l);
    setLangS(l);
  }, []);
  const setLowBw = useCallback((b: boolean) => {
    localStorage.setItem("lsg_lowbw", b ? "1" : "0");
    setLowBwS(b);
  }, []);
  const t = useCallback((k: Key, v?: Record<string, string | number>) => tr(lang, k, v), [lang]);

  return <Ctx.Provider value={{ lang, setLang, lowBw, setLowBw, t, user }}>{children}</Ctx.Provider>;
}

export function usePrefs(): Prefs {
  const c = useContext(Ctx);
  if (!c) throw new Error("PrefsProvider missing");
  return c;
}
