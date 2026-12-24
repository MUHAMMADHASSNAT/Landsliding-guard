import { describe, expect, it } from "vitest";
import { dict, tr } from "../lib/i18n";
import { reasonText } from "../lib/reasons";

describe("translations", () => {
  it("English and Urdu have the same keys, none empty", () => {
    const en = Object.keys(dict.en).sort();
    const ur = Object.keys(dict.ur).sort();
    expect(ur).toEqual(en);
    for (const k of en) {
      expect(dict.en[k as keyof typeof dict.en].trim()).not.toBe("");
      expect(dict.ur[k as keyof typeof dict.ur].trim()).not.toBe("");
    }
  });

  it("never calls a route safe (only 'not guaranteed safe')", () => {
    for (const [k, v] of Object.entries(dict.en)) {
      if (/\bsafe\b/i.test(v)) expect(v, k).toMatch(/no route is guaranteed safe|not.*safe|never.*safe/i);
    }
  });

  it("keeps the official-warning disclaimer", () => {
    const all = Object.values(dict.en).join(" ");
    expect(all).toMatch(/not an official warning/i);
    expect(all).toMatch(/PDMA/);
  });

  it("fills placeholders", () => {
    const s = tr("en", "verified_sites", { n: 3, need: 30 });
    expect(s).toContain("3");
    expect(s).toContain("30");
    expect(s).not.toMatch(/\{\w+\}/);
  });
});

describe("reason text", () => {
  it("renders every reason code in both languages without leftover placeholders", () => {
    const reasons = [
      { code: "slope", value: 38, unit: "deg" },
      { code: "near_river", value: 40, unit: "m" },
      { code: "near_fault", value: 900, unit: "m" },
      { code: "rain", past_mm: 12, forecast_mm: 30, hourly_max_mm: 6 },
      { code: "model_factor", feature: "slope", effect: "raises" },
    ] as const;
    for (const lang of ["en", "ur"] as const) {
      for (const r of reasons) {
        const s = reasonText(lang, r);
        expect(s.length).toBeGreaterThan(3);
        expect(s).not.toMatch(/\{\w+\}/);
      }
    }
    expect(reasonText("en", reasons[0])).toContain("38");
  });
});

describe("model factor labels", () => {
  it("translates known features and keeps unknown names", async () => {
    const { featureLabel } = await import("../lib/reasons");
    expect(featureLabel("en", "twi")).toMatch(/wetness/);
    expect(featureLabel("ur", "slope")).not.toBe("slope");
    expect(featureLabel("en", "unknown_x")).toBe("unknown_x");
    expect(reasonText("en", { code: "model_factor", feature: "slope", effect: "raises" })).toMatch(/slope steepness.*raises/);
  });
});
