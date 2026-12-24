"use client";
import type { GeoJSONSource, Map as MlMap, MapMouseEvent } from "maplibre-gl";
import type * as GeoJSON from "geojson";
import { useCallback, useEffect, useRef, useState } from "react";
import MapView from "@/components/MapView";
import { addSegmentLayers } from "@/components/segLayers";
import { api } from "@/lib/api";
import { LEVEL_COLOR } from "@/lib/i18n";
import { usePrefs } from "@/lib/prefs";

type Tab = "reports" | "closures" | "alerts" | "users" | "audit";
type Rep = { id: number; lat: number; lon: number; description: string; status: string; photo: string | null; created_at: string };
type Closure = { id: number; segment_id: string; reason: string; source: string; active: boolean; created_at: string };
type AlertT = { id: number; level: string; title_en: string; title_ur: string; body_en: string; status: string; automatic: boolean; delivery: Record<string, unknown>; created_at: string };
type U = { id: number; email: string; name: string; role: string; active: boolean };
type Audit = { id: number; user_id: number | null; action: string; target: string; ip: string; at: string; detail: unknown };

function AuthImg({ src }: { src: string }) {
  const [url, setUrl] = useState<string | null>(null);
  useEffect(() => {
    let u: string | null = null;
    fetch(src, { headers: { Authorization: `Bearer ${sessionStorage.getItem("lsg_token")}` } })
      .then((r) => (r.ok ? r.blob() : null))
      .then((b) => { if (b) { u = URL.createObjectURL(b); setUrl(u); } });
    return () => { if (u) URL.revokeObjectURL(u); };
  }, [src]);
  return url ? <img src={url} alt="report photo" className="max-h-48 rounded" /> : null;
}

