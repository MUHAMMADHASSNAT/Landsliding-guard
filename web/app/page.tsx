"use client";
import type { GeoJSONSource, Map as MlMap, MapMouseEvent } from "maplibre-gl";
import { useCallback, useEffect, useRef, useState } from "react";
import Legend from "@/components/Legend";
import { addSegmentLayers } from "@/components/segLayers";
import MapView from "@/components/MapView";
import { api, ApiError } from "@/lib/api";
import { LEVEL_COLOR } from "@/lib/i18n";
import { usePrefs } from "@/lib/prefs";
import { reasonText, type Reason } from "@/lib/reasons";

type Meta = {
  generated_at: string;
  rain: { fetched_at: string | null; error: string | null; max_total_mm: number | null };
  verified_sites: number;
  verified_needed: number;
  experimental: boolean;
  demo?: boolean;
  model: { model_name: string; note?: string };
  rule: string;
};
type SegProps = {
  id: string;
  level: string;
  closed: boolean;
  name?: string;
  highway?: string;
  length_m?: number;
  susceptibility?: number;
  static_class?: string;
  rain_bump?: number;
  source?: string;
  reasons?: Reason[];
  data_time?: string;
  confidence?: string;
};
type PubReport = { id: number; lat: number; lon: number; description: string; created_at: string; photo: string | null; confirmations: number };
type FC = { type: "FeatureCollection"; features: { properties: SegProps; geometry: unknown }[]; meta: Meta };

