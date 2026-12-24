"""Unit tests for the data pipeline helpers (no network)."""
import importlib.util
from pathlib import Path

import numpy as np
import pytest
from shapely.geometry import LineString

ROOT = Path(__file__).resolve().parents[1]


def _load_script(name):
    spec = importlib.util.spec_from_file_location(name, ROOT / "ml" / "scripts" / f"{name}.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_slope_aspect_on_known_plane():
    from lsg.terrain import derivatives

    # plane rising 1 m per 1 m towards the east -> slope 45 deg, faces west (270)
    x = np.arange(20, dtype="float32") * 30.0
    z = np.tile(x, (20, 1))
    d = derivatives(z, res=30.0)
    assert abs(float(np.median(d["slope"])) - 45.0) < 0.01
    assert abs(float(np.median(d["aspect"])) - 270.0) < 0.01
    assert abs(float(np.median(d["profile_curv"]))) < 1e-9


def test_segment_split_lengths():
    ms = _load_script("make_segments")
    parts = ms.split(LineString([(0, 0), (370, 0)]))
    assert len(parts) == 4 and all(50 <= p.length <= 100 for p in parts)
    assert len(ms.split(LineString([(0, 0), (60, 0)]))) == 1


def test_geocode_rejects_shops_and_wrong_names():
    bm = _load_script("build_murree_inventory")
    shop = {"addresstype": "shop", "name": "Shujat General Store", "display_name": "Shujat General Store, Murree"}
    assert not bm.acceptable("Jhika Gali, Murree", shop)
    urdu_only = {"addresstype": "village", "name": "جھیکا گلی", "display_name": "جھیکا گلی, تحصیل مری",
                 "namedetails": {"name": "جھیکا گلی", "name:en": "Jhika Gali"}}
    assert bm.acceptable("Jhika Gali, Murree", urdu_only)
    other = {"addresstype": "village", "name": "Salgran", "display_name": "Salgran"}
    assert not bm.acceptable("Aliot", other)


def test_scripts_cannot_write_verified(tmp_path, monkeypatch):
    from lsg import inventory

    monkeypatch.setattr(inventory, "INVENTORY", tmp_path / "inv.csv")
    inventory.write([{"id": "MUR-S2-X-01", "status": "Verified", "verified_by": "human@x"}])
    with pytest.raises(ValueError):
        inventory.merge_rows([{"id": "MUR-S2-Y", "status": "Verified"}], "MUR-S2-")
    inventory.merge_rows([{"id": "MUR-S2-X-01", "status": "Unverified"}], "MUR-S2-")
    rows = inventory.read()
    assert rows[0]["status"] == "Verified" and rows[0]["verified_by"] == "human@x"   # human decision kept
