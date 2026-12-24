"""Mark POSSIBLE landslides near dated Murree reports from Sentinel-2 vegetation loss.

For every geocoded, dated news report (data/murree/news_reports.csv):
  * window = 4 x 4 km around the geocoded place (the place is only a centroid)
  * BEFORE = median of clear Sentinel-2 L2A pixels, 90..5 days before the date
  * AFTER  = median of clear pixels, 3..60 days after the date
  * clear  = SCL classes 4 (vegetation), 5 (bare), 6 (water), 7 (unclassified)
  * candidate pixel: NDVI_before >= 0.35, NDVI_after < 0.30,
    dNDVI - median(dNDVI of window) <= -0.20, slope >= 15 deg,
    not WorldCover cropland (40) or built-up (50) when WorldCover is available
  * at least 3 usable scenes on each side, else the report is skipped
  * connected groups >= 5 pixels (500 m2) become candidate polygons

Every result is status "Unverified", confidence "low": a pointer for a human to
check, nothing more. Imagery: Copernicus Sentinel-2 (ESA) via the Microsoft
Planetary Computer STAC API (free, no key).
"""
from __future__ import annotations

import csv
import sys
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
CLEAR = (4, 5, 6, 7)
HALF = 2000  # m, half window
TODAY = date(2026, 12, 24)
MIN_SCENES = 3  # clear scenes needed on each side, else cloud residue dominates


def search(catalog, bounds_ll, start: date, end: date):
    s = catalog.search(collections=["sentinel-2-l2a"], bbox=bounds_ll,
                       datetime=f"{start.isoformat()}/{end.isoformat()}",
                       query={"eo:cloud_cover": {"lt": 60}})
    return list(s.items())


def read_band(href: str, dst_bounds, shp, resampling=Resampling.bilinear) -> np.ndarray:
    dst_tr = rasterio.transform.from_bounds(*dst_bounds, shp[1], shp[0])
    out = np.full(shp, np.nan, dtype="float32")
    with rasterio.open(href) as src:
        b = transform_bounds(UTM, src.crs, *dst_bounds)
        win = from_bounds(*b, transform=src.transform).round_offsets().round_lengths()
        data = src.read(1, window=win, boundless=True, fill_value=0).astype("float32")
        reproject(data, out, src_transform=src.window_transform(win), src_crs=src.crs, src_nodata=0,
                  dst_transform=dst_tr, dst_crs=UTM, dst_nodata=np.nan, resampling=resampling)
    return out


def composite(items, dst_bounds, shp):
    stack, used = [], []
    for it in items:
        try:
            scl = read_band(it.assets["SCL"].href, dst_bounds, shp, Resampling.nearest)
            ok = np.isin(scl, CLEAR)
            if ok.mean() < 0.3:
                continue
            red = read_band(it.assets["B04"].href, dst_bounds, shp)
            nir = read_band(it.assets["B08"].href, dst_bounds, shp)
            ndvi = (nir - red) / np.maximum(nir + red, 1)
            stack.append(np.where(ok, ndvi, np.nan))
            used.append(it.id)
        except Exception as e:  # noqa: BLE001
            print("    skip item", it.id, type(e).__name__, flush=True)
    if not stack:
        return None, []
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
        entry = dict(rid=r["rid"], date=r["date"], place=r["place"], scenes_before=0, scenes_after=0,
                     candidates=0, note="")
        if d + timedelta(days=20) > TODAY:
            entry["note"] = "too recent for an after-image window"
            log.append(entry)
            continue
        pt = gpd.GeoSeries.from_xy([float(r["lon"])], [float(r["lat"])], crs=4326).to_crs(UTM)[0]
        bnds = (pt.x - HALF, pt.y - HALF, pt.x + HALF, pt.y + HALF)
        shp = (int(2 * HALF / 10), int(2 * HALF / 10))
        bll = transform_bounds(UTM, "EPSG:4326", *bnds)
        pre_items = search(catalog, bll, d - timedelta(days=90), d - timedelta(days=5))
        post_items = search(catalog, bll, d + timedelta(days=3), d + timedelta(days=60))
        print(f"{r['rid']} {r['date']} {r['place'][:30]}: {len(pre_items)} before / {len(post_items)} after scenes",
              flush=True)
        pre, pre_ids = composite(pre_items, bnds, shp)
        post, post_ids = composite(post_items, bnds, shp)
        entry.update(scenes_before=len(pre_ids), scenes_after=len(post_ids))
        if pre is None or post is None or len(pre_ids) < MIN_SCENES or len(post_ids) < MIN_SCENES:
            entry["note"] = f"fewer than {MIN_SCENES} clear scenes before or after - no candidates (cloud)"
            log.append(entry)
            continue
        slope = sample_raster(FEATURES / "murree" / "slope.tif", bnds, shp)
        lc = np.zeros(shp, dtype="float32")
        for f in wc:
            v = sample_raster(f, bnds, shp, Resampling.nearest)
            lc = np.where(np.isnan(v) | (v == 0), lc, v)
        dn = post - pre
        dn_rel = dn - np.nanmedian(dn)
        with np.errstate(invalid="ignore"):
            cand = (pre >= 0.35) & (post < 0.30) & (dn_rel <= -0.20) & (slope >= 15) & ~np.isin(lc, (40, 50))
        cand = ndimage.binary_opening(cand, iterations=1)
        lab, n = ndimage.label(cand)
        sizes = ndimage.sum(cand, lab, range(1, n + 1))
        tr = rasterio.transform.from_bounds(*bnds, shp[1], shp[0])
        k = 0
        for geom, val in shapes(lab.astype("int32"), mask=lab > 0, transform=tr):
            if sizes[int(val) - 1] < 5:
                continue
            g = shape(geom)
            k += 1
            c = gpd.GeoSeries([g.representative_point()], crs=UTM).to_crs(4326)[0]
            mean_dn = float(np.nanmean(dn_rel[lab == int(val)]))
            cid = f"MUR-S2-{r['rid']}-{k:02d}"
            rows.append(dict(id=cid, lat=round(c.y, 5), lon=round(c.x, 5), date=r["date"],
                             date_accuracy=f"between S2 medians: {len(pre_ids)} scenes before, {len(post_ids)} after",
                             type="possible landslide (vegetation loss on slope)", source="Sentinel-2 L2A NDVI change",
                             source_url=r["url"], confidence="low", status="Unverified",
                             labelled_by="script:s2-ndvi-change", verified_by="", location_accuracy="10 m pixel polygon",
                             notes=(f"Near report {r['rid']} ({r['place']}). Area {g.area:.0f} m2, relative dNDVI "
                                    f"{mean_dn:.2f}. Could be a landslide, construction, fire, logging or cloud "
                                    f"residue; needs a human check.")))
            polys.append(dict(id=cid, report=r["rid"], area_m2=round(g.area), d_ndvi=round(mean_dn, 3), geometry=g))
        entry["candidates"] = k
        log.append(entry)
    merge_rows(rows, replace_prefix="MUR-S2-")
    (MURREE / "s2_candidates.geojson").unlink(missing_ok=True)
    if polys:
        gpd.GeoDataFrame(polys, crs=UTM).to_crs(4326).to_file(MURREE / "s2_candidates.geojson", driver="GeoJSON")
    with (RESULTS / "s2_change_log.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(log[0]))
        w.writeheader()
        w.writerows(log)
    for e in log:
        print(e)


if __name__ == "__main__":
    main()
