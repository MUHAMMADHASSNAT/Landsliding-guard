"""Admin dashboard API: verify reports, close roads, alerts, users, audit log."""
from __future__ import annotations

from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from .. import risk, state
from ..alerts import channel_status, deliver
from ..db import get_db
from ..loaders import load_inventory, load_segments
from ..models import ROLES, Alert, AuditLog, Report, RoadClosure, RoadSegment, Subscription, User
from ..security import audit, require

router = APIRouter(prefix="/api/admin", tags=["admin"])
ADMIN = require("admin")


@router.get("/summary")
def summary(db: Session = Depends(get_db), user: User = Depends(ADMIN)):
    return {"reports_pending": db.query(Report).filter(Report.status == "pending").count(),
            "closures_active": db.query(RoadClosure).filter(RoadClosure.active.is_(True)).count(),
            "alerts": db.query(Alert).count(), "subscriptions": db.query(Subscription).count(),
            "users": db.query(User).count(), "channels": channel_status(), "rain": risk.rain.status()}


# ---- citizen reports -------------------------------------------------------
@router.get("/reports")
def reports(status: Literal["pending", "verified", "rejected"] = "pending", db: Session = Depends(get_db),
            user: User = Depends(ADMIN)):
    out = []
    for r in db.query(Report).filter(Report.status == status).order_by(Report.created_at.desc()).limit(500):
        out.append({"id": r.id, "lat": r.lat, "lon": r.lon, "description": r.description, "status": r.status,
                    "photo": f"/api/photos/{r.photo}" if r.photo else None, "user_id": r.user_id,
                    "review_note": r.review_note, "created_at": r.created_at.isoformat()})
    return out


class ReviewIn(BaseModel):
    decision: Literal["verified", "rejected"]
    note: str = Field(max_length=2000, default="")


@router.post("/reports/{rid}/review")
def review(rid: int, body: ReviewIn, request: Request, db: Session = Depends(get_db), user: User = Depends(ADMIN)):
    r = db.get(Report, rid)
    if not r:
        raise HTTPException(404, "not found")
    r.status, r.reviewed_by, r.review_note = body.decision, user.id, body.note
    audit(db, user, f"report_{body.decision}", str(rid), request=request)
    db.commit()
    return {"ok": True}


# ---- road closures ---------------------------------------------------------
class ClosureIn(BaseModel):
    segment_ids: list[str] = Field(min_length=1, max_length=500)
    reason: str = Field(min_length=3, max_length=1000)
    source: str = Field(max_length=200, default="")


@router.get("/closures")
def closures(db: Session = Depends(get_db), user: User = Depends(ADMIN)):
    return [{"id": c.id, "segment_id": c.segment_id, "reason": c.reason, "source": c.source, "active": c.active,
             "created_at": c.created_at.isoformat()} for c in db.query(RoadClosure).order_by(RoadClosure.id.desc())]


@router.post("/closures")
def close_road(body: ClosureIn, request: Request, db: Session = Depends(get_db), user: User = Depends(ADMIN)):
    missing = [s for s in body.segment_ids if not db.get(RoadSegment, s)]
    if missing:
        raise HTTPException(422, f"unknown segment ids: {missing[:5]}")
    for sid in body.segment_ids:
        db.add(RoadClosure(segment_id=sid, reason=body.reason, source=body.source, created_by=user.id))
    audit(db, user, "road_close", ",".join(body.segment_ids)[:120], detail={"reason": body.reason}, request=request)
    db.commit()
    state.cache.refresh_closures(db)
    return {"ok": True, "closed": len(body.segment_ids)}


@router.post("/closures/{cid}/reopen")
def reopen(cid: int, request: Request, db: Session = Depends(get_db), user: User = Depends(ADMIN)):
    c = db.get(RoadClosure, cid)
    if not c:
        raise HTTPException(404, "not found")
    c.active = False
    audit(db, user, "road_reopen", c.segment_id, request=request)
    db.commit()
    state.cache.refresh_closures(db)
    return {"ok": True}


# ---- alerts ----------------------------------------------------------------
class AlertIn(BaseModel):
    level: Literal["yellow", "orange", "red"]
    title_en: str = Field(min_length=3, max_length=200)
    title_ur: str = Field(max_length=200, default="")
    body_en: str = Field(min_length=3, max_length=2000)
    body_ur: str = Field(max_length=2000, default="")


def alert_out(a: Alert) -> dict:
    return {"id": a.id, "level": a.level, "title_en": a.title_en, "title_ur": a.title_ur, "body_en": a.body_en,
            "body_ur": a.body_ur, "status": a.status, "automatic": a.automatic, "delivery": a.delivery,
            "created_at": a.created_at.isoformat()}


