import type { Map as MlMap } from "maplibre-gl";
import { LEVEL_COLOR } from "@/lib/i18n";

const COLOR = ["match", ["get", "level"], "green", LEVEL_COLOR.green, "yellow", LEVEL_COLOR.yellow, "orange",
  LEVEL_COLOR.orange, "red", LEVEL_COLOR.red, "#999"] as unknown as string;

export function addSegmentLayers(m: MlMap, id: string, width: number) {
  m.addSource(id, { type: "geojson", data: { type: "FeatureCollection", features: [] } });
  m.addLayer({
    id: `${id}-line`, type: "line", source: id,
    paint: { "line-color": COLOR, "line-width": ["interpolate", ["linear"], ["zoom"], 9, width * 0.6, 15, width * 2.5] },
    layout: { "line-cap": "round" },
  });
  m.addLayer({
    id: `${id}-closed`, type: "line", source: id, filter: ["==", ["get", "closed"], true],
    paint: { "line-color": "#000", "line-width": 3, "line-dasharray": [1, 1] },
  });
}

