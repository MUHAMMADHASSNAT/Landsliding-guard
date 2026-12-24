"use client";
import * as maplibregl from "maplibre-gl";
import { type GeoJSONSource, type Map as MlMap } from "maplibre-gl";
import { useCallback, useRef, useState } from "react";
import Legend from "@/components/Legend";
import MapView from "@/components/MapView";
import { addSegmentLayers } from "@/components/segLayers";
import { api } from "@/lib/api";
import { LEVEL_COLOR } from "@/lib/i18n";
import { usePrefs } from "@/lib/prefs";

type RouteSummary = {
  distance_km: number;
  time_min: number;
  worst_level: string;
  km_by_level: Record<string, number>;
  geometry: { type: "LineString"; coordinates: number[][] };
};
type RouteResp = { fastest: RouteSummary | null; lower_risk: RouteSummary | null; same_route: boolean; note: string };

export default function RoutePage() {
  const { t, lowBw } = usePrefs();
  const mapRef = useRef<MlMap | null>(null);
  const pts = useRef<[number, number][]>([]);
  const markers = useRef<maplibregl.Marker[]>([]);
  const [n, setN] = useState(0);
  const [res, setRes] = useState<RouteResp | null>(null);
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState<string | null>(null);

  const setPoint = useCallback((lng: number, lat: number) => {
    const m = mapRef.current;
    if (!m) return;
    if (pts.current.length >= 2) return;
    pts.current.push([lng, lat]);
    const el = document.createElement("div");
    el.className = "rounded-full px-2 py-0.5 text-xs font-bold text-white";
    el.style.background = pts.current.length === 1 ? "#0f172a" : "#7c3aed";
    el.textContent = pts.current.length === 1 ? "A" : "B";
    markers.current.push(new maplibregl.Marker({ element: el }).setLngLat([lng, lat]).addTo(m));
    setN(pts.current.length);
  }, []);

  const onReady = useCallback(
    async (m: MlMap) => {
      mapRef.current = m;
      addSegmentLayers(m, "lite", 1.2);
      m.setPaintProperty("lite-line", "line-opacity", 0.45);
      for (const [id, color, dash] of [["fastest", "#1d4ed8", [1]], ["lower_risk", "#7c3aed", [2, 1]]] as const) {
        m.addSource(id, { type: "geojson", data: { type: "FeatureCollection", features: [] } });
        m.addLayer({ id, type: "line", source: id, paint: { "line-color": color, "line-width": 5, "line-dasharray": [...dash] } });
      }
      m.on("click", (e) => setPoint(e.lngLat.lng, e.lngLat.lat));
      // shareable links: /route?from=lat,lon&to=lat,lon (validated against the study area)
      const q = new URLSearchParams(window.location.search);
      for (const k of ["from", "to"]) {
        const [lat, lon] = (q.get(k) || "").split(",").map(Number);
        if (lat >= 33.75 && lat <= 34.15 && lon >= 73.2 && lon <= 73.65) setPoint(lon, lat);
      }
      try {
        const fc = await api("/api/segments?lite=true");
        (m.getSource("lite") as GeoJSONSource).setData(fc as never);
      } catch {
        /* map still usable */
      }
    },
    [setPoint],
  );

  const reset = () => {
    pts.current = [];
    markers.current.forEach((mk) => mk.remove());
    markers.current = [];
    setN(0);
    setRes(null);
    const m = mapRef.current;
    for (const id of ["fastest", "lower_risk"])
      (m?.getSource(id) as GeoJSONSource | undefined)?.setData({ type: "FeatureCollection", features: [] });
  };

  const go = async () => {
    if (pts.current.length < 2) return;
    const [[a1, a2], [b1, b2]] = pts.current;
    setBusy(true);
    setErr(null);
    try {
      const r = await api<RouteResp>(`/api/route?from_lat=${a2}&from_lon=${a1}&to_lat=${b2}&to_lon=${b1}`);
      setRes(r);
      const m = mapRef.current!;
      for (const id of ["fastest", "lower_risk"] as const) {
        const g = r[id]?.geometry;
        (m.getSource(id) as GeoJSONSource).setData(
          g ? { type: "Feature", properties: {}, geometry: g } : { type: "FeatureCollection", features: [] },
        );
      }
    } catch (e) {
      setErr(String((e as Error).message));
    } finally {
      setBusy(false);
    }
  };

  const locate = () =>
    navigator.geolocation?.getCurrentPosition((p) => setPoint(p.coords.longitude, p.coords.latitude),
      () => setErr("location not available"));

  const Card = ({ title, r, color }: { title: string; r: RouteSummary | null; color: string }) =>
    r ? (
      <div className="card space-y-1" style={{ borderColor: color }}>
        <div className="font-semibold" style={{ color }}>{title}</div>
        <div>{t("distance")}: {r.distance_km} km · {t("time")}: {r.time_min} min</div>
        <div>
          {t("worst")}:{" "}
          <span className="rounded px-1.5 text-xs font-bold text-white" style={{ background: LEVEL_COLOR[r.worst_level] }}>
            {t(r.worst_level as "green")}
          </span>
        </div>
        <div className="text-xs">{t("km_by_level")}:</div>
        <div className="flex h-3 overflow-hidden rounded">
          {(["green", "yellow", "orange", "red"] as const).map((l) => (
            <div key={l} title={`${t(l)} ${r.km_by_level[l]} km`} style={{ width: `${(100 * r.km_by_level[l]) / r.distance_km}%`, background: LEVEL_COLOR[l] }} />
          ))}
        </div>
        <div className="text-xs text-slate-600">
          {(["green", "yellow", "orange", "red"] as const).map((l) => `${t(l)} ${r.km_by_level[l]} km`).join(" · ")}
        </div>
      </div>
    ) : null;

  return (
    <div className="flex flex-1 flex-col md:flex-row">
      <div className="relative h-[55vh] flex-none md:h-auto md:flex-1">
        <MapView basemap={lowBw ? "none" : "streets"} onReady={onReady} />
        <div className="absolute left-2 top-2"><Legend /></div>
      </div>
      <aside className="w-full space-y-3 border-s border-slate-200 bg-white p-3 text-sm md:w-96">
        <h1 className="font-semibold">{t("route_title")}</h1>
        <p className="text-slate-600">{t("route_help")}</p>
        <div className="flex flex-wrap gap-2">
          <button className="btn" onClick={locate} disabled={n >= 2}>{t("my_location")}</button>
          <button className="btn-primary" onClick={go} disabled={n < 2 || busy}>{busy ? t("loading") : t("route_go")}</button>
          <button className="btn" onClick={reset}>{t("route_reset")}</button>
        </div>
        <div className="text-xs">{t("route_start")}: {n >= 1 ? "✓" : "—"} · {t("route_end")}: {n >= 2 ? "✓" : "—"}</div>
        {err && <div className="text-red-700">{err}</div>}
        {res && (
          <>
            <Card title={t("fastest")} r={res.fastest} color="#1d4ed8" />
            <Card title={t("lower_risk")} r={res.lower_risk} color="#7c3aed" />
            {res.same_route && <div className="text-xs">{t("same_route")}</div>}
          </>
        )}
        <div className="rounded border border-amber-300 bg-amber-50 p-2 text-xs text-amber-900">{t("never_safe")}</div>
      </aside>
    </div>
  );
}
