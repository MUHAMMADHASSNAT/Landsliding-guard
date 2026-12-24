# LandslideGuard Murree

A student research web app (FYP). It maps **relative landslide susceptibility** of roads around Murree
(lon 73.20–73.65, lat 33.75–34.15), raises the level when rain is heavy, and compares a fastest route
with a lower-risk route.

> **Student research tool, not an official warning.** Follow PDMA, NHA and local authorities.
> No route is ever "safe". The model is **experimental and not validated for Murree**.

**Live demo:** https://landslideguard-murree.vercel.app (free Vercel hosting; the database there is still
temporary, see [docs/DEPLOY.md](docs/DEPLOY.md)).

Pages: risk map, **Today** (rain at Murree, road km per level, common trips), route comparison, citizen reports
(with "I saw this too" confirmations), alerts, **History** (risk over time), labelling and admin. Installable and
usable offline with the last saved data.

Everything uses free, public data and free software. Where data is missing, the app says so. See [DATA.md](DATA.md).

## What is inside

| Folder | What |
|---|---|
| `ml/` | Data pipeline: downloads, 30 m feature rasters, inventories, susceptibility models, U-Net |
| `api/` | FastAPI backend: auth, roles, risk rule, routing, reports, alerts, admin, audit log |
| `web/` | Next.js + TypeScript + Tailwind + MapLibre frontend (English / اردو, mobile, low-data mode) |
| `config/risk_rule.json` | The dynamic risk rule, documented in [docs/risk_rule.md](docs/risk_rule.md) |
| `notebooks/` | U-Net training notebook for Colab / Kaggle (free GPU) |
| `tests/` | API and pipeline tests (pytest), `web/` has vitest tests |
| `docs/` | Architecture, DB diagram, deployment, report outline, viva script |

## Quick start on Windows (no Docker)

Needs: **Python 3.12** (python.org), **Node.js 22+** (nodejs.org), Git. About 3 GB of free disk space.

```bat
git clone <your repo url> landslideguard-murree
cd landslideguard-murree
setup.bat
```

`setup.bat` creates `.venv`, installs Python and npm packages, and copies `.env.example` to `.env`.
Open `.env` and set `LSG_ADMIN_EMAIL` and `LSG_ADMIN_PASSWORD` (the first admin is created from these).

### Build the data (first time only, 1–3 hours on a slow connection)
```bat
run_pipeline.bat
```
This downloads the public datasets, builds the rasters, trains the susceptibility models and writes
`data/murree/road_segments.geojson`. A failed download stops the script with a message. It never fakes data.

### Start
```bat
start.bat
```
This opens the API (http://localhost:8020/docs) and the web app (http://localhost:3000) in two windows.
Log in with the admin account from `.env`.

Manual start, if you prefer:
```bat
.venv\Scripts\python -m uvicorn api.app.main:app --port 8020
cd web && npm run build && npm start
```

## Docker (PostgreSQL + PostGIS)

Install Docker Desktop. Then:
```bat
copy .env.example .env      :: set LSG_SECRET_KEY, POSTGRES_PASSWORD, admin email/password
docker compose up --build
```
Open http://localhost:3000. The `data/` and `results/` folders are mounted read-only, so run the
pipeline first. Docker was **not** available on the development PC, so this stack has not been run end to end yet.

## Tests
```bat
.venv\Scripts\python -m pytest -q tests
cd web && npm test && npm run build
```

## Optional keys (the app works without them)
| Feature | Where to get it (free) | `.env` keys |
|---|---|---|
| Email alerts | Any SMTP account (e.g. a Gmail app password) | `LSG_SMTP_*` |
| Telegram alerts | Talk to @BotFather in Telegram, create a bot, copy the token | `LSG_TELEGRAM_BOT_TOKEN` |
| Web push | `.venv\Scripts\pip install pywebpush`, then `vapid --gen` (from py-vapid) | `LSG_VAPID_*` |
| SMS | Write a small class with `send(phone, text)` for your provider | `LSG_SMS_PLUGIN` |

## U-Net (needs a free GPU)
1. `.venv\Scripts\python scripts\make_colab_bundle.py` → `dist\colab_bundle.zip`
2. Open `notebooks/unet_landslide4sense.ipynb` in Google Colab (Runtime → T4 GPU), run all cells, upload the zip when asked.
3. Put the downloaded `unet_l4s.pt` in `models\` and `unet_metrics.json` in `results\`.
4. `.venv\Scripts\python ml\scripts\unet_murree_inference.py`. Detections appear on the labelling page as **Unverified**.
   The script refuses to run if the held-out F1 is below 0.5.

## Documents
[DATA.md](DATA.md) · [MODEL_CARD.md](MODEL_CARD.md) · [PROGRESS.md](PROGRESS.md) · [PLAN.md](PLAN.md) ·
[docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) · [docs/DEPLOY.md](docs/DEPLOY.md) · [docs/risk_rule.md](docs/risk_rule.md) ·
[docs/REPORT_OUTLINE.md](docs/REPORT_OUTLINE.md) · [docs/VIVA_DEMO.md](docs/VIVA_DEMO.md)

## Attribution
Map data © OpenStreetMap contributors (ODbL). Sentinel-2 cloudless 2023 by EOX IT Services GmbH (contains modified
Copernicus Sentinel data 2023, CC BY-NC-SA 4.0). Copernicus DEM GLO-30, ESA WorldCover 2021, SoilGrids 2.0 (ISRIC),
GEM Global Active Faults, USGS Ground Failure Database, BGR/GSP LSAT test data, Landslide4Sense, CHIRPS3, Open-Meteo.
Full citations are in DATA.md. No official logos are used.
