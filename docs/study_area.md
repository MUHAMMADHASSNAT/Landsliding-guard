# Study area

![Study area](../results/figures/study_area.png)

*Left:* training region (black box, lon 73.15–74.05, lat 33.70–34.80) with the two landslide inventories used for
training and the GEM active faults. The red box is the Murree study area (lon 73.20–73.65, lat 33.75–34.15).
*Right:* roads in the study area coloured by their static class (before rain), with the 6 Unverified candidates
from news reports and Sentinel-2 change detection.

Key facts (all computed from the data, see DATA.md):
- 54,639 road segments of ≤100 m (4,828 km) from OpenStreetMap.
- Elevation 583–2,512 m (1st–99th percentile); median slope 24.5°.
- Land cover: tree cover 63.9 %, grassland 30.6 %, cropland 2.5 %, built-up 2.4 % (WorldCover 2021).
- Only 4 of the 10,627 training polygons lie inside the study area. The model is applied **outside** the area it learned from.

Regenerate the figure: `.venv\Scripts\python ml\scripts\figure_study_area.py`
