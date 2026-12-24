# PROGRESS.md: LandslideGuard Murree (Roman Urdu)

Aakhri update: 2026-12-24. Project ab **C:\Users\Hasnat\Projects\landslideguard-murree** mein hai.
(D: drive kaam ke dauran disconnect ho gayi thi, is liye sab kuch C: par dobara banaya. D: wali copy purani hai.)

---

## Phase 0: Plan aur working slice
**Kya bana:** PLAN.md; roads → slope → simple risk → map wala pehla working slice.
**Test hua:** API tests pass, map par roads rang ke saath nazar aayin.
**Fail hua:** kuch nahi.
**Aap ko kya karna hai:** kuch nahi.

## Phase 1: Data
**Kya bana:**
- Har dataset asal file se check kiya gaya, aur sab DATA.md mein likha hai (link, licence, citation, records, coordinates, dates).
- Kashmir 2005 zalzale ke 6,807 landslide polygons (USGS) aur Kaghan/Siran ke 3,820 polygons (BGR–GSP) training ke liye.
- GLO-30 DEM se slope, aspect, curvature, relief, TWI aur DEM se nikle nalay (streams). WorldCover, SoilGrids (clay/sand), GEM faults bhi.
- OSM se 24,432 road edges → 54,639 tukre (har ek zyada se zyada 100 m).
- Murree ki 9 news reports parhi gayin (apne alfaz mein summary). 5 jagah settlement level par geocode huin. Sentinel-2 se 1 mumkin candidate mila. Ye **sab "Unverified"** hain.
- CHIRPS v3 se har report se pehle ki barish (sirf sanity check, validation nahi).

**Test hua:** download log (`data/raw/download_log.csv`), record counts script se nikale, aur inventory par "sirf Unverified likh sakta hai" wala test.

**Fail hua (seedhi baat):**
- NASA COOLR: har link 404, viewer par anti-bot. Download nahi hua.
- NSIDC HMA catalog: free Earthdata login chahiye.
- Overpass se regional rivers/roads: saare mirrors timeout. Is ki jagah DEM streams use kiye.
- Murree ka koi public, dated, verified landslide inventory maujood nahi.
- Muzaffarabad CSV reject ki: na coordinates, na licence.

**Aap ko kya karna hai:**
1. (Optional) COOLR CSV khud download karein: https://landslides.nasa.gov/viewer → `data/raw/coolr/` mein rakhein.
2. (Optional) Free Earthdata account banayein: https://urs.earthdata.nasa.gov/users/new (HMA catalog ke liye).

## Phase 2: Labelling page
**Kya bana:** `/label` page: satellite map (Sentinel-2 cloudless), point/polygon, date aur confidence, Verify/Reject, **doosre insaan ka second check** (wohi banda dobara check nahi kar sakta), CSV/GeoJSON export.
**Test hua:** API tests (verify, reject, second-check, export, formula-injection), browser screenshot (6 candidates nazar aaye).
**Fail hua:** kuch nahi.
**Aap ko kya karna hai:** Admin → Users mein dono students ko `labeller` role dein. Phir 100–200 Murree sites verify karein (har site do mukhtalif log check karein). 30 verified sites ke baad hi "validated" ki baat ho sakti hai.

## Phase 3: Models
**Kya bana:**
- Susceptibility: Logistic Regression vs Random Forest vs XGBoost, **spatial block CV** (5 km aur 15 km blocks), ROC-AUC, PR-AUC, F1, Brier, calibration aur TreeSHAP. Zalzale wali (Kashmir 2005) aur "trigger maloom nahi" wali (Kaghan) inventories ke results alag alag hain, aur ek se doosri par transfer test bhi hai. Numbers MODEL_CARD.md mein hain.
- WorldCover ko main model se nikala, kyun ke 2005 ke landslide nishaan 2021 mein bhi "bare" dikhte hain (label leakage). Ye sirf ek flagged sensitivity run mein hai.
- U-Net (Landslide4Sense): code, Colab/Kaggle notebook, CPU smoke test (160 patches, 2 epochs). Smoke ka F1 0.30 hai. Ye **result nahi**, sirf proof hai ke code chalta hai.
- Murree inference script: agar held-out F1 0.5 se kam ho to wo candidates bhejne se **inkaar** karta hai (test kiya).
- Dynamic risk ek likha hua, configurable rule hai (docs/risk_rule.md). Ye forecast nahi hai.

