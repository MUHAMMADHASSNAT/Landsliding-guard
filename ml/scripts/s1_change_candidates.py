"""Mark POSSIBLE landslides near dated Murree reports from Sentinel-1 radar backscatter change.

Radar sees through cloud, so it can help in the monsoon when Sentinel-2 has no clear scene
(see results/s2_change_log.csv). For every geocoded, dated report inside the study area
(data/murree/news_reports.csv):
  * window = 4 x 4 km around the geocoded place (the place is only a centroid)
  * imagery = Sentinel-1 RTC (terrain-corrected gamma0, 10 m), Microsoft Planetary Computer, free, no key
  * one relative orbit only (the one with most scenes in both windows), so geometry is identical
  * BEFORE = median VV (dB) of scenes 60..3 days before the date; AFTER = 3..36 days after
  * at least 2 scenes on each side, else the report is skipped
  * candidate pixel: |dVV - median(dVV of window)| >= 3 dB, slope >= 15 deg, not built-up or
    water (WorldCover 50/80), not radar shadow (VV < -22 dB before or after)
  * 3x3 median filter on dVV (speckle), connected groups >= 10 pixels (1,000 m2)

Every result is status "Unverified", confidence "low": a pointer for a human to check on the
labelling page. Backscatter also changes with soil moisture, snow, vegetation, construction
and residual layover, so most candidates will NOT be landslides.

  .venv\\Scripts\\python ml\\scripts\\s1_change_candidates.py
"""
from __future__ import annotations

import csv
import sys
from collections import Counter
from datetime import date, timedelta
from pathlib import Path

import geopandas as gpd
import numpy as np
import rasterio
from rasterio.features import shapes
from rasterio.warp import Resampling, reproject, transform_bounds
from rasterio.windows import from_bounds
from scipy import ndimage
from shapely.geometry import shape

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from lsg.config import FEATURES, MURREE, RAW, RESULTS, UTM  # noqa: E402
from lsg.inventory import merge_rows  # noqa: E402

STAC = "https://planetarycomputer.microsoft.com/api/stac/v1"
HALF = 2000          # m, half window
TODAY = date(2026, 12, 24)
MIN_SCENES = 2
DB_CHANGE = 3.0      # dB, relative to the window median
SHADOW_DB = -22.0
MIN_PIXELS = 10


def search(catalog, bounds_ll, start: date, end: date):
    s = catalog.search(collections=["sentinel-1-rtc"], bbox=bounds_ll, datetime=f"{start.isoformat()}/{end.isoformat()}")
    return list(s.items())


def read_vv_db(href: str, dst_bounds, shp) -> np.ndarray:
    dst_tr = rasterio.transform.from_bounds(*dst_bounds, shp[1], shp[0])
    out = np.full(shp, np.nan, dtype="float32")
    with rasterio.open(href) as src:
        b = transform_bounds(UTM, src.crs, *dst_bounds)
        win = from_bounds(*b, transform=src.transform).round_offsets().round_lengths()
        data = src.read(1, window=win, boundless=True, fill_value=0).astype("float32")
        reproject(data, out, src_transform=src.window_transform(win), src_crs=src.crs, src_nodata=0,
                  dst_transform=dst_tr, dst_crs=UTM, dst_nodata=np.nan, resampling=Resampling.bilinear)
    with np.errstate(divide="ignore", invalid="ignore"):
        return np.where(out > 0, 10 * np.log10(out), np.nan)


def composite(items, dst_bounds, shp):
    stack, used = [], []
    for it in items:
        try:
            stack.append(read_vv_db(it.assets["vv"].href, dst_bounds, shp))
            used.append(it.id)
        except Exception as e:  # noqa: BLE001
            print(f"   skip {it.id}: {type(e).__name__}", flush=True)
    if not stack:
        return None, used
    with np.errstate(all="ignore"):
        return np.nanmedian(np.stack(stack), axis=0), used


def sample_raster(path: Path, dst_bounds, shp, resampling=Resampling.bilinear):
    dst_tr = rasterio.transform.from_bounds(*dst_bounds, shp[1], shp[0])
    out = np.full(shp, np.nan, dtype="float32")
    with rasterio.open(path) as src:
        reproject(rasterio.band(src, 1), out, dst_transform=dst_tr, dst_crs=UTM, resampling=resampling,
                  dst_nodata=np.nan)
    return out


