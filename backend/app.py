import math
import random
import sqlite3
import sys
import json
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from collections import OrderedDict
from collections import defaultdict
from pathlib import Path


import numpy as np
from fastapi import FastAPI, HTTPException, Query
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from backend.bgp_router import BGPPolicyRouter, RoutingPolicy  # noqa: E402
from cpp_engine import nexus_engine  # noqa: E402

GRAPH_DIR = PROJECT_ROOT / "data" / "compiled_graph"
DB_PATH = GRAPH_DIR / "titles.sqlite"
FRONTEND_HTML = PROJECT_ROOT / "frontend" / "index.html"

class BoundedLRUCache:
    """Thread-safe LRU Buffer Pool for FIB Route Caching & Wikipedia Summary Caching."""

    def __init__(self, capacity: int = 256) -> None:
        self.capacity = capacity
        self._data: OrderedDict = OrderedDict()
        self._lock = threading.Lock()
        self.hits = 0
        self.misses = 0
        self.evictions = 0

    def get(self, key):
        with self._lock:
            val = self._data.get(key)
            if val is None:
                self.misses += 1
                return None
            self._data.move_to_end(key)
            self.hits += 1
            return val

    def put(self, key, val) -> None:
        with self._lock:
            if key in self._data:
                self._data.move_to_end(key)
            self._data[key] = val
            while len(self._data) > self.capacity:
                self._data.popitem(last=False)
                self.evictions += 1

    def stats(self) -> dict:
        with self._lock:
            total = self.hits + self.misses
            return {
                "entries": len(self._data),
                "capacity": self.capacity,
                "hits": self.hits,
                "misses": self.misses,
                "evictions": self.evictions,
                "hit_ratio_pct": round((100.0 * self.hits / total), 1) if total else 0.0,
            }
        
