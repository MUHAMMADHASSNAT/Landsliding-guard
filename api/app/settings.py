"""Runtime settings, read from environment / .env (see .env.example). Prefix: LSG_."""
from __future__ import annotations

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
    graph_path: str = str(ROOT / "data" / "raw" / "osm" / "murree_drive.graphml")
    segments_path: str = str(ROOT / "data" / "murree" / "road_segments.geojson")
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


settings = Settings()
