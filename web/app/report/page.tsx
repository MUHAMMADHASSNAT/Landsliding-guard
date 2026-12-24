"use client";
import * as maplibregl from "maplibre-gl";
import { type Map as MlMap } from "maplibre-gl";
import { useCallback, useRef, useState } from "react";
import MapView from "@/components/MapView";
import { api } from "@/lib/api";
import { usePrefs } from "@/lib/prefs";

// In low-data mode the photo is shrunk in the browser before upload.
async function shrink(file: File, maxSide = 1280): Promise<Blob> {
  const img = await createImageBitmap(file);
  const s = Math.min(1, maxSide / Math.max(img.width, img.height));
  const c = document.createElement("canvas");
  c.width = Math.round(img.width * s);
  c.height = Math.round(img.height * s);
  c.getContext("2d")!.drawImage(img, 0, 0, c.width, c.height);
  return new Promise((res) => c.toBlob((b) => res(b!), "image/jpeg", 0.75));
}

export default function ReportPage() {
  const { t, lowBw } = usePrefs();
  const marker = useRef<maplibregl.Marker | null>(null);
  const [pos, setPos] = useState<{ lat: number; lon: number } | null>(null);
  const [desc, setDesc] = useState("");
  const [file, setFile] = useState<File | null>(null);
  const [msg, setMsg] = useState<string | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const onReady = useCallback((m: MlMap) => {
    const place = (lng: number, lat: number) => {
      setPos({ lat, lon: lng });
      marker.current?.remove();
      marker.current = new maplibregl.Marker({ color: "#7c3aed" }).setLngLat([lng, lat]).addTo(m);
    };
    m.on("click", (e) => place(e.lngLat.lng, e.lngLat.lat));
  }, []);

  const submit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!pos) return setErr(t("pick_location"));
    setBusy(true);
    setErr(null);
    try {
      const fd = new FormData();
      fd.set("lat", String(pos.lat));
      fd.set("lon", String(pos.lon));
      fd.set("description", desc);
      if (file) fd.set("photo", lowBw ? new File([await shrink(file)], "photo.jpg", { type: "image/jpeg" }) : file);
      const r = await api<{ message: string }>("/api/reports", { method: "POST", body: fd });
      setMsg(t("sent_ok"));
      setDesc("");
      setFile(null);
      void r;
    } catch (e2) {
      setErr((e2 as Error).message);
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="flex flex-1 flex-col md:flex-row">
      <div className="h-[50vh] flex-none md:h-auto md:flex-1">
        <MapView basemap={lowBw ? "none" : "streets"} onReady={onReady} />
      </div>
      <form onSubmit={submit} className="w-full space-y-3 border-s border-slate-200 bg-white p-3 text-sm md:w-96">
        <h1 className="font-semibold">{t("report_title")}</h1>
        <p className="text-slate-600">{t("report_help")}</p>
        <div className="text-xs">
          {t("location")}: {pos ? `${pos.lat.toFixed(5)}, ${pos.lon.toFixed(5)}` : t("pick_location")}
        </div>
        <button type="button" className="btn" onClick={() =>
          navigator.geolocation?.getCurrentPosition((p) => setPos({ lat: p.coords.latitude, lon: p.coords.longitude }))}>
          {t("my_location")}
        </button>
        <label className="block">
          {t("description")}
          <textarea className="input mt-1" rows={4} minLength={10} maxLength={2000} required value={desc}
            onChange={(e) => setDesc(e.target.value)} />
        </label>
        <label className="block">
          {t("photo")}
          <input className="mt-1 block text-xs" type="file" accept="image/jpeg,image/png,image/webp"
            onChange={(e) => setFile(e.target.files?.[0] ?? null)} />
        </label>
        <button className="btn-primary" disabled={busy}>{busy ? t("loading") : t("submit")}</button>
        {msg && <div className="text-green-800">{msg}</div>}
        {err && <div className="text-red-700">{err}</div>}
      </form>
    </div>
  );
}
