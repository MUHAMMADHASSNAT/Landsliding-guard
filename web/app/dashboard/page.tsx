"use client";
import { useEffect, useState } from "react";
import LineChart from "@/components/LineChart";
import { api } from "@/lib/api";
import { LEVEL_COLOR } from "@/lib/i18n";
import { usePrefs } from "@/lib/prefs";

type Snap = {
  taken_at: string;
  km: Record<"green" | "yellow" | "orange" | "red", number>;
  closed_segments: number;
  rain_max_total_mm: number | null;
  rule: string;
  trigger: string;
};

const RAIN_COLOR = "#1d4ed8"; // not a level colour: rain is a different quantity

export default function Dashboard() {
  const { t, lang } = usePrefs();
  const [snaps, setSnaps] = useState<Snap[] | null>(null);
  const [days, setDays] = useState(30);
  const [err, setErr] = useState<string | null>(null);
  useEffect(() => {
    api<{ snapshots: Snap[] }>(`/api/history?days=${days}`).then((d) => setSnaps(d.snapshots)).catch((e) => setErr(String(e)));
  }, [days]);
  const fmtTime = (ms: number) =>
    new Date(ms).toLocaleString(lang === "ur" ? "ur-PK" : "en-PK", {
      timeZone: "Asia/Karachi", day: "numeric", month: "short", hour: "2-digit", minute: "2-digit",
    });
  const high = (snaps || []).map((s) => ({ t: Date.parse(s.taken_at), v: Math.round((s.km.orange + s.km.red) * 10) / 10 }));
  const rain = (snaps || []).map((s) => ({ t: Date.parse(s.taken_at), v: s.rain_max_total_mm }));

  return (
    <div className="mx-auto w-full max-w-3xl space-y-4 p-4 text-sm">
      <h1 className="text-xl font-semibold">{t("dash_title")}</h1>
      <p className="text-slate-600">{t("dash_intro")}</p>
      <div className="flex gap-1">
        {[7, 30, 90].map((d) => (
          <button key={d} className="btn" aria-pressed={d === days}
            style={d === days ? { background: "#1e293b", color: "#fff" } : undefined} onClick={() => setDays(d)}>
            {d}d
          </button>
        ))}
      </div>
      {err && <div className="text-red-700">{err}</div>}
      {snaps && snaps.length === 0 && <div className="card text-slate-600">{t("dash_empty")}</div>}
      {snaps && snaps.length > 0 && (
        <>
          <div className="card">
            <div className="mb-1 font-semibold">{t("dash_high_km")}</div>
            <LineChart data={high} color={LEVEL_COLOR.orange} unit={t("km")} label={t("dash_high_km")} fmtTime={fmtTime} />
          </div>
          <div className="card">
            <div className="mb-1 font-semibold">{t("dash_rain")}</div>
            <LineChart data={rain} color={RAIN_COLOR} unit="mm" label={t("dash_rain")} fmtTime={fmtTime} />
          </div>
          <details className="card">
            <summary className="cursor-pointer font-semibold">{t("dash_table")}</summary>
            <div className="overflow-x-auto">
              <table className="mt-2 w-full text-xs">
                <thead>
                  <tr className="text-start text-slate-500">
                    <th className="text-start">{t("when")}</th>
                    {(["green", "yellow", "orange", "red"] as const).map((l) => (
                      <th key={l} className="text-end">{t(l)} ({t("km")})</th>
                    ))}
                    <th className="text-end">mm</th>
                    <th className="text-end">{t("closed")}</th>
                  </tr>
                </thead>
                <tbody>
                  {[...snaps].reverse().map((s) => (
                    <tr key={s.taken_at} className="border-t border-slate-100">
                      <td>{fmtTime(Date.parse(s.taken_at))}</td>
                      <td className="text-end">{s.km.green}</td>
                      <td className="text-end">{s.km.yellow}</td>
                      <td className="text-end">{s.km.orange}</td>
                      <td className="text-end">{s.km.red}</td>
                      <td className="text-end">{s.rain_max_total_mm ?? "—"}</td>
                      <td className="text-end">{s.closed_segments}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </details>
        </>
      )}
    </div>
  );
}
