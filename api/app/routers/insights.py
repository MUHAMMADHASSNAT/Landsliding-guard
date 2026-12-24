"""History dashboard, "today's trip" summary and report confirmations.

* /api/history      road km per dynamic level over time (RiskSnapshot rows)
* /api/cron/snapshot  takes a snapshot; called by the Vercel cron (Bearer CRON_SECRET)
* /api/today        rain at Murree + road km per level + worst named roads + preset places
* /api/reports/{id}/confirm  a logged-in user confirms a public (admin-verified) report

Snapshots are also taken lazily (at most every `snapshot_hours`) when /api/today or
/api/history is requested, so the history fills without a cron. Snapshots are never taken
while rain data is missing or simulated, so the history never mixes in made-up rain.
"""
from __future__ import annotations

import json
import os
import secrets
from datetime import datetime, timedelta, timezone
from pathlib import Path

from fastapi import APIRouter, Depends, Header, HTTPException, Query, Request
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from .. import risk, state
from ..db import get_db
from ..models import Report, ReportConfirm, RiskSnapshot, User
from ..security import audit, current_user, limiter
from ..settings import ROOT, settings

router = APIRouter(prefix="/api", tags=["insights"])
LEVELS = ["green", "yellow", "orange", "red"]


def level_summary() -> dict:
    """Road km per dynamic level (real segments only) with the current rain + rule."""
    rule = risk.load_rule()
    km = {lv: 0.0 for lv in LEVELS}
    roads: dict[str, dict] = {}
    with state.cache.lock:
        segs, closed = list(state.cache.segs), set(state.cache.closed)
    for s in segs:
        if s["demo"]:
            continue
        cell = risk.rain.at(s["lat"], s["lon"])
        d = risk.combine(s["s"], cell.total if cell else None, cell.hourly_max if cell else None, rule)
        L = (s["length_m"] or 0) / 1000
        km[d["level"]] += L
        if d["level"] == "red" and s["name"]:
            r = roads.setdefault(s["name"], {"name": s["name"], "km_red": 0.0, "lat": s["lat"], "lon": s["lon"]})
            r["km_red"] += L
    worst = sorted(roads.values(), key=lambda r: -r["km_red"])[:8]
    return {"km": {k: round(v, 1) for k, v in km.items()},
            "closed_segments": len(closed),
            "worst_roads": [{**r, "km_red": round(r["km_red"], 2)} for r in worst],
            "rule": rule["version"]}


def take_snapshot(db: Session, trigger: str) -> RiskSnapshot | None:
    risk.rain.refresh()
    if risk.rain.simulated or not risk.rain.cells:
        return None                      # no real rain data: do not record a misleading point
    state.cache.refresh_closures(db)
    s = level_summary()
    snap = RiskSnapshot(km_green=s["km"]["green"], km_yellow=s["km"]["yellow"], km_orange=s["km"]["orange"],
                        km_red=s["km"]["red"], closed_segments=s["closed_segments"],
                        rain_max_total_mm=risk.rain.status()["max_total_mm"], rain_ok=True,
                        rule=s["rule"], trigger=trigger)
    db.add(snap)
    db.commit()
    return snap


def maybe_snapshot(db: Session) -> None:
    last = db.query(RiskSnapshot).order_by(RiskSnapshot.taken_at.desc()).first()
    if last is not None:
        t = last.taken_at if last.taken_at.tzinfo else last.taken_at.replace(tzinfo=timezone.utc)
        if datetime.now(timezone.utc) - t < timedelta(hours=settings.snapshot_hours):
            return
    take_snapshot(db, "auto")


def snap_out(s: RiskSnapshot) -> dict:
    t = s.taken_at if s.taken_at.tzinfo else s.taken_at.replace(tzinfo=timezone.utc)
    return {"taken_at": t.isoformat(timespec="minutes"), "km": {"green": s.km_green, "yellow": s.km_yellow,
            "orange": s.km_orange, "red": s.km_red}, "closed_segments": s.closed_segments,
            "rain_max_total_mm": s.rain_max_total_mm, "rule": s.rule, "trigger": s.trigger}


@router.get("/history", dependencies=[Depends(limiter("history", 60, 60))])
def history(days: int = Query(30, ge=1, le=365), db: Session = Depends(get_db)):
    maybe_snapshot(db)
    since = datetime.now(timezone.utc) - timedelta(days=days)
    rows = db.query(RiskSnapshot).filter(RiskSnapshot.taken_at >= since).order_by(RiskSnapshot.taken_at).all()
    return {"snapshots": [snap_out(r) for r in rows], "every_hours": settings.snapshot_hours,
            "note": "Levels from the documented rule (static susceptibility + Open-Meteo rain). Not a forecast."}


@router.get("/cron/snapshot")
def cron_snapshot(db: Session = Depends(get_db), authorization: str = Header("")):
    expected = os.environ.get("CRON_SECRET", "")
    if not expected or not secrets.compare_digest(authorization, f"Bearer {expected}"):
        raise HTTPException(401, "unauthorized")
    s = take_snapshot(db, "cron")
    return {"ok": s is not None, "reason": None if s else (risk.rain.error or "no rain data")}


def load_places() -> list[dict]:
    p = Path(settings.places_path)
    if not p.exists():
        return []
    return json.loads(p.read_text(encoding="utf-8")).get("places", [])


@router.get("/today", dependencies=[Depends(limiter("today", 60, 60))])
def today(db: Session = Depends(get_db)):
    risk.rain.refresh()
    state.cache.refresh_closures(db)
    places = load_places()
    centre = next((p for p in places if p["name"] == "Murree"), {"lat": 33.9057, "lon": 73.3927})
    cell = risk.rain.at(centre["lat"], centre["lon"])
    maybe_snapshot(db)
    return {"summary": level_summary(),
            "rain_murree": None if cell is None else {"past_mm": cell.past_mm, "forecast_mm": cell.forecast_mm,
                                                       "hourly_max_mm": cell.hourly_max},
            "rain": risk.rain.status(),
            "places": [{"name": p["name"], "lat": p["lat"], "lon": p["lon"]} for p in places],
            "places_source": "OpenStreetMap Nominatim (ODbL)",
            "disclaimer": "Student research tool, not an official warning. No route is guaranteed safe; follow PDMA, NHA and local authorities."}


@router.post("/reports/{rid}/confirm", dependencies=[Depends(limiter("confirm", 20, 600))])
def confirm_report(rid: int, request: Request, db: Session = Depends(get_db), user: User = Depends(current_user)):
    r = db.get(Report, rid)
    if r is None or r.status != "verified":
        raise HTTPException(404, "not found")
    if r.user_id == user.id:
        raise HTTPException(409, "you cannot confirm your own report")
    db.add(ReportConfirm(report_id=rid, user_id=user.id))
    try:
        db.flush()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "you already confirmed this report")
    audit(db, user, "report_confirm", str(rid), request=request)
    db.commit()
    return {"ok": True, "confirmations": db.query(ReportConfirm).filter(ReportConfirm.report_id == rid).count()}
