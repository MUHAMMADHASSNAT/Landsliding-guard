"""In-memory cache of road segments + their dynamic risk (rebuilt when data change)."""
from __future__ import annotations

import json
import threading
from datetime import datetime, timezone
from pathlib import Path

from sqlalchemy.orm import Session

from . import risk
from .models import RoadClosure, RoadSegment, Site
from .settings import settings

MAIN_ROADS = {"motorway", "trunk", "primary", "secondary", "tertiary", "motorway_link", "trunk_link",
              "primary_link", "secondary_link"}


class SegmentCache:
    def __init__(self):
        self.lock = threading.Lock()
        self.segs: list[dict] = []
        self.closed: set[str] = set()
        self.version = 0

    def reload(self, db: Session) -> None:
        segs = []
        for s in db.query(RoadSegment).all():
            g = json.loads(s.geometry)
            c = g["coordinates"][len(g["coordinates"]) // 2]
            segs.append(dict(id=s.id, name=s.name, highway=s.highway, u=s.u, v=s.v, length_m=s.length_m,
                             geometry=g, s=s.susceptibility, src=s.susc_source, reasons=s.reasons,
                             data_time=s.data_time, demo=s.is_demo, lon=c[0], lat=c[1]))
        closed = {c.segment_id for c in db.query(RoadClosure).filter(RoadClosure.active.is_(True))}
        with self.lock:
            self.segs, self.closed = segs, closed
            self.version += 1


cache = SegmentCache()


def verified_count(db: Session) -> int:
    """Sites that a human verified AND a second, different human agreed with."""
    return db.query(Site).filter(Site.status == "Verified", Site.second_check_result == "agree",
                                 Site.is_demo.is_(False)).count()


def model_status() -> dict:
    p = Path(settings.model_status_path)
    if p.exists():
        return json.loads(p.read_text(encoding="utf-8"))
    return {"model_name": "slope-rule", "validated_on_murree": False,
            "note": "No trained model yet: susceptibility = simple slope rule."}


def reasons_for(seg: dict, cell) -> list[dict]:
    r = seg["reasons"] or {}
    out = []
    sp = r.get("slope_p90")
    if sp is not None:
        out.append({"code": "slope", "value": round(sp), "unit": "deg"})
    for f in (r.get("top_factors") or [])[:3]:
        out.append({"code": "model_factor", "feature": f.get("feature"), "effect": f.get("effect")})
    d_water = r.get("dist_stream", r.get("dist_river"))
    if d_water is not None and d_water < 150:
        out.append({"code": "near_river", "value": round(d_water), "unit": "m"})
    if r.get("dist_fault") is not None and r["dist_fault"] < 1000:
        out.append({"code": "near_fault", "value": round(r["dist_fault"]), "unit": "m"})
    if cell is not None:
        out.append({"code": "rain", "past_mm": cell.past_mm, "forecast_mm": cell.forecast_mm,
                    "hourly_max_mm": cell.hourly_max})
    return out


def dynamic(db: Session, lite: bool = False, include_demo: bool = False, bbox: tuple | None = None) -> dict:
    rule = risk.load_rule()
    nver = verified_count(db)
    validated = nver >= settings.verified_sites_needed and model_status().get("validated_on_murree", False)
    conf = "medium" if validated else "low"
    feats = []
    with cache.lock:
        segs, closed = list(cache.segs), set(cache.closed)
    for s in segs:
        if s["demo"] != include_demo:
            continue
        if lite and s["highway"] not in MAIN_ROADS:
            continue
        if bbox and not (bbox[0] <= s["lon"] <= bbox[2] and bbox[1] <= s["lat"] <= bbox[3]):
            continue
        cell = risk.rain.at(s["lat"], s["lon"])
        d = risk.combine(s["s"], cell.total if cell else None, cell.hourly_max if cell else None, rule)
        props = {"id": s["id"], "level": d["level"], "closed": s["id"] in closed}
        geom = s["geometry"]
        if lite:
            geom = {"type": "LineString", "coordinates": [[round(x, 4), round(y, 4)] for x, y in geom["coordinates"]]}
        else:
            props.update(name=s["name"], highway=s["highway"], length_m=s["length_m"], susceptibility=s["s"],
                         static_class=d["static_class"], rain_bump=d["rain_bump"], source=s["src"],
                         reasons=reasons_for(s, cell), data_time=s["data_time"], confidence=conf,
                         demo=s["demo"])
        feats.append({"type": "Feature", "geometry": geom, "properties": props})
    return {"type": "FeatureCollection", "features": feats,
            "meta": {"rule": rule["version"], "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                     "rain": risk.rain.status(), "verified_sites": nver,
                     "verified_needed": settings.verified_sites_needed, "experimental": not validated,
                     "model": model_status(), "demo": include_demo}}


_edge_cache: dict = {}


def edge_levels(db: Session) -> tuple[dict, set]:
    key = (cache.version, risk.rain.fetched_at)
    if key in _edge_cache:
        return _edge_cache[key]
    rule = risk.load_rule()
    lv: dict = {}
    closed_edges = set()
    with cache.lock:
        segs, closed = list(cache.segs), set(cache.closed)
    for s in segs:
        if s["demo"]:
            continue
        cell = risk.rain.at(s["lat"], s["lon"])
        d = risk.combine(s["s"], cell.total if cell else None, cell.hourly_max if cell else None, rule)
        k = frozenset((s["u"], s["v"]))
        lv[k] = max(lv.get(k, 0), d["level_index"])
        if s["id"] in closed:
            closed_edges.add(k)
    _edge_cache.clear()
    _edge_cache[key] = (lv, closed_edges)
    return lv, closed_edges
