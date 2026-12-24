# MODEL_CARD.md

> **Experimental, not validated for Murree.** These models produce a *relative* susceptibility score for
> research. They are not a forecast and not an official hazard map.

## 1. Regional landslide susceptibility model (`xgboost-regional-v1-terrain`, deployed)

| | |
|---|---|
| Task | Pixel (30 m) classification: inside a mapped landslide vs. not, used as a relative susceptibility score |
| Code | `ml/scripts/train_susceptibility.py` (data: `prepare_inventories.py`, features: `build_features.py`) |
| Model file | `models/xgb_susceptibility.json` (XGBoost 3.4); Murree raster `data/features/murree/susceptibility.tif` |
| Compared with | Logistic Regression (standardised, class-balanced), Random Forest (300 trees, class-balanced) |
| Training data | USGS GFDB v4 Kashmir 2005 earthquake polygons (Basharat 2014, Basharat 2016, Sato 2007; 6,807) and BGR–GSP Kaghan/Siran polygons (3,820, trigger not recorded). See DATA.md |
| Region | lon 73.15–74.05, lat 33.70–34.80. Almost all training landslides lie **north** of the Murree study area (only 4 polygons inside it) |
| Features, **full** variant (12) | slope, northness, eastness, profile & plan curvature, local relief, TWI, elevation (GLO-30); log distance to DEM-derived stream (≥1 km² drainage); log distance to GEM active fault; SoilGrids topsoil clay and sand |
| Features, **terrain** variant (10, deployed) | the same without elevation and distance to fault |
| Why the terrain variant is deployed | In the full model, elevation (lower → higher score) and fault distance are the two strongest SHAP factors. They mostly encode **where** the 2005 rupture and its deep valleys are. 7 of the 9 Murree news reports we found attribute the failure to rain (2 unknown), far from that rupture, so these two features would carry the earthquake's geography into Murree. The choice rests on this SHAP argument alone, not on comparing Murree maps: with 0 verified Murree sites there is nothing to compare them against. Expect slightly lower CV scores for the terrain variant; that is the price of a more transferable model. Random forest was not re-run for the terrain variant (about 35 min per CV run on CPU); LR and XGBoost were |
| Excluded on purpose | WorldCover land cover: 2005 scars still show as bare ground in 2021, which leaks the label (tested only as a flagged sensitivity run). Distance to road: every app segment is on a road, and road mapping is biased. Sentinel-2 NDVI: same leakage problem as land cover |
| Sampling | Positives: up to 5 random pixels inside each polygon. Negatives: random pixels inside the area each inventory mapped (convex hull + 500 m), ≥200 m from **any** known landslide, 3 negatives per positive |
| Validation | Spatial block CV: blocks of 5 km and 15 km, `StratifiedGroupKFold`, 5 folds, seed 42. Metrics: ROC-AUC, PR-AUC, F1 at 0.5, precision, recall, Brier (mean ± sd over folds) |
| Imbalance | 1:3 sampling plus `class_weight="balanced"` / `scale_pos_weight` |

### Results (spatial block CV, mean ± sd over 5 folds)

Source: `results/susceptibility_cv_{terrain,full}.csv` (per-fold values in `results/susceptibility_cv_folds_*.csv`).
The PR-AUC baseline (positive share in the sample) is 0.25.

