"""Terrain features from Copernicus GLO-30.

Mosaics the 1x1 degree tiles, reprojects to UTM 43N at 30 m and writes:
  elevation, slope (deg), aspect (deg, 0=N), northness, eastness,
  profile and plan curvature (1/m, Zevenbergen & Thorne 1987),
  TWI = ln(a / tan(beta)) with D8 flow accumulation (pysheds), and
  relief (max - min in a 450 m window).
"""
from __future__ import annotations

import glob

import numpy as np
import rasterio
from rasterio.merge import merge
from rasterio.warp import Resampling, calculate_default_transform, reproject
from scipy import ndimage

from .config import FEATURES, RAW, UTM

RES = 30.0


def mosaic_dem(bbox) -> tuple[np.ndarray, dict]:
    files = sorted(glob.glob(str(RAW / "glo30" / "*.tif")))
    if not files:
        raise FileNotFoundError("no GLO-30 tiles in data/raw/glo30 - run fetch_features.py dem")
    srcs = [rasterio.open(f) for f in files]
    arr, tr = merge(srcs, bounds=bbox, nodata=-9999)
    crs = srcs[0].crs
    for s in srcs:
        s.close()
    h0, w0 = arr.shape[1:]
    dst_tr, w, h = calculate_default_transform(crs, UTM, w0, h0, *bbox, resolution=RES)
    out = np.full((h, w), np.nan, dtype="float32")
    reproject(arr[0].astype("float32"), out, src_transform=tr, src_crs=crs, src_nodata=-9999,
              dst_transform=dst_tr, dst_crs=UTM, dst_nodata=np.nan, resampling=Resampling.bilinear)
    meta = dict(driver="GTiff", height=h, width=w, count=1, dtype="float32", crs=UTM, transform=dst_tr,
                nodata=np.nan, compress="deflate", tiled=True)
    return out, meta


def derivatives(z: np.ndarray, res: float = RES) -> dict[str, np.ndarray]:
    zf = np.where(np.isnan(z), np.nanmean(z), z)
    p = np.pad(zf, 1, mode="edge")
    z1, z2, z3 = p[:-2, :-2], p[:-2, 1:-1], p[:-2, 2:]
    z4, z5, z6 = p[1:-1, :-2], p[1:-1, 1:-1], p[1:-1, 2:]
    z7, z8, z9 = p[2:, :-2], p[2:, 1:-1], p[2:, 2:]
    D = ((z4 + z6) / 2 - z5) / res**2
    E = ((z2 + z8) / 2 - z5) / res**2
    F = (-z1 + z3 + z7 - z9) / (4 * res**2)
    G = (-z4 + z6) / (2 * res)   # dz/dx (east)
    H = (z2 - z8) / (2 * res)    # dz/dy (north; row 0 is north)
    slope = np.degrees(np.arctan(np.hypot(G, H)))
    aspect = (np.degrees(np.arctan2(-G, -H)) + 360) % 360  # direction the slope faces, 0 = north
    with np.errstate(divide="ignore", invalid="ignore"):
        gg = G**2 + H**2
        prof = np.where(gg > 0, -2 * (D * G**2 + E * H**2 + F * G * H) / gg, 0)
        plan = np.where(gg > 0, 2 * (D * H**2 + E * G**2 - F * G * H) / gg, 0)
    relief = ndimage.maximum_filter(zf, 15) - ndimage.minimum_filter(zf, 15)
    out = dict(slope=slope, aspect=aspect, northness=np.cos(np.radians(aspect)),
               eastness=np.sin(np.radians(aspect)), profile_curv=prof, plan_curv=plan, relief=relief)
    nan = np.isnan(z)
    return {k: np.where(nan, np.nan, v).astype("float32") for k, v in out.items()}


def twi(z: np.ndarray, meta: dict, slope_deg: np.ndarray) -> np.ndarray:
    if not hasattr(np, "in1d"):  # pysheds 0.4 still calls np.in1d, removed in NumPy 2.x
        np.in1d = lambda a, b, *args, **kw: np.isin(a, b, *args, **kw).ravel()  # type: ignore[attr-defined]
    from pysheds.grid import Grid
    from pysheds.sview import Raster, ViewFinder

    zf = np.where(np.isnan(z), np.nanmin(z) - 1, z).astype("float64")
    vf = ViewFinder(affine=meta["transform"], shape=z.shape, crs=meta["crs"], nodata=np.nan)
    dem = Raster(zf, viewfinder=vf)
    g = Grid(viewfinder=vf)
    dem = g.resolve_flats(g.fill_depressions(g.fill_pits(dem)))
    fdir = g.flowdir(dem)
    acc = np.asarray(g.accumulation(fdir), dtype="float64")
    a = (acc + 1) * RES  # specific catchment area (m2 per m contour width)
    tanb = np.tan(np.radians(np.maximum(slope_deg, 0.5)))
    t = np.log(a / tanb).astype("float32")
    return np.where(np.isnan(z), np.nan, t)


def write(name: str, arr: np.ndarray, meta: dict, folder=FEATURES) -> None:
    folder.mkdir(parents=True, exist_ok=True)
    with rasterio.open(folder / f"{name}.tif", "w", **meta) as dst:
        dst.write(arr.astype(meta.get("dtype", "float32")), 1)


def build(bbox, folder=FEATURES) -> dict:
    z, meta = mosaic_dem(bbox)
    write("elevation", z, meta, folder)
    d = derivatives(z)
    for k, v in d.items():
        write(k, v, meta, folder)
    write("twi", twi(z, meta, d["slope"]), meta, folder)
    return meta
