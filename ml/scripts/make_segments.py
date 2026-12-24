"""Split OSM drivable roads in the study area into segments of at most 100 m and score them.

Output: data/murree/road_segments.geojson (WGS84). Per segment: OSM edge u/v/key,
name, highway, length_m, terrain stats in a 30 m corridor (slope p90/mean/max,
relief, TWI, elevation, distances), susceptibility + source.

Susceptibility source:
  * "slope-rule": simple baseline  s = clip((slope_p90 - 15) / 30, 0, 1)
  * model name  : if data/features/murree/susceptibility.tif and
                  results/model_status.json exist (Phase 3), the model raster is sampled.
"""
from __future__ import annotations

import json
import math
import sys
from datetime import datetime, timezone
from pathlib import Path

import geopandas as gpd
import numpy as np
import osmnx as ox
import rasterio
from rasterio.features import geometry_mask
from shapely.geometry import LineString
from shapely.ops import substring

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from lsg.config import FEATURES, MURREE, RAW, RESULTS, ROOT, UTM  # noqa: E402

MAXLEN, MINLEN = 100.0, 50.0
F = FEATURES / "murree"


def split(line: LineString) -> list[LineString]:
    L = line.length
    if L <= MAXLEN:
        return [line]
    n = math.ceil(L / MAXLEN)
    step = L / n
    return [substring(line, i * step, (i + 1) * step) for i in range(n)]


_ARR: dict[str, tuple] = {}


def _load(path: Path):
    """Rasters of the study area are small (~1500 x 1400 px): keep them in memory."""
    k = str(path)
    if k not in _ARR:
        with rasterio.open(path) as src:
            a = src.read(1).astype("float32")
            if src.nodata is not None and not np.isnan(src.nodata):
                a[a == src.nodata] = np.nan
            _ARR[k] = (a, src.transform)
    return _ARR[k]


_CELLS: dict[float, list] = {}


