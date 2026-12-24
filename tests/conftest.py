"""Test setup: temporary SQLite DB, no network (rain offline), tiny TEST-ONLY road graph.

The fixture road network below is invented geometry for unit tests only. It is
never loaded by the app outside tests and never shown on the map.
"""
from __future__ import annotations

import json
import os
import sys
import tempfile
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "ml"))

TMP = Path(tempfile.mkdtemp(prefix="lsg_test_"))
os.environ.update({
    "LSG_DATABASE_URL": f"sqlite:///{(TMP / 'test.sqlite').as_posix()}",
    "LSG_SECRET_KEY": "test-secret-key-for-unit-tests-only-32b",
    "LSG_OFFLINE_RAIN": "true",
    "LSG_UPLOAD_DIR": str(TMP / "uploads"),
    "LSG_SEGMENTS_PATH": str(TMP / "segments.geojson"),
    "LSG_SEGMENTS_CACHE_PATH": str(TMP / "segments_cache.json.gz"),
    "LSG_INVENTORY_CSV": str(TMP / "inventory.csv"),
    "LSG_CANDIDATES_DIR": str(TMP),
    "LSG_MODEL_STATUS_PATH": str(TMP / "model_status.json"),
    "LSG_ADMIN_EMAIL": "admin@example.org",
    "LSG_ADMIN_PASSWORD": "admin-password-123",
    "LSG_MAX_UPLOAD_MB": "1",
})

# --- TEST-ONLY fixture: a 4-node square road loop near Murree ------------------
#   A(1) --short, steep-- B(2)
#   |                      |
#   D(4) ------long------- C(3)
NODES = {1: (73.390, 33.900), 2: (73.400, 33.900), 3: (73.400, 33.880), 4: (73.390, 33.880)}
EDGES = [(1, 2, 900.0, "steep"), (1, 4, 2200.0, "flat"), (4, 3, 900.0, "flat"), (3, 2, 2200.0, "flat")]


def _segments_fc():
    feats = []
    for u, v, L, kind in EDGES:
        (x0, y0), (x1, y1) = NODES[u], NODES[v]
        feats.append({"type": "Feature",
                      "geometry": {"type": "LineString", "coordinates": [[x0, y0], [x1, y1]]},
                      "properties": {"id": f"{u}-{v}-0-0", "u": str(u), "v": str(v), "key": 0, "name": f"test {kind}",
                                     "highway": "primary", "length_m": L,
                                     "susceptibility": 0.9 if kind == "steep" else 0.1,
                                     "susc_source": "slope-rule", "slope_p90": 40 if kind == "steep" else 5,
                                     "data_time": "2026-12-24T00:00Z"}})
    return {"type": "FeatureCollection", "features": feats}


(TMP / "segments.geojson").write_text(json.dumps(_segments_fc()))
(TMP / "inventory.csv").write_text(
    "id,lat,lon,date,date_accuracy,type,source,source_url,confidence,status,labelled_by,verified_by,notes,location_accuracy\n"
    "MUR-NEWS-T1,33.9,73.39,2025-07-17,day,landslide,news: test,https://example.org/a,low,Unverified,script:test,,"
    "test row rainfall,named-place centroid\n", encoding="utf-8")


def test_graph():
    import networkx as nx

    G = nx.MultiDiGraph(crs="EPSG:4326")
    for n, (x, y) in NODES.items():
        G.add_node(n, x=x, y=y)
    for u, v, L, _ in EDGES:
        for a, b in ((u, v), (v, u)):
            G.add_edge(a, b, key=0, length=L, travel_time=L / 11.1)   # ~40 km/h
    return G


@pytest.fixture(scope="session")
def client():
    from fastapi.testclient import TestClient

    from api.app import main
    from api.app.routing import router

    main.init_data(load_graph=False)
    router.load_graph(test_graph())
    with TestClient(main.app) as c:
        router.load_graph(test_graph())
        yield c


@pytest.fixture(autouse=True)
def _no_rate_limit():
    from api.app.security import limiter

    limiter.reset()
    yield
    limiter.reset()


def make_user(client, email, role="citizen", password="password-12345"):
    from api.app.db import SessionLocal
    from api.app.models import User

    r = client.post("/api/auth/register", json={"email": email, "name": "Test User", "password": password})
    if r.status_code == 409:
        r = client.post("/api/auth/login", json={"email": email, "password": password})
    assert r.status_code == 200, r.text
    if role != "citizen":
        with SessionLocal() as db:
            u = db.query(User).filter(User.email == email).one()
            u.role = role
            db.commit()
        r = client.post("/api/auth/login", json={"email": email, "password": password})
    return {"Authorization": f"Bearer {r.json()['token']}"}


def admin_headers(client):
    r = client.post("/api/auth/login", json={"email": "admin@example.org", "password": "admin-password-123"})
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['token']}"}
