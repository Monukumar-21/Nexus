from collections import defaultdict
from dataclasses import dataclass

import numpy as np

from ml_pipeline.storage.csr_io import CSRGraph


@dataclass(slots=True)
class PeeringStats:
    as_sizes: np.ndarray
    as_intra_edges: np.ndarray
    as_egress_edges: np.ndarray
    as_asbr_count: np.ndarray
    inter_as_links: dict[str, dict[str, dict]]
    rel_counts: dict[str, int]
    total_intra_edges: int
    total_inter_edges: int


def classify_gao_rexford(size_a: int, size_b: int, ratio: float = 1.5) -> str:
    """
    Commercial relationship for directed AS transition A -> B:
    - 'p2c': A is Provider, B is Customer (downhill)
    - 'c2p': A is Customer, B is Provider (uphill)
    - 'p2p': Settlement-Free Peers (flat)
    """
    if size_a > ratio * max(1, size_b):
        return "p2c"
    if size_b > ratio * max(1, size_a):
        return "c2p"
    return "p2p"


def extract_peering_stats(
    graph: CSRGraph,
    asn: np.ndarray,
    active_as_count: int,
) -> PeeringStats:
    u_arr = np.repeat(
        np.arange(graph.num_nodes, dtype=np.uint32),
        graph.out_deg.astype(np.int64),
    )
    v_arr = graph.fwd_edges
    u_as = asn[u_arr]
    v_as = asn[v_arr]

    valid_mask = (u_as > 0) & (v_as > 0)
    intra_mask = valid_mask & (u_as == v_as)
    inter_mask = valid_mask & (u_as != v_as)

    as_sizes = np.bincount(asn, minlength=active_as_count + 1)

    inter_u_as = u_as[inter_mask].astype(np.uint32)
    inter_v_as = v_as[inter_mask].astype(np.uint32)
    pair_keys = inter_u_as * np.uint32(active_as_count + 1) + inter_v_as
    uniq_pairs, pair_counts = np.unique(pair_keys, return_counts=True)

    inter_as_links: dict[str, dict[str, dict]] = defaultdict(dict)
    as_egress_edges = np.zeros(active_as_count + 1, dtype=np.uint64)
    rel_counts = {"c2p": 0, "p2p": 0, "p2c": 0}

    for key, cnt in zip(uniq_pairs.tolist(), pair_counts.tolist()):
        a = key // (active_as_count + 1)
        b = key % (active_as_count + 1)
        rel = classify_gao_rexford(int(as_sizes[a]), int(as_sizes[b]))
        rel_counts[rel] += 1
        inter_as_links[str(a)][str(b)] = {"edge_count": int(cnt), "rel": rel}
        as_egress_edges[a] += cnt

    intra_as_ids, intra_counts = np.unique(u_as[intra_mask], return_counts=True)
    as_intra_edges = np.zeros(active_as_count + 1, dtype=np.uint64)
    for a, cnt in zip(intra_as_ids.tolist(), intra_counts.tolist()):
        as_intra_edges[a] = cnt

    egress_asbr_nodes = np.unique(u_arr[inter_mask])
    asbr_as_ids, asbr_counts = np.unique(asn[egress_asbr_nodes], return_counts=True)
    as_asbr_count = np.zeros(active_as_count + 1, dtype=np.uint64)
    for a, cnt in zip(asbr_as_ids.tolist(), asbr_counts.tolist()):
        as_asbr_count[a] = cnt

    return PeeringStats(
        as_sizes=as_sizes,
        as_intra_edges=as_intra_edges,
        as_egress_edges=as_egress_edges,
        as_asbr_count=as_asbr_count,
        inter_as_links=dict(inter_as_links),
        rel_counts=rel_counts,
        total_intra_edges=int(np.count_nonzero(intra_mask)),
        total_inter_edges=int(np.count_nonzero(inter_mask)),
    )