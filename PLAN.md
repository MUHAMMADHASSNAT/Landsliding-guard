# LandslideGuard Murree — Plan

Student research tool (2-person FYP, PKR 10,000 budget, free/open tools only).
**Not an official warning system.** Follow PDMA Punjab, NHA, NDMA and local authorities.

## Study area
WGS84 bbox: lat 33.75–34.15, lon 73.20–73.65 (Murree, Islamabad–Murree Expressway,
Nathia Gali side roads, Kohala). Checked on a map in Phase 1 (see `docs/study_area.md`).

## Honesty rules (these override everything else)
1. Never invent landslide locations, coordinates, labels, metrics or citations.
2. A failed download is reported in `DATA.md` / `PROGRESS.md`. No silent synthetic data.
3. Demo data lives only in `data/demo/` and is shown with a **DEMO** badge in the UI.
4. Only a logged-in human can set a site to `Verified`. Model output is always `Unverified`.
5. Every metric in docs comes from a file in `results/` that a script wrote.

## Architecture (short)
```
 Next.js + TS + Tailwind + MapLibre  (web/)
            │  REST/JSON
 FastAPI (api/)  ── SQLAlchemy ──  PostgreSQL + PostGIS (Docker)
            │                      SQLite fallback (local, no Docker)
 ML + data pipeline (ml/, package `lsg`)
   data download → features → susceptibility (XGBoost) → dynamic rainfall rule
   U-Net (Landslide4Sense) trained on Colab/Kaggle GPU (notebook)
```

## Working slice first
real OSM roads → real GLO-30 slope → simple rule score → map. Then extend.

## Phases
| Phase | Output |
|---|---|
| 1 Data | `DATA.md` with every dataset checked from the real file; `data/murree/inventory.csv` (all Unverified); feature rasters; summary table |
| 2 Labelling | `/label` page: satellite basemap, draw point/polygon, date + confidence, Verify/Reject, 2nd-person check, CSV/GeoJSON export |
| 3 Models | U-Net notebook (Colab/Kaggle) + CPU smoke run; XGBoost vs LR vs RF with spatial block CV, ROC/PR-AUC, F1, calibration, SHAP; dynamic rainfall rule (config file) |
| 4 Web app | risk map, route compare, citizen reports, alerts (web push, email/Telegram, SMS plug-in stub), admin, Urdu RTL + EN, low-bandwidth mode, auth/roles/rate-limit/safe uploads |
| 5 Tests & docs | pytest + frontend tests, one-command start, README (Windows), .env.example, DEPLOY.md, diagrams, MODEL_CARD.md, REPORT_OUTLINE.md, VIVA_DEMO.md |

## Known constraints on this PC
- No Docker, no PostgreSQL installed → local run uses SQLite; Docker Compose + PostGIS files
  are provided for the user to run once Docker Desktop is installed.
- CPU only, 7.7 GB RAM → U-Net full training goes to Colab/Kaggle.
- Slow network → big downloads are clipped to the study area where the source allows.
- The external D: drive disconnected during Phase 1 (2026-12-24); the project moved to
  `C:\Users\Hasnat\Projects\landslideguard-murree`.

## Evaluation rules
- Spatial block CV (blocks ≥ 5 km), never random split.
- Verified Murree sites → test only. Same site never in train and test.
- Earthquake-triggered (2005 Kashmir) and rainfall/unknown-triggered reported separately.
- With < 30 verified Murree sites the map shows "Experimental, not validated for Murree".
- Dynamic risk = documented rule, not a "trained forecast".
