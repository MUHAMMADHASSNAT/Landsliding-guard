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

PENALTY = {0: 0.0, 1: 0.5, 2: 2.0, 3: 6.0}
LEVELS = ["green", "yellow", "orange", "red"]


class Router:
    def __init__(self):
        self.G: nx.MultiDiGraph | None = None
        self.lock = threading.Lock()
        self.error: str | None = None

    def load(self, graphml: str) -> None:
        import osmnx as ox

        if not Path(graphml).exists():
            self.error = f"road graph not found: {graphml}"
            return
        G = ox.load_graphml(graphml)
        G = ox.add_edge_speeds(G)
        G = ox.add_edge_travel_times(G)
        self.G = G
        self.error = None

    def load_graph(self, G: nx.MultiDiGraph) -> None:
        """For tests: a ready graph with x/y node attrs and length/travel_time on edges."""
        self.G = G

    def nearest(self, lat: float, lon: float):
        best, bd = None, 1e18
        for n, d in self.G.nodes(data=True):
            dd = (d["y"] - lat) ** 2 + ((d["x"] - lon) * 0.83) ** 2   # cos(33.9 deg) ~ 0.83
            if dd < bd:
                best, bd = n, dd
        return best, (bd ** 0.5) * 111_000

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
        for u, v in zip(path[:-1], path[1:]):
            data = min(self.G[u][v].values(), key=lambda d: d.get("travel_time", 1.0))
            L = float(data.get("length", 0))
            dist += L
            tt += float(data.get("travel_time", 0))
            lvl = edge_level.get(frozenset((str(u), str(v))), 0)
            worst = max(worst, lvl)
            km[LEVELS[lvl]] += L / 1000
            g = data.get("geometry")
            pts = list(g.coords) if g is not None else [(self.G.nodes[u]["x"], self.G.nodes[u]["y"]),
                                                          (self.G.nodes[v]["x"], self.G.nodes[v]["y"])]
            if coords and pts and tuple(coords[-1]) != tuple(pts[0]):
                pts = pts[::-1] if tuple(pts[-1]) == tuple(coords[-1]) else pts
            coords.extend([list(p) for p in (pts[1:] if coords else pts)])
        return {"distance_km": round(dist / 1000, 2), "time_min": round(tt / 60, 1),
                "worst_level": LEVELS[worst], "km_by_level": {k: round(v, 2) for k, v in km.items()},
                "geometry": {"type": "LineString", "coordinates": coords}, "nodes": [str(n) for n in path]}


router = Router()
