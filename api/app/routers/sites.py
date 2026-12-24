"""Labelling tool API. Only logged-in humans (labeller/admin) can change status."""
from __future__ import annotations

import csv
import io
import json
import re
import secrets
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.responses import Response
from pydantic import BaseModel, Field, field_validator
from shapely.geometry import shape
from sqlalchemy.orm import Session

from ..db import get_db
from ..models import Site, SiteReview, User
from ..security import audit, require

router = APIRouter(prefix="/api/sites", tags=["labelling"])
LABELLER = require("labeller", "admin")
BBOX_PAD = (73.0, 33.6, 73.85, 34.3)


def site_out(s: Site, with_reviews: bool = False) -> dict:
    d = {c: getattr(s, c) for c in ("id", "lat", "lon", "date", "date_accuracy", "type", "source", "source_url",
                                     "confidence", "status", "labelled_by", "verified_by", "second_check_by",
                                     "second_check_result", "trigger", "location_accuracy", "notes", "origin",
                                     "is_demo")}
    d["geometry"] = json.loads(s.geometry) if s.geometry else None
    d["updated_at"] = s.updated_at.isoformat() if s.updated_at else None
    if with_reviews:
        d["reviews"] = [{"action": r.action, "user_id": r.user_id, "comment": r.comment,
                         "at": r.created_at.isoformat()} for r in s.reviews]
    return d


class GeometryIn(BaseModel):
    type: Literal["Point", "Polygon"]
    coordinates: list

    @field_validator("coordinates")
    @classmethod
    def valid(cls, v, info):
        return v


class SiteIn(BaseModel):
    geometry: GeometryIn
    date: str = Field(pattern=r"^(\d{4}(-\d{2}(-\d{2})?)?)?$", default="")
    date_accuracy: str = Field(max_length=160, default="")
    type: str = Field(max_length=80, default="landslide (unspecified)")
    confidence: Literal["low", "medium", "high"] = "low"
    trigger: Literal["rainfall", "earthquake", "human", "unknown"] = "unknown"
    source: str = Field(max_length=200, default="visual interpretation")
    source_url: str = Field(max_length=500, default="")
    notes: str = Field(max_length=4000, default="")

    @field_validator("source_url")
    @classmethod
    def url_ok(cls, v):
        if v and not re.match(r"^https?://", v):
            raise ValueError("source_url must start with http:// or https://")
        return v


class Decision(BaseModel):
    comment: str = Field(max_length=2000, default="")


class SecondCheck(BaseModel):
    agree: bool
    comment: str = Field(max_length=2000, default="")


class SiteEdit(BaseModel):
    date: str | None = Field(default=None, pattern=r"^(\d{4}(-\d{2}(-\d{2})?)?)?$")
    date_accuracy: str | None = Field(default=None, max_length=160)
    confidence: Literal["low", "medium", "high"] | None = None
    trigger: Literal["rainfall", "earthquake", "human", "unknown"] | None = None
    type: str | None = Field(default=None, max_length=80)
    notes: str | None = Field(default=None, max_length=4000)
    geometry: GeometryIn | None = None


def _geom(g: GeometryIn) -> tuple[str, float, float]:
    try:
        shp = shape(g.model_dump())
    except Exception:  # noqa: BLE001
        raise HTTPException(422, "invalid geometry")
    if not shp.is_valid or shp.is_empty:
        raise HTTPException(422, "invalid geometry")
    x0, y0, x1, y1 = BBOX_PAD
    minx, miny, maxx, maxy = shp.bounds
    if minx < x0 or maxx > x1 or miny < y0 or maxy > y1:
        raise HTTPException(422, "geometry must be in/near the Murree study area")
    if g.type == "Polygon" and shp.area > 0.0005:  # ~5 km2
        raise HTTPException(422, "polygon too large for a single landslide")
    c = shp.representative_point()
    return json.dumps(g.model_dump()), round(c.y, 6), round(c.x, 6)


@router.get("")
def list_sites(status: str | None = Query(None, pattern="^(Unverified|Verified|Rejected)$"),
               origin: str | None = Query(None, pattern="^(news|s2|s1|unet|human)$"),
               db: Session = Depends(get_db), user: User = Depends(LABELLER)):
    q = db.query(Site)
    if status:
        q = q.filter(Site.status == status)
    if origin:
        q = q.filter(Site.origin == origin)
    return [site_out(s) for s in q.order_by(Site.id).all()]


@router.get("/stats")
def stats(db: Session = Depends(get_db)):
    """Public counts (no locations)."""
    out = {}
    for st in ("Unverified", "Verified", "Rejected"):
        out[st] = db.query(Site).filter(Site.status == st, Site.is_demo.is_(False)).count()
    out["verified_and_second_checked"] = db.query(Site).filter(
        Site.status == "Verified", Site.second_check_result == "agree", Site.is_demo.is_(False)).count()
    out["target"] = "100-200 verified sites"
    return out


