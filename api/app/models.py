"""SQLAlchemy models. See docs/database.md for the ER diagram."""
from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import JSON, Boolean, DateTime, Float, ForeignKey, LargeBinary, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .db import Base


def now() -> datetime:
    return datetime.now(timezone.utc)


ROLES = ("citizen", "labeller", "admin")
SITE_STATUS = ("Unverified", "Verified", "Rejected")


class User(Base):
    __tablename__ = "users"
    id: Mapped[int] = mapped_column(primary_key=True)
    email: Mapped[str] = mapped_column(String(254), unique=True, index=True)
    name: Mapped[str] = mapped_column(String(100))
    password_hash: Mapped[str] = mapped_column(String(100))
    role: Mapped[str] = mapped_column(String(20), default="citizen")
    active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


class Site(Base):
    """A landslide candidate or human label in/near Murree (labelling tool)."""
    __tablename__ = "sites"
    id: Mapped[str] = mapped_column(String(40), primary_key=True)
    lat: Mapped[float] = mapped_column(Float)
    lon: Mapped[float] = mapped_column(Float)
    geometry: Mapped[str | None] = mapped_column(Text, nullable=True)   # GeoJSON Point/Polygon
    date: Mapped[str] = mapped_column(String(20), default="")
    date_accuracy: Mapped[str] = mapped_column(String(160), default="")
    type: Mapped[str] = mapped_column(String(80), default="")
    source: Mapped[str] = mapped_column(String(200), default="")
    source_url: Mapped[str] = mapped_column(String(500), default="")
    confidence: Mapped[str] = mapped_column(String(10), default="low")   # low / medium / high
    status: Mapped[str] = mapped_column(String(12), default="Unverified", index=True)
    labelled_by: Mapped[str] = mapped_column(String(120), default="")
    verified_by: Mapped[str] = mapped_column(String(120), default="")     # 1st human decision
    second_check_by: Mapped[str] = mapped_column(String(120), default="")  # 2nd, different human
    second_check_result: Mapped[str] = mapped_column(String(12), default="")  # agree / disagree
    trigger: Mapped[str] = mapped_column(String(20), default="unknown")   # rainfall / earthquake / human / unknown
    location_accuracy: Mapped[str] = mapped_column(String(160), default="")
    notes: Mapped[str] = mapped_column(Text, default="")
    origin: Mapped[str] = mapped_column(String(20), default="human")      # news / s2 / s1 / unet / human
    is_demo: Mapped[bool] = mapped_column(Boolean, default=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now, onupdate=now)
    reviews: Mapped[list["SiteReview"]] = relationship(back_populates="site", cascade="all, delete-orphan")