<!-- RESULTS -->
| Features | Experiment (trigger group, block size) | Model | ROC-AUC | PR-AUC | F1 | Precision | Recall | Brier |
|---|---|---|---|---|---|---|---|---|
| terrain (deployed) | all · block15km | logistic_regression | 0.741 ± 0.045 | 0.476 ± 0.072 | 0.507 ± 0.043 | 0.409 ± 0.034 | 0.667 ± 0.061 | 0.203 ± 0.023 |
| terrain (deployed) | all · block15km | xgboost | 0.762 ± 0.024 | 0.511 ± 0.050 | 0.525 ± 0.032 | 0.452 ± 0.045 | 0.630 ± 0.041 | 0.184 ± 0.015 |
| terrain (deployed) | all · block5km | logistic_regression | 0.747 ± 0.025 | 0.491 ± 0.031 | 0.517 ± 0.033 | 0.416 ± 0.024 | 0.684 ± 0.067 | 0.204 ± 0.008 |
| terrain (deployed) | all · block5km | xgboost | 0.781 ± 0.022 | 0.549 ± 0.036 | 0.550 ± 0.026 | 0.468 ± 0.022 | 0.669 ± 0.059 | 0.181 ± 0.007 |
| terrain (deployed) | eq_kashmir2005 · block15km | logistic_regression | 0.762 ± 0.027 | 0.501 ± 0.028 | 0.529 ± 0.019 | 0.426 ± 0.048 | 0.711 ± 0.071 | 0.201 ± 0.018 |
| terrain (deployed) | eq_kashmir2005 · block15km | xgboost | 0.775 ± 0.017 | 0.537 ± 0.046 | 0.540 ± 0.037 | 0.471 ± 0.052 | 0.640 ± 0.058 | 0.178 ± 0.011 |
| terrain (deployed) | eq_kashmir2005 · block5km | logistic_regression | 0.759 ± 0.010 | 0.500 ± 0.023 | 0.532 ± 0.012 | 0.427 ± 0.022 | 0.709 ± 0.039 | 0.200 ± 0.011 |
| terrain (deployed) | eq_kashmir2005 · block5km | xgboost | 0.794 ± 0.012 | 0.569 ± 0.020 | 0.564 ± 0.011 | 0.481 ± 0.009 | 0.682 ± 0.041 | 0.174 ± 0.003 |
| terrain (deployed) | kaghan_not_recorded · block15km | logistic_regression | 0.752 ± 0.039 | 0.413 ± 0.245 | 0.400 ± 0.205 | 0.319 ± 0.200 | 0.597 ± 0.214 | 0.190 ± 0.041 |
| terrain (deployed) | kaghan_not_recorded · block15km | xgboost | 0.751 ± 0.056 | 0.426 ± 0.234 | 0.407 ± 0.192 | 0.367 ± 0.238 | 0.541 ± 0.228 | 0.173 ± 0.043 |
| terrain (deployed) | kaghan_not_recorded · block5km | logistic_regression | 0.795 ± 0.073 | 0.589 ± 0.129 | 0.551 ± 0.101 | 0.455 ± 0.077 | 0.699 ± 0.144 | 0.182 ± 0.014 |
| terrain (deployed) | kaghan_not_recorded · block5km | xgboost | 0.802 ± 0.071 | 0.612 ± 0.123 | 0.575 ± 0.100 | 0.513 ± 0.074 | 0.657 ± 0.138 | 0.162 ± 0.016 |
| full | all · block15km | logistic_regression | 0.825 ± 0.018 | 0.641 ± 0.062 | 0.597 ± 0.045 | 0.497 ± 0.064 | 0.755 ± 0.049 | 0.169 ± 0.026 |
| full | all · block15km | random_forest | 0.821 ± 0.026 | 0.645 ± 0.076 | 0.597 ± 0.056 | 0.627 ± 0.081 | 0.576 ± 0.075 | 0.140 ± 0.022 |
| full | all · block15km | xgboost | 0.815 ± 0.035 | 0.644 ± 0.082 | 0.599 ± 0.049 | 0.558 ± 0.066 | 0.652 ± 0.068 | 0.151 ± 0.025 |
| full | all · block5km | logistic_regression | 0.829 ± 0.021 | 0.657 ± 0.017 | 0.604 ± 0.025 | 0.503 ± 0.034 | 0.762 ± 0.064 | 0.169 ± 0.013 |
| full | all · block5km | random_forest | 0.848 ± 0.027 | 0.695 ± 0.042 | 0.634 ± 0.043 | 0.651 ± 0.052 | 0.624 ± 0.074 | 0.132 ± 0.009 |
| full | all · block5km | xgboost | 0.847 ± 0.026 | 0.699 ± 0.043 | 0.636 ± 0.031 | 0.584 ± 0.035 | 0.703 ± 0.069 | 0.143 ± 0.011 |
| full | all · block5km · +landcover(LEAKAGE RISK) | logistic_regression | 0.838 ± 0.021 | 0.675 ± 0.021 | 0.617 ± 0.024 | 0.521 ± 0.036 | 0.760 ± 0.061 | 0.163 ± 0.013 |
| full | all · block5km · +landcover(LEAKAGE RISK) | random_forest | 0.855 ± 0.026 | 0.709 ± 0.041 | 0.648 ± 0.036 | 0.652 ± 0.046 | 0.648 ± 0.069 | 0.130 ± 0.009 |
| full | all · block5km · +landcover(LEAKAGE RISK) | xgboost | 0.856 ± 0.024 | 0.715 ± 0.040 | 0.647 ± 0.030 | 0.594 ± 0.033 | 0.714 ± 0.065 | 0.138 ± 0.010 |
| full | eq_kashmir2005 · block15km | logistic_regression | 0.829 ± 0.035 | 0.640 ± 0.055 | 0.599 ± 0.042 | 0.492 ± 0.042 | 0.768 ± 0.064 | 0.171 ± 0.014 |
| full | eq_kashmir2005 · block15km | random_forest | 0.834 ± 0.035 | 0.658 ± 0.070 | 0.610 ± 0.054 | 0.626 ± 0.054 | 0.599 ± 0.076 | 0.137 ± 0.013 |
| full | eq_kashmir2005 · block15km | xgboost | 0.829 ± 0.041 | 0.661 ± 0.072 | 0.610 ± 0.061 | 0.564 ± 0.057 | 0.669 ± 0.093 | 0.147 ± 0.016 |
| full | eq_kashmir2005 · block5km | logistic_regression | 0.830 ± 0.030 | 0.651 ± 0.040 | 0.607 ± 0.029 | 0.505 ± 0.016 | 0.761 ± 0.063 | 0.167 ± 0.007 |
| full | eq_kashmir2005 · block5km | random_forest | 0.857 ± 0.017 | 0.696 ± 0.020 | 0.642 ± 0.024 | 0.649 ± 0.018 | 0.637 ± 0.047 | 0.129 ± 0.005 |
| full | eq_kashmir2005 · block5km | xgboost | 0.855 ± 0.016 | 0.700 ± 0.024 | 0.644 ± 0.019 | 0.593 ± 0.011 | 0.707 ± 0.042 | 0.137 ± 0.005 |
| full | kaghan_not_recorded · block15km | logistic_regression | 0.800 ± 0.066 | 0.492 ± 0.265 | 0.448 ± 0.242 | 0.354 ± 0.221 | 0.669 ± 0.319 | 0.166 ± 0.050 |
| full | kaghan_not_recorded · block15km | random_forest | 0.770 ± 0.079 | 0.443 ± 0.265 | 0.407 ± 0.239 | 0.430 ± 0.281 | 0.432 ± 0.246 | 0.138 ± 0.047 |
| full | kaghan_not_recorded · block15km | xgboost | 0.770 ± 0.054 | 0.427 ± 0.267 | 0.413 ± 0.216 | 0.413 ± 0.273 | 0.473 ± 0.237 | 0.150 ± 0.051 |
| full | kaghan_not_recorded · block5km | logistic_regression | 0.830 ± 0.098 | 0.663 ± 0.139 | 0.599 ± 0.117 | 0.507 ± 0.080 | 0.753 ± 0.206 | 0.164 ± 0.018 |
| full | kaghan_not_recorded · block5km | random_forest | 0.827 ± 0.109 | 0.677 ± 0.166 | 0.602 ± 0.147 | 0.650 ± 0.103 | 0.578 ± 0.192 | 0.133 ± 0.024 |
| full | kaghan_not_recorded · block5km | xgboost | 0.823 ± 0.103 | 0.668 ± 0.160 | 0.595 ± 0.142 | 0.590 ± 0.081 | 0.617 ± 0.203 | 0.142 ± 0.025 |
<!-- /RESULTS -->