@router.get("/export.csv")
def export_csv(db: Session = Depends(get_db), user: User = Depends(LABELLER)):
    cols = ["id", "lat", "lon", "date", "date_accuracy", "type", "source", "source_url", "confidence", "status",
            "labelled_by", "verified_by", "second_check_by", "second_check_result", "trigger", "location_accuracy",
            "notes", "origin"]
    buf = io.StringIO()
    w = csv.DictWriter(buf, fieldnames=cols, extrasaction="ignore")
    w.writeheader()
    for s in db.query(Site).filter(Site.is_demo.is_(False)).order_by(Site.id):
        row = site_out(s)
        for k, v in row.items():   # neutralise spreadsheet formula injection
            if isinstance(v, str) and v[:1] in ("=", "+", "-", "@"):
                row[k] = "'" + v
        w.writerow(row)
    return Response(buf.getvalue(), media_type="text/csv",
                    headers={"Content-Disposition": "attachment; filename=murree_sites.csv"})


@router.get("/export.geojson")
def export_geojson(db: Session = Depends(get_db), user: User = Depends(LABELLER)):
    feats = []
    for s in db.query(Site).filter(Site.is_demo.is_(False)).order_by(Site.id):
        d = site_out(s)
        g = d.pop("geometry")
        feats.append({"type": "Feature", "geometry": g, "properties": d})
    return Response(json.dumps({"type": "FeatureCollection", "features": feats}), media_type="application/geo+json",
                    headers={"Content-Disposition": "attachment; filename=murree_sites.geojson"})


@router.get("/{sid}")
def get_site(sid: str, db: Session = Depends(get_db), user: User = Depends(LABELLER)):
    s = db.get(Site, sid)
    if not s:
        raise HTTPException(404, "not found")
    return site_out(s, with_reviews=True)


@router.post("")
def create_site(body: SiteIn, request: Request, db: Session = Depends(get_db), user: User = Depends(LABELLER)):
    gj, lat, lon = _geom(body.geometry)
    sid = f"MUR-HUM-{secrets.token_hex(4)}"
    s = Site(id=sid, lat=lat, lon=lon, geometry=gj, date=body.date, date_accuracy=body.date_accuracy,
             type=body.type, source=body.source, source_url=body.source_url, confidence=body.confidence,
             status="Unverified", labelled_by=user.email, trigger=body.trigger,
             location_accuracy="drawn on satellite basemap", notes=body.notes, origin="human")
    db.add(s)
    db.add(SiteReview(site_id=sid, user_id=user.id, action="create"))
    audit(db, user, "site_create", sid, request=request)
    db.commit()
    return site_out(s)


@router.patch("/{sid}")
def edit_site(sid: str, body: SiteEdit, request: Request, db: Session = Depends(get_db),
              user: User = Depends(LABELLER)):
    s = db.get(Site, sid)
    if not s:
        raise HTTPException(404, "not found")
    ch = body.model_dump(exclude_none=True)
    if "geometry" in ch:
        s.geometry, s.lat, s.lon = _geom(body.geometry)
        s.location_accuracy = "edited on satellite basemap"
        ch.pop("geometry")
    for k, v in ch.items():
        setattr(s, k, v)
    if s.status == "Verified":     # any change to a verified site needs a fresh check
        s.status, s.verified_by, s.second_check_by, s.second_check_result = "Unverified", "", "", ""
    db.add(SiteReview(site_id=sid, user_id=user.id, action="edit", comment=json.dumps(list(ch))))
    audit(db, user, "site_edit", sid, detail={"fields": list(ch)}, request=request)
    db.commit()
    return site_out(s)


def _decide(sid: str, status: str, body: Decision, request: Request, db: Session, user: User):
    s = db.get(Site, sid)
    if not s:
        raise HTTPException(404, "not found")
    s.status, s.verified_by = status, user.email
    s.second_check_by, s.second_check_result = "", ""
    db.add(SiteReview(site_id=sid, user_id=user.id, action="verify" if status == "Verified" else "reject",
                      comment=body.comment))
    audit(db, user, f"site_{status.lower()}", sid, request=request)
    db.commit()
    return site_out(s)


@router.post("/{sid}/verify")
def verify(sid: str, body: Decision, request: Request, db: Session = Depends(get_db), user: User = Depends(LABELLER)):
    return _decide(sid, "Verified", body, request, db, user)


@router.post("/{sid}/reject")
def reject(sid: str, body: Decision, request: Request, db: Session = Depends(get_db), user: User = Depends(LABELLER)):
    return _decide(sid, "Rejected", body, request, db, user)


@router.post("/{sid}/second-check")
def second_check(sid: str, body: SecondCheck, request: Request, db: Session = Depends(get_db),
                 user: User = Depends(LABELLER)):
    s = db.get(Site, sid)
    if not s:
        raise HTTPException(404, "not found")
    if s.status == "Unverified" or not s.verified_by:
        raise HTTPException(409, "the first person must Verify or Reject before a second check")
    if user.email == s.verified_by:
        raise HTTPException(409, "the second check must be done by a different person")
    s.second_check_by = user.email
    s.second_check_result = "agree" if body.agree else "disagree"
    if not body.agree:    # disagreement sends the site back to the queue
        s.status = "Unverified"
    db.add(SiteReview(site_id=sid, user_id=user.id, action="second_agree" if body.agree else "second_disagree",
                      comment=body.comment))
    audit(db, user, "site_second_check", sid, detail={"agree": body.agree}, request=request)
    db.commit()
    return site_out(s)
