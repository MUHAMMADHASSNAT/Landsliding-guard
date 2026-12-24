"""Public map endpoints: risk segments, route comparison, status."""
from __future__ import annotations

import json

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from sqlalchemy.orm import Session

from .. import risk, state
from ..alerts import channel_status
from ..db import get_db
from ..routing import router as road_router
from ..security import limiter
from ..settings import settings

router = APIRouter(prefix="/api", tags=["map"])


@router.get("/status")
def status(db: Session = Depends(get_db)):
    risk.rain.refresh()
    return {"segments": len(state.cache.segs), "rain": risk.rain.status(), "model": state.model_status(),
            "verified_sites": state.verified_count(db), "verified_needed": settings.verified_sites_needed,
            "router": road_router.error or ("ok" if road_router.G is not None else "not loaded"),
            "alert_channels": channel_status(), "demo_mode": settings.demo_mode,
            "temporary_database": settings.ephemeral_db,
            "disclaimer": "Student research tool, not an official warning. Follow PDMA, NHA and local authorities."}


_cache: dict = {}


@router.get("/segments", dependencies=[Depends(limiter("segments", 120, 60))])
def segments(lite: bool = False, demo: bool = False,
             bbox: str | None = Query(None, pattern=r"^-?\d+(\.\d+)?(,-?\d+(\.\d+)?){3}$"),
             db: Session = Depends(get_db)):
    """Road segments with dynamic level. lite=true: main roads, minimal fields (low bandwidth).
    bbox=minLon,minLat,maxLon,maxLat limits the result to the visible map area."""
    if demo and not settings.demo_mode:
        raise HTTPException(404, "demo data not enabled")
    risk.rain.refresh()
    box = tuple(float(x) for x in bbox.split(",")) if bbox else None
    if box and ((box[2] - box[0]) * (box[3] - box[1]) > 0.06):
        raise HTTPException(422, "bbox too large: zoom in, or use lite=true for the whole area")
    state.cache.refresh_closures(db)           # closures can change on another API instance
    key = (lite, demo, box, state.cache.version, frozenset(state.cache.closed), risk.rain.fetched_at,
           state.verified_count(db))
    hit = _cache.get(key)
    if hit is None:
        fc = state.dynamic(db, lite=lite, include_demo=demo, bbox=box)
        hit = json.dumps(fc, separators=(",", ":"), ensure_ascii=False).encode()
        if len(_cache) > 64:
            _cache.clear()
        _cache[key] = hit
    return Response(hit, media_type="application/json", headers={"Cache-Control": "public, max-age=60"})


@router.get("/rule")
def rule():
    return risk.load_rule()


@router.get("/route", dependencies=[Depends(limiter("route", 30, 60))])
def route(from_lat: float = Query(..., ge=33.6, le=34.3), from_lon: float = Query(..., ge=73.0, le=73.8),
          to_lat: float = Query(..., ge=33.6, le=34.3), to_lon: float = Query(..., ge=73.0, le=73.8),
          db: Session = Depends(get_db)):
    risk.rain.refresh()
    lv, closed = state.edge_levels(db)
    try:
        r = road_router.route((from_lat, from_lon), (to_lat, to_lon), lv, closed)
    except ValueError as e:
        raise HTTPException(422, str(e))
    except RuntimeError as e:
        raise HTTPException(503, str(e))
    for k in ("fastest", "lower_risk"):
        if r.get(k):
            r[k].pop("nodes", None)
    r["note"] = ("Neither route is guaranteed safe. 'Lower-risk' only means fewer road-km in higher "
                 "risk classes under this experimental rule. Check official closures before travel.")
    return r