**Test hua (asal numbers, spatial block CV):**
- Full features (12), sab inventories, 5 km blocks: XGBoost ROC-AUC 0.847 ± 0.026, RF 0.848, LR 0.829. 15 km blocks par LR 0.825, RF 0.821, XGBoost 0.815, yani sakht spatial test par simple model bhi utna hi acha hai.
- SHAP ne dikhaya ke full model ka sab se bara factor **elevation** aur doosra **fault se faasla** hai. Ye zyada tar 2005 zalzale ki jagah ko yaad karte hain, Murree ki barish wali slides ko nahi. Is liye app mein **terrain variant** lagaya (elevation aur fault ke baghair): XGBoost ROC-AUC 0.781 ± 0.022 (5 km), 0.762 ± 0.024 (15 km).
- Transfer (terrain): Kashmir → Kaghan 0.746, Kaghan → Kashmir 0.696.
- Murree sarkon ki lambai ke hisaab se: hara 61.2%, peela 25.4%, narangi 10.4%, laal 3.0% (barish se pehle).
- Saari tables MODEL_CARD.md mein script se bhari gayi hain (`model_card_tables.py`); haath se koi number nahi likha.
- U-Net smoke metrics: `results/unet_metrics_smoke.json`.

**Fail hua:** Murree par model validate **nahi** ho saka (0 verified sites). Rainfall-triggered regional inventory nahi mili. Full U-Net training CPU par mumkin nahi.