class GraphStore:
    def __init__(self) -> None:
        if not DB_PATH.exists():
            raise RuntimeError(f"Missing compiled graph database: {DB_PATH}")

        self.engine = nexus_engine.CSRGraphEngine(str(GRAPH_DIR), True)
        self.num_nodes = self.engine.num_nodes
        self.num_edges = self.engine.num_edges

        fwd_off = np.fromfile(GRAPH_DIR / "fwd_offsets.bin", dtype=np.uint64)
        rev_off = np.fromfile(GRAPH_DIR / "rev_offsets.bin", dtype=np.uint64)
        self.out_deg = np.diff(fwd_off)
        self.in_deg = np.diff(rev_off)
        self.total_deg = self.out_deg + self.in_deg

        conn = sqlite3.connect(DB_PATH)
        self.titles = [""] * self.num_nodes
        for dense_id, title in conn.execute("SELECT dense_id, title FROM articles"):
            if 0 <= dense_id < self.num_nodes:
                self.titles[dense_id] = title
        conn.close()

        self.display_titles = [t.replace("_", " ") for t in self.titles]

        # Initialize Autonomous System + BGP/OSPF Policy Router
        self.bgp_router: BGPPolicyRouter | None = None
        if (GRAPH_DIR / "asn.bin").exists() and (GRAPH_DIR / "as_topology.json").exists():
            self.bgp_router = BGPPolicyRouter(self.engine, GRAPH_DIR, self.display_titles)

        self.start_pool = np.flatnonzero(self.out_deg >= 15).tolist()
        self.target_pool = np.flatnonzero(self.in_deg >= 15).tolist()
        if not self.start_pool:
            self.start_pool = np.flatnonzero(self.out_deg > 0).tolist()
        if not self.target_pool:
            self.target_pool = np.flatnonzero(self.in_deg > 0).tolist()

        self._universe_cache: dict | None = None

    def display_title(self, node_id: int) -> str:
        return self.display_titles[node_id]

    def node_asn(self, node_id: int) -> int:
        if self.bgp_router is None:
            return 0
        return int(self.bgp_router.asn[node_id])

    def as_name(self, as_id: int) -> str:
        if self.bgp_router is None:
            return "AS-0"
        return self.bgp_router.as_name(as_id)

    def resolve_title(self, raw: str) -> int | None:
        norm = raw.strip().replace(" ", "_")
        if not norm:
            return None
        conn = sqlite3.connect(f"file:{DB_PATH}?mode=ro", uri=True)
        try:
            cur = conn.cursor()
            for sql in (
                "SELECT dense_id FROM articles WHERE title = ?",
                "SELECT dense_id FROM aliases WHERE alias = ?",
                "SELECT dense_id FROM articles WHERE title = ? COLLATE NOCASE",
                "SELECT dense_id FROM aliases WHERE alias = ? COLLATE NOCASE",
            ):
                row = cur.execute(sql, (norm,)).fetchone()
                if row is not None:
                    return int(row[0])
            return None
        finally:
            conn.close()

    def search_titles(self, query: str, limit: int = 12) -> list[dict]:
        q = query.strip().replace(" ", "_")
        if not q:
            return []
        conn = sqlite3.connect(f"file:{DB_PATH}?mode=ro", uri=True)
        try:
            cur = conn.cursor()
            rows = cur.execute(
                "SELECT dense_id, title FROM articles WHERE title LIKE ? LIMIT ?",
                (f"{q}%", limit * 4),
            ).fetchall()
            if len(rows) < limit:
                seen = {r[0] for r in rows}
                extra = cur.execute(
                    "SELECT dense_id, title FROM articles WHERE title LIKE ? LIMIT ?",
                    (f"%{q}%", limit * 4),
                ).fetchall()
                for r in extra:
                    if r[0] not in seen:
                        rows.append(r)
                        seen.add(r[0])

            rows.sort(key=lambda r: int(self.total_deg[r[0]]), reverse=True)
            return [
                {
                    "id": int(nid),
                    "title": title.replace("_", " "),
                    "raw_title": title,
                    "out_deg": int(self.out_deg[nid]),
                    "in_deg": int(self.in_deg[nid]),
                    "asn": self.node_asn(int(nid)),
                }
                for nid, title in rows[:limit]
            ]
        finally:
            conn.close()

    def get_universe(self, limit: int = 2400) -> dict:
        if self._universe_cache is not None and len(self._universe_cache["nodes"]) == limit:
            return self._universe_cache

        connected = np.flatnonzero(self.total_deg > 0)
        if connected.size == 0:
            return {
                "nodes": [],
                "edges": [],
                "as_clusters": [],
                "total_nodes": self.num_nodes,
                "total_edges": self.num_edges,
                "mapped_mb": 0.0,
            }

        order = connected[np.argsort(self.total_deg[connected])[::-1]]
        selected = order[:limit].tolist()
        selected_set = set(selected)
        max_deg = max(1, int(self.total_deg[selected[0]]))
        golden_angle = 2.399963229728653

        nodes = []
        as_clusters = []

        if self.bgp_router is not None:
            # Group selected nodes into visual Autonomous System constellations
            by_as: dict[int, list[int]] = defaultdict(list)
            for nid in selected:
                by_as[int(self.bgp_router.asn[nid])].append(nid)

            active_asns = sorted(
                (a for a in by_as.keys() if a > 0),
                key=lambda a: len(by_as[a]),
                reverse=True,
            )

            # Place AS cluster centers across 2 concentric rings (big ASes inner, rest outer)
            as_centers: dict[int, tuple[float, float]] = {}
            inner_count = min(10, len(active_asns))
            for idx, a in enumerate(active_asns):
                if idx < inner_count:
                    ang = (2.0 * math.pi * idx) / max(1, inner_count)
                    dist = 235.0
                else:
                    outer_idx = idx - inner_count
                    outer_total = max(1, len(active_asns) - inner_count)
                    ang = (2.0 * math.pi * outer_idx) / outer_total + 0.22
                    dist = 475.0
                cx, cy = dist * math.cos(ang), dist * math.sin(ang)
                as_centers[a] = (cx, cy)

                members = by_as[a]
                cluster_r = 34.0 + 7.2 * math.sqrt(len(members))
                as_clusters.append(
                    {
                        "asn": a,
                        "name": self.as_name(a),
                        "short_name": f"AS-{a}",
                        "cx": round(cx, 1),
                        "cy": round(cy, 1),
                        "r": round(cluster_r, 1),
                        "sample_count": len(members),
                        "total_nodes": self.bgp_router.as_meta[a]["node_count"],
                    }
                )

                for m_idx, nid in enumerate(members):
                    local_r = (cluster_r * 0.88) * math.sqrt((m_idx + 0.4) / len(members))
                    theta = m_idx * golden_angle
                    deg = int(self.total_deg[nid])
                    nodes.append(
                        {
                            "id": nid,
                            "title": self.display_title(nid),
                            "x": round(cx + local_r * math.cos(theta), 1),
                            "y": round(cy + local_r * math.sin(theta), 1),
                            "out_deg": int(self.out_deg[nid]),
                            "in_deg": int(self.in_deg[nid]),
                            "asn": a,
                            "as_name": self.as_name(a),
                            "weight": round(math.log1p(deg) / math.log1p(max_deg), 3),
                        }
                    )
        else:
            for idx, nid in enumerate(selected):
                r = 55.0 + 480.0 * math.sqrt((idx + 0.5) / len(selected))
                theta = idx * golden_angle
                deg = int(self.total_deg[nid])
                nodes.append(
                    {
                        "id": nid,
                        "title": self.display_title(nid),
                        "x": round(r * math.cos(theta), 1),
                        "y": round(r * math.sin(theta), 1),
                        "out_deg": int(self.out_deg[nid]),
                        "in_deg": int(self.in_deg[nid]),
                        "asn": 0,
                        "as_name": "AS-0",
                        "weight": round(math.log1p(deg) / math.log1p(max_deg), 3),
                    }
                )

        # Inter-AS peering backbone edges between top hubs
        edges = []
        for u in selected[:240]:
            added = 0
            u_as = self.node_asn(u)
            for v in self.engine.out_neighbors(u):
                if v in selected_set:
                    edges.append([u, v, 1 if (u_as != self.node_asn(v)) else 0])
                    added += 1
                    if added >= 4 or len(edges) >= 950:
                        break
            if len(edges) >= 950:
                break

        self._universe_cache = {
            "nodes": nodes,
            "edges": edges,
            "as_clusters": as_clusters,
            "total_nodes": self.num_nodes,
            "total_edges": self.num_edges,
            "active_as_count": len(as_clusters),
            "mapped_mb": round(self.engine.mapped_bytes / (1024 * 1024), 2),
        }
        return self._universe_cache

    def build_visual_trace(
        self,
        start: int,
        target: int,
        algorithm: str,
        exact_path: list[int],
        max_new_per_wave: int = 140,
        max_waves_if_missing: int = 4,
    ) -> dict:
        found = len(exact_path) > 0
        if start == target:
            return {
                "nodes": {
                    str(start): {
                        "id": start,
                        "title": self.display_title(start),
                        "out_deg": int(self.out_deg[start]),
                        "in_deg": int(self.in_deg[start]),
                        "asn": self.node_asn(start),
                        "as_name": self.as_name(self.node_asn(start)),
                        "side": "path",
                        "depth": 0,
                    }
                },
                "waves": [],
                "meeting_edge": None,
            }

        path_edges = (
            {(exact_path[i], exact_path[i + 1]) for i in range(len(exact_path) - 1)}
            if found
            else set()
        )
        fwd_path_next = {u: v for u, v in path_edges}
        rev_path_prev = {v: u for u, v in path_edges}

        nodes_meta: dict[int, dict] = {}

        def register_node(nid: int, side: str, depth: int) -> None:
            if nid not in nodes_meta:
                a = self.node_asn(nid)
                nodes_meta[nid] = {
                    "id": nid,
                    "title": self.display_title(nid),
                    "out_deg": int(self.out_deg[nid]),
                    "in_deg": int(self.in_deg[nid]),
                    "asn": a,
                    "as_name": self.as_name(a),
                    "side": side,
                    "depth": depth,
                }

        register_node(start, "fwd", 0)
        register_node(target, "rev", 0)

        seen_fwd = {start}
        seen_rev = {target} if algorithm == "bidirectional_bfs" else set()
        front_fwd = [start]
        front_rev = [target] if algorithm == "bidirectional_bfs" else []

        waves: list[dict] = []
        meeting_edge: list[int] | None = None
        fwd_depth = 0
        rev_depth = 0
        max_steps = (len(exact_path) + 2) if found else max_waves_if_missing

        for step in range(1, max_steps + 1):
            if algorithm == "bidirectional_bfs":
                if not front_fwd or not front_rev:
                    break
                expand_fwd = len(front_fwd) <= len(front_rev)
            else:
                if not front_fwd:
                    break
                expand_fwd = True

            wave_edges: list[list[int]] = []
            next_front: list[int] = []
            hit_bridge = False

            if expand_fwd:
                fwd_depth += 1
                for u in front_fwd:
                    pv = fwd_path_next.get(u)
                    if pv is not None:
                        if algorithm == "bidirectional_bfs" and pv in seen_rev:
                            wave_edges.append([u, pv])
                            meeting_edge = [u, pv]
                            hit_bridge = True
                        elif algorithm == "bfs" and pv == target:
                            wave_edges.append([u, pv])
                            meeting_edge = [u, pv]
                            hit_bridge = True
                        elif pv not in seen_fwd:
                            seen_fwd.add(pv)
                            register_node(pv, "fwd", fwd_depth)
                            wave_edges.append([u, pv])
                            next_front.append(pv)

                per_parent = max(2, max_new_per_wave // max(1, len(front_fwd)))
                for u in front_fwd:
                    if len(wave_edges) >= max_new_per_wave:
                        break
                    added = 0
                    for v in self.engine.out_neighbors(u):
                        if v in seen_fwd or (algorithm == "bidirectional_bfs" and v in seen_rev):
                            continue
                        if v == target:
                            continue
                        seen_fwd.add(v)
                        register_node(v, "fwd", fwd_depth)
                        wave_edges.append([u, v])
                        next_front.append(v)
                        added += 1
                        if added >= per_parent or len(wave_edges) >= max_new_per_wave:
                            break

                front_fwd = next_front
                waves.append({"step": step, "side": "fwd", "depth": fwd_depth, "edges": wave_edges})
            else:
                rev_depth += 1
                for v in front_rev:
                    pu = rev_path_prev.get(v)
                    if pu is not None:
                        if pu in seen_fwd:
                            wave_edges.append([v, pu])
                            meeting_edge = [pu, v]
                            hit_bridge = True
                        elif pu not in seen_rev:
                            seen_rev.add(pu)
                            register_node(pu, "rev", rev_depth)
                            wave_edges.append([v, pu])
                            next_front.append(pu)

                per_parent = max(2, max_new_per_wave // max(1, len(front_rev)))
                for v in front_rev:
                    if len(wave_edges) >= max_new_per_wave:
                        break
                    added = 0
                    for u in self.engine.in_neighbors(v):
                        if u in seen_rev or u in seen_fwd:
                            continue
                        seen_rev.add(u)
                        register_node(u, "rev", rev_depth)
                        wave_edges.append([v, u])
                        next_front.append(u)
                        added += 1
                        if added >= per_parent or len(wave_edges) >= max_new_per_wave:
                            break

                front_rev = next_front
                waves.append({"step": step, "side": "rev", "depth": rev_depth, "edges": wave_edges})

            if hit_bridge:
                break

        return {
            "nodes": {str(k): v for k, v in nodes_meta.items()},
            "waves": waves,
            "meeting_edge": meeting_edge,
        }

    def build_bgp_visual_trace(self, start: int, target: int, bgp_res: dict, policy: RoutingPolicy) -> dict:
        nodes_meta: dict[int, dict] = {}

        def register_node(nid: int, depth: int, side: str = "ospf") -> None:
            if nid not in nodes_meta:
                a = self.node_asn(nid)
                nodes_meta[nid] = {
                    "id": nid,
                    "title": self.display_title(nid),
                    "out_deg": int(self.out_deg[nid]),
                    "in_deg": int(self.in_deg[nid]),
                    "asn": a,
                    "as_name": self.as_name(a),
                    "side": side,
                    "depth": depth,
                }

        register_node(start, 0, "ospf")
        register_node(target, 0, "target")
        waves: list[dict] = []

        # Register outage nodes so severed links / crashed routers can be drawn in red on Canvas
        outage_cut_edges = []
        for u, v in sorted(policy.cut_edges):
            if u < self.num_nodes and v < self.num_nodes:
                register_node(u, 1, "outage")
                register_node(v, 1, "outage")
                outage_cut_edges.append([u, v])
        outage_failed_nodes = []
        for nid in sorted(policy.failed_nodes):
            if nid < self.num_nodes:
                register_node(nid, 1, "outage")
                outage_failed_nodes.append(nid)

        if bgp_res["found"] and len(bgp_res["path"]) > 1:
            path_ids = [p["id"] for p in bgp_res["path"]]
            seen = set(path_ids) | set(policy.failed_nodes)

            for i in range(len(path_ids) - 1):
                u = path_ids[i]
                v = path_ids[i + 1]
                u_as = self.node_asn(u)
                v_as = self.node_asn(v)
                is_border = u_as != v_as

                register_node(u, i, "ospf")
                register_node(v, i + 1, "border" if is_border else "ospf")

                wave_edges = [[u, v]]
                added = 0
                for nbr in self.engine.out_neighbors(u):
                    if nbr in seen or (u, nbr) in policy.cut_edges or nbr in policy.failed_nodes:
                        continue
                    nbr_as = self.node_asn(nbr)
                    if nbr_as != u_as and not (is_border and nbr_as == v_as):
                        continue
                    seen.add(nbr)
                    register_node(nbr, i + 1, "ospf")
                    wave_edges.append([u, nbr])
                    added += 1
                    if added >= 36:
                        break

                waves.append(
                    {
                        "step": i + 1,
                        "side": "border" if is_border else "ospf",
                        "depth": i + 1,
                        "from_asn": u_as,
                        "to_asn": v_as,
                        "edges": wave_edges,
                    }
                )

            return {
                "nodes": {str(k): v for k, v in nodes_meta.items()},
                "waves": waves,
                "meeting_edge": [path_ids[-2], path_ids[-1]],
                "outage_cut_edges": outage_cut_edges,
                "outage_failed_nodes": outage_failed_nodes,
            }

        # Failed route: bounded probe waves avoiding cut links & failed routers
        seen = {start} | set(policy.failed_nodes)
        frontier = [] if start in policy.failed_nodes else [start]
        src_as = self.node_asn(start)
        max_probe_waves = min(3, max(1, policy.ttl))

        for step in range(1, max_probe_waves + 1):
            if not frontier:
                break
            wave_edges = []
            nxt_frontier = []
            for u in frontier:
                added = 0
                for nbr in self.engine.out_neighbors(u):
                    if nbr in seen or nbr == target or (u, nbr) in policy.cut_edges:
                        continue
                    nbr_as = self.node_asn(nbr)
                    if nbr_as in policy.avoid_asns:
                        continue
                    if nbr_as != src_as and step == 1:
                        continue
                    seen.add(nbr)
                    register_node(nbr, step, "ospf")
                    wave_edges.append([u, nbr])
                    nxt_frontier.append(nbr)
                    added += 1
                    if added >= 16 or len(wave_edges) >= 75:
                        break
                if len(wave_edges) >= 75:
                    break
            if wave_edges:
                waves.append(
                    {
                        "step": step,
                        "side": "ospf",
                        "depth": step,
                        "from_asn": src_as,
                        "to_asn": src_as,
                        "edges": wave_edges,
                    }
                )
            frontier = nxt_frontier

        return {
            "nodes": {str(k): v for k, v in nodes_meta.items()},
            "waves": waves,
            "meeting_edge": None,
            "outage_cut_edges": outage_cut_edges,
            "outage_failed_nodes": outage_failed_nodes,
        }

app = FastAPI(title="Project Nexus — Mini-Internet Hyperlink Hopper")
app.mount(
    "/static",
    StaticFiles(directory=PROJECT_ROOT / "frontend"),
    name="frontend",
)
store = GraphStore()
fib_cache = BoundedLRUCache(capacity=256)
summary_cache = BoundedLRUCache(capacity=512)


@app.get("/health")
def api_health():
    return {
        "status": "ok",
        "nodes": store.num_nodes,
        "edges": store.num_edges,
        "active_as": len(store.bgp_router.as_meta) if store.bgp_router else 0,
        "fib_cache": fib_cache.stats(),
    }


@app.get("/api/cache-stats")
def api_cache_stats():
    return {
        "fib_route_cache": fib_cache.stats(),
        "node_summary_cache": summary_cache.stats(),
    }


@app.get("/api/article-summary")
def api_article_summary(title: str = Query(..., min_length=1)):
    """
    Zero-key Node Narrator endpoint: fetches a concise 2-sentence factual intro
    on demand from Wikipedia's public REST API and caches it in an LRU buffer.
    """
    norm = title.strip().replace(" ", "_")
    cached = summary_cache.get(norm)
    if cached is not None:
        return {**cached, "cached": True}

    encoded = urllib.parse.quote(norm, safe="")
    url = f"https://en.wikipedia.org/api/rest_v1/page/summary/{encoded}"
    req = urllib.request.Request(
        url,
        headers={
            "User-Agent": "ProjectNexus/1.0 (BTech Systems Showcase; Wikipedia Hyperlink Router)",
            "Accept": "application/json",
        },
    )

    try:
        with urllib.request.urlopen(req, timeout=4.5) as resp:
            payload = json.loads(resp.read().decode("utf-8"))
        result = {
            "available": True,
            "title": payload.get("title", title.replace("_", " ")),
            "description": payload.get("description", ""),
            "extract": payload.get("extract", ""),
            "thumbnail": (payload.get("thumbnail") or {}).get("source"),
            "wiki_url": (payload.get("content_urls", {}).get("desktop") or {}).get(
                "page", f"https://en.wikipedia.org/wiki/{encoded}"
            ),
        }
        summary_cache.put(norm, result)
        return {**result, "cached": False}
    except (urllib.error.URLError, urllib.error.HTTPError, TimeoutError, ValueError) as exc:
        return {
            "available": False,
            "title": title.replace("_", " "),
            "description": "",
            "extract": f"Live Wikipedia summary unavailable ({type(exc).__name__}).",
            "thumbnail": None,
            "wiki_url": f"https://en.wikipedia.org/wiki/{encoded}",
            "cached": False,
        }


@app.get("/")
def serve_frontend():
    if not FRONTEND_HTML.exists():
        raise HTTPException(status_code=404, detail="frontend/index.html not found")
    return FileResponse(FRONTEND_HTML)


@app.get("/api/universe")
def api_universe(limit: int = Query(default=2400, ge=200, le=5000)):
    return store.get_universe(limit=limit)


@app.get("/api/as-topology")
def api_as_topology():
    if store.bgp_router is None:
        return {"available": False, "as_list": []}
    as_list = sorted(
        store.bgp_router.as_meta.values(),
        key=lambda x: x["node_count"],
        reverse=True,
    )
    return {
        "available": True,
        "active_as_count": len(as_list),
        "total_intra_edges": store.bgp_router.topology["total_intra_edges"],
        "total_inter_edges": store.bgp_router.topology["total_inter_edges"],
        "as_list": as_list,
    }


@app.get("/api/search")
def api_search(q: str = Query(default="", min_length=1), limit: int = 12):
    return {"results": store.search_titles(q, limit=limit)}


@app.get("/api/random-pair")
def api_random_pair(cross_as: bool = True):
    """Sample a connected pair (preferring distinct ASes and 3-5 hops)."""
    best = None
    for _ in range(50):
        s = random.choice(store.start_pool)
        t = random.choice(store.target_pool)
        if s == t:
            continue
        if cross_as and store.bgp_router is not None:
            if store.node_asn(s) == 0 or store.node_asn(t) == 0 or store.node_asn(s) == store.node_asn(t):
                continue
        res = store.engine.bidirectional_bfs(s, t)
        if res.found:
            best = (s, t, res.hops)
            if 3 <= res.hops <= 5:
                break
    if best is None:
        raise HTTPException(status_code=500, detail="Could not sample a connected pair.")
    s, t, hops = best
    return {
        "start": {"id": s, "title": store.display_title(s), "asn": store.node_asn(s)},
        "target": {"id": t, "title": store.display_title(t), "asn": store.node_asn(t)},
        "hops": hops,
    }


@app.get("/api/trace")
def api_trace(
    start: str = Query(...),
    target: str = Query(...),
    algorithm: str = Query(default="bidirectional_bfs", pattern="^(bidirectional_bfs|bfs)$"),
):
    s_id = int(start) if start.isdigit() else store.resolve_title(start)
    t_id = int(target) if target.isdigit() else store.resolve_title(target)

    if s_id is None or s_id >= store.num_nodes:
        raise HTTPException(status_code=404, detail=f"Start article not found: '{start}'")
    if t_id is None or t_id >= store.num_nodes:
        raise HTTPException(status_code=404, detail=f"Target article not found: '{target}'")

    r_bi = store.engine.bidirectional_bfs(s_id, t_id)
    r_bfs = store.engine.bfs(s_id, t_id)
    active = r_bi if algorithm == "bidirectional_bfs" else r_bfs

    visual = store.build_visual_trace(
        start=s_id,
        target=t_id,
        algorithm=algorithm,
        exact_path=list(active.path),
        max_new_per_wave=140 if algorithm == "bidirectional_bfs" else 220,
    )

    def pack_stats(r) -> dict:
        return {
            "found": r.found,
            "hops": r.hops,
            "visited_nodes": r.visited_nodes,
            "expanded_nodes": r.expanded_nodes,
            "examined_edges": r.examined_edges,
            "elapsed_us": round(r.elapsed_us, 2),
            "status": r.status,
            "verified": r.verified,
        }

    return {
        "algorithm": algorithm,
        "start": {"id": s_id, "title": store.display_title(s_id), "asn": store.node_asn(s_id)},
        "target": {"id": t_id, "title": store.display_title(t_id), "asn": store.node_asn(t_id)},
        "path": [
            {
                "id": nid,
                "title": store.display_title(nid),
                "raw_title": store.titles[nid],
                "out_deg": int(store.out_deg[nid]),
                "in_deg": int(store.in_deg[nid]),
                "asn": store.node_asn(nid),
                "as_name": store.as_name(store.node_asn(nid)),
            }
            for nid in active.path
        ],
        "stats": {
            "bidirectional_bfs": pack_stats(r_bi),
            "bfs": pack_stats(r_bfs),
        },
        "visual": visual,
    }


@app.get("/api/bgp-trace")
def api_bgp_trace(
    start: str = Query(...),
    target: str = Query(...),
    avoid_asns: str = Query(default=""),
    preferred_asns: str = Query(default=""),
    avoid_tier1_hubs: bool = Query(default=False),
    valley_free: bool = Query(default=True),
    cut_edges: str = Query(default=""),
    failed_nodes: str = Query(default=""),
    cut_as_links: str = Query(default=""),
    ttl: int = Query(default=16, ge=1, le=32),
):
    if store.bgp_router is None:
        raise HTTPException(
            status_code=503,
            detail="AS topology not loaded. Run `python ml_pipeline/02_build_as_topology.py` first.",
        )

    s_id = int(start) if start.isdigit() else store.resolve_title(start)
    t_id = int(target) if target.isdigit() else store.resolve_title(target)
    if s_id is None or s_id >= store.num_nodes:
        raise HTTPException(status_code=404, detail=f"Start article not found: '{start}'")
    if t_id is None or t_id >= store.num_nodes:
        raise HTTPException(status_code=404, detail=f"Target article not found: '{target}'")

    def parse_ints(raw: str) -> set[int]:
        return {int(x) for x in raw.split(",") if x.strip().isdigit()}

    def parse_pairs(raw: str) -> set[tuple[int, int]]:
        pairs = set()
        for item in raw.split(","):
            parts = item.strip().split("-")
            if len(parts) == 2 and parts[0].isdigit() and parts[1].isdigit():
                pairs.add((int(parts[0]), int(parts[1])))
        return pairs

    policy = RoutingPolicy(
        avoid_asns=parse_ints(avoid_asns),
        preferred_asns=parse_ints(preferred_asns),
        avoid_tier1_hubs=avoid_tier1_hubs,
        valley_free=valley_free,
        cut_edges=parse_pairs(cut_edges),
        failed_nodes=parse_ints(failed_nodes),
        cut_as_links=parse_pairs(cut_as_links),
        ttl=ttl,
    )

    bgp_res = store.bgp_router.route(s_id, t_id, policy)
    if bgp_res.get("found"):
        for step in bgp_res["path"]:
            step["raw_title"] = store.titles[step["id"]]
    else:
        bgp_res["path"] = []

    visual = store.build_bgp_visual_trace(s_id, t_id, bgp_res, policy)
    return {"algorithm": "bgp_policy", **bgp_res, "visual": visual}