import { tr, type Lang } from "./i18n";

export type Reason =
  | { code: "slope"; value: number; unit: string }
  | { code: "near_river"; value: number; unit: string }
  | { code: "near_fault"; value: number; unit: string }
  | { code: "rain"; past_mm: number; forecast_mm: number; hourly_max_mm: number }
  | { code: "model_factor"; feature: string; effect: string };

const FEATURE: Record<string, { en: string; ur: string }> = {
  slope: { en: "slope steepness", ur: "ڈھلوان کی شدت" },
  northness: { en: "slope facing north/south", ur: "ڈھلوان کا رخ (شمال/جنوب)" },
  eastness: { en: "slope facing east/west", ur: "ڈھلوان کا رخ (مشرق/مغرب)" },
  profile_curv: { en: "slope shape (down-slope curvature)", ur: "ڈھلوان کی شکل (نیچے کی طرف خم)" },
  plan_curv: { en: "slope shape (across-slope curvature)", ur: "ڈھلوان کی شکل (آڑا خم)" },
  relief: { en: "local height difference", ur: "مقامی اونچائی کا فرق" },
  twi: { en: "wetness (water collects here)", ur: "نمی (پانی جمع ہونے کا امکان)" },
  elevation: { en: "elevation", ur: "بلندی" },
  dist_stream: { en: "distance to stream", ur: "نالے سے فاصلہ" },
  dist_fault: { en: "distance to active fault", ur: "فالٹ لائن سے فاصلہ" },
  clay: { en: "topsoil clay", ur: "مٹی میں چکنی مٹی کی مقدار" },
  sand: { en: "topsoil sand", ur: "مٹی میں ریت کی مقدار" },
};
const EFFECT: Record<string, { en: string; ur: string }> = {
  raises: { en: "raises the score", ur: "خطرہ بڑھاتا ہے" },
  lowers: { en: "lowers the score", ur: "خطرہ کم کرتا ہے" },
};

export function featureLabel(lang: Lang, f: string): string {
  return FEATURE[f]?.[lang] ?? f;
}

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
      return tr(lang, "r_model", { f: featureLabel(lang, r.feature), e: EFFECT[r.effect]?.[lang] ?? r.effect });
  }
}