export default function RiskMap() {
  const { t, lang, lowBw } = usePrefs();
  const mapRef = useRef<MlMap | null>(null);
  const [meta, setMeta] = useState<Meta | null>(null);
  const [sel, setSel] = useState<SegProps | null>(null);
  const [rep, setRep] = useState<PubReport | null>(null);
  const [repMsg, setRepMsg] = useState<string | null>(null);
  const reportsRef = useRef<PubReport[]>([]);
  const [err, setErr] = useState<string | null>(null);
  const lowRef = useRef(lowBw);
  lowRef.current = lowBw;

  const loadDetail = useCallback(async () => {
    const m = mapRef.current;
    if (!m) return;
    const src = m.getSource("detail") as GeoJSONSource | undefined;
    if (!src) return;
    if (lowRef.current || m.getZoom() < 13) {
      src.setData({ type: "FeatureCollection", features: [] });
      return;
    }
    const b = m.getBounds();
    const bbox = [b.getWest(), b.getSouth(), b.getEast(), b.getNorth()].map((x) => x.toFixed(4)).join(",");
    try {
      const fc = await api<FC>(`/api/segments?bbox=${bbox}`);
      src.setData(fc as never);
    } catch {
      /* zoomed out too far or offline: keep lite layer */
    }
  }, []);

  const onReady = useCallback(
    async (m: MlMap) => {
      mapRef.current = m;
      addSegmentLayers(m, "lite", 2);
      addSegmentLayers(m, "detail", 1.6);
      m.addSource("reports", { type: "geojson", data: { type: "FeatureCollection", features: [] } });
      m.addLayer({ id: "reports", type: "circle", source: "reports",
        paint: { "circle-radius": 6, "circle-color": "#7c3aed", "circle-stroke-color": "#fff", "circle-stroke-width": 2 } });
      try {
        const fc = await api<FC>("/api/segments?lite=true");
        (m.getSource("lite") as GeoJSONSource).setData(fc as never);
        setMeta(fc.meta);
      } catch (e) {
        setErr(String(e));
      }
      api<PubReport[]>("/api/reports/public")
        .then((rs) => {
          reportsRef.current = rs;
          (m.getSource("reports") as GeoJSONSource).setData({
            type: "FeatureCollection",
            features: rs.map((r) => ({ type: "Feature", properties: { id: r.id, description: r.description },
              geometry: { type: "Point", coordinates: [r.lon, r.lat] } })),
          });
        })
        .catch(() => undefined);
      m.on("click", "reports", (e) => {
        const id = (e.features?.[0]?.properties as { id?: number } | undefined)?.id;
        const r = reportsRef.current.find((x) => x.id === id);
        if (r) {
          setRep(r);
          setRepMsg(null);
          setSel(null);
        }
      });
      m.on("moveend", loadDetail);
      const click = async (e: MapMouseEvent) => {
        if (m.queryRenderedFeatures(e.point, { layers: ["reports"] }).length) return;
        const f = m.queryRenderedFeatures(e.point, { layers: ["detail-line", "lite-line"] })[0];
        if (!f) return;
        setRep(null);
        const id = (f.properties as SegProps).id;
        const d = 0.004;
        const bbox = [e.lngLat.lng - d, e.lngLat.lat - d, e.lngLat.lng + d, e.lngLat.lat + d].map((x) => x.toFixed(4)).join(",");
        try {
          const fc = await api<FC>(`/api/segments?bbox=${bbox}`);
          setSel(fc.features.find((x) => x.properties.id === id)?.properties ?? (f.properties as SegProps));
        } catch {
          setSel(f.properties as SegProps);
        }
      };
      m.on("click", "lite-line", click);
      m.on("click", "detail-line", click);
      for (const l of ["lite-line", "detail-line", "reports"]) {
        m.on("mouseenter", l, () => (m.getCanvas().style.cursor = "pointer"));
        m.on("mouseleave", l, () => (m.getCanvas().style.cursor = ""));
      }
    },
    [loadDetail],
  );

  useEffect(() => {
    loadDetail();
  }, [lowBw, loadDetail]);

  const fmt = (s?: string | null) => (s ? new Date(s).toLocaleString(lang === "ur" ? "ur-PK" : "en-PK", { timeZone: "Asia/Karachi" }) : "—");

  return (
    <div className="relative flex flex-1 flex-col md:flex-row">
      <div className="relative h-[60vh] flex-none md:h-auto md:flex-1">
        <MapView basemap={lowBw ? "none" : "streets"} onReady={onReady} />
        <div className="absolute left-2 top-2 flex max-w-xs flex-col gap-2">
          {meta?.demo && (
            <div className="rounded bg-fuchsia-700 px-2 py-1 text-sm font-bold text-white">{t("demo")} DATA</div>
          )}
          {meta?.experimental && (
            <div className="rounded bg-red-700 px-2 py-1 text-xs font-semibold text-white">{t("experimental")}</div>
          )}
          <Legend />
        </div>
      </div>
      <aside className="w-full space-y-3 overflow-y-auto border-s border-slate-200 bg-white p-3 text-sm md:w-96">
        {err && <div className="text-red-700">{err}</div>}
        {meta && (
          <div className="card space-y-1 text-xs">
            <div>{t("data_time")}: {fmt(meta.generated_at)} (PKT)</div>
            <div>
              {t("rain_time")}: {meta.rain.fetched_at ? fmt(meta.rain.fetched_at) : t("no_rain")}
            </div>
            <div>{t("verified_sites", { n: meta.verified_sites, need: meta.verified_needed })}</div>
            <div>
              {t("source")}: {meta.model.model_name} · {meta.rule}
            </div>
          </div>
        )}
        {rep && (
          <div className="card space-y-2">
            <div className="font-semibold">{t("pub_report_title")}</div>
            <div className="text-xs text-slate-600">{fmt(rep.created_at)} (PKT)</div>
            <p className="text-sm">{rep.description}</p>
            {rep.photo && <img src={rep.photo} alt="" className="max-h-48 rounded" loading="lazy" />}
            <div className="text-xs">{t("confirmations", { n: rep.confirmations })}</div>
            <button
              className="btn"
              onClick={async () => {
                try {
                  const r = await api<{ confirmations: number }>(`/api/reports/${rep.id}/confirm`, { method: "POST" });
                  setRep({ ...rep, confirmations: r.confirmations });
                  reportsRef.current = reportsRef.current.map((x) => (x.id === rep.id ? { ...x, confirmations: r.confirmations } : x));
                  setRepMsg(t("report_confirmed"));
                } catch (e) {
                  setRepMsg(e instanceof ApiError && e.status === 401 ? t("login_to_confirm") : String((e as Error).message));
                }
              }}
            >
              {t("report_confirm")}
            </button>
            {repMsg && <div className="text-xs text-slate-700">{repMsg}</div>}
          </div>
        )}
        {!sel && !rep && <p className="text-slate-500">{t("click_road")}</p>}
        {sel && (
          <div className="card space-y-2">
            <div className="flex items-center justify-between">
              <div className="font-semibold">{sel.name || t("unnamed")}</div>
              <span className="rounded px-2 py-0.5 text-xs font-bold text-white" style={{ background: LEVEL_COLOR[sel.level] }}>
                {t(sel.level as "green")}
              </span>
            </div>
            {sel.closed && <div className="font-semibold text-black">⛔ {t("closed")}</div>}
            <div className="text-xs text-slate-600">
              {t("segment")} {sel.id} · {sel.highway} · {sel.length_m} m
            </div>
            <div className="text-xs">
              {t("static_level")}: {sel.static_class && t(sel.static_class as "green")} · {t("rain_bump")}: +{sel.rain_bump ?? 0}
            </div>
            <div>
              <div className="text-xs font-semibold">{t("why")}</div>
              <ul className="list-disc ps-5 text-xs">
                {(sel.reasons || []).map((r, i) => (
                  <li key={i}>{reasonText(lang, r)}</li>
                ))}
              </ul>
            </div>
            <div className="text-xs text-slate-600">
              {t("confidence")}: {sel.confidence === "medium" ? t("conf_medium") : t("conf_low")} · {t("source")}: {sel.source} ·{" "}
              {t("data_time")}: {sel.data_time}
            </div>
          </div>
        )}
      </aside>
    </div>
  );
}
