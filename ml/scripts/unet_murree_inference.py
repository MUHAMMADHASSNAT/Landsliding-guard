"""Run the trained U-Net over Murree and send detections to the labelling page as Unverified.

  python ml/scripts/unet_murree_inference.py --model models/unet_l4s.pt --start 2026-10-01 --end 2026-11-30

Safeguards:
  * refuses to write candidates unless the model's held-out test F1 (results/unet_metrics*.json)
    is >= --min-f1 (default 0.5); --dry-run writes only a GeoJSON preview, never the inventory
  * every detection is status "Unverified", confidence "low": a pointer for a human
  * cloud/snow/water pixels (Sentinel-2 SCL) are masked; detections need slope >= 15 deg,
    area >= 900 m2 and must not be WorldCover built-up (50) or water (80)

Imagery: one clear Sentinel-2 L2A scene (Planetary Computer, free) per 4 km window.
Band values are quantile-matched to the Landslide4Sense training distribution, because
the L4S authors' exact rescaling is not documented; this is an approximation and a
known source of domain shift (see MODEL_CARD.md).
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import geopandas as gpd
import numpy as np
import rasterio
import torch
from rasterio.features import shapes
from rasterio.warp import Resampling, transform_bounds
from scipy import ndimage
from shapely.geometry import shape

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from lsg.config import FEATURES, MURREE, RAW, RESULTS, ROOT, STUDY_BBOX, UTM  # noqa: E402
from lsg.inventory import merge_rows  # noqa: E402
from lsg.unet import UNet  # noqa: E402

sys.path.insert(0, str(Path(__file__).resolve().parent))
from s2_change_candidates import STAC, read_band, sample_raster  # noqa: E402

S2_BANDS = ["B01", "B02", "B03", "B04", "B05", "B06", "B07", "B08", "B09", "B11", "B12"]  # + slope + DEM = 13
CLEAR = (4, 5, 7)  # vegetation, bare, unclassified (no water, cloud, shadow, snow)
WIN = 4000  # m
PATCH, STRIDE = 128, 96


def quantile_match(x: np.ndarray, ref_q: np.ndarray) -> np.ndarray:
    ok = np.isfinite(x)
    if ok.sum() < 100:
        return x
    src_q = np.percentile(x[ok], np.arange(101))
    out = np.full_like(x, np.nan)
    out[ok] = np.interp(x[ok], src_q, ref_q)
    return out


def predict(model, x: np.ndarray, mean, std) -> np.ndarray:
    c, h, w = x.shape
    x = np.nan_to_num((x - mean[:, None, None]) / std[:, None, None])
    acc = np.zeros((h, w), "float32"); cnt = np.zeros((h, w), "float32")
    ys = list(range(0, max(1, h - PATCH + 1), STRIDE)) + [max(0, h - PATCH)]
    xs = list(range(0, max(1, w - PATCH + 1), STRIDE)) + [max(0, w - PATCH)]
    with torch.no_grad():
        for i in sorted(set(ys)):
            for j in sorted(set(xs)):
                t = torch.from_numpy(np.ascontiguousarray(x[None, :, i:i + PATCH, j:j + PATCH])).float()
                acc[i:i + PATCH, j:j + PATCH] += torch.sigmoid(model(t))[0, 0].numpy()
                cnt[i:i + PATCH, j:j + PATCH] += 1
    return acc / np.maximum(cnt, 1)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", default=str(ROOT / "models" / "unet_l4s.pt"))
    ap.add_argument("--metrics", default=str(RESULTS / "unet_metrics.json"))
    ap.add_argument("--start", default="2026-10-01")
    ap.add_argument("--end", default="2026-11-30")
    ap.add_argument("--min-f1", type=float, default=0.5)
    ap.add_argument("--max-windows", type=int, default=0, help="for testing: stop after N windows")
    ap.add_argument("--dry-run", action="store_true", help="write a preview GeoJSON only, not the inventory")
    a = ap.parse_args()

    metrics = json.loads(Path(a.metrics).read_text()) if Path(a.metrics).exists() else {}
    f1 = metrics.get("test_heldout", {}).get("f1", 0.0)
    if f1 < a.min_f1 and not a.dry_run:
        raise SystemExit(f"held-out test F1 {f1:.3f} < {a.min_f1}: model too weak to send candidates to "
                         "labellers. Train the full model first (notebook), or use --dry-run.")
    ck = torch.load(a.model, weights_only=False, map_location="cpu")
    model = UNet(base=ck["base"]); model.load_state_dict(ck["state"]); model.eval()
    mean, std, refq, thr = ck["mean"], ck["std"], ck["quantiles"], ck["thr"]

    import planetary_computer
    import pystac_client
    cat = pystac_client.Client.open(STAC, modifier=planetary_computer.sign_inplace)
    full = gpd.GeoSeries.from_xy([STUDY_BBOX[0], STUDY_BBOX[2]], [STUDY_BBOX[1], STUDY_BBOX[3]], crs=4326).to_crs(UTM)
    x0, y0, x1, y1 = full[0].x, full[0].y, full[1].x, full[1].y
    wc = sorted((RAW / "worldcover").glob("*.tif"))
    rows, polys, n_win = [], [], 0
    for wy in np.arange(y0, y1, WIN):
        for wx in np.arange(x0, x1, WIN):
            if a.max_windows and n_win >= a.max_windows:
                break
            n_win += 1
            b = (wx, wy, wx + WIN, wy + WIN)
            shp = (WIN // 10, WIN // 10)
            items = sorted(cat.search(collections=["sentinel-2-l2a"], bbox=transform_bounds(UTM, 4326, *b),
                                      datetime=f"{a.start}/{a.end}", query={"eo:cloud_cover": {"lt": 20}}).items(),
                           key=lambda it: it.properties["eo:cloud_cover"])
            scene = None
            for it in items[:4]:
                scl = read_band(it.assets["SCL"].href, b, shp, Resampling.nearest)
                if np.isin(scl, CLEAR).mean() > 0.8:
                    scene = it
                    break
            if scene is None:
                print(f"window {n_win}: no clear scene", flush=True)
                continue
            bands = [read_band(scene.assets[k].href, b, shp) for k in S2_BANDS]
            slope = sample_raster(FEATURES / "murree" / "slope.tif", b, shp)
            dem = sample_raster(FEATURES / "murree" / "elevation.tif", b, shp)
            x = np.stack(bands + [slope, dem])
            x = np.stack([quantile_match(x[i], refq[i]) for i in range(x.shape[0])])
            p = predict(model, x, mean, std)
            ok = np.isin(scl, CLEAR) & (slope >= 15)
            if wc:
                lc = sample_raster(wc[0], b, shp, Resampling.nearest)
                ok &= ~np.isin(lc, (50, 80))
            det = (p >= thr) & ok
            lab, n = ndimage.label(det)
            tr = rasterio.transform.from_bounds(*b, shp[1], shp[0])
            for geom, val in shapes(lab.astype("int32"), mask=lab > 0, transform=tr):
                g = shape(geom)
                if g.area < 900:
                    continue
                c = gpd.GeoSeries([g.representative_point()], crs=UTM).to_crs(4326)[0]
                cid = f"MUR-UNET-{len(polys) + 1:04d}"
                pm = float(p[lab == int(val)].mean())
                date = scene.properties["datetime"][:10]
                rows.append(dict(id=cid, lat=round(c.y, 5), lon=round(c.x, 5), date="", date_accuracy=f"visible on {date}",
                                 type="possible landslide (U-Net detection)", source=f"U-Net on Sentinel-2 {scene.id}",
                                 source_url="https://planetarycomputer.microsoft.com/dataset/sentinel-2-l2a",
                                 confidence="low", status="Unverified", labelled_by="script:unet-l4s", verified_by="",
                                 location_accuracy="10 m pixel polygon",
                                 notes=(f"Area {g.area:.0f} m2, mean score {pm:.2f}. Model held-out F1 {f1:.2f} on "
                                        f"Landslide4Sense, never validated on Murree. Date of failure unknown.")))
                polys.append(dict(id=cid, scene=scene.id, area_m2=round(g.area), score=round(pm, 3), geometry=g))
            print(f"window {n_win}: scene {scene.id}, detections so far {len(polys)}", flush=True)
    out = MURREE / ("unet_candidates_preview.geojson" if a.dry_run else "unet_candidates.geojson")
    out.unlink(missing_ok=True)
    if polys:
        gpd.GeoDataFrame(polys, crs=UTM).to_crs(4326).to_file(out, driver="GeoJSON")
    if not a.dry_run:
        merge_rows(rows, replace_prefix="MUR-UNET-")
    print(f"{len(polys)} detections -> {out}{' (dry run: inventory untouched)' if a.dry_run else ''}")


if __name__ == "__main__":
    main()
