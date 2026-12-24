"""Fastest vs lower-risk route on the OSM drive graph (networkx).

Neither route is ever called "safe". The lower-risk route minimises
    travel_time * (1 + PENALTY[level])
summed over edges, where level is the current dynamic risk level of the edge
(max over its 50-100 m segments). Closed roads are removed from the graph.
"""
from __future__ import annotations

import threading
from pathlib import Path

import networkx as nx
import numpy as np

PENALTY = {0: 0.0, 1: 0.5, 2: 2.0, 3: 6.0}
LEVELS = ["green", "yellow", "orange", "red"]


class Router:
    def __init__(self):
        self.G: nx.MultiDiGraph | None = None
        self.lock = threading.Lock()
        self.error: str | None = None

    def load(self, path: str) -> None:
        """Load a compact .json.gz graph (scripts/export_route_graph.py) or, if osmnx is
        installed, the raw OSM .graphml."""
        if not Path(path).exists():
            self.error = f"road graph not found: {path}"
            return
        if path.endswith(".json.gz"):
            G = self._load_compact(path)
        else:
            import osmnx as ox

            G = ox.load_graphml(path)
            G = ox.add_edge_speeds(G)
            G = ox.add_edge_travel_times(G)
        self.load_graph(G)
        self.error = None

    @staticmethod
    def _load_compact(path: str) -> nx.MultiDiGraph:
        import gzip
        import json

        with gzip.open(path, "rt", encoding="utf-8") as f:
            doc = json.load(f)
        if doc.get("format") != "lsg-route-graph/1":
            raise ValueError(f"unknown graph format in {path}")
        G = nx.MultiDiGraph()
        ids = []
        for nid, x, y in doc["nodes"]:
            n = int(nid) if nid.lstrip("-").isdigit() else nid    # osmnx node ids are ints
            ids.append(n)
            G.add_node(n, x=x, y=y)
        for u, v, length, tt, coords in doc["edges"]:
            attrs = {"length": length, "travel_time": tt}
            if coords:
                attrs["geometry"] = coords        # plain [[x, y], ...]; _summary accepts both
            G.add_edge(ids[u], ids[v], **attrs)
        return G

    def load_graph(self, G: nx.MultiDiGraph) -> None:
        """Set the graph (tests pass a ready graph with x/y node attrs and length/travel_time)."""
        self.G = G
        self._ids = list(G.nodes)
        self._xy = np.array([(G.nodes[n]["x"], G.nodes[n]["y"]) for n in self._ids])

    def nearest(self, lat: float, lon: float):
        d2 = (self._xy[:, 1] - lat) ** 2 + ((self._xy[:, 0] - lon) * 0.83) ** 2   # cos(33.9 deg) ~ 0.83
        i = int(np.argmin(d2))
        return self._ids[i], float(d2[i] ** 0.5) * 111_000

    def route(self, a: tuple[float, float], b: tuple[float, float], edge_level: dict, closed: set) -> dict:
        """edge_level: {frozenset({u, v}): level_index}; closed: {frozenset({u, v})}."""
        if self.G is None:
            raise RuntimeError(self.error or "road graph not loaded")
        src, ds = self.nearest(*a)
        dst, dd = self.nearest(*b)
        if max(ds, dd) > 2000:
            raise ValueError("start or end is more than 2 km from a mapped road in the study area")

        def key(u, v):
            return frozenset((str(u), str(v)))

        def ok(u, v, k):
            return key(u, v) not in closed

        H = nx.subgraph_view(self.G, filter_edge=ok)

        def w_fast(u, v, data):
            return min(d.get("travel_time", 1.0) for d in data.values())

        def w_risk(u, v, data):
            lvl = edge_level.get(key(u, v), 0)
            return min(d.get("travel_time", 1.0) for d in data.values()) * (1 + PENALTY[lvl])

        out = {}
        for name, w in (("fastest", w_fast), ("lower_risk", w_risk)):
            try:
                path = nx.shortest_path(H, src, dst, weight=w)
            except nx.NetworkXNoPath:
                out[name] = None
                continue
            out[name] = self._summary(path, edge_level)
        out["same_route"] = bool(out.get("fastest") and out.get("lower_risk")
                                 and out["fastest"]["nodes"] == out["lower_risk"]["nodes"])
        out["snap_distance_m"] = round(max(ds, dd))
        return out

    def _summary(self, path, edge_level) -> dict:
        coords, dist, tt = [], 0.0, 0.0
        km = {lv: 0.0 for lv in LEVELS}
        worst = 0
        stretches: list[dict] = []   # consecutive edges with the same level, in travel order
        for u, v in zip(path[:-1], path[1:]):
            data = min(self.G[u][v].values(), key=lambda d: d.get("travel_time", 1.0))
            L = float(data.get("length", 0))
            dist += L
            tt += float(data.get("travel_time", 0))
            lvl = edge_level.get(frozenset((str(u), str(v))), 0)
            worst = max(worst, lvl)
            km[LEVELS[lvl]] += L / 1000
            g = data.get("geometry")
            if g is not None:
                pts = list(g.coords) if hasattr(g, "coords") else [tuple(p) for p in g]
            else:
                pts = [(self.G.nodes[u]["x"], self.G.nodes[u]["y"]),
                                                          (self.G.nodes[v]["x"], self.G.nodes[v]["y"])]
            if coords and pts and tuple(coords[-1]) != tuple(pts[0]):
                pts = pts[::-1] if tuple(pts[-1]) == tuple(coords[-1]) else pts
            coords.extend([list(p) for p in (pts[1:] if coords else pts)])
            if stretches and stretches[-1]["level"] == LEVELS[lvl]:
                st = stretches[-1]
                st["coordinates"].extend([list(p) for p in pts[1:]])
            else:
                st = {"level": LEVELS[lvl], "from_km": (dist - L) / 1000, "coordinates": [list(p) for p in pts]}
                stretches.append(st)
            st["to_km"] = dist / 1000
        for st in stretches:
            st["from_km"], st["to_km"] = round(st["from_km"], 2), round(st["to_km"], 2)
        return {"distance_km": round(dist / 1000, 2), "time_min": round(tt / 60, 1),
                "worst_level": LEVELS[worst], "km_by_level": {k: round(v, 2) for k, v in km.items()},
                "geometry": {"type": "LineString", "coordinates": coords}, "stretches": stretches,
                "nodes": [str(n) for n in path]}


router = Router()
