import argparse
import platform
import random
import resource
import statistics
import sys
import time
from collections import deque
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from backend.bgp_router import BGPPolicyRouter, RoutingPolicy
from cpp_engine import nexus_engine


def read_rss_mb() -> float:
    try:
        with open("/proc/self/status", "r", encoding="utf-8") as f:
            for line in f:
                if line.startswith("VmRSS:"):
                    return int(line.split()[1]) / 1024.0
    except OSError:
        pass
    return resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024.0


def minor_faults() -> int:
    return resource.getrusage(resource.RUSAGE_SELF).ru_minflt


def pct(sorted_vals: list[float], p: float) -> float:
    if not sorted_vals:
        return 0.0
    idx = min(len(sorted_vals) - 1, int(round((p / 100.0) * (len(sorted_vals) - 1))))
    return sorted_vals[idx]


def py_dict_bfs(adj: dict[int, list[int]], start: int, target: int) -> tuple[int, int, float]:
    t0 = time.perf_counter()
    if start == target:
        return 0, 1, (time.perf_counter() - t0) * 1e6

    visited = {start}
    queue = deque([(start, 0)])
    while queue:
        u, d = queue.popleft()
        for v in adj.get(u, ()):
            if v == target:
                return d + 1, len(visited) + 1, (time.perf_counter() - t0) * 1e6
            if v not in visited:
                visited.add(v)
                queue.append((v, d + 1))
    return -1, len(visited), (time.perf_counter() - t0) * 1e6


def sample_cross_as_pairs(
    engine: nexus_engine.CSRGraphEngine,
    router: BGPPolicyRouter,
    out_deg: np.ndarray,
    in_deg: np.ndarray,
    count: int,
    seed: int,
) -> list[tuple[int, int]]:
    rng = random.Random(seed)
    starts = [int(i) for i in np.flatnonzero((out_deg >= 10) & (router.asn > 0))]
    targets = [int(i) for i in np.flatnonzero((in_deg >= 10) & (router.asn > 0))]

    pairs: list[tuple[int, int]] = []
    attempts = 0
    while len(pairs) < count and attempts < count * 25:
        attempts += 1
        s = rng.choice(starts)
        t = rng.choice(targets)
        if s == t or router.asn[s] == router.asn[t]:
            continue
        probe = engine.bidirectional_bfs(s, t)
        if probe.found and probe.hops >= 2:
            pairs.append((s, t))
    return pairs