### What the numbers say
- **Full features:** XGBoost and RF reach ROC-AUC ≈ 0.85 under 5 km blocks, but with 15 km blocks LR is as good
  (0.825 vs 0.815–0.821, within the fold-to-fold spread). The extra flexibility of the tree models does not survive
  stricter spatial separation.
- **Terrain variant (deployed):** removing elevation and fault distance lowers ROC-AUC to 0.78 (5 km) / 0.76 (15 km)
  for XGBoost, and transfer between the two inventories drops to 0.70–0.75. Much of the full model's skill came from
  *where* the 2005 landslides happened. That is useful inside the earthquake zone, but it is not evidence for Murree.
- **Land cover** adds only +0.01 ROC-AUC under 5 km blocks, so leakage is small here. It stays out anyway, because the
  label leakage argument holds in principle.
- **Kaghan** (trigger not recorded) has large fold-to-fold variation (± 0.07–0.25), because it covers a small area.
- PR-AUC should be compared with the 0.25 baseline. F1 is at a 0.5 threshold, which was not tuned.

### Transfer between trigger groups (train on one inventory, test on the other)

Source: `results/susceptibility_transfer_{terrain,full}.csv`

<!-- TRANSFER -->
| Features | Train on | Test on | Model | ROC-AUC | PR-AUC | F1 |
|---|---|---|---|---|---|---|
| terrain (deployed) | eq_kashmir2005 | kaghan_not_recorded | logistic_regression | 0.725 | 0.474 | 0.493 |
| terrain (deployed) | eq_kashmir2005 | kaghan_not_recorded | xgboost | 0.746 | 0.511 | 0.520 |
| terrain (deployed) | kaghan_not_recorded | eq_kashmir2005 | logistic_regression | 0.673 | 0.379 | 0.417 |
| terrain (deployed) | kaghan_not_recorded | eq_kashmir2005 | xgboost | 0.696 | 0.417 | 0.437 |
| full | eq_kashmir2005 | kaghan_not_recorded | logistic_regression | 0.821 | 0.671 | 0.601 |
| full | eq_kashmir2005 | kaghan_not_recorded | random_forest | 0.814 | 0.680 | 0.606 |
| full | eq_kashmir2005 | kaghan_not_recorded | xgboost | 0.815 | 0.680 | 0.608 |
| full | kaghan_not_recorded | eq_kashmir2005 | logistic_regression | 0.793 | 0.563 | 0.568 |
| full | kaghan_not_recorded | eq_kashmir2005 | random_forest | 0.783 | 0.587 | 0.503 |
| full | kaghan_not_recorded | eq_kashmir2005 | xgboost | 0.776 | 0.580 | 0.539 |
<!-- /TRANSFER -->

