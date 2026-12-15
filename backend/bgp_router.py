import heapq
import json
import math
import sqlite3
import sys
import time
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from cpp_engine import nexus_engine  # noqa: E402


@dataclass
class RoutingPolicy:
    avoid_asns: set[int] = field(default_factory=set)
    preferred_asns: set[int] = field(default_factory=set)
    avoid_tier1_hubs: bool = False
    valley_free: bool = True
    cut_edges: set[tuple[int, int]] = field(default_factory=set)
    failed_nodes: set[int] = field(default_factory=set)
    cut_as_links: set[tuple[int, int]] = field(default_factory=set)
    tier1_cost: int = 12
    ttl: int = 16
    max_rib_candidates: int = 6


class BGPPolicyRouter:
    def __init__(
        self,
        engine: nexus_engine.CSRGraphEngine,
        graph_dir: Path,
        titles: list[str] | None = None,
    ) -> None:
        self.engine = engine
        self.graph_dir = Path(graph_dir)

        asn_path = self.graph_dir / "asn.bin"
        topo_path = self.graph_dir / "as_topology.json"
        if not asn_path.exists() or not topo_path.exists():
            raise FileNotFoundError(
                "Missing asn.bin or as_topology.json. Run `python ml_pipeline/02_build_as_topology.py` first."
            )

        self.asn = np.fromfile(asn_path, dtype=np.uint16)
        if len(self.asn) != engine.num_nodes:
            raise ValueError("asn.bin node count does not match compiled CSR graph.")

        with open(topo_path, "r", encoding="utf-8") as f:
            self.topology = json.load(f)

        self.as_meta: dict[int, dict] = {
            int(k): v for k, v in self.topology["as_meta"].items()
        }
        self.tier1_hubs: set[int] = set(self.topology.get("tier1_hubs", []))

        # Inter-AS peering adjacency: as_u -> list of (as_v, edge_count, rel)
        self.as_adj: dict[int, list[tuple[int, int, str]]] = {}
        self.as_rel: dict[tuple[int, int], str] = {}

        for src_str, nbrs in self.topology["inter_as_links"].items():
            src_as = int(src_str)
            src_sz = self.as_meta.get(src_as, {}).get("node_count", 1)
            entries = []
            for dst_str, info in nbrs.items():
                dst_as = int(dst_str)
                dst_sz = self.as_meta.get(dst_as, {}).get("node_count", 1)
                rel = info.get("rel")
                if not rel:
                    # Automatic fallback if as_topology.json predates Gao-Rexford fields
                    if src_sz > 1.5 * max(1, dst_sz):
                        rel = "p2c"
                    elif dst_sz > 1.5 * max(1, src_sz):
                        rel = "c2p"
                    else:
                        rel = "p2p"
                self.as_rel[(src_as, dst_as)] = rel
                entries.append((dst_as, int(info["edge_count"]), rel))
            self.as_adj[src_as] = sorted(entries, key=lambda x: x[1], reverse=True)

        if titles is not None:
            self.titles = titles
        else:
            conn = sqlite3.connect(self.graph_dir / "titles.sqlite")
            self.titles = [""] * engine.num_nodes
            for nid, t in conn.execute("SELECT dense_id, title FROM articles"):
                if 0 <= nid < engine.num_nodes:
                    self.titles[nid] = t.replace("_", " ")
            conn.close()

    def as_name(self, as_id: int) -> str:
        if as_id == 0:
            return "AS-0: Isolated"
        meta = self.as_meta.get(as_id)
        return meta["name"] if meta else f"AS-{as_id}"

    # ---------- Control Plane: Gao-Rexford Valley-Free BGP RIB ----------

    def compute_bgp_rib(
        self, src_as: int, dst_as: int, policy: RoutingPolicy
    ) -> tuple[list[dict], int, int]:
        """
        Best-first path-vector search over the Inter-AS peering graph.
        Enforces:
          1) BGP Loop Prevention (no repeated AS in AS_PATH)
          2) Transit Filtering (avoid_asns) & Severed Inter-AS Peerings (cut_as_links)
          3) Gao-Rexford Valley-Free Automaton: c2p* -> p2p? -> p2c*
             - state 0 (UPHILL): can take c2p (->0), p2p (->1), p2c (->2)
             - state 1 (AFTER_PEER): can ONLY take p2c (->2)
             - state 2 (DOWNHILL): can ONLY take p2c (->2)
        """
        if src_as == 0 or dst_as == 0:
            return [], 0, 0
        if src_as == dst_as:
            return (
                [
                    {
                        "as_path": [src_as],
                        "as_names": [self.as_name(src_as)],
                        "rel_path": [],
                        "as_hops": 0,
                        "local_pref": 100,
                        "is_valley_free": True,
                        "score": 0.0,
                    }
                ],
                0,
                0,
            )

        # PQ entry: (score, hops, state, has_violation, -min_bw, as_path, rel_path)
        pq: list[tuple[float, int, int, bool, float, list[int], list[str]]] = [
            (0.0, 0, 0, False, -1e9, [src_as], [])
        ]
        rib: list[dict] = []
        valley_pruned = 0
        peering_cut_hits = 0
        expansions = 0

        while pq and len(rib) < policy.max_rib_candidates and expansions < 6000:
            score, hops, state, had_violation, neg_bw, path, rels = heapq.heappop(pq)
            curr_as = path[-1]
            expansions += 1

            if curr_as == dst_as:
                pref_hits = sum(1 for a in path[1:-1] if a in policy.preferred_asns)
                # Commercial Local-Pref: Customer (p2c) > Peer (p2p) > Provider (c2p)
                base_lp = 100
                if rels:
                    base_lp = {"p2c": 120, "p2p": 100, "c2p": 80}.get(rels[0], 100)
                rib.append(
                    {
                        "as_path": path,
                        "as_names": [self.as_name(a) for a in path],
                        "rel_path": rels,
                        "as_hops": len(path) - 1,
                        "local_pref": base_lp + 50 * pref_hits,
                        "is_valley_free": not had_violation,
                        "score": round(score, 3),
                    }
                )
                continue

            if hops >= 6:
                continue

            for nxt_as, edge_cnt, rel in self.as_adj.get(curr_as, ()):
                if nxt_as in path:
                    continue
                if nxt_as != dst_as and nxt_as in policy.avoid_asns:
                    continue
                if (curr_as, nxt_as) in policy.cut_as_links:
                    peering_cut_hits += 1
                    continue

                # Check Gao-Rexford Valley-Free invariant
                violates_valley = state > 0 and rel != "p2c"
                if violates_valley and policy.valley_free:
                    valley_pruned += 1
                    continue

                if rel == "c2p":
                    nxt_state = 0 if state == 0 else state
                elif rel == "p2p":
                    nxt_state = 1 if state == 0 else state
                else:  # p2c
                    nxt_state = 2

                # Commercial BGP cost model
                if nxt_as in policy.preferred_asns:
                    step_cost = 0.45
                elif policy.valley_free:
                    step_cost = {"p2c": 0.85, "p2p": 1.0, "c2p": 1.2}.get(rel, 1.0)
                else:
                    step_cost = 1.0

                bw_bonus = 0.04 * math.log1p(edge_cnt)
                nxt_score = score + max(0.1, step_cost - bw_bonus)

                heapq.heappush(
                    pq,
                    (
                        nxt_score,
                        hops + 1,
                        nxt_state,
                        had_violation or violates_valley,
                        max(neg_bw, -float(edge_cnt)),
                        path + [nxt_as],
                        rels + [rel],
                    ),
                )

        return rib, valley_pruned, peering_cut_hits

    # ---------- Data Plane: Intra-AS IGP (OSPF with Outage Avoidance) ----------

    def _intra_as_igp(
        self,
        start_node: int,
        current_as: int,
        target_node: int | None,
        next_as: int | None,
        policy: RoutingPolicy,
        remaining_ttl: int,
        global_used: set[int],
    ) -> tuple[list[int] | None, int, str]:
        if start_node in policy.failed_nodes:
            return None, 0, "ROUTER_DOWN"
        if target_node is not None and target_node in policy.failed_nodes:
            return None, 0, "TARGET_ROUTER_DOWN"
        if next_as is not None and (current_as, next_as) in policy.cut_as_links:
            return None, 0, "PEERING_CUT"
        if start_node == target_node:
            return [start_node], 1, "OK"

        pq: list[tuple[int, int, int]] = [(0, 0, start_node)]
        best_cost: dict[int, int] = {start_node: 0}
        parent: dict[int, int] = {start_node: -1}
        visited_count = 0
        hit_ttl = False
        max_igp_nodes = 25000

        while pq and visited_count < max_igp_nodes:
            cost, hops, u = heapq.heappop(pq)
            if cost > best_cost.get(u, 10**9):
                continue
            visited_count += 1

            if hops >= remaining_ttl:
                hit_ttl = True
                continue

            for v in self.engine.out_neighbors(u):
                # Enforce Fiber Cuts & Router Outages
                if (u, v) in policy.cut_edges:
                    continue
                if v in policy.failed_nodes:
                    continue
                if v in global_used and v != target_node:
                    continue

                if target_node is not None and v == target_node:
                    parent[v] = u
                    return self._reconstruct(parent, start_node, v), visited_count, "OK"

                v_as = int(self.asn[v])
                if next_as is not None and v_as == next_as:
                    parent[v] = u
                    return self._reconstruct(parent, start_node, v), visited_count, "OK"

                if v_as != current_as:
                    continue

                edge_weight = (
                    policy.tier1_cost
                    if (policy.avoid_tier1_hubs and v in self.tier1_hubs)
                    else 1
                )
                nxt_cost = cost + edge_weight
                if nxt_cost < best_cost.get(v, 10**9):
                    best_cost[v] = nxt_cost
                    parent[v] = u
                    heapq.heappush(pq, (nxt_cost, hops + 1, v))

        reason = "TTL_EXCEEDED" if hit_ttl else ("ASBR_UNREACHABLE" if next_as else "NO_IGP_PATH")
        return None, visited_count, reason

    @staticmethod
    def _reconstruct(parent: dict[int, int], start: int, end: int) -> list[int]:
        path = []
        curr = end
        while curr != -1:
            path.append(curr)
            if curr == start:
                break
            curr = parent.get(curr, -1)
        path.reverse()
        return path

    # ---------- Main Routing & Reconvergence Engine ----------

    def route(
        self,
        start: int,
        target: int,
        policy: RoutingPolicy | None = None,
        _compute_pre_outage: bool = True,
    ) -> dict:
        # t0 = time.perf_counter()

        policy = policy or RoutingPolicy()

        exact = self.engine.bidirectional_bfs(start, target)
        src_as = int(self.asn[start])
        dst_as = int(self.asn[target])

        has_outage = bool(policy.cut_edges or policy.failed_nodes or policy.cut_as_links)

        pre_outage_info = None
        if has_outage and _compute_pre_outage:
            clean_policy = RoutingPolicy(
                avoid_asns=set(policy.avoid_asns),
                preferred_asns=set(policy.preferred_asns),
                avoid_tier1_hubs=policy.avoid_tier1_hubs,
                valley_free=policy.valley_free,
                tier1_cost=policy.tier1_cost,
                ttl=policy.ttl,
                max_rib_candidates=policy.max_rib_candidates,
            )
            clean_res = self.route(start, target, clean_policy, _compute_pre_outage=False)
            if clean_res.get("found"):
                pre_outage_info = {
                    "hops": clean_res["hops"],
                    "as_path": [a["asn"] for a in clean_res.get("as_path", [])],
                }

        t0 = time.perf_counter()

        base_resp = {
            "start": {"id": start, "title": self.titles[start], "asn": src_as, "as_name": self.as_name(src_as)},
            "target": {"id": target, "title": self.titles[target], "asn": dst_as, "as_name": self.as_name(dst_as)},
            "policy": {
                "avoid_asns": sorted(policy.avoid_asns),
                "preferred_asns": sorted(policy.preferred_asns),
                "avoid_tier1_hubs": policy.avoid_tier1_hubs,
                "valley_free": policy.valley_free,
                "ttl": policy.ttl,
                "cut_edges": [
                    {"u": u, "v": v, "u_title": self.titles[u], "v_title": self.titles[v]}
                    for u, v in sorted(policy.cut_edges)
                ],
                "failed_nodes": [
                    {"id": nid, "title": self.titles[nid], "asn": int(self.asn[nid])}
                    for nid in sorted(policy.failed_nodes)
                ],
                "cut_as_links": [
                    {"from_asn": a, "to_asn": b}
                    for a, b in sorted(policy.cut_as_links)
                ],
            },
            "exact_baseline": {
                "found": exact.found,
                "hops": exact.hops,
                "visited_nodes": exact.visited_nodes,
                "elapsed_us": round(exact.elapsed_us, 2),
            },
        }

        if src_as == 0 or dst_as == 0:
            return {
                **base_resp,
                "found": False,
                "status": "ISOLATED_NODE",
                "routing_mode": "UNROUTABLE",
                "valley_pruned_routes": 0,
                "withdrawn_routes": [],
                "elapsed_ms": round((time.perf_counter() - t0) * 1000, 3),
            }

        if start == target:
            return {
                **base_resp,
                "found": True,
                "status": "FOUND",
                "routing_mode": "LOCAL_LOOPBACK",
                "hops": 0,
                "ttl_remaining": policy.ttl,
                "visited_nodes": 1,
                "as_path": [{"asn": src_as, "name": self.as_name(src_as)}],
                "rel_path": [],
                "is_valley_free": True,
                "valley_pruned_routes": 0,
                "border_crossings": [],
                "rib_candidates": [],
                "withdrawn_routes": [],
                "selected_rib_index": 1,
                "reconvergence": None,
                "path": [{"id": start, "title": self.titles[start], "asn": src_as}],
                "stretch_factor": 1.0,
                "work_reduction_x": 1.0,
                "verified": True,
                "elapsed_ms": round((time.perf_counter() - t0) * 1000, 3),
            }

        # Mode 1: Intra-AS OSPF Routing (same AS)
        if src_as == dst_as:
            seg, visited, reason = self._intra_as_igp(
                start_node=start,
                current_as=src_as,
                target_node=target,
                next_as=None,
                policy=policy,
                remaining_ttl=policy.ttl,
                global_used={start},
            )
            if seg is not None:
                return self._finalize_success(
                    base_resp, "IGP_INTRA_AS", seg, [src_as], [], True, 0,
                    [], [], [], 1, visited, exact, policy, pre_outage_info, t0
                )
            return {
                **base_resp,
                "found": False,
                "status": "OUTAGE_DISCONNECTED" if has_outage else reason,
                "routing_mode": "IGP_INTRA_AS",
                "visited_nodes": visited,
                "valley_pruned_routes": 0,
                "withdrawn_routes": [],
                "rib_candidates": [],
                "elapsed_ms": round((time.perf_counter() - t0) * 1000, 3),
            }

        # Mode 2: Inter-AS Gao-Rexford BGP Control Plane + Intra-AS OSPF Data Plane
        rib, valley_pruned, peering_cut_hits = self.compute_bgp_rib(src_as, dst_as, policy)
        if not rib:
            if policy.valley_free and valley_pruned > 0:
                status = "VALLEY_FREE_BLOCKED"
            elif peering_cut_hits > 0:
                status = "PEERING_CUT_ISOLATED"
            elif policy.avoid_asns:
                status = "POLICY_BLOCKED"
            else:
                status = "NO_BGP_ROUTE"
            return {
                **base_resp,
                "found": False,
                "status": status,
                "routing_mode": "BGP_INTER_AS",
                "valley_pruned_routes": valley_pruned,
                "withdrawn_routes": [],
                "rib_candidates": [],
                "elapsed_ms": round((time.perf_counter() - t0) * 1000, 3),
            }

        total_visited = 0
        hit_ttl = False
        withdrawn_routes: list[dict] = []

        for rib_idx, cand in enumerate(rib, start=1):
            as_path = cand["as_path"]
            rel_path = cand["rel_path"]
            full_path = [start]
            global_used = {start}
            border_crossings = []
            curr_node = start
            fail_reason = None

            for idx, cur_as in enumerate(as_path):
                rem_ttl = policy.ttl - (len(full_path) - 1)
                if rem_ttl <= 0:
                    hit_ttl = True
                    fail_reason = "TTL_EXCEEDED"
                    break

                is_last = idx == len(as_path) - 1
                seg, vis, seg_reason = self._intra_as_igp(
                    start_node=curr_node,
                    current_as=cur_as,
                    target_node=target if is_last else None,
                    next_as=None if is_last else as_path[idx + 1],
                    policy=policy,
                    remaining_ttl=rem_ttl,
                    global_used=global_used,
                )
                total_visited += vis

                if seg is None:
                    if seg_reason == "TTL_EXCEEDED":
                        hit_ttl = True
                    fail_reason = f"{seg_reason} in AS-{cur_as}"
                    break

                if not is_last:
                    asbr_u, ingress_v = seg[-2], seg[-1]
                    border_crossings.append(
                        {
                            "from_node": {"id": asbr_u, "title": self.titles[asbr_u], "asn": cur_as},
                            "to_node": {"id": ingress_v, "title": self.titles[ingress_v], "asn": as_path[idx + 1]},
                            "rel": rel_path[idx] if idx < len(rel_path) else "p2p",
                        }
                    )

                for node in seg[1:]:
                    full_path.append(node)
                    global_used.add(node)
                curr_node = full_path[-1]

            if fail_reason is None and full_path[-1] == target:
                cand["status"] = "ACTIVE"
                return self._finalize_success(
                    base_resp,
                    "BGP_INTER_AS",
                    full_path,
                    as_path,
                    rel_path,
                    cand["is_valley_free"],
                    valley_pruned,
                    border_crossings,
                    rib,
                    withdrawn_routes,
                    rib_idx,
                    total_visited,
                    exact,
                    policy,
                    pre_outage_info,
                    t0,
                )

            cand["status"] = f"WITHDRAWN ({fail_reason})"
            withdrawn_routes.append(
                {
                    "rib_index": rib_idx,
                    "as_path": as_path,
                    "rel_path": rel_path,
                    "reason": fail_reason,
                }
            )

        return {
            **base_resp,
            "found": False,
            "status": "TTL_EXCEEDED" if hit_ttl else ("OUTAGE_NO_FAILOVER" if has_outage else "NO_CONVERGENT_ROUTE"),
            "routing_mode": "BGP_INTER_AS",
            "visited_nodes": total_visited,
            "valley_pruned_routes": valley_pruned,
            "withdrawn_routes": withdrawn_routes,
            "rib_candidates": rib,
            "elapsed_ms": round((time.perf_counter() - t0) * 1000, 3),
        }

    def _finalize_success(
        self,
        base_resp: dict,
        mode: str,
        full_path: list[int],
        as_path: list[int],
        rel_path: list[str],
        is_valley_free: bool,
        valley_pruned: int,
        border_crossings: list[dict],
        rib: list[dict],
        withdrawn_routes: list[dict],
        selected_rib_index: int,
        visited: int,
        exact,
        policy: RoutingPolicy,
        pre_outage_info: dict | None,
        t0: float,
    ) -> dict:
        hops = len(full_path) - 1
        verified = self.engine.verify_path(full_path, full_path[0], full_path[-1])
        stretch = round(hops / exact.hops, 3) if (exact.found and exact.hops > 0) else None
        work_red = round(exact.visited_nodes / max(1, visited), 2) if exact.visited_nodes > 0 else None

        reconvergence = None
        if pre_outage_info is not None:
            as_changed = pre_outage_info["as_path"] != as_path
            reconvergence = {
                "type": "BGP_INTER_AS_FAILOVER" if as_changed else "OSPF_LOCAL_REROUTE",
                "pre_outage_hops": pre_outage_info["hops"],
                "post_outage_hops": hops,
                "hop_penalty": hops - pre_outage_info["hops"],
                "pre_outage_as_path": pre_outage_info["as_path"],
                "as_path_changed": as_changed,
                "withdrawn_count": len(withdrawn_routes),
            }

        return {
            **base_resp,
            "found": True,
            "status": "FOUND",
            "routing_mode": mode,
            "hops": hops,
            "ttl_remaining": policy.ttl - hops,
            "visited_nodes": visited,
            "stretch_factor": stretch,
            "work_reduction_x": work_red,
            "verified": verified,
            "as_path": [{"asn": a, "name": self.as_name(a)} for a in as_path],
            "rel_path": rel_path,
            "is_valley_free": is_valley_free,
            "valley_pruned_routes": valley_pruned,
            "border_crossings": border_crossings,
            "rib_candidates": rib,
            "withdrawn_routes": withdrawn_routes,
            "selected_rib_index": selected_rib_index,
            "reconvergence": reconvergence,
            "path": [
                {
                    "id": nid,
                    "title": self.titles[nid],
                    "asn": int(self.asn[nid]),
                    "as_name": self.as_name(int(self.asn[nid])),
                    "is_tier1_hub": nid in self.tier1_hubs,
                }
                for nid in full_path
            ],
            "elapsed_ms": round((time.perf_counter() - t0) * 1000, 3),
        }