class SiteReview(Base):
    __tablename__ = "site_reviews"
    id: Mapped[int] = mapped_column(primary_key=True)
    site_id: Mapped[str] = mapped_column(ForeignKey("sites.id", ondelete="CASCADE"), index=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    action: Mapped[str] = mapped_column(String(20))   # verify / reject / second_agree / second_disagree / edit / create
    comment: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    site: Mapped[Site] = relationship(back_populates="reviews")


class RoadSegment(Base):
    __tablename__ = "road_segments"
    id: Mapped[str] = mapped_column(String(60), primary_key=True)
    name: Mapped[str] = mapped_column(String(200), default="")
    highway: Mapped[str] = mapped_column(String(40), default="")
    u: Mapped[str] = mapped_column(String(30), default="")
    v: Mapped[str] = mapped_column(String(30), default="")
    key: Mapped[str] = mapped_column(String(6), default="0")
    length_m: Mapped[float] = mapped_column(Float)
    geometry: Mapped[str] = mapped_column(Text)                 # GeoJSON LineString
    susceptibility: Mapped[float] = mapped_column(Float)        # 0..1
    susc_source: Mapped[str] = mapped_column(String(40))        # slope-rule / model name
    reasons: Mapped[dict] = mapped_column(JSON, default=dict)   # feature values, top factors
    data_time: Mapped[str] = mapped_column(String(40), default="")
    is_demo: Mapped[bool] = mapped_column(Boolean, default=False)


class Report(Base):
    """Citizen report of a slide / road damage."""
    __tablename__ = "reports"
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    lat: Mapped[float] = mapped_column(Float)
    lon: Mapped[float] = mapped_column(Float)
    description: Mapped[str] = mapped_column(Text)
    photo: Mapped[str | None] = mapped_column(String(80), nullable=True)   # random stored name
    status: Mapped[str] = mapped_column(String(12), default="pending")     # pending / verified / rejected
    reviewed_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    review_note: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


class Photo(Base):
    """Re-encoded report photo (JPEG, EXIF stripped). Kept in the database so the API needs no
    writable disk (serverless hosting); only served through /api/photos/{name}."""
    __tablename__ = "photos"
    name: Mapped[str] = mapped_column(String(80), primary_key=True)
    data: Mapped[bytes] = mapped_column(LargeBinary)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


class RoadClosure(Base):
    __tablename__ = "road_closures"
    id: Mapped[int] = mapped_column(primary_key=True)
    segment_id: Mapped[str] = mapped_column(ForeignKey("road_segments.id"), index=True)
    reason: Mapped[str] = mapped_column(Text)
    source: Mapped[str] = mapped_column(String(200), default="")
    active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_by: Mapped[int] = mapped_column(ForeignKey("users.id"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


class Alert(Base):
    __tablename__ = "alerts"
    id: Mapped[int] = mapped_column(primary_key=True)
    level: Mapped[str] = mapped_column(String(10))       # yellow / orange / red
    title_en: Mapped[str] = mapped_column(String(200))
    title_ur: Mapped[str] = mapped_column(String(200), default="")
    body_en: Mapped[str] = mapped_column(Text)
    body_ur: Mapped[str] = mapped_column(Text, default="")
    status: Mapped[str] = mapped_column(String(12), default="draft")   # draft / sent
    automatic: Mapped[bool] = mapped_column(Boolean, default=False)
    created_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    delivery: Mapped[dict] = mapped_column(JSON, default=dict)          # channel -> count / error
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


class Subscription(Base):
    __tablename__ = "subscriptions"
    id: Mapped[int] = mapped_column(primary_key=True)
    channel: Mapped[str] = mapped_column(String(12))     # webpush / email / telegram / sms
    target: Mapped[str] = mapped_column(Text)            # push JSON / email / chat id / phone
    lang: Mapped[str] = mapped_column(String(2), default="en")
    min_level: Mapped[str] = mapped_column(String(10), default="orange")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


class AuditLog(Base):
    __tablename__ = "audit_log"
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    action: Mapped[str] = mapped_column(String(60), index=True)
    target: Mapped[str] = mapped_column(String(120), default="")
    detail: Mapped[dict] = mapped_column(JSON, default=dict)
    ip: Mapped[str] = mapped_column(String(64), default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now, index=True)


class ReportConfirm(Base):
    """A logged-in user saying "I saw this too" about a public (admin-verified) report."""
    __tablename__ = "report_confirms"
    __table_args__ = (UniqueConstraint("report_id", "user_id", name="uq_report_confirm"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    report_id: Mapped[int] = mapped_column(ForeignKey("reports.id"), index=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


class RiskSnapshot(Base):
    """Road length (km) in each dynamic level at one moment, for the history dashboard."""
    __tablename__ = "risk_snapshots"
    id: Mapped[int] = mapped_column(primary_key=True)
    taken_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now, index=True)
    km_green: Mapped[float] = mapped_column(Float)
    km_yellow: Mapped[float] = mapped_column(Float)
    km_orange: Mapped[float] = mapped_column(Float)
    km_red: Mapped[float] = mapped_column(Float)
    closed_segments: Mapped[int] = mapped_column(default=0)
    rain_max_total_mm: Mapped[float | None] = mapped_column(Float, nullable=True)
    rain_ok: Mapped[bool] = mapped_column(Boolean, default=False)   # False: rain data missing -> levels are static only
    rule: Mapped[str] = mapped_column(String(40), default="")
    trigger: Mapped[str] = mapped_column(String(20), default="auto")  # auto / cron / admin
