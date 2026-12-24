"""Static susceptibility classes + rainfall rule -> dynamic level per road segment.

This is a documented RULE (config/risk_rule.json), not a trained forecast.
"""
from __future__ import annotations

import json
import threading
import time
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

import httpx

from .settings import settings

LEVELS = ["green", "yellow", "orange", "red"]
GRID = 0.05
BBOX = (73.20, 33.75, 73.65, 34.15)


def load_rule(path: str | None = None) -> dict:
    return json.loads(Path(path or settings.risk_rule_path).read_text(encoding="utf-8"))


def static_class(s: float, rule: dict) -> int:
    c = rule["susceptibility_classes"]
    return 3 if s >= c["red_from"] else 2 if s >= c["orange_from"] else 1 if s >= c["yellow_from"] else 0


def rain_bump(total_mm: float | None, hourly_max: float | None, rule: dict) -> int:
    if total_mm is None:
        return 0
    r = rule["rain"]
    hm = hourly_max or 0.0
    if total_mm >= r["bump2_total_mm"] or hm >= r["bump2_hourly_max_mm"]:
        return 2
    if total_mm >= r["bump1_total_mm"] or hm >= r["bump1_hourly_max_mm"]:
        return 1
    return 0


def combine(s: float, total_mm: float | None, hourly_max: float | None, rule: dict) -> dict:
    sc = static_class(s, rule)
    b = rain_bump(total_mm, hourly_max, rule)
    if sc == 0:
        b = min(b, rule["combine"]["max_bump_for_green"])
    lvl = min(3, sc + b)
    return {"static_class": LEVELS[sc], "rain_bump": b, "level": LEVELS[lvl], "level_index": lvl}


@dataclass
class RainCell:
    lat: float
    lon: float
    past_mm: float
    forecast_mm: float
    hourly_max: float

    @property
    def total(self) -> float:
        return round(self.past_mm + self.forecast_mm, 1)


def grid_points() -> list[tuple[float, float]]:
    x0, y0, x1, y1 = BBOX
    pts = []
    nlat, nlon = round((y1 - y0) / GRID), round((x1 - x0) / GRID)
    for i in range(nlat):
        for j in range(nlon):
            pts.append((round(y0 + GRID * (i + 0.5), 3), round(x0 + GRID * (j + 0.5), 3)))
    return pts


def parse_open_meteo(data, pts, rule: dict, now_utc: datetime) -> list[RainCell]:
    if isinstance(data, dict):
        data = [data]
    now_iso = now_utc.strftime("%Y-%m-%dT%H:00")
    cells = []
    for p, d in zip(pts, data):
        times = d["hourly"]["time"]
        pr = [x or 0.0 for x in d["hourly"]["precipitation"]]
        i = next((k for k, t in enumerate(times) if t >= now_iso), len(times))
        past = pr[max(0, i - rule["rain"]["past_hours"]):i]
        fut = pr[i:i + rule["rain"]["forecast_hours"]]
        both = past + fut
        cells.append(RainCell(p[0], p[1], round(sum(past), 1), round(sum(fut), 1),
                              round(max(both), 1) if both else 0.0))
    return cells


class RainService:
    """Past + forecast hourly rain on a 0.05 degree grid from Open-Meteo, cached in memory."""

    def __init__(self):
        self.cells: list[RainCell] = []
        self.fetched_at: datetime | None = None
        self.error: str | None = None
        self.simulated = False          # True after set_cells(): never recorded in the history
        self.lock = threading.Lock()
        self._t = 0.0

    def refresh(self, force: bool = False) -> None:
        if settings.offline_rain:
            self.error = "offline mode: rainfall not fetched"
            return
        with self.lock:
            if not force and self.cells and time.time() - self._t < settings.rain_cache_minutes * 60:
                return
            rule = load_rule()
            pts = grid_points()
            try:
                r = httpx.get(settings.open_meteo_url, params={
                    "latitude": ",".join(str(p[0]) for p in pts),
                    "longitude": ",".join(str(p[1]) for p in pts),
                    "hourly": "precipitation", "past_days": 3, "forecast_days": 2, "timezone": "GMT"},
                    timeout=40)
                r.raise_for_status()
                self.cells = parse_open_meteo(r.json(), pts, rule, datetime.now(timezone.utc))
                self.fetched_at = datetime.now(timezone.utc)
                self.error = None
                self.simulated = False
                self._t = time.time()
            except Exception as e:  # noqa: BLE001
                self.error = f"rain fetch failed: {type(e).__name__}: {e}"

    def set_cells(self, cells: list[RainCell]) -> None:
        """Used by tests and by the admin 'simulate rain' DEMO tool."""
        self.cells = cells
        self.fetched_at = datetime.now(timezone.utc)
        self.error = None
        self.simulated = True

    def at(self, lat: float, lon: float) -> RainCell | None:
        if not self.cells:
            return None
        return min(self.cells, key=lambda c: (c.lat - lat) ** 2 + (c.lon - lon) ** 2)

    def status(self) -> dict:
        return {"source": "Open-Meteo forecast API (hourly precipitation: past 3 days + forecast)",
                "fetched_at": self.fetched_at.isoformat() if self.fetched_at else None,
                "cells": len(self.cells), "error": self.error,
                "max_total_mm": max((c.total for c in self.cells), default=None)}


rain = RainService()
