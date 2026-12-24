"use client";
import type { GeoJSONSource, Map as MlMap, MapMouseEvent } from "maplibre-gl";
import type * as GeoJSON from "geojson";
import { useCallback, useEffect, useRef, useState } from "react";
import MapView, { type Basemap } from "@/components/MapView";
import { api, download } from "@/lib/api";
import { usePrefs } from "@/lib/prefs";

type Site = {
  id: string; lat: number; lon: number; geometry: GeoJSON.Geometry | null; date: string; date_accuracy: string; type: string;
  source: string; source_url: string; confidence: string; status: string; labelled_by: string; verified_by: string;
  second_check_by: string; second_check_result: string; trigger: string; location_accuracy: string; notes: string;
  origin: string; reviews?: { action: string; user_id: number; comment: string; at: string }[];
};

const STATUS_COLOR: Record<string, string> = { Unverified: "#f59e0b", Verified: "#16a34a", Rejected: "#64748b" };
const EMPTY = { type: "FeatureCollection", features: [] } as GeoJSON.FeatureCollection;

export default function LabelPage() {
  const { t, user } = usePrefs();
  const mapRef = useRef<MlMap | null>(null);
  const [basemap, setBasemap] = useState<Basemap>("satellite");
  const [sites, setSites] = useState<Site[]>([]);
  const [filter, setFilter] = useState("Unverified");
  const [sel, setSel] = useState<Site | null>(null);
  const [comment, setComment] = useState("");
  const [draw, setDraw] = useState<null | "Point" | "Polygon">(null);
  const drawPts = useRef<number[][]>([]);
  const [drawN, setDrawN] = useState(0);
  const [form, setForm] = useState({ date: "", date_accuracy: "", confidence: "low", trigger: "unknown", notes: "", source_url: "" });
  const [err, setErr] = useState<string | null>(null);
  const drawRef = useRef(draw);
  drawRef.current = draw;

  const allowed = user && (user.role === "labeller" || user.role === "admin");

  const refresh = useCallback(async () => {
    try {
      const all = await api<Site[]>("/api/sites");
      setSites(all);
      const m = mapRef.current;
      (m?.getSource("sites") as GeoJSONSource | undefined)?.setData({
        type: "FeatureCollection",
        features: all.filter((s) => s.geometry).map((s) => ({ type: "Feature", geometry: s.geometry!, properties: { id: s.id, status: s.status } })),
      });
    } catch (e) {
      setErr((e as Error).message);
    }
  }, []);

  const select = useCallback(async (id: string) => {
    try {
      setSel(await api<Site>(`/api/sites/${encodeURIComponent(id)}`));
      setComment("");
    } catch (e) {
      setErr((e as Error).message);
    }
  }, []);

  const showDraft = () => {
    const m = mapRef.current;
    const p = drawPts.current;
    const feats: GeoJSON.Feature[] = p.map((c) => ({ type: "Feature", properties: {}, geometry: { type: "Point", coordinates: c } }));
    if (p.length > 1) feats.push({ type: "Feature", properties: {}, geometry: { type: "LineString", coordinates: [...p, p[0]] } });
    (m?.getSource("draft") as GeoJSONSource | undefined)?.setData({ type: "FeatureCollection", features: feats });
  };

  const onReady = useCallback(
    (m: MlMap) => {
      mapRef.current = m;
      m.addSource("sites", { type: "geojson", data: EMPTY });
      const color = ["match", ["get", "status"], "Verified", STATUS_COLOR.Verified, "Rejected", STATUS_COLOR.Rejected, STATUS_COLOR.Unverified] as unknown as string;
      m.addLayer({ id: "site-fill", type: "fill", source: "sites", filter: ["==", ["geometry-type"], "Polygon"], paint: { "fill-color": color, "fill-opacity": 0.35 } });
      m.addLayer({ id: "site-outline", type: "line", source: "sites", filter: ["==", ["geometry-type"], "Polygon"], paint: { "line-color": color, "line-width": 2 } });
      m.addLayer({ id: "site-pt", type: "circle", source: "sites", filter: ["==", ["geometry-type"], "Point"],
        paint: { "circle-radius": 7, "circle-color": color, "circle-stroke-color": "#fff", "circle-stroke-width": 2 } });
      m.addSource("draft", { type: "geojson", data: EMPTY });
      m.addLayer({ id: "draft-line", type: "line", source: "draft", paint: { "line-color": "#22d3ee", "line-width": 2 } });
      m.addLayer({ id: "draft-pt", type: "circle", source: "draft", filter: ["==", ["geometry-type"], "Point"], paint: { "circle-radius": 4, "circle-color": "#22d3ee" } });
      m.on("click", (e: MapMouseEvent) => {
        if (drawRef.current) {
          if (drawRef.current === "Point") drawPts.current = [[e.lngLat.lng, e.lngLat.lat]];
          else drawPts.current.push([e.lngLat.lng, e.lngLat.lat]);
          setDrawN(drawPts.current.length);
          showDraft();
          return;
        }
        const f = m.queryRenderedFeatures(e.point, { layers: ["site-pt", "site-fill"] })[0];
        if (f) select(String(f.properties.id));
      });
      refresh();
    },
    [refresh, select],
  );

  useEffect(() => {
    if (allowed && mapRef.current) refresh();
  }, [allowed, refresh]);

  const zoomTo = (s: Site) => {
    mapRef.current?.flyTo({ center: [s.lon, s.lat], zoom: 15 });
    select(s.id);
  };

  const act = async (path: string, body: object) => {
    if (!sel) return;
    setErr(null);
    try {
      await api(`/api/sites/${encodeURIComponent(sel.id)}/${path}`, { method: "POST", body: JSON.stringify(body) });
      await refresh();
      await select(sel.id);
    } catch (e) {
      setErr((e as Error).message);
    }
  };

  const saveNew = async () => {
    const p = drawPts.current;
    if (!draw || p.length === 0 || (draw === "Polygon" && p.length < 3)) return;
    const geometry = draw === "Point" ? { type: "Point", coordinates: p[0] } : { type: "Polygon", coordinates: [[...p, p[0]]] };
    try {
      const s = await api<Site>("/api/sites", { method: "POST", body: JSON.stringify({ geometry, ...form }) });
      cancelDraw();
      await refresh();
      await select(s.id);
    } catch (e) {
      setErr((e as Error).message);
    }
  };

  const cancelDraw = () => {
    setDraw(null);
    drawPts.current = [];
    setDrawN(0);
    showDraft();
  };

  if (!user) return <div className="p-6">{t("need_login")}</div>;
  if (!allowed) return <div className="p-6">{t("need_role")}</div>;

  const shown = sites.filter((s) => filter === "all" || s.status === filter);

  return (
    <div className="flex flex-1 flex-col md:flex-row">
      <div className="relative h-[55vh] flex-none md:h-auto md:flex-1">
        <MapView basemap={basemap} onReady={onReady} />
        <div className="absolute left-2 top-2 flex gap-1">
          <button className="btn" onClick={() => setBasemap("satellite")}>{t("satellite")}</button>
          <button className="btn" onClick={() => setBasemap("streets")}>{t("streets")}</button>
        </div>
      </div>
      <aside className="w-full space-y-3 overflow-y-auto border-s border-slate-200 bg-white p-3 text-sm md:max-h-[calc(100vh-90px)] md:w-[26rem]">
        <h1 className="font-semibold">{t("label_title")}</h1>
        <p className="text-xs text-slate-600">{t("label_help")}</p>
        {err && <div className="text-red-700">{err}</div>}
        <div className="flex flex-wrap gap-1">
          <button className="btn" onClick={() => { cancelDraw(); setDraw("Point"); }}>{t("draw_point")}</button>
          <button className="btn" onClick={() => { cancelDraw(); setDraw("Polygon"); }}>{t("draw_polygon")}</button>
          <button className="btn" onClick={() => download("/api/sites/export.csv", "murree_sites.csv")}>{t("export_csv")}</button>
          <button className="btn" onClick={() => download("/api/sites/export.geojson", "murree_sites.geojson")}>{t("export_geojson")}</button>
        </div>
        {draw && (
          <div className="card space-y-2 border-cyan-400">
            <div className="text-xs">{draw} · {drawN} pt</div>
            <input className="input" placeholder={t("date")} value={form.date} onChange={(e) => setForm({ ...form, date: e.target.value })} />
            <input className="input" placeholder={t("date_accuracy")} value={form.date_accuracy} onChange={(e) => setForm({ ...form, date_accuracy: e.target.value })} />
            <div className="flex gap-2">
              <select className="input" value={form.confidence} onChange={(e) => setForm({ ...form, confidence: e.target.value })}>
                {["low", "medium", "high"].map((c) => <option key={c}>{c}</option>)}
              </select>
              <select className="input" value={form.trigger} onChange={(e) => setForm({ ...form, trigger: e.target.value })}>
                {["unknown", "rainfall", "earthquake", "human"].map((c) => <option key={c}>{c}</option>)}
              </select>
            </div>
            <input className="input" placeholder="source URL (optional)" value={form.source_url} onChange={(e) => setForm({ ...form, source_url: e.target.value })} />
            <textarea className="input" placeholder={t("notes")} value={form.notes} onChange={(e) => setForm({ ...form, notes: e.target.value })} />
            <div className="flex gap-2">
              <button className="btn-primary" onClick={saveNew} disabled={drawN === 0 || (draw === "Polygon" && drawN < 3)}>{t("save")}</button>
              <button className="btn" onClick={cancelDraw}>{t("cancel")}</button>
            </div>
          </div>
        )}
        {sel && (
          <div className="card space-y-1">
            <div className="flex items-center justify-between">
              <b>{sel.id}</b>
              <span className="rounded px-1.5 text-xs text-white" style={{ background: STATUS_COLOR[sel.status] }}>{sel.status}</span>
            </div>
            <div className="text-xs">{sel.type} · {sel.date || "no date"} ({sel.date_accuracy || "?"}) · trigger: {sel.trigger}</div>
            <div className="text-xs">confidence: {sel.confidence} · origin: {sel.origin} · location: {sel.location_accuracy}</div>
            <div className="text-xs">{t("source")}: {sel.source}{" "}
              {sel.source_url && /^https?:\/\//.test(sel.source_url) && (
                <a className="underline" href={sel.source_url} target="_blank" rel="noopener noreferrer nofollow">link</a>
              )}
            </div>
            <div className="whitespace-pre-wrap text-xs text-slate-700">{sel.notes}</div>
            <div className="text-xs text-slate-500">
              labelled: {sel.labelled_by || "—"} · 1st: {sel.verified_by || "—"} · 2nd: {sel.second_check_by || "—"} {sel.second_check_result}
            </div>
            <textarea className="input" placeholder="comment" value={comment} onChange={(e) => setComment(e.target.value)} />
            <div className="flex flex-wrap gap-1">
              <button className="btn" onClick={() => act("verify", { comment })}>{t("verify")}</button>
              <button className="btn" onClick={() => act("reject", { comment })}>{t("reject")}</button>
              <button className="btn" disabled={sel.status === "Unverified" || sel.verified_by === user.email}
                onClick={() => act("second-check", { agree: true, comment })}>{t("second_agree")}</button>
              <button className="btn" disabled={sel.status === "Unverified" || sel.verified_by === user.email}
                onClick={() => act("second-check", { agree: false, comment })}>{t("second_disagree")}</button>
            </div>
            {sel.reviews && sel.reviews.length > 0 && (
              <ul className="text-xs text-slate-500">
                {sel.reviews.map((r, i) => <li key={i}>{r.at.slice(0, 16)} · user {r.user_id} · {r.action} {r.comment && `— ${r.comment}`}</li>)}
              </ul>
            )}
          </div>
        )}
        <div className="flex items-center gap-2">
          {t("status")}:
          <select className="input w-auto" value={filter} onChange={(e) => setFilter(e.target.value)}>
            <option value="all">{t("filter_all")}</option>
            {["Unverified", "Verified", "Rejected"].map((s) => <option key={s}>{s}</option>)}
          </select>
          <span className="text-xs text-slate-500">{shown.length}</span>
        </div>
        <ul className="divide-y divide-slate-100">
          {shown.map((s) => (
            <li key={s.id}>
              <button className="w-full py-1 text-start hover:bg-slate-50" onClick={() => zoomTo(s)}>
                <span className="me-1 inline-block h-2 w-2 rounded-full" style={{ background: STATUS_COLOR[s.status] }} />
                <b className="text-xs">{s.id}</b> <span className="text-xs text-slate-600">{s.date} · {s.type}</span>
              </button>
            </li>
          ))}
        </ul>
      </aside>
    </div>
  );
}
