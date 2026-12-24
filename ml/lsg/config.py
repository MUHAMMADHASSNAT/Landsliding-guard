"""Paths and study-area constants shared by all scripts."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DATA = ROOT / "data"
RAW = DATA / "raw"
INTERIM = DATA / "interim"
FEATURES = DATA / "features"
MURREE = DATA / "murree"
DEMO = DATA / "demo"
RESULTS = ROOT / "results"
MODELS = ROOT / "models"

# Study area (WGS84). lon_min, lat_min, lon_max, lat_max
STUDY_BBOX = (73.20, 33.75, 73.65, 34.15)
# Wider training region: Hazara / AJK / Kaghan. The 2005 Kashmir earthquake slides
# and the BGR Kaghan-Siran inventory lie in its northern half.
REGION_BBOX = (73.15, 33.70, 74.05, 34.80)  # training region: Kashmir-2005 + Kaghan inventories + Murree
# Metric CRS for the area (UTM 43N)
UTM = "EPSG:32643"

USER_AGENT = "LandslideGuard-Murree student research (open data)"

for p in (RAW, INTERIM, FEATURES, MURREE, DEMO, RESULTS, MODELS):
    p.mkdir(parents=True, exist_ok=True)
