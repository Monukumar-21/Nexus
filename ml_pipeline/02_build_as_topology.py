import argparse
import sys
import time
from pathlib import Path

_PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(_PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(_PROJECT_ROOT))

from ml_pipeline.storage.csr_io import load_csr_graph
from ml_pipeline.storage.title_db import load_article_titles
from ml_pipeline.topology.partitioning import (
    compact_asn_labels,
    run_balanced_lpa,
    select_dispersed_seeds,
)
from ml_pipeline.topology.peering import extract_peering_stats
from ml_pipeline.topology.serializer import build_as_metadata, save_topology_artifacts


def build_as_topology(graph_dir: Path, num_as: int, iterations: int) -> None:
    t0 = time.time()
    print(f"[1/4] Loading CSR arrays from {graph_dir} ...")
    graph = load_csr_graph(graph_dir)
    titles = load_article_titles(graph_dir / "titles.sqlite", graph.num_nodes)

    print(f"[2/4] Partitioning {graph.num_nodes:,} nodes into ~{num_as} Autonomous Systems ...")
    seeds = select_dispersed_seeds(num_as, graph)
    raw_asn = run_balanced_lpa(graph, seeds, iterations=iterations)
    asn, active_as_count = compact_asn_labels(raw_asn)

    print(
        f"[3/4] Extracting Inter-AS Peering & Gao-Rexford Economics ({active_as_count} active ASes) ..."
    )
    stats = extract_peering_stats(graph, asn, active_as_count)
    tier1_hubs, as_meta = build_as_metadata(graph, titles, asn, active_as_count, stats)

    print("[4/4] Saving asn.bin and as_topology.json ...")
    save_topology_artifacts(
        graph_dir=graph_dir,
        num_nodes=graph.num_nodes,
        asn=asn,
        active_as_count=active_as_count,
        stats=stats,
        tier1_hubs=tier1_hubs,
        as_meta=as_meta,
    )

    print(
        f"\nDone in {time.time() - t0:.1f}s! Active ASes: {active_as_count} | "
        f"Gao-Rexford Peering Links -> c2p: {stats.rel_counts['c2p']}, "
        f"p2p: {stats.rel_counts['p2p']}, p2c: {stats.rel_counts['p2c']}"
    )


def main() -> None:
    parser = argparse.ArgumentParser(description="Project Nexus Autonomous System Partitioner")
    parser.add_argument("--graph-dir", type=Path, default=Path("data/compiled_graph"))
    parser.add_argument("--num-as", type=int, default=32)
    parser.add_argument("--iterations", type=int, default=8)
    args = parser.parse_args()
    build_as_topology(args.graph_dir, args.num_as, args.iterations)


if __name__ == "__main__":
    main()