def corridor_cells(geoms, tr, shape, width: float) -> list[np.ndarray]:
    """Raster cells within `width` m of each line (sampled every 10 m along the line and on
    parallel offsets, de-duplicated). All Murree rasters share one grid, so this is cached."""
    if width in _CELLS:
        return _CELLS[width]
    inv = ~tr
    H, W = shape
    offs = np.arange(-width, width + 1e-6, 15.0)
    out = []
    for g in geoms:
        n = max(2, int(g.length // 10) + 1)
        d = np.linspace(0, g.length, n)
        pts = np.array([g.interpolate(x).coords[0] for x in d])
        tang = np.gradient(pts, axis=0)
        nrm = np.stack([-tang[:, 1], tang[:, 0]], 1)
        nrm /= np.maximum(np.linalg.norm(nrm, axis=1, keepdims=True), 1e-9)
        allp = (pts[None, :, :] + offs[:, None, None] * nrm[None, :, :]).reshape(-1, 2)
        cols, rows = inv * (allp[:, 0], allp[:, 1])
        rc = np.unique(np.stack([np.floor(rows), np.floor(cols)], 1).astype(np.int32), axis=0)
        ok = (rc[:, 0] >= 0) & (rc[:, 0] < H) & (rc[:, 1] >= 0) & (rc[:, 1] < W)
        out.append(rc[ok])
    _CELLS[width] = out
    return out


def corridor_stats(geoms, path: Path, stats=("p90", "mean"), width=30.0) -> dict[str, np.ndarray]:
    arr, tr = _load(path)
    cells = corridor_cells(geoms, tr, arr.shape, width)
    out = {s: np.full(len(geoms), np.nan, dtype="float32") for s in stats}
    for i, rc in enumerate(cells):
        v = arr[rc[:, 0], rc[:, 1]]
        v = v[~np.isnan(v)]
        if v.size:
            for s in stats:
                out[s][i] = {"p90": np.percentile(v, 90), "mean": v.mean(), "max": v.max(), "min": v.min()}[s]
    return out


def top_factors(geoms) -> list[str] | None:
    """Per segment: the 3 features that raise the XGBoost score most, by TreeSHAP evaluated at the
    segment's corridor-average feature values (an approximation of the pixel-level explanation)."""
    model_path = ROOT / "models" / "xgb_susceptibility.json"
    if not model_path.exists():
        return None
    import pandas as pd
    import xgboost as xgb
    from train_susceptibility import LOG_FEATS
    FEATS = json.loads((RESULTS / "model_status.json").read_text())["features"]  # the deployed variant
    cols = {}
    for f in FEATS:
        m = corridor_stats(geoms, F / f"{f}.tif", ("mean",))["mean"]
        cols[f] = np.log1p(np.maximum(m, 0)) if f in LOG_FEATS else m
    X = pd.DataFrame(cols)
    booster = xgb.Booster()
    booster.load_model(model_path)
    contrib = booster.predict(xgb.DMatrix(X), pred_contribs=True)[:, :-1]
    out = []
    for row in contrib:
        idx = [i for i in np.argsort(-row)[:3] if row[i] > 0]
        out.append(json.dumps([{"feature": FEATS[i], "effect": "raises"} for i in idx]))
    return out


def main() -> None:
    G = ox.load_graphml(RAW / "osm" / "murree_drive.graphml")
    edges = ox.graph_to_gdfs(G, nodes=False).reset_index().to_crs(UTM)
    rows = []
    for e in edges.itertuples():
        if e.u > e.v and G.has_edge(e.v, e.u):   # two-way street: keep one direction
            continue
        name = e.name if isinstance(e.name, str) else (", ".join(e.name) if isinstance(e.name, list) else "")
        hw = e.highway if isinstance(e.highway, str) else (e.highway[0] if isinstance(e.highway, list) else "")
        for k, piece in enumerate(split(e.geometry)):
            rows.append(dict(id=f"{e.u}-{e.v}-{e.key}-{k}", u=str(e.u), v=str(e.v), key=int(e.key), part=k,
                             name="" if name == "nan" else name, highway=hw, length_m=round(piece.length, 1),
                             geometry=piece))
    seg = gpd.GeoDataFrame(rows, crs=UTM)
    print("segments:", len(seg), "km:", round(seg.length_m.sum() / 1000, 1), flush=True)
    geoms = list(seg.geometry)
    st = corridor_stats(geoms, F / "slope.tif", ("p90", "mean", "max"))
    seg["slope_p90"], seg["slope_mean"], seg["slope_max"] = st["p90"], st["mean"], st["max"]
    for name in ("relief", "twi", "elevation"):
        if (F / f"{name}.tif").exists():
            seg[f"{name}_mean"] = corridor_stats(geoms, F / f"{name}.tif", ("mean",))["mean"]
    for name in ("dist_stream", "dist_river", "dist_fault"):
        if (F / f"{name}.tif").exists():
            seg[name] = corridor_stats(geoms, F / f"{name}.tif", ("mean",), width=15)["mean"]
    model_raster, status_path = F / "susceptibility.tif", RESULTS / "model_status.json"
    if model_raster.exists() and status_path.exists():
        status = json.loads(status_path.read_text())
        seg["susceptibility"] = corridor_stats(geoms, model_raster, ("p90",))["p90"]
        seg["susc_source"] = status.get("model_name", "model")
        tf = top_factors(geoms)
        if tf is not None:
            seg["top_factors"] = tf
    else:
        seg["susceptibility"] = np.clip((seg["slope_p90"] - 15.0) / 30.0, 0, 1)
        seg["susc_source"] = "slope-rule"
    seg["susceptibility"] = seg["susceptibility"].fillna(0).round(3)
    seg["data_time"] = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%MZ")
    out = seg.to_crs(4326)
    for c in out.columns:
        if c != "geometry" and out[c].dtype.kind == "f":
            out[c] = out[c].round(3)
    out.to_file(MURREE / "road_segments.geojson", driver="GeoJSON", COORDINATE_PRECISION=6)
    print(out[["slope_p90", "susceptibility"]].describe().round(3).to_string())
    print("source:", out.susc_source.iloc[0])


if __name__ == "__main__":
    main()