**Aap ko kya karna hai:** U-Net ko Colab par train karein (README → "U-Net"): 1 ghanta, free T4 GPU. Phir `unet_l4s.pt` ko `models\` aur `unet_metrics.json` ko `results\` mein rakh kar `unet_murree_inference.py` chalayein.

## Phase 4: Web app
**Kya bana:** Next.js + MapLibre frontend aur FastAPI backend:
- Risk map: hara/peela/narangi/laal rang, har tukre par "kyun" (slope, model factors, barish), data ka waqt aur confidence.
- Route planner: fastest vs lower-risk. Kabhi "safe" nahi likha.
- Citizen reports (photo re-encode hoti hai, GPS hata diya jata hai), alerts (email/Telegram/web push/SMS plug-in), admin dashboard (reports, road closures, alerts, users, audit log).
- Urdu RTL + English, mobile, low-data mode, share-able route link (`/route?from=lat,lon&to=lat,lon`).
- Security: bcrypt, JWT, roles, rate limits, input validation, safe uploads, security headers.

**Test hua:** 31 API tests + 6 frontend tests pass; `npm run build` theek; browser screenshots (risk map, route Murree→Kohala, Urdu mobile, labelling, admin).
- Route test (naya model, Murree → Kohala): fastest 40.91 km / 29.4 min (laal 5.26 km); lower-risk 30.70 km / 33.8 min (laal 0.40 km). Route API 0.16 s; main roads ka data 282 KB (gzip).

**Fail hua / theek kiya:** "Reload data" road closure hone par crash kar sakta tha (foreign key). Ab upsert hai aur us ka test bhi hai. MapLibre worker load nahi ho raha tha (fix kiya); mobile par map ki height 0 thi (fix kiya); RTL mein legend zoom buttons ke neeche chhup raha tha (fix kiya).

**Aap ko kya karna hai:** (Optional) alerts ke liye keys `.env` mein daalein (SMTP / Telegram bot token / VAPID). Bina keys ke alerts "skipped" dikhate hain.

## Phase 5: Deployment aur documents
**Kya bana:** `setup.bat`, `start.bat`, `run_pipeline.bat`, `.env.example`, Docker Compose (PostGIS + API + web), README (Windows), docs/DEPLOY.md, docs/ARCHITECTURE.md (architecture + DB diagram), DATA.md, MODEL_CARD.md, docs/REPORT_OUTLINE.md, docs/VIVA_DEMO.md (5 minute script), docs/risk_rule.md.
**Test hua:** start.bat ke andar wali commands (uvicorn, npm build/start) alag alag chala kar dekhi; .bat files khud poori nahi chalayi gayin. Docker **nahi** chala (PC par Docker nahi hai).
**Fail hua:** Docker stack end-to-end test nahi hua.
**Aap ko kya karna hai:** Docker Desktop install karein (https://www.docker.com/products/docker-desktop/), phir `docker compose up --build`. Agar error aaye to mujhe batayein.

## GitHub push aur Vercel deploy (2026-12-24)

- Code GitHub par push ho gaya: https://github.com/MUHAMMADHASSNAT/Landsliding-guard
- Web app live hai: **https://landslideguard-murree.vercel.app**, aur API: https://landslideguard-api.vercel.app
- Browser mein check kiya: risk map, route (Murree→Kohala: fastest 41.01 km, lower-risk 30.8 km), admin login, `/api/status`.
- Serverless ke liye tabdeeliyan: road graph ki compact file (osmnx ke baghair, 24 s ki jagah 2 s), segments ka snapshot,
  photos database mein, closures har request par database se. 5 naye tests (`tests/test_deploy.py`).
- **Database abhi temporary hai.** Neon (free Postgres) ke liye Marketplace terms account ke maalik ko khud accept karni hain.
  Is liye abhi API `/tmp` mein SQLite istemal karti hai: accounts, reports aur admin tabdeeliyan restart par mit jaati hain.
  Site par laal banner yahi batata hai.

**Update:** Neon database jud gaya (project `little-dew-13923055`, Ohio). Ab accounts aur reports mehfooz rehte hain.
Web project ka Root Directory `web` set kiya (GitHub push ke baad galat build ho raha tha).

~~Aap ko kya karna hai:~~ (ho gaya) yeh link kholein aur Neon ki terms accept karein:
https://vercel.com/muhammad-hasnats-projects-c1c075d8/~/integrations/accept-terms/neon?source=cli
Phir mujhe batayein; baqi steps (database banana, segments daalna, redeploy) main kar dunga (docs/DEPLOY.md mein bhi likhe hain).
Admin ka password `.env.deploy` file mein hai (git mein nahi).

## Naye features (2026-12-24, shaam)

- **Aaj ka safar (`/today`):** Murree mein barish (pichle 3 din, agle 2 din, sab se tez ghanta), har level mein sarak ke km,
  sab se zyada laal hisse wali sarkein, aur 5 aam safar (Murree → Nathia Gali, Kohala, Ghora Gali, Changla Gali, Lower Topa)
  ek click mein check. Jagahon ke points OpenStreetMap Nominatim se (`config/places.json`, sirf town/village).
- **History dashboard (`/history`):** har 3 ghante (aur Vercel cron se rozana 8 baje PKT) High+Very high sarak ke km aur
  barish save hoti hai. Line charts + table. Jab barish ka data na ho ya nakli (simulated) ho to point save nahi hota.
- **Report confirm:** map par public report par click → "Main ne bhi dekha" (sirf login users, apni report nahi, ek dafa).
- **Offline (PWA):** app phone par install ho sakti hai; pages, map data aur dekhe hue tiles save hote hain; offline par
  banner aata hai. Tiles bulk download nahi hote (OSM ki policy).
- 5 naye API tests (`tests/test_insights.py`), kul 41 pytest + 6 vitest pass.

**Baqi (aap ka kaam ya account chahiye):** Murree sites ki labelling (sirf insaan), U-Net GPU training (Colab), NASA Earthdata
account (GPM barish), Telegram bot token (alerts). Sentinel-1 aur NDMA reports par abhi kaam nahi hua.

---

## Sentinel-1 aur NDMA reports (2026-12-24)

- **Sentinel-1 radar:** Planetary Computer se Sentinel-1 RTC (free, CC BY 4.0) liya. Har dated news report ke gird 4 km mein, report se pehle aur baad ke radar (VV) ka farq dekha. Radar badal se guzar jata hai, is liye monsoon ki dates bhi cover hoti hain.
  - Nateeja: 5 reports check huin, 132 candidate polygons mile (`data/murree/s1_candidates.geojson`, log `results/s1_change_log.csv`).
  - Imandari: radar ka farq mitti ki nami, barf, darakht aur construction se bhi aata hai. Zyada tar candidates shayad landslide **nahi** hain. Sab `Unverified`, `low` confidence, origin `s1` hain. Labelling page par sirf insaan inhein Verified/Rejected kar sakta hai.
- **NDMA sitreps:** ndma.gov.pk ki 97 monsoon sitrep PDFs parhi gayin (`ml/scripts/fetch_ndma_sitreps.py`). 5 lines mein Murree ka naam hai; ek (24 July 2026) mein Upper Jhikagali par landsliding aur road block ka zikr hai, jo news report N07 (Jhika Gali, 22 July 2026) se milta hai.
  - Sitreps mein sirf district aur date hoti hai, location nahi. Is liye in se koi map point nahi banaya; sirf dates ki tasdeeq ke liye `data/murree/ndma_sitrep_mentions.csv` mein rakha.
- **News:** 3 nayi reports (N10–N12) shamil. Barori aur Sanj Morri ka OSM par sahi naam nahi mila, is liye un ka point nahi banaya.
- Tests: 43 pytest + 6 vitest pass.

## Aakhri table: Feature | Working / Partial / Not done | Evidence

| Feature | Status | Evidence |
|---|---|---|
| Data audit (DATA.md, har dataset asal file se) | Working | DATA.md, `data/raw/download_log.csv` |
| Murree candidate inventory (sab Unverified) | Working | `data/murree/inventory.csv` (6 rows), test `test_pipeline.py` |
| Terrain/soil/stream/fault features 30 m | Working | `data/features/{murree,region}/*.tif`, `build_features.py` |
| Labelling page + do-insaan verification + export | Working | `/label` screenshot, API tests (verify/second-check/export) |
| 100–200 verified Murree sites | Not done | Is ke liye insaani labelling chahiye (0 abhi tak) |
| Susceptibility LR vs RF vs XGBoost, spatial CV, SHAP, calibration | Working | MODEL_CARD.md, `results/susceptibility_cv_*.csv`, `results/figures/` |
| Earthquake vs rainfall results alag | Partial | Earthquake vs "trigger not recorded" alag hain; rainfall-triggered inventory mili hi nahi |
| Murree par model validation | Not done | 0 verified sites |
| U-Net code + notebook + class imbalance + IoU/F1/P/R | Partial | CPU smoke test (`unet_metrics_smoke.json`); full GPU training user step hai |
| U-Net Murree detections → labelling page (Unverified) | Partial | Script bana aur test hua (dry run); weak model ko gate rok deta hai |
| Dynamic risk rule (documented, configurable) | Working | `config/risk_rule.json`, docs/risk_rule.md, tests |
| Risk map (rang, reasons, time, confidence) | Working | Screenshot, `/api/segments` |
| Route planner (fastest vs lower-risk) | Working | Browser test Murree→Kohala, `test_api_map_reports.py` |
| Citizen reports + safe photo upload | Working | API tests (size, type, EXIF re-encode, rate limit) |
| Alerts: web push / email / Telegram / SMS plug-in | Partial | Code aur tests hain; asal bhejna keys ke baghair test nahi hua |
| Admin: verify reports, close roads, alerts, audit log | Working | `/admin` screenshot, API tests |
| Login, roles, validation, rate limits | Working | `test_api_auth_sites.py` |
| Urdu RTL + English, mobile, low-data mode | Working | Urdu mobile screenshot, vitest i18n tests |
| PostgreSQL/PostGIS + Docker Compose | Partial | Files likhi hain; Docker PC par nahi tha, is liye chalaya nahi |
| One-command start (Windows) | Partial | `start.bat` likha; andar wali commands test huin, .bat poora nahi chalaya |
| Docs: README, DEPLOY, ARCHITECTURE/DB, MODEL_CARD, REPORT_OUTLINE, VIVA_DEMO | Working | `docs/`, root files |
| Online deployment (Vercel + Neon) | Working | Live URL, Neon Postgres database (permanent), screenshots/curl checks |
| Aaj ka safar, history dashboard, report confirm, offline PWA | Working | Local screenshots, `test_insights.py`, service worker cache check |
| Sentinel-1 radar change candidates (Unverified) | Working | `s1_candidates.geojson` (132), `results/s1_change_log.csv`, `test_s1_ndma.py` |
| NDMA sitreps se dates ki tasdeeq | Working | `ndma_sitrep_mentions.csv` (97 PDFs, 5 Murree lines) |
| Tests | Working | 43 pytest + 6 vitest pass, `npm run build` theek |
