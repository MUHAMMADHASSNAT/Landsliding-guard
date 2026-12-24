"""Load pipeline outputs (GeoJSON / CSV written by ml/scripts) into the database.

Script outputs are the source of truth for road segments and machine candidates.
Human decisions (Verified/Rejected, second checks) live only in the database and
are never overwritten by a reload.
"""
from __future__ import annotations

import csv
import json
from pathlib import Path

from sqlalchemy.orm import Session

from .models import RoadClosure, RoadSegment, Site
from .settings import settings

REASON_KEYS = ["slope_p90", "slope_mean", "slope_max", "relief_mean", "twi_mean", "elevation_mean",
               "dist_stream", "dist_river", "dist_fault", "top_factors"]


def load_segments(db: Session, path: str | None = None, demo: bool = False) -> int:
    """Upsert road segments from the pipeline GeoJSON. Segment ids are stable (OSM u-v-key-part), so
    existing rows are updated in place; stale rows are removed unless a road closure still refers to them."""
    p = Path(path or settings.segments_path)
    if not p.exists():
        return 0
    fc = json.loads(p.read_text(encoding="utf-8"))
    existing = {s.id: s for s in db.query(RoadSegment).filter(RoadSegment.is_demo == demo)}
    seen = set()
    for f in fc["features"]:
        pr = f["properties"]
        reasons = {k: pr[k] for k in REASON_KEYS if k in pr and pr[k] is not None}
        if isinstance(reasons.get("top_factors"), str):
            try:
                reasons["top_factors"] = json.loads(reasons["top_factors"])
            except ValueError:
                pass
        sid = str(pr["id"])
        seen.add(sid)
        vals = dict(name=pr.get("name") or "", highway=pr.get("highway") or "",
                    u=str(pr.get("u", "")), v=str(pr.get("v", "")), key=str(pr.get("key", 0)),
                    length_m=float(pr.get("length_m") or 0), geometry=json.dumps(f["geometry"]),
                    susceptibility=float(pr.get("susceptibility") or 0),
                    susc_source=pr.get("susc_source") or "unknown", reasons=reasons,
                    data_time=pr.get("data_time") or "", is_demo=demo)
        row = existing.get(sid)
        if row is None:
            db.add(RoadSegment(id=sid, **vals))
        else:
            for k, v in vals.items():
                setattr(row, k, v)
    referenced = {c.segment_id for c in db.query(RoadClosure.segment_id)}
    for sid, row in existing.items():
        if sid not in seen and sid not in referenced:
            db.delete(row)
    db.commit()
    return len(seen)


def _origin(sid: str) -> str:
    return "news" if sid.startswith("MUR-NEWS") else "s2" if sid.startswith("MUR-S2") else \
        "s1" if sid.startswith("MUR-S1") else "unet" if sid.startswith("MUR-UNET") else "human"


def load_inventory(db: Session, csv_path: str | None = None) -> int:
    """Insert machine/news candidates that are not yet in the DB. Existing rows keep
    their human status; only descriptive fields of still-Unverified rows refresh."""
    p = Path(csv_path or settings.inventory_csv)
    if not p.exists():
        return 0
    polys: dict[str, dict] = {}
    for fn in ("s2_candidates.geojson", "s1_candidates.geojson", "unet_candidates.geojson"):
        gp = Path(settings.candidates_dir) / fn
        if gp.exists():
            for f in json.loads(gp.read_text(encoding="utf-8"))["features"]:
                polys[f["properties"]["id"]] = f["geometry"]
    n = 0
    with p.open(newline="", encoding="utf-8") as fh:
        for r in csv.DictReader(fh):
            if r.get("status") != "Unverified":
                continue  # only humans set other statuses, via the API
            geom = polys.get(r["id"]) or {"type": "Point", "coordinates": [float(r["lon"]), float(r["lat"])]}
            trig = "rainfall" if "rainfall" in (r.get("notes") or "").lower() else "unknown"
            fields = dict(lat=float(r["lat"]), lon=float(r["lon"]), geometry=json.dumps(geom), date=r["date"],
                          date_accuracy=r["date_accuracy"], type=r["type"], source=r["source"],
                          source_url=r["source_url"], confidence=r["confidence"] or "low",
                          labelled_by=r["labelled_by"], notes=r["notes"],
                          location_accuracy=r.get("location_accuracy", ""), origin=_origin(r["id"]), trigger=trig)
            s = db.get(Site, r["id"])
            if s is None:
                db.add(Site(id=r["id"], status="Unverified", **fields))
                n += 1
            elif s.status == "Unverified" and not s.verified_by:
                for k, v in fields.items():
                    setattr(s, k, v)
    db.commit()
    return n


def load_demo(db: Session) -> dict:
    """DEMO data only (data/demo). Everything loaded here is flagged is_demo=True."""
    out = {}
    seg = Path(settings.demo_dir) / "demo_segments.geojson"
    if seg.exists():
        out["segments"] = load_segments(db, str(seg), demo=True)
    return out