def main() -> None:
    parser = argparse.ArgumentParser(description="Benchmark CSR storage, traversal, routing, and concurrency.")
    parser.add_argument("--graph-dir", type=Path, default=PROJECT_ROOT / "data" / "compiled_graph")
    parser.add_argument("--queries", type=int, default=200)
    parser.add_argument("--py-sample", type=int, default=35)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--report-out", type=Path, default=PROJECT_ROOT / "benchmarks" / "BENCHMARK_REPORT.md")
    args = parser.parse_args()

    rss_before = read_rss_mb()
    faults_before = minor_faults()

    t0 = time.perf_counter()
    engine = nexus_engine.CSRGraphEngine(str(args.graph_dir), False)
    mmap_init_ms = (time.perf_counter() - t0) * 1000.0
    cold_rss_mb = max(0.1, read_rss_mb() - rss_before)
    mmap_faults = minor_faults() - faults_before

    csr_files = ("fwd_offsets.bin", "fwd_edges.bin", "rev_offsets.bin", "rev_edges.bin")
    disk_csr_mb = sum((args.graph_dir / name).stat().st_size for name in csr_files) / (1024.0 * 1024.0)

    print(f"graph: {engine.num_nodes:,} nodes, {engine.num_edges:,} edges ({disk_csr_mb:.2f} MB CSR on disk)")
    print(f"mmap init: {mmap_init_ms:.2f} ms | cold RSS delta: +{cold_rss_mb:.2f} MB | minor faults: {mmap_faults:,}")

    router = BGPPolicyRouter(engine, args.graph_dir)
    fwd_off = np.fromfile(args.graph_dir / "fwd_offsets.bin", dtype=np.uint64)
    rev_off = np.fromfile(args.graph_dir / "rev_offsets.bin", dtype=np.uint64)
    out_deg = np.diff(fwd_off)
    in_deg = np.diff(rev_off)

    pairs = sample_cross_as_pairs(engine, router, out_deg, in_deg, args.queries, args.seed)
    print(f"sampled {len(pairs)} cross-AS pairs")

    for s, t in pairs[:15]:
        engine.bidirectional_bfs(s, t)

    bfs_us, bibfs_us, bgp_us = [], [], []
    bfs_vis, bibfs_vis, bgp_vis = [], [], []
    stretches: list[float] = []
    bgp_found = 0
    exact_matches = 0
    verified_paths = 0
    vf_policy = RoutingPolicy(valley_free=True, ttl=16)

    for s, t in pairs:
        r_bfs = engine.bfs(s, t)
        r_bi = engine.bidirectional_bfs(s, t)
        r_bgp = router.route(s, t, vf_policy, _compute_pre_outage=False)

        if r_bfs.found == r_bi.found and r_bfs.hops == r_bi.hops:
            exact_matches += 1
        if r_bi.verified:
            verified_paths += 1

        bfs_us.append(r_bfs.elapsed_us)
        bibfs_us.append(r_bi.elapsed_us)
        bfs_vis.append(r_bfs.visited_nodes)
        bibfs_vis.append(r_bi.visited_nodes)

        if r_bgp["found"]:
            bgp_found += 1
            bgp_us.append(r_bgp["elapsed_ms"] * 1000.0)
            bgp_vis.append(r_bgp["visited_nodes"])
            if r_bgp["stretch_factor"] is not None:
                stretches.append(r_bgp["stretch_factor"])

    bfs_us.sort()
    bibfs_us.sort()
    bgp_us.sort()

    batch_pairs = (pairs * 10)[:2000]
    thread_rows: list[tuple[int, float, float]] = []

    def run_chunk(chunk: list[tuple[int, int]]) -> list[float]:
        return [engine.bidirectional_bfs(s, t).elapsed_us for s, t in chunk]

    for workers in (1, 2, 4, 8):
        chunks = [batch_pairs[i::workers] for i in range(workers)]
        with ThreadPoolExecutor(max_workers=workers) as pool:
            list(pool.map(lambda c: engine.bidirectional_bfs(c[0][0], c[0][1]), chunks))
            t_start = time.perf_counter()
            nested = list(pool.map(run_chunk, chunks))
            wall_s = time.perf_counter() - t_start
        lat = sorted(x for sub in nested for x in sub)
        thread_rows.append((workers, len(batch_pairs) / max(1e-6, wall_s), pct(lat, 99)))

    rss_before_py = read_rss_mb()
    t_py0 = time.perf_counter()
    py_adj: dict[int, list[int]] = {}
    fwd_edges = np.fromfile(args.graph_dir / "fwd_edges.bin", dtype=np.uint32)
    for u in range(engine.num_nodes):
        s_idx, e_idx = int(fwd_off[u]), int(fwd_off[u + 1])
        if e_idx > s_idx:
            py_adj[u] = fwd_edges[s_idx:e_idx].tolist()
    py_build_ms = (time.perf_counter() - t_py0) * 1000.0
    py_mem_mb = max(1.0, read_rss_mb() - rss_before_py)

    py_bfs_us = sorted(py_dict_bfs(py_adj, s, t)[2] for s, t in pairs[: args.py_sample])

    size_ratio = py_mem_mb / max(0.1, disk_csr_mb)
    node_reduction = statistics.mean(bfs_vis) / max(1.0, statistics.mean(bibfs_vis))
    vs_cpp_bfs = pct(bfs_us, 50) / max(0.1, pct(bibfs_us, 50))
    vs_py_bfs = pct(py_bfs_us, 50) / max(0.1, pct(bibfs_us, 50))
    avg_stretch = statistics.mean(stretches) if stretches else 1.0

    thread_table = "\n".join(
        f"| {w} | {qps:,.0f} | {p99_u:,.1f} us |" for w, qps, p99_u in thread_rows
    )

    report = f"""# Benchmark Report

- **Graph:** {engine.num_nodes:,} nodes, {engine.num_edges:,} directed edges, {len(router.as_meta)} Autonomous Systems
- **Environment:** Python {platform.python_version()}, {platform.system()} {platform.machine()}
- **Verification:** {exact_matches}/{len(pairs)} exact hop matches (Bi-BFS vs. BFS), {verified_paths}/{len(pairs)} edge-verified paths

## Storage and Load Time

| Representation | Load / Build Time | Size / RSS Footprint | Relative Size |
| :--- | :---: | :---: | :---: |
| C++ `mmap` CSR (`MADV_RANDOM`) | {mmap_init_ms:.2f} ms | {disk_csr_mb:.2f} MB on disk ({cold_rss_mb:.2f} MB cold RSS) | 1.0x |
| Python `dict[int, list[int]]` | {py_build_ms:.1f} ms | {py_mem_mb:.2f} MB RSS | {size_ratio:.1f}x |

## Traversal and Routing Latency ({len(pairs)} Cross-AS Queries)

| Engine | p50 | p95 | p99 | Mean Visited | Notes |
| :--- | :---: | :---: | :---: | :---: | :--- |
| Python `dict` BFS ({args.py_sample} sample) | {pct(py_bfs_us, 50):,.1f} us | {pct(py_bfs_us, 95):,.1f} us | {pct(py_bfs_us, 99):,.1f} us | - | Managed heap objects |
| C++ BFS (`mmap` CSR) | {pct(bfs_us, 50):,.1f} us | {pct(bfs_us, 95):,.1f} us | {pct(bfs_us, 99):,.1f} us | {statistics.mean(bfs_vis):,.0f} | Single-frontier baseline |
| C++ Bi-BFS (`mmap` CSR) | {pct(bibfs_us, 50):,.1f} us | {pct(bibfs_us, 95):,.1f} us | {pct(bibfs_us, 99):,.1f} us | {statistics.mean(bibfs_vis):,.0f} | {node_reduction:.1f}x fewer nodes, {vs_cpp_bfs:.0f}x vs C++ BFS, {vs_py_bfs:,.0f}x vs Python |
| BGP + OSPF Router (Python) | {pct(bgp_us, 50):,.1f} us | {pct(bgp_us, 95):,.1f} us | {pct(bgp_us, 99):,.1f} us | {statistics.mean(bgp_vis):,.0f} | Valley-free convergent: {bgp_found}/{len(pairs)}, avg stretch {avg_stretch:.2f}x |

## Multi-Threaded C++ Throughput ({len(batch_pairs):,} Chunked Queries)

| Threads | Throughput (QPS) | p99 Latency |
| :---: | :---: | :---: |
{thread_table}
"""

    args.report_out.write_text(report, encoding="utf-8")
    print(f"wrote {args.report_out}")


if __name__ == "__main__":
    main()