def main() -> None:
    import planetary_computer
    import pystac_client

    catalog = pystac_client.Client.open(STAC, modifier=planetary_computer.sign_inplace)
    reports = [r for r in csv.DictReader((MURREE / "news_reports.csv").open(encoding="utf-8"))
               if r["geocoded"] == "True" and r["inside_study_area"] == "True"]
    done, rows, polys, log = set(), [], [], []
    wc = sorted((RAW / "worldcover").glob("*.tif"))
    for r in reports:
        key = (r["lat"], r["lon"], r["date"])
        if key in done:
            continue
        done.add(key)
        d = date.fromisoformat(r["date"])
        entry = dict(rid=r["rid"], date=r["date"], place=r["place"], orbit="", scenes_before=0, scenes_after=0,
                     candidates=0, note="")
        if d + timedelta(days=15) > TODAY:
            entry["note"] = "too recent for an after-image window"
            log.append(entry)
            continue
        pt = gpd.GeoSeries.from_xy([float(r["lon"])], [float(r["lat"])], crs=4326).to_crs(UTM)[0]
        bnds = (pt.x - HALF, pt.y - HALF, pt.x + HALF, pt.y + HALF)
        shp = (int(2 * HALF / 10), int(2 * HALF / 10))
        bll = transform_bounds(UTM, "EPSG:4326", *bnds)
        pre_all = search(catalog, bll, d - timedelta(days=60), d - timedelta(days=3))
        post_all = search(catalog, bll, d + timedelta(days=3), d + timedelta(days=36))
        both = Counter(i.properties.get("sat:relative_orbit") for i in pre_all) & \
            Counter(i.properties.get("sat:relative_orbit") for i in post_all)
        if not both:
            entry["note"] = f"no common orbit ({len(pre_all)} scenes before, {len(post_all)} after)"
            log.append(entry)
            print(f"{r['rid']}: {entry['note']}", flush=True)
            continue
        orbit = max(both, key=both.get)          # Counter & keeps the smaller count per orbit
        pre_items = [i for i in pre_all if i.properties.get("sat:relative_orbit") == orbit]
        post_items = [i for i in post_all if i.properties.get("sat:relative_orbit") == orbit]
        print(f"{r['rid']} {r['date']} {r['place'][:30]}: orbit {orbit}, {len(pre_items)} before / "
              f"{len(post_items)} after", flush=True)
        pre, pre_ids = composite(pre_items, bnds, shp)
        post, post_ids = composite(post_items, bnds, shp)
        entry.update(orbit=orbit, scenes_before=len(pre_ids), scenes_after=len(post_ids))
        if pre is None or post is None or len(pre_ids) < MIN_SCENES or len(post_ids) < MIN_SCENES:
            entry["note"] = f"fewer than {MIN_SCENES} scenes before or after on one orbit - no candidates"
            log.append(entry)
            continue
        slope = sample_raster(FEATURES / "murree" / "slope.tif", bnds, shp)
        lc = np.zeros(shp, dtype="float32")
        for f in wc:
            v = sample_raster(f, bnds, shp, Resampling.nearest)
            lc = np.where(np.isnan(v) | (v == 0), lc, v)
        dvv = ndimage.median_filter(np.nan_to_num(post - pre, nan=0.0), size=3)
        rel = dvv - np.nanmedian(dvv)
        with np.errstate(invalid="ignore"):
            cand = ((np.abs(rel) >= DB_CHANGE) & (slope >= 15) & ~np.isin(lc, (50, 80))
                    & (pre > SHADOW_DB) & (post > SHADOW_DB))
        cand = ndimage.binary_opening(cand, iterations=1)
        lab, n = ndimage.label(cand)
        sizes = ndimage.sum(cand, lab, range(1, n + 1))
        tr = rasterio.transform.from_bounds(*bnds, shp[1], shp[0])
        k = 0
        for geom, val in shapes(lab.astype("int32"), mask=lab > 0, transform=tr):
            if sizes[int(val) - 1] < MIN_PIXELS:
                continue
            g = shape(geom)
            k += 1
            c = gpd.GeoSeries([g.representative_point()], crs=UTM).to_crs(4326)[0]
            mean_d = float(np.nanmean(rel[lab == int(val)]))
            cid = f"MUR-S1-{r['rid']}-{k:02d}"
            rows.append(dict(id=cid, lat=round(c.y, 5), lon=round(c.x, 5), date=r["date"],
                             date_accuracy=f"between S1 medians (orbit {orbit}): {len(pre_ids)} scenes before, "
                                           f"{len(post_ids)} after",
                             type="possible landslide (radar backscatter change on slope)",
                             source="Sentinel-1 RTC VV change", source_url=r["url"], confidence="low",
                             status="Unverified", labelled_by="script:s1-vv-change", verified_by="",
                             location_accuracy="10 m pixel polygon",
                             notes=(f"Near report {r['rid']} ({r['place']}). Area {g.area:.0f} m2, relative dVV "
                                    f"{mean_d:+.1f} dB. Could be a landslide, soil moisture, snow, vegetation, "
                                    f"construction or radar geometry; needs a human check.")))
            polys.append(dict(id=cid, report=r["rid"], area_m2=round(g.area), d_vv_db=round(mean_d, 2), geometry=g))
        entry["candidates"] = k
        log.append(entry)
    merge_rows(rows, replace_prefix="MUR-S1-")
    (MURREE / "s1_candidates.geojson").unlink(missing_ok=True)
    if polys:
        gpd.GeoDataFrame(polys, crs=UTM).to_crs(4326).to_file(MURREE / "s1_candidates.geojson", driver="GeoJSON")
    with (RESULTS / "s1_change_log.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(log[0]))
        w.writeheader()
        w.writerows(log)
    for e in log:
        print(e)


if __name__ == "__main__":
    main()