### Explanation (TreeSHAP on the final XGBoost model, 4,000 sampled pixels)

Source: `results/shap_importance_{terrain,full}.csv`, figures `results/figures/susceptibility_shap_*.png`

<!-- SHAP -->
| Model | Feature | mean abs SHAP (log-odds) | mean SHAP when feature is above its median |
|---|---|---|---|
| terrain (deployed) | sand | 0.483 | -0.467 |
| terrain (deployed) | dist_stream | 0.477 | -0.472 |
| terrain (deployed) | northness | 0.473 | -0.546 |
| terrain (deployed) | slope | 0.365 | +0.284 |
| terrain (deployed) | clay | 0.271 | -0.113 |
| terrain (deployed) | relief | 0.262 | +0.175 |
| terrain (deployed) | plan_curv | 0.137 | +0.079 |
| terrain (deployed) | profile_curv | 0.084 | -0.046 |
| terrain (deployed) | twi | 0.063 | -0.044 |
| terrain (deployed) | eastness | 0.053 | -0.037 |
| full | elevation | 0.775 | -0.858 |
| full | dist_fault | 0.515 | -0.610 |
| full | northness | 0.483 | -0.556 |
| full | relief | 0.474 | +0.377 |
| full | sand | 0.380 | -0.448 |
| full | dist_stream | 0.334 | -0.270 |
| full | slope | 0.302 | +0.256 |
| full | clay | 0.201 | -0.206 |
| full | plan_curv | 0.110 | +0.070 |
| full | profile_curv | 0.078 | -0.019 |
| full | twi | 0.053 | -0.027 |
| full | eastness | 0.051 | -0.014 |
<!-- /SHAP -->

