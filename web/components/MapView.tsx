"use client";
import * as maplibregl from "maplibre-gl";
import { type Map as MlMap, type StyleSpecification } from "maplibre-gl";
import { useEffect, useRef } from "react";

// Worker file is copied to /public/vendor by scripts/copy-maplibre-worker.mjs.
if (typeof window !== "undefined") maplibregl.setWorkerUrl("/vendor/maplibre-gl-worker.mjs");

export type Basemap = "streets" | "satellite" | "none";

// Study area: lon 73.20-73.65, lat 33.75-34.15
export const STUDY_BOUNDS: [number, number, number, number] = [73.2, 33.75, 73.65, 34.15];

const SOURCES = {
  streets: {
    type: "raster" as const,
    tiles: ["https://tile.openstreetmap.org/{z}/{x}/{y}.png"],
    tileSize: 256,
    maxzoom: 19,
    attribution: "© OpenStreetMap contributors",
  },
  // Sentinel-2 cloudless 2023 by EOX (CC BY-NC-SA 4.0; non-commercial use with attribution)
  satellite: {
    type: "raster" as const,
    tiles: ["https://tiles.maps.eox.at/wmts/1.0.0/s2cloudless-2023_3857/default/g/{z}/{y}/{x}.jpg"],
    tileSize: 256,
    maxzoom: 15,
    attribution:
      'Sentinel-2 cloudless 2023 by <a href="https://s2maps.eu" target="_blank" rel="noreferrer">EOX IT Services GmbH</a> (contains modified Copernicus Sentinel data 2023)',
  },
};

function style(base: Basemap): StyleSpecification {
  const s: StyleSpecification = {
    version: 8,
    sources: {},
    layers: [{ id: "bg", type: "background", paint: { "background-color": "#eef2f5" } }],
  };
  if (base !== "none") {
    s.sources.base = SOURCES[base];
    s.layers.push({ id: "base", type: "raster", source: "base" });
  }
  return s;
}

export default function MapView({
  basemap,
  onReady,
  className = "h-full w-full",
}: {
  basemap: Basemap;
  onReady: (map: MlMap) => void;
  className?: string;
}) {
  const div = useRef<HTMLDivElement>(null);
  const map = useRef<MlMap | null>(null);
  const ready = useRef(onReady);
  ready.current = onReady;

  useEffect(() => {
    if (!div.current) return;
    const m = new maplibregl.Map({
      container: div.current,
      style: style(basemap),
      bounds: STUDY_BOUNDS,
      maxBounds: [72.9, 33.55, 73.95, 34.35],
      attributionControl: { compact: true },
    });
    m.addControl(new maplibregl.NavigationControl({ showCompass: false }), "top-right");
    m.addControl(new maplibregl.ScaleControl({ unit: "metric" }), "bottom-left");
    m.on("load", () => {
      m.addSource("study", {
        type: "geojson",
        data: {
          type: "Feature",
          properties: {},
          geometry: {
            type: "Polygon",
            coordinates: [
              [
                [73.2, 33.75],
                [73.65, 33.75],
                [73.65, 34.15],
                [73.2, 34.15],
                [73.2, 33.75],
              ],
            ],
          },
        },
      });
      m.addLayer({ id: "study", type: "line", source: "study", paint: { "line-color": "#334155", "line-dasharray": [2, 2] } });
      ready.current(m);
    });
    map.current = m;
    return () => m.remove();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  // switch basemap without recreating the map
  useEffect(() => {
    const m = map.current;
    if (!m || !m.isStyleLoaded()) return;
    if (m.getLayer("base")) m.removeLayer("base");
    if (m.getSource("base")) m.removeSource("base");
    if (basemap !== "none") {
      m.addSource("base", SOURCES[basemap]);
      m.addLayer({ id: "base", type: "raster", source: "base" }, "study");
    }
  }, [basemap]);

  return <div ref={div} className={className} />;
}
