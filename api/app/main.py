"""LandslideGuard Murree API (FastAPI).

Run (Windows, from the project folder):
  .venv\\Scripts\\python -m uvicorn api.app.main:app --port 8020
"""
from __future__ import annotations

import os
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.gzip import GZipMiddleware

from . import state
from .db import Base, SessionLocal, engine
from .loaders import load_demo, load_inventory, load_segments
from .models import RoadSegment, User
from .routers import admin, auth, map as map_router, reports, sites
from .routing import router as road_router
from .security import hash_password
from .settings import settings


def init_data(load_graph: bool = True) -> None:
    public = not settings.database_url.startswith("sqlite") or os.environ.get("VERCEL")
    if settings.secret_key == "dev-only-change-me" and public:
        raise RuntimeError("LSG_SECRET_KEY is still the development default: set a long random value in .env")
    Base.metadata.create_all(engine)
    if engine.dialect.name == "postgresql":
        sql = (Path(__file__).resolve().parents[2] / "db" / "postgis_geom.sql").read_text(encoding="utf-8")
        with engine.begin() as conn:
            conn.exec_driver_sql(sql)
    with SessionLocal() as db:
        if settings.admin_email and settings.admin_password and not db.query(User).filter(User.role == "admin").first():
            db.add(User(email=settings.admin_email.lower(), name="Admin", role="admin",
                        password_hash=hash_password(settings.admin_password)))
            db.commit()
        fresh = False
        if settings.auto_seed_segments and db.query(RoadSegment).filter(RoadSegment.is_demo.is_(False)).count() == 0:
            fresh = load_segments(db) > 0
        load_inventory(db)
        if settings.demo_mode:
            load_demo(db)
        state.cache.reload(db, use_snapshot=not fresh)
    if load_graph:
        try:
            road_router.load(settings.graph_path)
        except Exception as e:  # noqa: BLE001
            road_router.error = f"road graph failed to load: {e}"


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_data()
    yield


app = FastAPI(title="LandslideGuard Murree API", version="0.1.0", lifespan=lifespan,
              description="Student research tool. Not an official warning system.")
app.add_middleware(GZipMiddleware, minimum_size=1000)
app.add_middleware(CORSMiddleware, allow_origins=[o.strip() for o in settings.cors_origins.split(",") if o.strip()],
                   allow_methods=["GET", "POST", "PATCH"], allow_headers=["Authorization", "Content-Type"])


@app.middleware("http")
async def security_headers(request: Request, call_next):
    resp = await call_next(request)
    resp.headers.setdefault("X-Content-Type-Options", "nosniff")
    resp.headers.setdefault("X-Frame-Options", "DENY")
    resp.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
    return resp


for r in (auth.router, map_router.router, sites.router, reports.router, admin.router):
    app.include_router(r)


@app.get("/api/health")
def health():
    return {"ok": True}
