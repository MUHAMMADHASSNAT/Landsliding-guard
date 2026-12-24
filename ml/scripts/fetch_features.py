"""Download open feature layers for the training region and the Murree study area.

Sources (all free, no key):
  dem        Copernicus GLO-30 DEM COGs, AWS open data bucket (copernicus-dem-30m)
  worldcover ESA WorldCover 2021 v200 10 m, AWS open data bucket (esa-worldcover)
  osm        OpenStreetMap roads + waterways via the Overpass API (osmnx)
  faults     GEM Global Active Faults database (GitHub, CC BY-SA 4.0)

Run:  .venv\\Scripts\\python ml\\scripts\\fetch_features.py dem worldcover osm faults
"""
from __future__ import annotations

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from lsg.config import RAW, REGION_BBOX, STUDY_BBOX  # noqa: E402
from lsg.download import download  # noqa: E402


def _tiles(bbox):
    x0, y0, x1, y1 = bbox
    for lat in range(math.floor(y0), math.ceil(y1)):
        for lon in range(math.floor(x0), math.ceil(x1)):
            yield lat, lon


def dem() -> None:
    for lat, lon in _tiles(REGION_BBOX):
        name = f"Copernicus_DSM_COG_10_N{lat:02d}_00_E{lon:03d}_00_DEM"
        download(f"https://copernicus-dem-30m.s3.amazonaws.com/{name}/{name}.tif",
                 RAW / "glo30" / f"{name}.tif", timeout=900)
        print("  ok", name, flush=True)


def worldcover() -> None:
    seen = set()
    for lat, lon in _tiles(REGION_BBOX):
        la, lo = 3 * math.floor(lat / 3), 3 * math.floor(lon / 3)   # 3x3 degree tiles
        if (la, lo) in seen:
            continue
        seen.add((la, lo))
        tile = f"N{la:02d}E{lo:03d}"
        url = (f"https://esa-worldcover.s3.eu-central-1.amazonaws.com/v200/2021/map/"
               f"ESA_WorldCover_10m_2021_v200_{tile}_Map.tif")
        download(url, RAW / "worldcover" / f"ESA_WorldCover_10m_2021_v200_{tile}_Map.tif", timeout=1800)
        print("  ok", tile, flush=True)


def _str_cols(gdf):
    for c in gdf.columns:
        if c != "geometry" and gdf[c].dtype == object:
            gdf[c] = gdf[c].astype(str)
    return gdf


def osm() -> None:
    import osmnx as ox

    out = RAW / "osm"
    (out / "cache").mkdir(parents=True, exist_ok=True)
    ox.settings.use_cache = True
    ox.settings.cache_folder = str(out / "cache")
    ox.settings.requests_timeout = 300
    mirrors = ["https://overpass-api.de/api", "https://overpass.kumi.systems/api",
               "https://overpass.private.coffee/api"]
    if not (out / "murree_drive.graphml").exists():
        G = ox.graph_from_bbox(STUDY_BBOX, network_type="drive", simplify=True, retain_all=False)
        ox.save_graphml(G, out / "murree_drive.graphml")
    G = ox.load_graphml(out / "murree_drive.graphml")
    print("  murree drive graph edges:", G.number_of_edges(), flush=True)
    def fetch(tags):
        last = None
        for m in mirrors:
            ox.settings.overpass_url = m
            try:
                return ox.features_from_bbox(REGION_BBOX, tags=tags)
            except Exception as e:  # noqa: BLE001
                last = e
                print(f"  overpass mirror failed: {m}: {type(e).__name__}", flush=True)
        raise RuntimeError(f"all Overpass mirrors failed: {last}")

    # Optional extras (the models use DEM-derived streams instead). Overpass is often
    # overloaded for a region this size; a failure here is reported, not fatal.
    try:
        if not (out / "region_waterways.gpkg").exists():
            w = fetch({"waterway": ["river", "stream"]})
            w = w[w.geom_type.isin(["LineString", "MultiLineString"])][["waterway", "name", "geometry"]].reset_index(drop=True)
            _str_cols(w).to_file(out / "region_waterways.gpkg", driver="GPKG")
            print("  waterways:", len(w), flush=True)
        if not (out / "region_roads.gpkg").exists():
            # main roads only: a query with residential/track over the whole region never finished
            r = fetch({"highway": ["motorway", "trunk", "primary", "secondary", "tertiary"]})
            r = r[r.geom_type.isin(["LineString", "MultiLineString"])][["highway", "geometry"]].reset_index(drop=True)
            _str_cols(r).to_file(out / "region_roads.gpkg", driver="GPKG")
            print("  region roads:", len(r), flush=True)
    except RuntimeError as e:
        print(f"  optional region OSM layers not downloaded: {e}", flush=True)


def faults() -> None:
    url = ("https://raw.githubusercontent.com/GEMScienceTools/gem-global-active-faults/master/"
           "geojson/gem_active_faults_harmonized.geojson")
    download(url, RAW / "faults" / "gem_active_faults_harmonized.geojson", timeout=900)


SOURCES = {"dem": dem, "worldcover": worldcover, "osm": osm, "faults": faults}

if __name__ == "__main__":
    bad = 0
    for n in sys.argv[1:] or list(SOURCES):
        try:
            SOURCES[n]()
            print(f"{n}: ok", flush=True)
        except Exception as e:  # noqa: BLE001
            bad += 1
            print(f"{n}: FAILED: {e}", flush=True)
    sys.exit(1 if bad else 0)
