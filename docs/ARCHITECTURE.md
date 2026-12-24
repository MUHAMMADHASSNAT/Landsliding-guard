# Architecture

```mermaid
flowchart LR
  subgraph PD["Public data (free)"]
    DEM[GLO-30 DEM] ; S2[Sentinel-2 L2A<br/>Planetary Computer] ; OSM[OpenStreetMap]
    INV[USGS GFDB Kashmir 2005<br/>BGR Kaghan inventory] ; SG[SoilGrids] ; GEM[GEM faults]
    WC[WorldCover] ; OM[Open-Meteo<br/>live rain] ; L4S[Landslide4Sense]
  end
  subgraph ML["ml/ pipeline (Python, offline)"]
    F[build_features.py<br/>30 m rasters] --> T[train_susceptibility.py<br/>LR / RF / XGBoost<br/>spatial block CV + SHAP]
    T --> SUS[susceptibility.tif<br/>model_status.json]
    SEG[make_segments.py<br/>≤100 m road pieces] --> GJ[road_segments.geojson]
    SUS --> SEG
    NEWS[build_murree_inventory.py] --> CSV[inventory.csv<br/>all Unverified]
    CH[s2_change_candidates.py] --> CSV
    U[U-Net notebook<br/>Colab/Kaggle GPU] --> UI[unet_murree_inference.py] --> CSV
  end
  DEM --> F ; SG --> F ; GEM --> F ; WC --> F ; INV --> T ; OSM --> SEG ; S2 --> CH ; S2 --> UI ; L4S --> U
  subgraph SV["Server"]
    API[FastAPI<br/>auth, roles, rate limits,<br/>risk rule, routing, alerts, audit]
    DB[(PostgreSQL + PostGIS<br/>SQLite locally)]
    API <--> DB
  end
  GJ --> API ; CSV --> API ; SUS --> API ; OM --> API
  WEB[Next.js + MapLibre<br/>EN / Urdu RTL, low-data mode] -- /api/* proxy --> API
  API -- email / Telegram / web push / SMS plug-in --> USERS((Subscribers))
```

Request flow for the risk map: the browser loads `/api/segments?lite=true` (main roads, ~280 KB gzip).
At zoom ≥ 13 it also loads `/api/segments?bbox=...` (all roads in view). For each segment the API combines
the static class with the cached Open-Meteo rain for that cell and active closures. Responses are cached
until the data, rain or closures change.

# Database (ER diagram)

```mermaid
erDiagram
  users ||--o{ site_reviews : writes
  users ||--o{ reports : submits
  users ||--o{ road_closures : creates
  users ||--o{ alerts : creates
  users ||--o{ audit_log : "acts in"
  sites ||--o{ site_reviews : has
  road_segments ||--o{ road_closures : "closed by"
  users { int id PK; string email UK; string name; string password_hash; string role; bool active }
  sites { string id PK; float lat; float lon; text geometry; string date; string date_accuracy; string type; string source; string source_url; string confidence; string status; string verified_by; string second_check_by; string second_check_result; string trigger; string origin; bool is_demo }
  site_reviews { int id PK; string site_id FK; int user_id FK; string action; text comment; datetime created_at }
  road_segments { string id PK; string name; string highway; float length_m; text geometry; float susceptibility; string susc_source; json reasons; bool is_demo }
  reports { int id PK; int user_id FK; float lat; float lon; text description; string photo; string status; int reviewed_by FK }
  road_closures { int id PK; string segment_id FK; text reason; string source; bool active; int created_by FK }
  alerts { int id PK; string level; string title_en; string title_ur; text body_en; text body_ur; string status; bool automatic; json delivery }
  subscriptions { int id PK; string channel; text target; string lang; string min_level }
  audit_log { int id PK; int user_id FK; string action; string target; json detail; string ip; datetime created_at }
```

On PostgreSQL the API also adds PostGIS `geom` columns with GIST indexes to `sites`, `road_segments` and `reports`.
Triggers keep them in sync (`db/postgis_geom.sql`).

## Security summary
- Passwords: bcrypt. Sessions: JWT (HS256, 12 h), kept in the browser's sessionStorage.
- Roles: citizen, labeller, admin. Only humans can verify a site; a **different** person must do the second check.
- Rate limits on login, register, reports and subscriptions. Pydantic validation and bounds checks on every input.
- Photo uploads: size limit, Pillow verify, JPEG/PNG/WEBP only, re-encoded (EXIF/GPS stripped), random file names;
  photos are served only after an admin verifies the report.
- CSV exports neutralise spreadsheet formulas. Security headers on every response. Every admin action goes to the audit log.
- The API refuses to start against Postgres while the JWT secret is still the development default.