@router.get("/alerts")
def alerts(db: Session = Depends(get_db), user: User = Depends(ADMIN)):
    return [alert_out(a) for a in db.query(Alert).order_by(Alert.id.desc()).limit(200)]


@router.post("/alerts")
def create_alert(body: AlertIn, request: Request, db: Session = Depends(get_db), user: User = Depends(ADMIN)):
    a = Alert(**body.model_dump(), status="draft", created_by=user.id)
    db.add(a)
    db.flush()
    audit(db, user, "alert_create", str(a.id), request=request)
    db.commit()
    return alert_out(a)


@router.post("/alerts/{aid}/send")
def send_alert(aid: int, request: Request, db: Session = Depends(get_db), user: User = Depends(ADMIN)):
    a = db.get(Alert, aid)
    if not a:
        raise HTTPException(404, "not found")
    if a.status == "sent":
        raise HTTPException(409, "already sent")
    a.delivery = deliver(db, a)
    a.status = "sent"
    audit(db, user, "alert_send", str(aid), detail=a.delivery, request=request)
    db.commit()
    return alert_out(a)


@router.post("/alerts/propose")
def propose(request: Request, db: Session = Depends(get_db), user: User = Depends(ADMIN)):
    """Check the rule's auto-alert condition now; create a DRAFT (never sends by itself)."""
    rule = risk.load_rule()
    risk.rain.refresh()
    fc = state.dynamic(db)
    want = risk.LEVELS[rule["auto_alert"]["level"]]
    km = sum(f["properties"]["length_m"] for f in fc["features"] if f["properties"]["level"] == want) / 1000
    if km < rule["auto_alert"]["min_km"]:
        return {"proposed": False, "km_at_level": round(km, 2), "level": want}
    a = Alert(level=want, automatic=True, status="draft", created_by=user.id,
              title_en=f"Higher landslide risk on {km:.1f} km of Murree roads",
              title_ur=f"مری کی {km:.1f} کلومیٹر سڑکوں پر لینڈ سلائیڈ کا زیادہ خطرہ",
              body_en="Rain plus steep slopes raise the experimental risk level. Avoid unnecessary travel on red roads.",
              body_ur="بارش اور ڈھلوان کی وجہ سے تجرباتی خطرہ بڑھ گیا ہے۔ سرخ سڑکوں پر غیر ضروری سفر سے گریز کریں۔")
    db.add(a)
    db.flush()
    audit(db, user, "alert_propose", str(a.id), detail={"km": round(km, 2)}, request=request)
    db.commit()
    return {"proposed": True, "alert": alert_out(a)}


# ---- users / audit / data --------------------------------------------------
class RoleIn(BaseModel):
    role: Literal["citizen", "labeller", "admin"]


@router.get("/users")
def users(db: Session = Depends(get_db), user: User = Depends(ADMIN)):
    return [{"id": u.id, "email": u.email, "name": u.name, "role": u.role, "active": u.active}
            for u in db.query(User).order_by(User.id)]


@router.post("/users/{uid}/role")
def set_role(uid: int, body: RoleIn, request: Request, db: Session = Depends(get_db), user: User = Depends(ADMIN)):
    u = db.get(User, uid)
    if not u:
        raise HTTPException(404, "not found")
    if u.id == user.id and body.role != "admin":
        raise HTTPException(409, "you cannot remove your own admin role")
    assert body.role in ROLES
    u.role = body.role
    audit(db, user, "user_role", u.email, detail={"role": body.role}, request=request)
    db.commit()
    return {"ok": True}


@router.get("/audit")
def audit_log(limit: int = 200, db: Session = Depends(get_db), user: User = Depends(ADMIN)):
    rows = db.query(AuditLog).order_by(AuditLog.id.desc()).limit(min(max(limit, 1), 1000))
    return [{"id": a.id, "user_id": a.user_id, "action": a.action, "target": a.target, "detail": a.detail,
             "ip": a.ip, "at": a.created_at.isoformat()} for a in rows]


@router.post("/reload-data")
def reload_data(request: Request, db: Session = Depends(get_db), user: User = Depends(ADMIN)):
    n_seg = load_segments(db)
    n_site = load_inventory(db)
    state.cache.reload(db, use_snapshot=False)
    risk.rain.refresh(force=True)
    audit(db, user, "data_reload", detail={"segments": n_seg, "new_sites": n_site}, request=request)
    db.commit()
    return {"segments": n_seg, "new_sites": n_site, "rain": risk.rain.status()}
