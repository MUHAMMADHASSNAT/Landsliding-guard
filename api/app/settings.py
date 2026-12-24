"""Runtime settings, read from environment / .env (see .env.example). Prefix: LSG_."""
from __future__ import annotations

import os
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

ROOT = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=str(ROOT / ".env"), env_prefix="LSG_", extra="ignore")

    database_url: str = f"sqlite:///{(ROOT / 'api' / 'landslideguard.sqlite').as_posix()}"
    secret_key: str = "dev-only-change-me"          # JWT signing key; MUST be changed for deployment
    token_minutes: int = 12 * 60
    cors_origins: str = "http://localhost:3000"
    upload_dir: str = str(ROOT / "api" / "uploads")
    max_upload_mb: int = 5
    risk_rule_path: str = str(ROOT / "config" / "risk_rule.json")
    # compact routing graph (scripts/export_route_graph.py); falls back to the raw OSM graphml
    graph_path: str = str(ROOT / "data" / "deploy" / "route_graph.json.gz"
                          if (ROOT / "data" / "deploy" / "route_graph.json.gz").exists()
                          else ROOT / "data" / "raw" / "osm" / "murree_drive.graphml")
    segments_path: str = str(ROOT / "data" / "murree" / "road_segments.geojson")
    # segment snapshot for fast cold starts (scripts/export_segment_snapshot.py); used only
    # when its fingerprint matches the database. Empty string disables it.
    segments_cache_path: str = str(ROOT / "data" / "deploy" / "segments_cache.json.gz")
    auto_seed_segments: bool = True                # load segments at startup if the DB has none
    inventory_csv: str = str(ROOT / "data" / "murree" / "inventory.csv")
    candidates_dir: str = str(ROOT / "data" / "murree")
    model_status_path: str = str(ROOT / "results" / "model_status.json")
    demo_dir: str = str(ROOT / "data" / "demo")
    # Rainfall: Open-Meteo is free with no key for non-commercial use.
    open_meteo_url: str = "https://api.open-meteo.com/v1/forecast"
    rain_cache_minutes: int = 60
    offline_rain: bool = False                     # True in tests: never call the network
    # Alerts (all optional). Leave empty to disable a channel.
    smtp_host: str = ""
    smtp_port: int = 587
    smtp_user: str = ""
    smtp_password: str = ""
    smtp_from: str = ""
    telegram_bot_token: str = ""
    vapid_public_key: str = ""
    vapid_private_key: str = ""
    vapid_subject: str = "mailto:admin@example.org"
    sms_plugin: str = ""                           # "module:Class" of an optional SMS sender
    # First admin, created at startup if no admin exists yet.
    admin_email: str = ""
    admin_password: str = ""
    demo_mode: bool = False                        # load data/demo/* (always badged DEMO)
    verified_sites_needed: int = 30                # below this the map says "Experimental"
    snapshot_hours: int = 3                        # history: at most one automatic snapshot per N hours
    places_path: str = str(ROOT / "config" / "places.json")
    ephemeral_db: bool = False                     # set automatically: temporary /tmp database


settings = Settings()


def _normalise_db_url(url: str) -> str:
    """Hosted Postgres (e.g. Neon via the Vercel Marketplace) hands out postgres:// URLs."""
    if url.startswith("postgres://"):
        url = "postgresql://" + url[len("postgres://"):]
    if url.startswith("postgresql://"):
        url = "postgresql+psycopg2://" + url[len("postgresql://"):]
    return url


# LSG_DATABASE_URL wins; otherwise use the DATABASE_URL a Marketplace database injects.
if "database_url" not in settings.model_fields_set and os.environ.get("DATABASE_URL"):
    settings.database_url = os.environ["DATABASE_URL"]
elif "database_url" not in settings.model_fields_set and os.environ.get("VERCEL"):
    # Serverless with no database connected: a copy of data/deploy/seed.sqlite in /tmp.
    # TEMPORARY: everything written (users, reports, closures) is lost when the instance stops.
    _tmp = Path("/tmp/landslideguard.sqlite")
    _seed = ROOT / "data" / "deploy" / "seed.sqlite"
    if not _tmp.exists() and _seed.exists():
        import shutil

        shutil.copyfile(_seed, _tmp)
    settings.database_url = f"sqlite:///{_tmp.as_posix()}"
    settings.ephemeral_db = True
settings.database_url = _normalise_db_url(settings.database_url)