### Calibration
`results/calibration_oof_*.csv`, figures `results/figures/susceptibility_calibration_*.png`. Scores come from a 1:3 sample,
so they are **not probabilities of failure**. The app uses them only as a relative ranking (class cut-offs 0.25 / 0.50 / 0.75).

### Limitations (read these before using the map)
1. **Not validated for Murree**: 0 human-verified Murree sites so far. The model is never tested where it is used.
2. **Trigger mix**: the training data is dominated by one earthquake (2005). Rain-triggered road-cut failures,
   which are typical around Murree, may follow different controls. No dated rainfall-triggered inventory with a
   licence was found for this region.
3. **Mapping bias**: the inventories were mapped from 2.5 m SPOT/QuickBird images. Small failures and failures under
   forest are missed. Negatives can contain unmapped landslides.
4. **Overlapping inventories** (Basharat 2014/2016, Sato 2007) count the same slides more than once.
5. **Resolution**: 30 m DEM (acquired 2011–2015, after the 2005 event), ~250 m soil data, fault traces at regional scale.
   SoilGrids sand/clay are themselves model predictions and vary smoothly, so the top terrain-variant factor (sand) may
   partly encode regional patterns rather than local soil.
6. **Spatial generalisation** drops from 5 km to 15 km blocks (see table): expect lower skill far from the training areas.

### How the app shows it
Each road segment's score is the 90th percentile of `susceptibility.tif` in a 60 m corridor. The "why" panel lists
the slope, the top 3 features that **raise** the XGBoost score (TreeSHAP at the segment's corridor-average features,
an approximation), and plain facts such as distance to a stream or a mapped fault. Fault distance is shown as a fact
even though the deployed terrain model does not use it.
Murree road length by static class: green 61.2 %, yellow 25.4 %, orange 10.4 %, red 3.0 % (cut-offs not tuned).

## 2. U-Net landslide detector (Landslide4Sense)

| | |
|---|---|
| Task | Pixel segmentation of landslides in 128×128 Sentinel-2 patches |
| Code | `ml/lsg/unet.py`, `ml/scripts/train_unet.py`, notebook `notebooks/unet_landslide4sense.ipynb` |
| Inputs | 13 channels: Sentinel-2 B1–B12 **without B10** (not in L2A) + slope + DEM; z-scored with statistics computed on our training split |
| Architecture | U-Net, 4 down/up levels, base 32 channels (16 in the CPU smoke test), BatchNorm, dropout 0.1 |
| Loss / imbalance | Weighted BCE (pos_weight = negative/positive pixel ratio, capped at 20) + soft Dice; rotation/flip augmentation |
| Data split | Only the L4S training split has public masks → split 70/15/15 by **chunks of 50 consecutive patch ids** (neighbouring patches stay together); threshold chosen on validation, applied once to test |
| Metrics | IoU, F1, precision, recall for the landslide class on the held-out test chunks; separately on Murree once verified Murree masks exist |
| Status | **CPU smoke test only** (160 patches, 2 epochs): held-out F1 0.297, IoU 0.174. This proves the pipeline runs; it is **not a result**. Full training is the Colab notebook (user step) |
| Murree use | `unet_murree_inference.py` quantile-matches Murree Sentinel-2 to the L4S value distribution (approximation, because L4S scaling is undocumented). It refuses to write candidates if held-out F1 < 0.5. Detections enter the labelling page as **Unverified** only |

## 3. Dynamic risk rule (`rule-v1`)
A documented, configurable rule, not a model: `config/risk_rule.json`, explained in `docs/risk_rule.md`.
CHIRPS v3 rain before 5 dated news reports is a sanity check, not a validation.

## 4. Intended use and misuse
- Intended: student research, teaching, a starting point for a verified Murree inventory, route comparison with caveats.
- Not intended: official warnings, evacuation decisions, engineering design, insurance, or any claim that a road is safe.
