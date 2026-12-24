"""Extract the regional landslide inventories used to train the susceptibility models.

Inputs (all downloaded by fetch_inventories.py, see DATA.md):
  * USGS Ground Failure Database v4: 2005-10-08 Kashmir earthquake polygons
      Basharat and others (2014), Basharat and others (2016), Sato and others (2007)
  * BGR-GSP LSAT test data (Kaghan/Siran): landslides.shp, mapped on 2014 imagery

Output: data/interim/regional_inventory.gpkg (EPSG:32643) with columns
  inv       inventory name (as given by the source)
  trigger   earthquake | not_recorded   (we never guess a trigger)
  event_date
  area_m2
Prints a per-inventory summary that is copied into DATA.md.
"""
from __future__ import annotations

import sys
from pathlib import Path

import geopandas as gpd
import pandas as pd
import pyogrio

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from lsg.config import INTERIM, RAW, REGION_BBOX, STUDY_BBOX, UTM  # noqa: E402

GDB = RAW / "usgs_kashmir" / "Ground_Failure_Database_v4.gdb"
KASHMIR = ["Basharat and others (2014)", "Basharat and others (2016)", "Sato and others (2007)"]
KAGHAN = RAW / "kaghan_bgr" / "BGR-EGHA-LSAT-TestData-c4af398" / "landslides.shp"


def kashmir() -> gpd.GeoDataFrame:
    # attribute filters on this gdb fail in GDAL (filegdbindex), so read names first, then by fid
    names = pyogrio.read_dataframe(GDB, layer="Ground_Failure_Polygons", columns=["inventory_name"],
                                   read_geometry=False, fid_as_index=True)
    fids = names.index[names["inventory_name"].isin(KASHMIR)].to_numpy()
    g = pyogrio.read_dataframe(GDB, layer="Ground_Failure_Polygons", fids=fids,
                               columns=["inventory_name", "event_date", "type"])
    g = g.rename(columns={"inventory_name": "inv"})
    g["trigger"] = "earthquake"
    g["event_date"] = "2005-10-08"
    return g.to_crs(UTM)[["inv", "trigger", "event_date", "type", "geometry"]]


def kaghan() -> gpd.GeoDataFrame:
    g = gpd.read_file(KAGHAN).to_crs(UTM)
    g["geometry"] = g.geometry.force_2d()
    g["inv"] = "BGR-GSP Kaghan/Siran (Torizin et al. 2017)"
    g["trigger"] = "not_recorded"
    g["event_date"] = g["Year_obs"].astype(str).str.slice(0, 4) + " (year observed)"
    g["type"] = "landslide"
    return g[["inv", "trigger", "event_date", "type", "geometry"]]


def main() -> None:
    INTERIM.mkdir(parents=True, exist_ok=True)
    g = pd.concat([kashmir(), kaghan()], ignore_index=True)
    g = gpd.GeoDataFrame(g, geometry="geometry", crs=UTM)
    g["geometry"] = g.geometry.make_valid()
    g = g[~g.geometry.is_empty & g.geometry.notna()].copy()
    g["area_m2"] = g.geometry.area.round(1)
    out = INTERIM / "regional_inventory.gpkg"
    g.to_file(out, driver="GPKG")

    ll = g.geometry.representative_point().to_crs(4326)
    g["lon"], g["lat"] = ll.x, ll.y
    def inbox(b):
        return (g.lon >= b[0]) & (g.lon <= b[2]) & (g.lat >= b[1]) & (g.lat <= b[3])
    g["in_study"], g["in_region"] = inbox(STUDY_BBOX), inbox(REGION_BBOX)
    s = g.groupby("inv").agg(n=("area_m2", "size"), in_region=("in_region", "sum"), in_study=("in_study", "sum"),
                             lat_min=("lat", "min"), lat_max=("lat", "max"), lon_min=("lon", "min"),
                             lon_max=("lon", "max"), area_median=("area_m2", "median"), trigger=("trigger", "first"))
    print(s.round(3).to_string())
    print("written", out, len(g))


if __name__ == "__main__":
    main()
