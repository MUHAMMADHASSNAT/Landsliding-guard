"""Study-area figure: training region, Murree bbox, regional inventories, Murree candidates.

Writes results/figures/study_area.png (used in docs/study_area.md and the report).
"""
import sys
from pathlib import Path

import geopandas as gpd
import matplotlib
import pandas as pd
from shapely.geometry import box

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from lsg.config import INTERIM, MURREE, RAW, REGION_BBOX, RESULTS, STUDY_BBOX  # noqa: E402

inv = gpd.read_file(INTERIM / "regional_inventory.gpkg").to_crs(4326)
pts = inv.copy(); pts["geometry"] = inv.geometry.representative_point()
faults = gpd.read_file(RAW / "faults" / "gem_active_faults_harmonized.geojson").clip(box(*REGION_BBOX))
cand = pd.read_csv(MURREE / "inventory.csv")
fig, axes = plt.subplots(1, 2, figsize=(13, 7), gridspec_kw={"width_ratios": [1, 1.1]})
ax = axes[0]
gpd.GeoSeries([box(*REGION_BBOX)], crs=4326).boundary.plot(ax=ax, color="k", lw=1)
gpd.GeoSeries([box(*STUDY_BBOX)], crs=4326).boundary.plot(ax=ax, color="red", lw=2)
faults.plot(ax=ax, color="purple", lw=0.8, label="GEM active faults")
for trig, col, lab in [("earthquake", "tab:orange", "Kashmir 2005 (USGS GFDB)"),
                       ("not_recorded", "tab:blue", "Kaghan/Siran (BGR-GSP), trigger not recorded")]:
    p = pts[pts.trigger == trig]
    p.plot(ax=ax, markersize=1, color=col, label=f"{lab}: {len(p)}")
ax.set_title("Training region and landslide inventories")
ax.legend(loc="lower right", fontsize=7, markerscale=6)
ax.set_xlabel("lon"); ax.set_ylabel("lat")
ax = axes[1]
seg = gpd.read_file(MURREE / "road_segments.geojson", columns=["susceptibility"])
lvl = pd.cut(seg.susceptibility, [-1, 0.25, 0.5, 0.75, 2], labels=["green", "yellow", "orange", "red"])
colors = {"green": "#2e7d32", "yellow": "#f9a825", "orange": "#ef6c00", "red": "#c62828"}
for k, c in colors.items():
    seg[lvl == k].plot(ax=ax, color=c, lw=0.4)
src = seg.susceptibility.name
c = cand[cand.lat.notna()]
ax.scatter(c.lon, c.lat, s=40, facecolor="white", edgecolor="k", zorder=5, label=f"Unverified candidates: {len(c)}")
ax.set_xlim(STUDY_BBOX[0], STUDY_BBOX[2]); ax.set_ylim(STUDY_BBOX[1], STUDY_BBOX[3])
ax.set_title("Murree study area: static road class (before rain)")
ax.legend(loc="lower right", fontsize=8)
fig.text(0.5, 0.01, "Student research figure. Not an official hazard map. Data: OSM (ODbL), USGS GFDB v4, BGR/GSP LSAT, GEM faults, Copernicus GLO-30.",
         ha="center", fontsize=8)
plt.tight_layout(rect=(0, 0.03, 1, 1))
out = RESULTS / "figures" / "study_area.png"
plt.savefig(out, dpi=140)
print("written", out)
