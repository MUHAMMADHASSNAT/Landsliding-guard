import { tr, type Lang } from "./i18n";

export type Reason =
  | { code: "slope"; value: number; unit: string }
  | { code: "near_river"; value: number; unit: string }
  | { code: "near_fault"; value: number; unit: string }
  | { code: "rain"; past_mm: number; forecast_mm: number; hourly_max_mm: number }
  | { code: "model_factor"; feature: string; effect: string };

export function reasonText(lang: Lang, r: Reason): string {
  switch (r.code) {
    case "slope":
      return tr(lang, "r_slope", { v: r.value });
    case "near_river":
      return tr(lang, "r_near_river", { v: r.value });
    case "near_fault":
      return tr(lang, "r_near_fault", { v: r.value });
    case "rain":
      return tr(lang, "r_rain", { p: r.past_mm, f: r.forecast_mm, h: r.hourly_max_mm });
    case "model_factor":
      return tr(lang, "r_model", { f: r.feature, e: r.effect });
  }
}