export default function Admin() {
  const { t, user } = usePrefs();
  const [tab, setTab] = useState<Tab>("reports");
  const [summary, setSummary] = useState<Record<string, unknown> | null>(null);
  const [reports, setReports] = useState<Rep[]>([]);
  const [closures, setClosures] = useState<Closure[]>([]);
  const [alerts, setAlerts] = useState<AlertT[]>([]);
  const [users, setUsers] = useState<U[]>([]);
  const [audit, setAudit] = useState<Audit[]>([]);
  const [picked, setPicked] = useState<string[]>([]);
  const [reason, setReason] = useState("");
  const [src, setSrc] = useState("");
  const [na, setNa] = useState({ level: "orange", title_en: "", title_ur: "", body_en: "", body_ur: "" });
  const [msg, setMsg] = useState<string | null>(null);
  const mapRef = useRef<MlMap | null>(null);
  const pickedFeats = useRef<Map<string, GeoJSON.Feature>>(new Map());
  const clearPicked = () => {
    pickedFeats.current.clear();
    setPicked([]);
    (mapRef.current?.getSource("picked") as GeoJSONSource | undefined)?.setData({ type: "FeatureCollection", features: [] });
  };

  const load = useCallback(async () => {
    try {
      setSummary(await api("/api/admin/summary"));
      if (tab === "reports") setReports(await api("/api/admin/reports?status=pending"));
      if (tab === "closures") setClosures(await api("/api/admin/closures"));
      if (tab === "alerts") setAlerts(await api("/api/admin/alerts"));
      if (tab === "users") setUsers(await api("/api/admin/users"));
      if (tab === "audit") setAudit(await api("/api/admin/audit?limit=300"));
    } catch (e) {
      setMsg((e as Error).message);
    }
  }, [tab]);

  useEffect(() => {
    if (user?.role === "admin") load();
  }, [user, load]);

  const post = async (path: string, body?: object) => {
    setMsg(null);
    try {
      const r = await api(path, { method: "POST", body: body ? JSON.stringify(body) : undefined });
      await load();
      return r;
    } catch (e) {
      setMsg((e as Error).message);
    }
  };

  const onMap = useCallback((m: MlMap) => {
    mapRef.current = m;
    addSegmentLayers(m, "seg", 2);
    m.addSource("picked", { type: "geojson", data: { type: "FeatureCollection", features: [] } });
    m.addLayer({ id: "picked", type: "line", source: "picked", paint: { "line-color": "#0ea5e9", "line-width": 7, "line-opacity": 0.6 } }, "seg-line");
    const refresh = async () => {
      if (m.getZoom() < 13) return;
      const b = m.getBounds();
      const bbox = [b.getWest(), b.getSouth(), b.getEast(), b.getNorth()].map((x) => x.toFixed(4)).join(",");
      try {
        (m.getSource("seg") as GeoJSONSource).setData((await api(`/api/segments?bbox=${bbox}`)) as never);
      } catch { /* too far out */ }
    };
    m.on("moveend", refresh);
    m.on("click", "seg-line", (ev) => {
      const e = ev as unknown as MapMouseEvent & { features?: { properties: { id: string }; geometry: GeoJSON.Geometry }[] };
      const f = e.features?.[0];
      if (!f) return;
      const id = f.properties.id;
      const sel = pickedFeats.current;
      if (sel.has(id)) sel.delete(id);
      else sel.set(id, { type: "Feature", properties: { id }, geometry: f.geometry });
      setPicked([...sel.keys()]);
      (m.getSource("picked") as GeoJSONSource).setData({ type: "FeatureCollection", features: [...sel.values()] });
    });
    m.flyTo({ center: [73.39, 33.907], zoom: 14 });
  }, []);

  if (!user) return <div className="p-6">{t("need_login")}</div>;
  if (user.role !== "admin") return <div className="p-6">{t("need_role")}</div>;

  const tabs: [Tab, string][] = [["reports", t("tab_reports")], ["closures", t("tab_closures")], ["alerts", t("tab_alerts")], ["users", t("tab_users")], ["audit", t("tab_audit")]];

  return (
    <div className="mx-auto w-full max-w-6xl space-y-3 p-3 text-sm">
      <h1 className="text-lg font-semibold">{t("admin_title")}</h1>
      {summary && (
        <div className="card flex flex-wrap gap-4 text-xs">
          <span>pending reports: {String(summary.reports_pending)}</span>
          <span>active closures: {String(summary.closures_active)}</span>
          <span>alerts: {String(summary.alerts)}</span>
          <span>subscriptions: {String(summary.subscriptions)}</span>
          <span>users: {String(summary.users)}</span>
          <span>channels on: {Object.entries(summary.channels as Record<string, boolean>).filter(([, v]) => v).map(([k]) => k).join(", ") || "none"}</span>
        </div>
      )}
      <div className="flex flex-wrap gap-1">
        {tabs.map(([k, label]) => (
          <button key={k} className={tab === k ? "btn-primary" : "btn"} onClick={() => setTab(k)}>{label}</button>
        ))}
        <button className="btn ms-auto" onClick={() => post("/api/admin/reload-data").then((r) => setMsg(JSON.stringify(r)))}>Reload pipeline data</button>
      </div>
      {msg && <div className="card text-xs">{msg}</div>}

      {tab === "reports" && (
        <div className="grid gap-2 md:grid-cols-2">
          {reports.length === 0 && <div className="text-slate-500">No pending reports.</div>}
          {reports.map((r) => (
            <div key={r.id} className="card space-y-1">
              <div className="text-xs text-slate-500">#{r.id} · {r.created_at.slice(0, 16)} · {r.lat.toFixed(5)}, {r.lon.toFixed(5)}</div>
              <div className="whitespace-pre-wrap">{r.description}</div>
              {r.photo && <AuthImg src={r.photo} />}
              <div className="flex gap-1">
                <button className="btn" onClick={() => post(`/api/admin/reports/${r.id}/review`, { decision: "verified" })}>{t("verify")}</button>
                <button className="btn" onClick={() => post(`/api/admin/reports/${r.id}/review`, { decision: "rejected" })}>{t("reject")}</button>
              </div>
            </div>
          ))}
        </div>
      )}

      {tab === "closures" && (
        <div className="grid gap-3 md:grid-cols-[1fr_22rem]">
          <div className="h-[60vh] overflow-hidden rounded border"><MapView basemap="streets" onReady={onMap} /></div>
          <div className="space-y-2">
            <div className="card space-y-2">
              <div className="text-xs">Zoom in (≥13) and tap road segments to select. Selected: {picked.length}</div>
              <input className="input" placeholder={t("reason")} value={reason} onChange={(e) => setReason(e.target.value)} />
              <input className="input" placeholder="source (e.g. traffic police notice)" value={src} onChange={(e) => setSrc(e.target.value)} />
              <div className="flex gap-1">
                <button className="btn-primary" disabled={!picked.length || reason.length < 3}
                  onClick={async () => { await post("/api/admin/closures", { segment_ids: picked, reason, source: src }); clearPicked(); }}>
                  {t("close_road")}
                </button>
                <button className="btn" onClick={clearPicked}>{t("cancel")}</button>
              </div>
            </div>
            {closures.filter((c) => c.active).map((c) => (
              <div key={c.id} className="card text-xs">
                <div>{c.segment_id}</div>
                <div>{c.reason} {c.source && `(${c.source})`}</div>
                <button className="btn mt-1" onClick={() => post(`/api/admin/closures/${c.id}/reopen`)}>{t("reopen")}</button>
              </div>
            ))}
          </div>
        </div>
      )}

      {tab === "alerts" && (
        <div className="grid gap-3 md:grid-cols-2">
          <div className="card space-y-2">
            <div className="font-semibold">{t("new_alert")}</div>
            <select className="input" value={na.level} onChange={(e) => setNa({ ...na, level: e.target.value })}>
              {["yellow", "orange", "red"].map((l) => <option key={l}>{l}</option>)}
            </select>
            <input className="input" placeholder="Title (English)" value={na.title_en} onChange={(e) => setNa({ ...na, title_en: e.target.value })} />
            <input className="input" dir="rtl" placeholder="عنوان (اردو)" value={na.title_ur} onChange={(e) => setNa({ ...na, title_ur: e.target.value })} />
            <textarea className="input" placeholder="Message (English)" value={na.body_en} onChange={(e) => setNa({ ...na, body_en: e.target.value })} />
            <textarea className="input" dir="rtl" placeholder="پیغام (اردو)" value={na.body_ur} onChange={(e) => setNa({ ...na, body_ur: e.target.value })} />
            <div className="flex gap-1">
              <button className="btn-primary" disabled={na.title_en.length < 3 || na.body_en.length < 3} onClick={() => post("/api/admin/alerts", na)}>{t("save")}</button>
              <button className="btn" onClick={() => post("/api/admin/alerts/propose").then((r) => setMsg(JSON.stringify(r)))}>{t("propose_alert")}</button>
            </div>
            <div className="text-xs text-slate-500">Alerts are saved as drafts. Nothing is sent until you press {t("send")}. The disclaimer is added to every message.</div>
          </div>
          <div className="space-y-2">
            {alerts.map((a) => (
              <div key={a.id} className="card text-xs" style={{ borderInlineStart: `6px solid ${LEVEL_COLOR[a.level]}` }}>
                <div className="font-semibold">{a.title_en} {a.automatic && "(auto)"} — {a.status}</div>
                <div>{a.body_en}</div>
                {a.status === "sent" ? (
                  <pre className="mt-1 overflow-x-auto bg-slate-50 p-1">{JSON.stringify(a.delivery)}</pre>
                ) : (
                  <button className="btn mt-1" onClick={() => post(`/api/admin/alerts/${a.id}/send`)}>{t("send")}</button>
                )}
              </div>
            ))}
          </div>
        </div>
      )}

      {tab === "users" && (
        <table className="card w-full text-xs">
          <thead><tr className="text-start"><th className="text-start">email</th><th className="text-start">name</th><th className="text-start">{t("role")}</th></tr></thead>
          <tbody>
            {users.map((u) => (
              <tr key={u.id}>
                <td>{u.email}</td><td>{u.name}</td>
                <td>
                  <select className="input w-auto" value={u.role} onChange={(e) => post(`/api/admin/users/${u.id}/role`, { role: e.target.value })}>
                    {["citizen", "labeller", "admin"].map((r) => <option key={r}>{r}</option>)}
                  </select>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      )}

      {tab === "audit" && (
        <table className="card w-full text-xs">
          <thead><tr><th className="text-start">time (UTC)</th><th className="text-start">user</th><th className="text-start">action</th><th className="text-start">target</th><th className="text-start">ip</th></tr></thead>
          <tbody>
            {audit.map((a) => (
              <tr key={a.id}><td>{a.at.slice(0, 19)}</td><td>{a.user_id ?? "—"}</td><td>{a.action}</td><td className="max-w-xs truncate">{a.target}</td><td>{a.ip}</td></tr>
            ))}
          </tbody>
        </table>
      )}
    </div>
  );
}
