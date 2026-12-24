"use client";
import { useEffect, useState } from "react";
import { api } from "@/lib/api";
import { LEVEL_COLOR } from "@/lib/i18n";
import { usePrefs } from "@/lib/prefs";

type PubAlert = { id: number; level: string; title_en: string; title_ur: string; body_en: string; body_ur: string; created_at: string };

function b64ToU8(b64: string) {
  const pad = "=".repeat((4 - (b64.length % 4)) % 4);
  const raw = atob((b64 + pad).replace(/-/g, "+").replace(/_/g, "/"));
  return Uint8Array.from(raw, (c) => c.charCodeAt(0));
}

export default function AlertsPage() {
  const { t, lang } = usePrefs();
  const [channel, setChannel] = useState<"email" | "telegram" | "webpush">("email");
  const [target, setTarget] = useState("");
  const [minLevel, setMinLevel] = useState("orange");
  const [vapid, setVapid] = useState<string | null>(null);
  const [alerts, setAlerts] = useState<PubAlert[]>([]);
  const [msg, setMsg] = useState<string | null>(null);

  useEffect(() => {
    api<{ public_key: string | null }>("/api/push/key").then((r) => setVapid(r.public_key)).catch(() => undefined);
    api<PubAlert[]>("/api/alerts/public").then(setAlerts).catch(() => undefined);
  }, []);

  const sub = async (e: React.FormEvent) => {
    e.preventDefault();
    setMsg(null);
    try {
      let tgt = target;
      if (channel === "webpush") {
        if (!vapid) throw new Error(t("push_unavailable"));
        const reg = await navigator.serviceWorker.register("/sw.js");
        const ps = await reg.pushManager.subscribe({ userVisibleOnly: true, applicationServerKey: b64ToU8(vapid) });
        tgt = JSON.stringify(ps.toJSON());
      }
      await api("/api/subscriptions", { method: "POST", body: JSON.stringify({ channel, target: tgt, lang, min_level: minLevel }) });
      setMsg(t("subscribed"));
    } catch (e2) {
      setMsg((e2 as Error).message);
    }
  };

  return (
    <div className="mx-auto w-full max-w-2xl space-y-4 p-4 text-sm">
      <h1 className="text-lg font-semibold">{t("alerts_title")}</h1>
      <p className="text-slate-600">{t("alerts_help")}</p>
      <form onSubmit={sub} className="card space-y-2">
        <label className="block">
          {t("channel")}
          <select className="input mt-1" value={channel} onChange={(e) => setChannel(e.target.value as typeof channel)}>
            <option value="email">{t("email")}</option>
            <option value="telegram">{t("telegram")}</option>
            <option value="webpush" disabled={!vapid}>{t("webpush")}{!vapid ? " — n/a" : ""}</option>
          </select>
        </label>
        {channel !== "webpush" && (
          <input className="input" required value={target} onChange={(e) => setTarget(e.target.value)}
            placeholder={channel === "email" ? "name@example.com" : "123456789"} />
        )}
        <label className="block">
          {t("min_level")}
          <select className="input mt-1" value={minLevel} onChange={(e) => setMinLevel(e.target.value)}>
            {(["yellow", "orange", "red"] as const).map((l) => <option key={l} value={l}>{t(l)}</option>)}
          </select>
        </label>
        <button className="btn-primary">{t("subscribe")}</button>
        {msg && <div>{msg}</div>}
        {!vapid && <div className="text-xs text-slate-500">{t("push_unavailable")}</div>}
      </form>
      <h2 className="font-semibold">{t("recent_alerts")}</h2>
      {alerts.length === 0 && <div className="text-slate-500">—</div>}
      {alerts.map((a) => (
        <div key={a.id} className="card" style={{ borderInlineStart: `6px solid ${LEVEL_COLOR[a.level]}` }}>
          <div className="font-semibold">{lang === "ur" && a.title_ur ? a.title_ur : a.title_en}</div>
          <div>{lang === "ur" && a.body_ur ? a.body_ur : a.body_en}</div>
          <div className="text-xs text-slate-500">{new Date(a.created_at).toLocaleString("en-PK", { timeZone: "Asia/Karachi" })} PKT</div>
        </div>
      ))}
    </div>
  );
}
