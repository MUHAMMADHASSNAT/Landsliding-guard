"""Rainfall before each dated, geocoded Murree report, from CHIRPS v3 daily (rnl).

CHIRPS3 (Climate Hazards Center, public domain / CC BY 4.0), DOI 10.15780/G2JQ0P;
Funk et al. (2026) Sci Data 13, 718. Daily values are disaggregated from pentads
(see the CHIRPS3 daily readme), so 1-day totals are rough; 3/7/14-day totals are
more meaningful. Reads single pixels remotely (no full-file download).

This is a sanity check of the rain rule's thresholds on a handful of events, NOT a
validation (n is tiny and the news dates are approximate).
Writes results/chirps_event_rain.csv
"""
from __future__ import annotations

import csv
import json
import sys
from datetime import date, timedelta
from pathlib import Path

import rasterio
from rasterio.windows import Window

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from lsg.config import MURREE, RESULTS, ROOT  # noqa: E402

BASE = "https://data.chc.ucsb.edu/products/CHIRPS/v3.0/daily/final/rnl/{y}/chirps-v3.0.rnl.{y}.{m:02d}.{d:02d}.tif"
DAYS = 14


def daily(lat: float, lon: float, day: date) -> float | None:
    url = "/vsicurl/" + BASE.format(y=day.year, m=day.month, d=day.day)
    try:
        with rasterio.open(url) as s:
            r, c = s.index(lon, lat)
            v = float(s.read(1, window=Window(c, r, 1, 1))[0, 0])
            return None if v < 0 else v
    except Exception as e:  # noqa: BLE001
        print(f"    {day}: not available ({type(e).__name__})", flush=True)
        return None


def main() -> None:
    rule = json.loads((ROOT / "config" / "risk_rule.json").read_text())
    reports = [r for r in csv.DictReader((MURREE / "news_reports.csv").open(encoding="utf-8"))
               if r["geocoded"] == "True" and r["date"]]
    out, seen = [], set()
    for r in reports:
        key = (r["lat"], r["lon"], r["date"])
        if key in seen:
            continue
        seen.add(key)
        d0 = date.fromisoformat(r["date"])
        vals = [daily(float(r["lat"]), float(r["lon"]), d0 - timedelta(days=k)) for k in range(DAYS)]
        got = [v for v in vals if v is not None]
        row = dict(rid=r["rid"], place=r["place"], report_date=r["date"], date_accuracy=r.get("date_accuracy", ""),
                   days_available=len(got))
        for n in (1, 3, 7, 14):
            part = vals[:n]
            row[f"rain_{n}d_mm"] = round(sum(part), 1) if all(v is not None for v in part) else ""
        t3 = row["rain_3d_mm"]
        row["rule_bump_from_3day_total"] = "" if t3 == "" else (
            2 if t3 >= rule["rain"]["bump2_total_mm"] else 1 if t3 >= rule["rain"]["bump1_total_mm"] else 0)
        out.append(row)
        print(row, flush=True)
    with (RESULTS / "chirps_event_rain.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(out[0]))
        w.writeheader()
        w.writerows(out)
    print("written results/chirps_event_rain.csv")


if __name__ == "__main__":
    main()
