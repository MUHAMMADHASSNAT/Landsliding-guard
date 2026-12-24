# DATA.md: every dataset, checked from the real file

Study area: lon 73.20–73.65 E, lat 33.75–34.15 N (Murree and surroundings).
Training region for the susceptibility model: lon 73.15–74.05, lat 33.70–34.80 (`REGION_BBOX` in `ml/lsg/config.py`).
All downloads were made on **2026-12-24** by the scripts in `ml/scripts/`. Every file is logged with its URL, size and time in
`data/raw/download_log.csv`. A failed download is reported as failed. No synthetic data replaces a missing dataset.

## 1. Summary table

| Dataset | Downloaded? | Total records | Records near Murree (study bbox) | Used for |
|---|---|---|---|---|
| USGS Ground Failure Database v4: Kashmir 2005 polygons (Basharat 2014, Basharat 2016, Sato 2007) | Yes | 6,807 polygons (1,453 + 2,930 + 2,424; inventories overlap) | 4 (Basharat 2016) | Training and spatial CV, earthquake trigger |
| BGR–GSP Kaghan/Siran landslide inventory (LSAT test data) | Yes | 3,820 polygons | 0 (34.50–34.75 N) | Training and spatial CV, trigger not recorded; transfer test |
| CPEC landslides + rockfalls (Yi et al.) | Yes | 1,083 landslide + 962 rockfall points/polygons | 0 | Not used (outside downloaded DEM; no dates); listed for a future transfer test |
| KKH landslides (Su et al.) | Yes | 762 polygons | 0 (34.8–38.95 N) | Not used (outside downloaded DEM; no dates) |
| Muzaffarabad "landslide prediction" CSV (opendata.com.pk) | Yes | 1,212 rows | – (no coordinates) | **Rejected**: no coordinates, no licence |
| NASA COOLR / Global Landslide Catalog | **No**: all endpoints returned 404, and the viewer is behind anti-bot protection | – | – | Would give dated points. User step (manual download) |
| NSIDC HMA_LS_Cat V002 (High Mountain Asia landslide catalog) | **No**: needs a free NASA Earthdata login | – | – | User step |
| Global earthquake-induced landslide DB (Zenodo 23468195, 904 MB) | No (size and slow network; the Kashmir part duplicates USGS GFDB) | – | – | – |
| Murree news reports (read by hand, own-words summaries) | Yes (pages that returned HTTP 403 were skipped) | 12 reports | 5 geocoded sites (settlement-level) | `data/murree/inventory.csv`, all **Unverified** |
| Sentinel-2 NDVI change near dated reports | Yes (Planetary Computer STAC) | 5 report windows checked | 1 candidate polygon | `inventory.csv` as **Unverified** candidate |
| Sentinel-1 RTC VV backscatter change near dated reports | Yes (Planetary Computer STAC, CC BY 4.0) | 5 report windows checked | 132 candidate polygons (noisy) | `inventory.csv` as **Unverified**, low-confidence candidates |
| NDMA monsoon situation reports (cat 3, 2026 season) | Yes (97 of 97 PDFs read) | 5 lines naming Murree | – (district level, no locations) | Date evidence only (`ndma_sitrep_mentions.csv`); **never** map points |
| Copernicus GLO-30 DEM | Yes | 6 tiles (N33–N34, E072–E074) | covers all | Elevation, slope, aspect, curvature, relief, TWI, streams |
| ESA WorldCover 2021 v200 | Yes | 1 tile (N33E072, covers 33–36 N, 72–75 E) | covers all | Masks; land-cover sensitivity run only (leakage risk, see MODEL_CARD) |
| SoilGrids 2.0 (clay, sand, 0–5 cm) | Yes (ISRIC WCS) | 2 rasters 442×502 (~250 m) | covers all | Model features |
| GEM Global Active Faults | Yes | 13,696 traces | 3 traces (11 in region) | Distance-to-fault feature |
| OpenStreetMap drivable roads (osmnx) | Yes | 24,432 edges → 54,639 segments ≤100 m (4,828 km) | all | Road segments, routing |
| OSM regional rivers / main roads (Overpass) | **No**: Overpass mirrors timed out repeatedly | – | – | Replaced by the DEM-derived stream network (better: consistent mapping) |
| CHIRPS v3 daily (rnl) | Yes (remote single-pixel reads) | 14 days × 5 report sites | 5 sites | Rain before reported events (sanity check of the rule) |
| Open-Meteo forecast API | Live (no key) | 72 grid cells, hourly | all | Live rain for the dynamic risk rule |
| NASA global landslide susceptibility map | Yes | 1 raster (~1 km) | Murree classes: 2 (26 px), 3 (613), 4 (1,118), 5 (835) | Baseline comparison only |
| Landslide4Sense (training split) | Partial: a sample of 84–160 of 3,799 patches pulled with HTTP Range; the full set is downloaded in the Colab notebook | 3,799 image/mask pairs | 0 (global patches) | U-Net smoke test (CPU); full training on GPU |
| Sentinel-2 cloudless 2023 (EOX) | Basemap tiles only | – | – | Labelling-page basemap |

