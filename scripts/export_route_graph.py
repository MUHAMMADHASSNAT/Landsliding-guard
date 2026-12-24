"""Export the OSM drive graph to a compact routing file for the API.

The API only needs, per edge: u, v, length (m), travel_time (s) and the line
geometry; per node: x, y. Writing these once here (with osmnx speeds/travel
times already added) lets the deployed API route with networkx alone, without
osmnx/geopandas (which are large and slow to import on a serverless cold start).

  .venv\\Scripts\\python scripts\\export_route_graph.py
    in : data/raw/osm/murree_drive.graphml   (OSM, ODbL; from ml/scripts/fetch_features.py)
    out: data/deploy/route_graph.json.gz

Coordinates are rounded to 6 decimals (~0.1 m), lengths to 0.1 m, times to 0.01 s.
"""
from __future__ import annotations

import gzip
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "data" / "raw" / "osm" / "murree_drive.graphml"
OUT = ROOT / "data" / "deploy" / "route_graph.json.gz"


def main() -> int:
    import osmnx as ox

    if not SRC.exists():
        print(f"missing {SRC}: run ml/scripts/fetch_features.py first", file=sys.stderr)
        return 1
    G = ox.load_graphml(SRC)
    G = ox.add_edge_speeds(G)
    G = ox.add_edge_travel_times(G)
    ids = {n: i for i, n in enumerate(G.nodes)}
    nodes = [[str(n), round(float(G.nodes[n]["x"]), 6), round(float(G.nodes[n]["y"]), 6)] for n in G.nodes]
    edges = []
    for u, v, d in G.edges(data=True):
        g = d.get("geometry")
        coords = [[round(x, 6), round(y, 6)] for x, y in g.coords] if g is not None else None
        edges.append([ids[u], ids[v], round(float(d.get("length", 0.0)), 1),
                      round(float(d.get("travel_time", 1.0)), 2), coords])
    doc = {"format": "lsg-route-graph/1", "source": SRC.name, "crs": "EPSG:4326",
           "note": "OSM drive network (ODbL, (c) OpenStreetMap contributors); speeds/times from osmnx.",
           "nodes": nodes, "edges": edges}
    OUT.parent.mkdir(parents=True, exist_ok=True)
    with gzip.open(OUT, "wt", encoding="utf-8", compresslevel=9) as f:
        json.dump(doc, f, separators=(",", ":"))
    print(f"{len(nodes)} nodes, {len(edges)} edges -> {OUT} ({OUT.stat().st_size / 1e6:.1f} MB)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
