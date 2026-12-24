"use client";
import { useEffect, useState } from "react";
import { api } from "@/lib/api";
import { usePrefs } from "@/lib/prefs";

export default function About() {
  const { t, lang } = usePrefs();
  const [stats, setStats] = useState<Record<string, number | string> | null>(null);
  useEffect(() => {
    api<Record<string, number | string>>("/api/sites/stats").then(setStats).catch(() => undefined);
  }, []);
  const ur = lang === "ur";
  return (
    <div className="mx-auto max-w-3xl space-y-4 p-4 text-sm leading-relaxed">
      <h1 className="text-lg font-semibold">{t("app")}</h1>
      <div className="rounded border border-red-300 bg-red-50 p-3 font-semibold text-red-900">{t("disclaimer")}</div>
      {ur ? (
        <>
          <p>یہ دو طلبہ کا فائنل ایئر پراجیکٹ ہے۔ نقشہ مری، ایکسپریس وے، نتھیا گلی اور کوہالہ کی سڑکوں کو زیادہ سے زیادہ 100 میٹر کے حصوں میں بانٹ کر ہر حصے کا خطرہ دکھاتا ہے۔ بنیادی خطرہ ایک علاقائی ماڈل (XGBoost) سے آتا ہے جو کشمیر 2005 زلزلے اور کاغان وادی کی لینڈ سلائیڈز پر سیکھا گیا ہے، اور بارش ہونے پر سطح بڑھائی جاتی ہے۔</p>
          <p>بارش کا اصول ایک سادہ، قابلِ تبدیلی قاعدہ ہے، تربیت یافتہ پیش گوئی نہیں۔ مری کے لیے ابھی کافی تصدیق شدہ لینڈ سلائیڈ مقامات موجود نہیں، اس لیے نتائج تجرباتی ہیں۔</p>
        </>
      ) : (
        <>
          <p>
            This is a two-student final-year project. Roads around Murree, the Expressway, Nathia Gali side roads and Kohala are cut into
            pieces of up to 100 m. Each piece gets a relative susceptibility score from a regional XGBoost model trained on mapped
            landslides of the 2005 Kashmir earthquake and the Kaghan valley (terrain, streams, faults and soil), and its level is raised
            by recent and forecast rain using a simple, documented and configurable rule.
          </p>
          <p>
            <b>What it is not:</b> it is not a trained rainfall forecast and it is not validated for Murree, because no public, dated and
            verified Murree landslide inventory exists yet. The labelling page exists so that people can build one. Until enough sites are
            verified by two different people, the map stays labelled “{t("experimental")}”.
          </p>
        </>
      )}
      {stats && (
        <div className="card text-xs">
          Murree sites — Unverified: {stats.Unverified} · Verified: {stats.Verified} · Rejected: {stats.Rejected} · Verified + second check:{" "}
          {stats.verified_and_second_checked} (target {stats.target})
        </div>
      )}
      <h2 className="font-semibold">Data</h2>
      <ul className="list-disc ps-5">
        <li>Roads: © OpenStreetMap contributors (ODbL)</li>
        <li>Terrain: Copernicus GLO-30 DEM (© DLR e.V. 2010–2014 and © Airbus Defence and Space GmbH 2014–2018, provided under COPERNICUS by the EU and ESA)</li>
        <li>Rain: Open-Meteo forecast API (CC BY 4.0)</li>
        <li>Satellite basemap: Sentinel-2 cloudless 2023 by EOX IT Services GmbH (CC BY-NC-SA 4.0)</li>
        <li>Training inventories and full source list: see DATA.md in the project repository</li>
      </ul>
      <p className="text-xs text-slate-500">No official logos are used. PDMA, NHA and NDMA are named only so that users know whom to follow.</p>
    </div>
  );
}