## 2. Per-dataset details

Columns: link · licence · citation · download date · record count · coordinates (y/n) · dates (y/n) · type · records in study area.

### USGS Ground Failure Database v4 (Kashmir 2005)
- Link: https://www.sciencebase.gov/catalog/item/583f4114e4b04fc80e3c4a1a (file `GFDB_V4.zip`, 102 MB)
- Licence: US Government work, public domain (USGS ScienceBase).
- Citations (taken from the database's own `Inventory_methods_V4.csv`):
  - Basharat, M., Rohn, J., Baig, M.S., and Khan, M.R., 2014, Spatial distribution analysis of mass movements triggered by the 2005 Kashmir earthquake in the Northeast Himalayas of Pakistan: Geomorphology, v. 206, p. 203–214, doi:10.1016/j.geomorph.2013.09.025.
  - Basharat, M., Ali, A., Jadoon, I.A.K., and Rohn, J., 2016, Using PCA in evaluating event-controlling attributes of landsliding in the 2005 Kashmir earthquake region, NW Himalayas, Pakistan: Natural Hazards, v. 81, p. 1999–2017, doi:10.1007/s11069-016-2172-9.
  - Sato, H.P., et al., 2007, Interpretation of landslide distribution triggered by the 2005 northern Pakistan earthquake using SPOT 5 imagery: Landslides, v. 4, p. 113–122, doi:10.1007/s10346-006-0069-5.
- Downloaded 2026-12-24 · 467,045 polygons in the whole database, 6,807 for these three Kashmir inventories · coordinates: yes (polygons) · dates: yes (event 2005-10-08) · type: earthquake-triggered landslides · study area: 4 (Basharat 2016). Lat range 33.91–34.75.
- Polygon area: median 19,066 m² (Basharat 2016), 14,235 m² (Basharat 2014), 1,742 m² (Sato 2007).
- Note: "Sekiguchi and Sato (2006)" in the same database is the 2004 Chūetsu (Japan) event and is excluded.

### BGR–GSP Kaghan/Siran inventory (LSAT test data)
- Link: https://zenodo.org/records/5109621 (`LSAT-TestData-1.0.0.zip`)
- Licence: CC BY-SA 4.0 (Zenodo record).
- Citation (from the dataset README): Torizin J, Fuchs M, Awan AA, et al. (2017): Statistical landslide susceptibility assessment of the Mansehra and Thorgar districts, Khyber Pakhtunkhwa Province, Pakistan. Natural Hazards 89(2): 757–784, https://doi.org/10.1007/s11069-017-2992-2.
- Downloaded 2026-12-24 · 3,820 polygons · coordinates: yes · dates: year of the image only (`Year_obs`: 2006 = 2,401, 2010 = 931, 2005 = 281, 2000 = 113, 2001 = 32, ...; sources QuickBird/DigitalGlobe) · type: landslides, trigger **not recorded** (many 2005–2006 polygons are probably earthquake-related, but we do not guess) · study area: 0.
- The archive also has geology (Calkins et al. 1975), faults, land cover and AW3D30 for that valley only. Not used, because they do not cover Murree.

### CPEC landslide and rockfall dataset
- Link: https://www.scidb.cn/en/detail?dataSetId=daadc1ed65ec4c3c9a8c0e028204a928 · DOI 10.11922/sciencedb.j00001.00294
- Licence: CC BY 4.0 · Citation: Yi et al. (2021), Science Data Bank (DOI above).
- 1,083 landslides + 962 rockfalls · coordinates: yes · dates: **no** · fields in Chinese (诱发因素 = trigger, e.g. 切坡 = slope cutting) · study area: 0.

### KKH landslide dataset
- Link: https://www.scidb.cn/en/detail?dataSetId=9e53f75e66b840b1ba388707a41de361 · DOI 10.11922/sciencedb.j00001.00374
- Licence: CC BY 4.0 · Citation: Su et al. (2022), Science Data Bank (DOI above).
- 762 polygons + 762 points · coordinates: yes · dates: **no** · lat 34.8–38.95 · study area: 0.

### Muzaffarabad CSV: rejected
- https://opendata.com.pk (dataset b6f38165-…) · 1,212 rows of class codes 1–5 · no coordinates · no licence stated → **rejected** (rule: no clear licence or source).

### Murree news reports → `data/murree/news_reports.csv`, `inventory.csv`
- 12 reports from Pakistani news pages (URLs in the CSV; N10–N12 added in Dec 2026: Barori 2024-04-30, Sanj Morri road 2025-08-18, Murree–Abbottabad highway). Barori and Sanj Morri did not geocode to a matching OSM settlement, so they have no point. Summaries are in our own words; nothing was copied.
- Places geocoded with Nominatim (OSM, ODbL) **only** when OSM returned a settlement whose name matches. The point is the settlement centre, so `location_accuracy` says "settlement centroid (~1–3 km)". Reports with no matching settlement (Barian, Dolai, Murree Expressway) have no point.
- All rows: `status = Unverified`, `confidence = low`. Scripts are blocked from writing anything else (`lsg/inventory.py`).

### Sentinel-2 change candidates → `data/murree/s2_candidates.geojson`
- Copernicus Sentinel-2 L2A via Microsoft Planetary Computer STAC (free, no key). Method in `ml/scripts/s2_change_candidates.py`.
- Result: 1 candidate (near report N04, Aliot, 2024-04-30). The Jhika Gali 2026-07-22 window was skipped because fewer than 3 clear scenes were available after the date. Log: `results/s2_change_log.csv`.

### Sentinel-1 change candidates → `data/murree/s1_candidates.geojson`
- Sentinel-1 RTC (gamma0, 10 m) via Microsoft Planetary Computer STAC (free, no key; licence CC BY 4.0, contains modified Copernicus Sentinel data). Radar sees through cloud, so it covers monsoon dates where Sentinel-2 had no clear scenes. Method in `ml/scripts/s1_change_candidates.py`.
- For each geocoded dated report: a 4 km window, one relative orbit, median VV of scenes 60–3 days before vs 3–36 days after (at least 2 each). Pixels flagged when |ΔVV| ≥ 3 dB, slope ≥ 15°, not built-up/water (WorldCover), VV > −22 dB (no radar shadow), clusters ≥ 10 pixels after a 3×3 median filter.
- Result: 132 candidates (N01 57, N03 10, N04 31, N07 17, N08 17). Log: `results/s1_change_log.csv`. Radar change is also caused by soil moisture, snow, vegetation, construction and viewing geometry, so most of these are probably **not** landslides. They are labelling leads only: `Unverified`, `low` confidence, origin `s1`.

### NDMA situation reports → `data/murree/ndma_sitrep_mentions.csv`
- Public monsoon sitreps from ndma.gov.pk (listing `sitreps?cat_id=3`). `ml/scripts/fetch_ndma_sitreps.py` downloads the PDFs to `data/raw/ndma/` (git-ignored, not redistributed), extracts text with pypdf and keeps only lines naming Murree or Kotli Sattian, plus the report date and URL. `ndma_sitrep_index.csv` lists every PDF read.
- Result: 97 PDFs read, 5 lines name Murree. One line (sitrep of 2026-07-24) mentions landsliding and road blockages at Upper Jhikagali, which agrees with news report N07 (Jhika Gali, 2026-07-22). PDF table extraction can merge neighbouring cells, so the raw line also contains text from a Sialkot row.
- Sitreps give district-level counts and dates, never coordinates. They are **not** turned into map points or inventory rows; they only support the dates of news reports.

### Copernicus GLO-30 DEM
- https://copernicus-dem-30m.s3.amazonaws.com (6 COG tiles) · Licence: Copernicus DEM GLO-30 licence (free of charge, attribution required; use the attribution text from the licence document on the Copernicus DEM pages when publishing maps).
- Derived at 30 m in UTM 43N (EPSG:32643): elevation, slope, aspect (northness, eastness), profile and plan curvature, local relief (15 px window), TWI (pysheds D8), distance to stream (cells draining ≥1 km²).

### ESA WorldCover 2021 v200
- https://esa-worldcover.s3.eu-central-1.amazonaws.com/v200/2021/map/ESA_WorldCover_10m_2021_v200_N33E072_Map.tif · CC BY 4.0 · © ESA WorldCover project 2021 / Contains modified Copernicus Sentinel data (2021) processed by ESA WorldCover consortium.
- Murree land cover: tree 63.9 %, grass 30.6 %, crop 2.5 %, built-up 2.4 %, bare 0.5 %, water 0.2 %.

### SoilGrids 2.0
- WCS https://maps.isric.org (clay_0-5cm_mean, sand_0-5cm_mean) · CC BY 4.0 · Poggio, L., et al. (2021): SoilGrids 2.0: producing soil information for the globe with quantified spatial uncertainty, SOIL 7, 217–240, https://doi.org/10.5194/soil-7-217-2021. Units g/kg ÷ 10 = %.
- Murree topsoil clay 25–34 %, sand 21–37 % (5th–95th percentile). The native ~250 m resolution is coarse.

### GEM Global Active Faults
- https://github.com/GEMScienceTools/gem-global-active-faults (harmonized GeoJSON) · CC BY-SA 4.0 (repository licence, checked via GitHub API) · Styron, R., and Pagani, M. (2020), The GEM Global Active Faults Database, Earthquake Spectra 36(1_suppl), 160–180.
- 13,696 traces; 3 intersect the study area.

### OpenStreetMap
- © OpenStreetMap contributors, ODbL 1.0. Drivable network via osmnx (`network_type="drive"`), 24,432 edges. These are split into 54,639 segments of ≤100 m (`ml/scripts/make_segments.py`).

### CHIRPS v3 daily
- https://data.chc.ucsb.edu/products/CHIRPS/v3.0/daily/final/rnl/ · public domain / CC BY 4.0 · CHIRPS3 Data Repository https://doi.org/10.15780/G2JQ0P (accessed 2026-12-24); Funk, C., et al. (2026), Sci Data 13, 718, https://doi.org/10.1038/s41597-026-07096-4.
- Daily values are disaggregated from pentads (CHIRPS readme), so 1-day values are rough. Results: `results/chirps_event_rain.csv`.

### Open-Meteo
- https://open-meteo.com · free for non-commercial use, CC BY 4.0 data · hourly precipitation, past 72 h + next 24 h, 0.05° grid of 72 points.

### NASA global landslide susceptibility
- https://gpm.nasa.gov/sites/default/files/downloads/global-landslide-susceptibility-map-2-27-23.tif · NASA open data · Stanley, T., and Kirschbaum, D.B. (2017), Natural Hazards 87, 145–164. Used only for comparison.

### Landslide4Sense
- https://zenodo.org/records/10463239 (TrainData.zip ~2.5 GB) · CC BY 4.0 · Ghorbanzadeh, O., Xu, Y., Ghamisi, P., Kopp, M., and Kreil, D. (2022), Landslide4Sense: Reference Benchmark Data and Deep Learning Models for Landslide Detection, IEEE Transactions on Geoscience and Remote Sensing 60, 1–17 (citation as given on the Zenodo record).
- 14 channels (Sentinel-2 B1–B12 + ALOS slope + DEM), 128×128 patches, binary masks. Only the training split has public masks.

## 3. What is missing, and why

| Missing | Why | What you can do |
|---|---|---|
| Dated, located Murree landslides (≥30 verified) | No public inventory exists for Murree; news gives only settlement-level places | Use the labelling page: verify candidates on satellite imagery (two people) |
| NASA COOLR | Endpoints 404, viewer anti-bot | Download the CSV by hand from https://landslides.nasa.gov/viewer and put it in `data/raw/coolr/` |
| NSIDC HMA_LS_Cat | Needs an Earthdata login | Free account: https://urs.earthdata.nasa.gov/users/new |
| Geology map for Murree | No openly licensed digital geology map found for Murree | Not used; noted as a limitation |
| Rainfall-triggered regional inventory with dates | None found with a licence | Earthquake vs trigger-unknown results are reported instead |
