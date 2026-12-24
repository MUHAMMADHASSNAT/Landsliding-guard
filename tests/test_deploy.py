"""Pieces that make the API run on serverless hosting (no osmnx, no writable disk, many instances)."""
from __future__ import annotations

import gzip
import json

from conftest import EDGES, NODES, TMP, admin_headers


def test_db_url_normalised_for_hosted_postgres():
    from api.app.settings import _normalise_db_url

    assert _normalise_db_url("postgres://u:p@h/db?sslmode=require") == "postgresql+psycopg2://u:p@h/db?sslmode=require"
    assert _normalise_db_url("postgresql://u:p@h/db") == "postgresql+psycopg2://u:p@h/db"
    assert _normalise_db_url("sqlite:///x.db") == "sqlite:///x.db"


def test_compact_graph_routes_like_the_networkx_graph():
    """A graph written in the export format loads without osmnx and gives the same route."""
    from api.app.routing import Router

    ids = list(NODES)
    edges = []
    for u, v, L, _ in EDGES:
        for a, b in ((u, v), (v, u)):
            edges.append([ids.index(a), ids.index(b), L, round(L / 11.1, 2), None])
    p = TMP / "graph.json.gz"
    with gzip.open(p, "wt", encoding="utf-8") as f:
        json.dump({"format": "lsg-route-graph/1", "nodes": [[str(n), x, y] for n, (x, y) in NODES.items()],
                   "edges": edges}, f)
    r = Router()
    r.load(str(p))
    assert r.error is None
    out = r.route((33.900, 73.390), (33.880, 73.390), {}, set())
    assert out["fastest"]["distance_km"] == 2.2
    closed = {frozenset(("1", "4"))}
    assert r.route((33.900, 73.390), (33.880, 73.390), {}, closed)["fastest"]["distance_km"] == 4.0


def test_segment_snapshot_used_only_when_it_matches_the_db(client):
    from api.app import state
    from api.app.db import SessionLocal
    from api.app.models import RoadSegment
    from api.app.settings import settings

    with SessionLocal() as db:
        state.cache.reload(db, use_snapshot=False)
        n = state.cache.write_snapshot(settings.segments_cache_path, db)
        assert n == len(EDGES)
        state.cache.reload(db)
        assert state.cache.source == "snapshot"
        seg = db.get(RoadSegment, "1-2-0-0")
        old = seg.susceptibility
        seg.susceptibility = 0.5          # DB changed after the snapshot was written
        db.commit()
        try:
            state.cache.reload(db)
            assert state.cache.source == "database"
            assert next(s for s in state.cache.segs if s["id"] == "1-2-0-0")["s"] == 0.5
        finally:
            seg.susceptibility = old
            db.commit()
            state.cache.reload(db, use_snapshot=False)


def test_closure_made_elsewhere_is_seen_without_reload(client):
    """Another API instance wrote the closure: this instance must still show it."""
    from api.app import state
    from api.app.db import SessionLocal
    from api.app.models import RoadClosure, User

    admin_headers(client)
    with SessionLocal() as db:
        admin = db.query(User).filter(User.role == "admin").first()
        c = RoadClosure(segment_id="3-2-0-0", reason="closed by another instance", source="test", created_by=admin.id)
        db.add(c)
        db.commit()
        try:
            feats = client.get("/api/segments").json()["features"]
            assert [f["properties"]["id"] for f in feats if f["properties"]["closed"]] == ["3-2-0-0"]
        finally:
            c.active = False
            db.commit()
    feats = client.get("/api/segments").json()["features"]
    assert not any(f["properties"]["closed"] for f in feats)
    assert state.cache.closed == set()


def test_photo_is_stored_in_the_database_not_on_disk(client):
    from test_api_map_reports import _png

    from api.app.db import SessionLocal
    from api.app.models import Photo, Report
    from api.app.settings import settings

    r = client.post("/api/reports", data={"lat": "33.91", "lon": "73.40", "description": "Cracks across the road"},
                    files={"photo": ("p.png", _png(), "image/png")})
    assert r.status_code == 200, r.text
    with SessionLocal() as db:
        name = db.get(Report, r.json()["id"]).photo
        row = db.get(Photo, name)
        assert row is not None and row.data[:2] == b"\xff\xd8"      # re-encoded JPEG
    assert not (TMP / "uploads" / name).exists() and settings.upload_dir == str(TMP / "uploads")
    a = admin_headers(client)
    got = client.get(f"/api/photos/{name}", headers=a)
    assert got.status_code == 200 and got.content == row.data
