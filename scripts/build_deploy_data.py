"""Build the data files the deployed (serverless) API reads at cold start.

  .venv\\Scripts\\python scripts\\build_deploy_data.py [--database-url URL]

  data/deploy/route_graph.json.gz     compact routing graph (run scripts/export_route_graph.py first)
  data/deploy/seed.sqlite             fresh database holding only the road segments: no users,
                                      reports or test data. Used when no hosted database is set
                                      (copied to /tmp at start: NOT persistent).
  data/deploy/segments_cache.json.gz  snapshot of the segment cache for fast cold starts; the API
                                      uses it only when its fingerprint matches the database.

--database-url seeds a hosted database (e.g. Neon) with the same segments instead of the
SQLite file, then writes the snapshot from it. Segments come from
data/murree/road_segments.geojson (ml/scripts/make_segments.py).
"""
from __future__ import annotations

import argparse
import os
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DEPLOY = ROOT / "data" / "deploy"


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--database-url", default="", help="seed this database instead of data/deploy/seed.sqlite")
    a = ap.parse_args()
    DEPLOY.mkdir(parents=True, exist_ok=True)
    seed = DEPLOY / "seed.sqlite"
    if a.database_url:
        os.environ["LSG_DATABASE_URL"] = a.database_url
    else:
        if seed.exists():
            seed.unlink()
        os.environ["LSG_DATABASE_URL"] = f"sqlite:///{seed.as_posix()}"
    os.environ["LSG_SEGMENTS_CACHE_PATH"] = ""          # never read an old snapshot while building
    os.environ.setdefault("LSG_SECRET_KEY", "build-only-not-used-for-tokens-0000000000")
    sys.path.insert(0, str(ROOT))

    from api.app import state
    from api.app.db import Base, SessionLocal, engine
    from api.app.loaders import load_segments
    from api.app.models import RoadSegment
    from api.app.settings import settings

    if not Path(settings.segments_path).exists():
        print(f"missing {settings.segments_path}: run ml/scripts/make_segments.py", file=sys.stderr)
        return 1
    Base.metadata.create_all(engine)
    if engine.dialect.name == "postgresql":
        with engine.begin() as conn:
            conn.exec_driver_sql((ROOT / "db" / "postgis_geom.sql").read_text(encoding="utf-8"))
    t = time.time()
    with SessionLocal() as db:
        n = load_segments(db)
        print(f"segments loaded: {n} ({time.time() - t:.0f} s)")
        if not n or db.query(RoadSegment).count() == 0:
            print("no segments loaded", file=sys.stderr)
            return 1
        state.cache.reload(db, use_snapshot=False)
        out = DEPLOY / "segments_cache.json.gz"
        state.cache.write_snapshot(out, db)
        print(f"snapshot: {len(state.cache.segs)} segments -> {out} ({out.stat().st_size / 1e6:.1f} MB)")
    if not a.database_url:
        engine.dispose()
        print(f"seed database: {seed} ({seed.stat().st_size / 1e6:.1f} MB)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
