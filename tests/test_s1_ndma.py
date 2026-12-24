"""Sentinel-1 candidates and NDMA sitrep evidence (no network)."""
import csv
import json
from pathlib import Path

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

ROOT = Path(__file__).resolve().parents[1]
MUR = ROOT / "data" / "murree"


def test_s1_candidates_load_as_unverified_polygons(tmp_path, monkeypatch):
    from api.app.db import Base
    from api.app.settings import settings
    from api.app.loaders import load_inventory
    from api.app.models import Site

    monkeypatch.setattr(settings, "candidates_dir", str(MUR))
    eng = create_engine(f"sqlite:///{tmp_path / 't.sqlite'}")
    Base.metadata.create_all(eng)
    db = sessionmaker(bind=eng)()
    load_inventory(db, str(MUR / "inventory.csv"))
    s1 = db.query(Site).filter(Site.origin == "s1").all()
    assert s1, "expected MUR-S1 rows in the inventory"
    for s in s1:
        assert s.id.startswith("MUR-S1-")
        assert s.status == "Unverified" and not s.verified_by     # only a human can verify
        assert s.confidence == "low"
        assert json.loads(s.geometry)["type"] == "Polygon"
    db.close()


def test_ndma_mentions_are_evidence_not_points():
    with (MUR / "ndma_sitrep_mentions.csv").open(encoding="utf-8") as fh:
        rows = list(csv.DictReader(fh))
    assert rows and set(rows[0]) == {"report_date", "district_match", "landslide_in_line", "line", "url"}
    assert all(r["url"].startswith("https://www.ndma.gov.pk/") for r in rows)
    with (MUR / "inventory.csv").open(encoding="utf-8") as fh:
        assert not any(r["id"].startswith("MUR-NDMA") for r in csv.DictReader(fh))
