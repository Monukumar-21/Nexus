import json
from pathlib import Path

import numpy as np

from ml_pipeline.storage.csr_io import CSRGraph
from .peering import PeeringStats


def build_as_metadata(
    graph: CSRGraph,
    titles: list[str],
    asn: np.ndarray,
    active_as_count: int,
    stats: PeeringStats,
) -> tuple[list[int], dict[str, dict]]:
    total_deg = graph.total_deg
    top_hub_order = np.argsort(total_deg)[::-1][:150]
    tier1_hubs = [int(i) for i in top_hub_order if total_deg[i] > 0]

    # Assign Internet tier labels based on AS size percentiles
    sorted_sizes = np.sort(stats.as_sizes[1:])
    t1_thresh = int(np.percentile(sorted_sizes, 75)) if sorted_sizes.size else 0
    t2_thresh = int(np.percentile(sorted_sizes, 35)) if sorted_sizes.size else 0

    as_meta: dict[str, dict] = {}
    for a in range(1, active_as_count + 1):
        members = np.flatnonzero(asn == a)
        top_m = members[np.argsort(total_deg[members])[::-1][:5]]
        hub_names = [titles[int(m)] for m in top_m]
        label = " / ".join(hub_names[:2]) if hub_names else f"Cluster {a}"
        sz = int(members.size)
        tier = "Tier-1" if sz >= t1_thresh else ("Tier-2" if sz >= t2_thresh else "Tier-3")
        as_meta[str(a)] = {
            "asn": a,
            "name": f"AS-{a}: {label}",
            "tier": tier,
            "node_count": sz,
            "internal_edges": int(stats.as_intra_edges[a]),
            "egress_edges": int(stats.as_egress_edges[a]),
            "egress_asbrs": int(stats.as_asbr_count[a]),
            "top_hubs": [
                {"id": int(m), "title": titles[int(m)], "degree": int(total_deg[m])}
                for m in top_m
            ],
        }

    return tier1_hubs, as_meta


def save_topology_artifacts(
    graph_dir: Path,
    num_nodes: int,
    asn: np.ndarray,
    active_as_count: int,
    stats: PeeringStats,
    tier1_hubs: list[int],
    as_meta: dict[str, dict],
) -> None:
    asn.tofile(graph_dir / "asn.bin")
    topology = {
        "num_nodes": num_nodes,
        "active_as_count": active_as_count,
        "isolated_nodes": int(np.count_nonzero(asn == 0)),
        "total_intra_edges": stats.total_intra_edges,
        "total_inter_edges": stats.total_inter_edges,
        "gao_rexford_links": stats.rel_counts,
        "tier1_hubs": tier1_hubs,
        "as_meta": as_meta,
        "inter_as_links": stats.inter_as_links,
    }
    with open(graph_dir / "as_topology.json", "w", encoding="utf-8") as f:
        json.dump(topology, f, indent=2)