"""Citizen reports (photo + location + description) and alert subscriptions."""
from __future__ import annotations

import json
import re
from typing import Literal

from fastapi import APIRouter, Depends, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import Response
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import func
from sqlalchemy.orm import Session

from ..db import get_db
from ..models import Report, ReportConfirm, Subscription, User
from ..security import audit, current_user_optional, limiter
from ..uploads import photo_bytes, save_photo

router = APIRouter(prefix="/api", tags=["citizen"])


def report_public(r: Report, confirmations: int = 0) -> dict:
    return {"id": r.id, "confirmations": confirmations, "lat": r.lat, "lon": r.lon, "description": r.description, "status": r.status,
            "photo": f"/api/photos/{r.photo}" if r.photo and r.status == "verified" else None,
            "created_at": r.created_at.isoformat()}


@router.post("/reports", dependencies=[Depends(limiter("report", 5, 600))])
async def create_report(request: Request, lat: float = Form(..., ge=33.6, le=34.3),
                        lon: float = Form(..., ge=73.0, le=73.85),
                        description: str = Form(..., min_length=10, max_length=2000),
                        photo: UploadFile | None = File(None), db: Session = Depends(get_db),
                        user: User | None = Depends(current_user_optional)):
    desc = re.sub(r"[\x00-\x08\x0b-\x1f\x7f]", "", description).strip()
    name = await save_photo(photo, db) if photo is not None and photo.filename else None
    r = Report(user_id=user.id if user else None, lat=lat, lon=lon, description=desc, photo=name)
    db.add(r)
    db.flush()
    audit(db, user, "report_create", str(r.id), request=request)
    db.commit()
    return {"id": r.id, "status": r.status,
            "message": "Thank you. An admin will check this report before it appears on the map."}


@router.get("/reports/public")
def public_reports(db: Session = Depends(get_db)):
    """Only admin-verified reports are public."""
    rows = db.query(Report).filter(Report.status == "verified").order_by(Report.created_at.desc()).limit(200).all()
    counts = dict(db.query(ReportConfirm.report_id, func.count(ReportConfirm.id))
                  .filter(ReportConfirm.report_id.in_([r.id for r in rows] or [-1]))
                  .group_by(ReportConfirm.report_id).all())
    return [report_public(r, counts.get(r.id, 0)) for r in rows]


@router.get("/photos/{name}")
def photo(name: str, db: Session = Depends(get_db), user: User | None = Depends(current_user_optional)):
    r = db.query(Report).filter(Report.photo == name).first()
    if not r:
        raise HTTPException(404, "not found")
    if r.status != "verified" and not (user and user.role == "admin"):
        raise HTTPException(404, "not found")
    return Response(photo_bytes(name, db), media_type="image/jpeg",
                        headers={"X-Content-Type-Options": "nosniff", "Cache-Control": "private, max-age=3600"})


class SubIn(BaseModel):
    channel: Literal["webpush", "email", "telegram", "sms"]
    target: str = Field(min_length=3, max_length=4000)
    lang: Literal["en", "ur"] = "en"
    min_level: Literal["yellow", "orange", "red"] = "orange"

    @field_validator("target")
    @classmethod
    def check(cls, v, info):
        ch = info.data.get("channel")
        if ch == "email" and not re.match(r"^[^@\s]+@[^@\s]+\.[^@\s]+$", v):
            raise ValueError("invalid email")
        if ch == "telegram" and not re.match(r"^-?\d{3,20}$", v):
            raise ValueError("telegram chat id must be numeric")
        if ch == "sms" and not re.match(r"^\+?\d{10,15}$", v):
            raise ValueError("phone must be digits, e.g. +923001234567")
        if ch == "webpush":
            try:
                d = json.loads(v)
                assert d["endpoint"].startswith("https://") and "keys" in d
            except Exception as e:  # noqa: BLE001
                raise ValueError("invalid push subscription") from e
        return v


@router.post("/subscriptions", dependencies=[Depends(limiter("subscribe", 5, 3600))])
def subscribe(body: SubIn, request: Request, db: Session = Depends(get_db)):
    if db.query(Subscription).filter(Subscription.channel == body.channel,
                                     Subscription.target == body.target).first():
        return {"ok": True, "message": "already subscribed"}
    db.add(Subscription(**body.model_dump()))
    audit(db, None, "subscribe", body.channel, request=request)
    db.commit()
    return {"ok": True}


@router.post("/subscriptions/remove", dependencies=[Depends(limiter("subscribe", 5, 3600))])
def unsubscribe(body: SubIn, db: Session = Depends(get_db)):
    n = db.query(Subscription).filter(Subscription.channel == body.channel,
                                      Subscription.target == body.target).delete()
    db.commit()
    return {"ok": True, "removed": n}


@router.get("/alerts/public")
def public_alerts(db: Session = Depends(get_db)):
    """Alerts an admin has SENT (drafts are never public)."""
    from ..models import Alert

    rows = db.query(Alert).filter(Alert.status == "sent").order_by(Alert.id.desc()).limit(20)
    return [{"id": a.id, "level": a.level, "title_en": a.title_en, "title_ur": a.title_ur, "body_en": a.body_en,
             "body_ur": a.body_ur, "created_at": a.created_at.isoformat()} for a in rows]


@router.get("/push/key")
def push_key():
    from ..settings import settings

    return {"public_key": settings.vapid_public_key or None}
