import time

import numpy as np

from ml_pipeline.storage.csr_io import CSRGraph


def select_dispersed_seeds(num_as: int, graph: CSRGraph) -> list[int]:
    total_deg = graph.total_deg
    fwd_off = graph.fwd_off
    fwd_edges = graph.fwd_edges
    rev_off = graph.rev_off
    rev_edges = graph.rev_edges

    candidates = np.flatnonzero(total_deg >= 10)
    if candidates.size == 0:
        candidates = np.flatnonzero(total_deg > 0)

    order = candidates[np.argsort(total_deg[candidates])[::-1]]
    cooled = np.zeros(len(total_deg), dtype=bool)
    seeds: list[int] = []

    for nid in order.tolist():
        if cooled[nid]:
            continue
        seeds.append(nid)
        cooled[nid] = True
        f_slice = fwd_edges[fwd_off[nid] : fwd_off[nid + 1]]
        r_slice = rev_edges[rev_off[nid] : rev_off[nid + 1]]
        if f_slice.size:
            cooled[f_slice[:200]] = True
        if r_slice.size:
            cooled[r_slice[:200]] = True
        if len(seeds) >= num_as:
            break

    if len(seeds) < num_as:
        seed_set = set(seeds)
        for nid in order.tolist():
            if nid not in seed_set:
                seeds.append(nid)
                seed_set.add(nid)
                if len(seeds) >= num_as:
                    break

    return seeds


def run_balanced_lpa(
    graph: CSRGraph,
    seeds: list[int],
    iterations: int = 8,
    max_nbrs: int = 40,
    size_penalty_exp: float = 0.35,
) -> np.ndarray:
    asn = np.zeros(graph.num_nodes, dtype=np.uint16)
    num_as = len(seeds)
    cluster_size = np.ones(num_as + 1, dtype=np.float64)

    for idx, s in enumerate(seeds, start=1):
        asn[s] = idx

    connected = np.flatnonzero(graph.total_deg > 0)
    rng = np.random.default_rng(42)
    f_off_list = graph.fwd_off.tolist()
    r_off_list = graph.rev_off.tolist()
    fwd_edges = graph.fwd_edges
    rev_edges = graph.rev_edges
    seed_set = set(seeds)

    for it in range(1, iterations + 1):
        t_it = time.time()
        order = connected.copy()
        rng.shuffle(order)
        changed = 0

        inv_weight = 1.0 / np.power(np.maximum(1.0, cluster_size), size_penalty_exp)
        inv_weight[0] = 0.0

        for u in order.tolist():
            if u in seed_set:
                continue

            scores: dict[int, float] = {}
            f_start, f_end = f_off_list[u], f_off_list[u + 1]
            r_start, r_end = r_off_list[u], r_off_list[u + 1]

            f_deg = f_end - f_start
            if f_deg > 0:
                step = max(1, f_deg // max_nbrs)
                for lbl in asn[fwd_edges[f_start:f_end:step]].tolist():
                    if lbl != 0:
                        scores[lbl] = scores.get(lbl, 0.0) + inv_weight[lbl]

            r_deg = r_end - r_start
            if r_deg > 0:
                step = max(1, r_deg // max_nbrs)
                for lbl in asn[rev_edges[r_start:r_end:step]].tolist():
                    if lbl != 0:
                        scores[lbl] = scores.get(lbl, 0.0) + inv_weight[lbl]

            if not scores:
                continue

            best_lbl = max(scores.items(), key=lambda kv: kv[1])[0]
            old_lbl = int(asn[u])
            if best_lbl != old_lbl:
                if old_lbl != 0:
                    cluster_size[old_lbl] = max(1.0, cluster_size[old_lbl] - 1.0)
                asn[u] = best_lbl
                cluster_size[best_lbl] += 1.0
                changed += 1

        labeled = int(np.count_nonzero(asn))
        print(
            f"      LPA iter {it}/{iterations}: changed={changed:,} | "
            f"labeled={labeled:,}/{connected.size:,} ({time.time() - t_it:.2f}s)"
        )
        if it >= 3 and changed < max(50, connected.size // 500):
            break

    return asn


def compact_asn_labels(asn: np.ndarray) -> tuple[np.ndarray, int]:
    unique_as = sorted(int(x) for x in np.unique(asn) if x != 0)
    remap = {old: new for new, old in enumerate(unique_as, start=1)}
    remap_arr = np.zeros(int(asn.max()) + 1, dtype=np.uint16)
    for old, new in remap.items():
        remap_arr[old] = new
    return remap_arr[asn], len(unique_as)