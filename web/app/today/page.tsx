"use client";
import Link from "next/link";
import { useEffect, useState } from "react";
import { api } from "@/lib/api";
import { LEVEL_COLOR } from "@/lib/i18n";
import { usePrefs } from "@/lib/prefs";

type Place = { name: string; lat: number; lon: number };
type Today = {
  summary: { km: Record<string, number>; closed_segments: number; worst_roads: { name: string; km_red: number }[]; rule: string };
  rain_murree: { past_mm: number; forecast_mm: number; hourly_max_mm: number } | null;
  rain: { fetched_at: string | null; error: string | null };
  places: Place[];
  places_source: string;
};
type RouteSum = { distance_km: number; time_min: number; worst_level: string; km_by_level: Record<string, number> };
type RouteRes = { fastest: RouteSum | null; lower_risk: RouteSum | null };

const LEVELS = ["green", "yellow", "orange", "red"] as const;
// Trips people commonly take inside the study area (start, end by place name).
const TRIPS: [string, string][] = [
  ["Murree", "Nathia Gali"],
  ["Murree", "Kohala"],
  ["Murree", "Ghora Gali"],
  ["Murree", "Changla Gali"],
  ["Murree", "Lower Topa"],
];

function TripCard({ a, b }: { a: Place; b: Place }) {
  const { t } = usePrefs();
  const [res, setRes] = useState<RouteRes | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const q = `from=${a.lat},${a.lon}&to=${b.lat},${b.lon}`;
  const check = async () => {
    setBusy(true);
    setErr(null);
    try {
      setRes(await api<RouteRes>(`/api/route?from_lat=${a.lat}&from_lon=${a.lon}&to_lat=${b.lat}&to_lon=${b.lon}`));
    } catch (e) {
      setErr(String(e));
    } finally {
      setBusy(false);
    }
  };
  const row = (label: string, r: RouteSum | null) =>
    r && (
      <div className="flex flex-wrap items-center gap-2 text-xs">
        <span className="w-24 font-semibold">{label}</span>
        <span>
          {r.distance_km} {t("km")} · {r.time_min} min
        </span>
        <span className="rounded px-1.5 font-bold text-white" style={{ background: LEVEL_COLOR[r.worst_level] }}>
          {t(r.worst_level as "green")}
        </span>
        <span className="text-slate-600">
          {t("red")}: {r.km_by_level.red} {t("km")}
        </span>
      </div>
    );
  return (
    <div className="card space-y-2">
      <div className="flex items-center justify-between gap-2">
        <div className="font-semibold">
          {a.name} → {b.name}
        </div>
        <button className="btn" onClick={check} disabled={busy}>
          {busy ? t("loading") : t("check_route")}
        </button>
      </div>
      {err && <div className="text-xs text-red-700">{err}</div>}
      {res && (
        <div className="space-y-1">
          {row(t("fastest"), res.fastest)}
          {row(t("lower_risk"), res.lower_risk)}
        </div>
      )}
      <Link className="text-xs text-blue-700 underline" href={`/route?${q}`}>
        {t("open_route")}
      </Link>
    </div>
  );
}

export default function TodayPage() {
  const { t, lang } = usePrefs();
  const [d, setD] = useState<Today | null>(null);
  const [err, setErr] = useState<string | null>(null);
  useEffect(() => {
    api<Today>("/api/today").then(setD).catch((e) => setErr(String(e)));
  }, []);
  const fmt = (s?: string | null) =>
    s ? new Date(s).toLocaleString(lang === "ur" ? "ur-PK" : "en-PK", { timeZone: "Asia/Karachi" }) : "—";
  const total = d ? LEVELS.reduce((x, l) => x + d.summary.km[l], 0) : 0;
  const byName = new Map((d?.places || []).map((p) => [p.name, p]));

  return (
    <div className="mx-auto w-full max-w-3xl space-y-4 p-4 text-sm">
      <h1 className="text-xl font-semibold">{t("today_title")}</h1>
      <p className="text-slate-600">{t("today_intro")}</p>
      {err && <div className="text-red-700">{err}</div>}
      {d && (
        <>
          <div className="card space-y-1">
            <div className="font-semibold">{t("rain_murree")}</div>
            {d.rain_murree ? (
              <div className="flex flex-wrap gap-4">
                <div>
                  <div className="text-2xl font-semibold">{d.rain_murree.past_mm} mm</div>
                  <div className="text-xs text-slate-600">{t("rain_past")}</div>
                </div>
                <div>
                  <div className="text-2xl font-semibold">{d.rain_murree.forecast_mm} mm</div>
                  <div className="text-xs text-slate-600">{t("rain_next")}</div>
                </div>
                <div>
                  <div className="text-2xl font-semibold">{d.rain_murree.hourly_max_mm} mm</div>
                  <div className="text-xs text-slate-600">{t("rain_hourly")}</div>
                </div>
              </div>
            ) : (
              <div className="text-red-700">{t("no_rain")}</div>
            )}
            <div className="text-xs text-slate-500">
              {t("rain_time")}: {fmt(d.rain.fetched_at)} · Open-Meteo
            </div>
          </div>

          <div className="card space-y-2">
            <div className="font-semibold">{t("roads_now")}</div>
            <div className="flex h-4 w-full gap-[2px] overflow-hidden rounded" role="img"
              aria-label={LEVELS.map((l) => `${t(l)} ${d.summary.km[l]} km`).join(", ")}>
              {LEVELS.map((l) => (
                <div key={l} title={`${t(l)}: ${d.summary.km[l]} ${t("km")}`}
                  style={{ width: `${(100 * d.summary.km[l]) / (total || 1)}%`, background: LEVEL_COLOR[l] }} />
              ))}
            </div>
            <div className="flex flex-wrap gap-3 text-xs">
              {LEVELS.map((l) => (
                <span key={l} className="flex items-center gap-1">
                  <span className="inline-block h-2.5 w-2.5 rounded-sm" style={{ background: LEVEL_COLOR[l] }} />
                  {t(l)}: {d.summary.km[l]} {t("km")}
                </span>
              ))}
            </div>
            {d.summary.worst_roads.length > 0 && (
              <div>
                <div className="mt-2 text-xs font-semibold">{t("worst_roads")}</div>
                <ul className="list-disc ps-5 text-xs">
                  {d.summary.worst_roads.map((r) => (
                    <li key={r.name}>
                      <bdi>{r.name}</bdi>: {r.km_red} {t("km")}
                    </li>
                  ))}
                </ul>
              </div>
            )}
          </div>

          <div className="space-y-2">
            <div className="font-semibold">{t("preset_routes")}</div>
            {TRIPS.map(([a, b]) => {
              const pa = byName.get(a);
              const pb = byName.get(b);
              return pa && pb ? <TripCard key={`${a}-${b}`} a={pa} b={pb} /> : null;
            })}
            <div className="text-xs text-slate-500">Place points: {d.places_source}</div>
          </div>
          <div className="rounded border border-amber-300 bg-amber-50 p-2 text-xs text-amber-900">{t("never_safe")}</div>
        </>
      )}
    </div>
  );
}
