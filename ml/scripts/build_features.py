"""Build terrain + land-cover + distance feature rasters (30 m, UTM 43N).

  data/features/murree/*.tif   study area (73.20-73.65 E, 33.75-34.15 N)
  data/features/region/*.tif   training region (Hazara / AJK / Kaghan, see lsg/config.py)

Run: .venv\\Scripts\\python ml\\scripts\\build_features.py [murree] [region]
"""
from __future__ import annotations

import sys
from pathlib import Path

import geopandas as gpd
import numpy as np
import rasterio
from rasterio.features import rasterize
from rasterio.warp import Resampling, reproject
from scipy import ndimage

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from lsg import terrain  # noqa: E402
from lsg.config import FEATURES, RAW, REGION_BBOX, STUDY_BBOX, UTM  # noqa: E402


def landcover(meta: dict, folder: Path) -> None:
    files = sorted((RAW / "worldcover").glob("*.tif"))
    if not files:
        print("  worldcover missing - skipped")
        return
    out = np.zeros((meta["height"], meta["width"]), dtype="uint8")
    for f in files:
        tmp = np.zeros_like(out)
        with rasterio.open(f) as src:
            reproject(rasterio.band(src, 1), tmp, dst_transform=meta["transform"], dst_crs=UTM,
                      resampling=Resampling.mode, dst_nodata=0)
        out = np.where(tmp > 0, tmp, out)
    terrain.write("landcover", out, {**meta, "dtype": "uint8", "nodata": 0}, folder)


def distance_to(layer: Path, meta: dict, folder: Path, name: str) -> None:
    if not layer.exists():
        print(f"  {layer.name} missing - {name} skipped")
        return
    g = gpd.read_file(layer).to_crs(UTM)
    burn = rasterize(((geom, 1) for geom in g.geometry if geom is not None and not geom.is_empty),
                     out_shape=(meta["height"], meta["width"]), transform=meta["transform"], fill=0,
                     dtype="uint8", all_touched=True)
    d = ndimage.distance_transform_edt(burn == 0) * terrain.RES
    terrain.write(name, d.astype("float32"), meta, folder)


def soil(meta: dict, folder: Path) -> None:
    """SoilGrids 2.0 topsoil (0-5 cm) clay and sand, g/kg -> %, bilinear to the 30 m grid.

    Native resolution is ~250 m, so these vary smoothly; ISRIC, CC BY 4.0, Poggio et al. 2021.
    """
    for v in ("clay", "sand"):
        f = RAW / "soilgrids" / f"{v}_0-5cm_mean.tif"
        if not f.exists():
            print(f"  {f.name} missing - {v} skipped")
            continue
        out = np.full((meta["height"], meta["width"]), np.nan, dtype="float32")
        with rasterio.open(f) as src:
            a = src.read(1).astype("float32")
            a[a <= 0] = np.nan
            reproject(a / 10.0, out, src_transform=src.transform, src_crs=src.crs, src_nodata=np.nan,
                      dst_transform=meta["transform"], dst_crs=UTM, dst_nodata=np.nan, resampling=Resampling.bilinear)
        terrain.write(v, out, meta, folder)


STREAM_AREA_M2 = 1_000_000  # a cell is "stream" when >= 1 km2 drains through it


def dist_stream(meta: dict, folder: Path) -> None:
    """Distance to a DEM-derived stream network.

    Flow accumulation is recovered from the saved rasters: twi = ln((acc+1)*RES / tan(slope)),
    using the same 0.5 deg slope floor as terrain.twi. Consistent everywhere, unlike OSM
    stream mapping. Catchments cut by the bbox edge are truncated (edge effect, documented).
    """
    with rasterio.open(folder / "twi.tif") as a, rasterio.open(folder / "slope.tif") as b:
        t, sl = a.read(1).astype("float64"), b.read(1).astype("float64")
    acc_cells = np.exp(t) * np.tan(np.radians(np.maximum(sl, 0.5))) / terrain.RES - 1
    stream = np.nan_to_num(acc_cells, nan=0) * terrain.RES ** 2 >= STREAM_AREA_M2
    d = ndimage.distance_transform_edt(~stream) * terrain.RES
    d[np.isnan(t)] = np.nan
    terrain.write("dist_stream", d.astype("float32"), meta, folder)
    print(f"  streams: {stream.mean() * 100:.2f}% of cells", flush=True)


def build(which: str, only_extra: bool = False) -> None:
    bbox = STUDY_BBOX if which == "murree" else REGION_BBOX
    folder = FEATURES / which
    folder.mkdir(parents=True, exist_ok=True)
    if only_extra and (folder / "elevation.tif").exists():
        with rasterio.open(folder / "elevation.tif") as src:
            meta = {**src.profile, "nodata": np.nan}
    else:
        print(f"[{which}] terrain", flush=True)
        meta = terrain.build(bbox, folder)
    print(f"[{which}] landcover", flush=True)
    landcover(meta, folder)
    print(f"[{which}] distances", flush=True)
    dist_stream(meta, folder)
    soil(meta, folder)
    osm = RAW / "osm"
    distance_to(osm / "region_waterways.gpkg", meta, folder, "dist_river")
    distance_to(osm / "region_roads.gpkg", meta, folder, "dist_road")
    distance_to(RAW / "faults" / "gem_active_faults_harmonized.geojson", meta, folder, "dist_fault")
    print(f"[{which}] done: {meta['width']}x{meta['height']} px", flush=True)


if __name__ == "__main__":
    args = sys.argv[1:]
    extra = "--extra-only" in args
    for w in [a for a in args if not a.startswith("--")] or ["murree", "region"]:
        build(w, extra)
