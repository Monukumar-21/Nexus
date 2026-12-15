import argparse
import sys
from pathlib import Path

_PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(_PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(_PROJECT_ROOT))

from ml_pipeline.dump_parser.edge_streamer import stream_edges_to_binary
from ml_pipeline.dump_parser.entities import (
    parse_linktargets,
    parse_pages,
    parse_redirects,
)
from ml_pipeline.dump_parser.sql_stream import GZ_BACKEND
from ml_pipeline.storage.csr_io import build_csr_files
from ml_pipeline.storage.title_db import save_titles_sqlite


def main() -> None:
    parser = argparse.ArgumentParser(description="Project Nexus Wikipedia Dump -> CSR Compiler")
    parser.add_argument("--raw-dir", type=Path, default=Path("data/raw_dumps"))
    parser.add_argument("--out-dir", type=Path, default=Path("data/compiled_graph"))
    parser.add_argument("--prefix", type=str, default="enwiki-20261001")
    parser.add_argument("--max-articles", type=int, default=None)
    parser.add_argument(
        "--max-edges",
        type=int,
        default=None,
        help="Optional cap on collected edges for a fast smoke test (e.g., 1000000).",
    )
    args = parser.parse_args()

    print(f"Decompression backend: {GZ_BACKEND}")
    args.out_dir.mkdir(parents=True, exist_ok=True)

    page_gz = args.raw_dir / f"{args.prefix}-page.sql.gz"
    redirect_gz = args.raw_dir / f"{args.prefix}-redirect.sql.gz"
    linktarget_gz = args.raw_dir / f"{args.prefix}-linktarget.sql.gz"
    pagelinks_gz = args.raw_dir / f"{args.prefix}-pagelinks.sql.gz"

    for p in (page_gz, redirect_gz, linktarget_gz, pagelinks_gz):
        if not p.exists():
            raise FileNotFoundError(f"Missing required dump file: {p}")

    (
        wiki_to_dense,
        title_to_dense,
        dense_to_title,
        redirect_id_to_title,
        max_wiki_id,
    ) = parse_pages(page_gz, args.max_articles)

    alias_to_dense = parse_redirects(
        redirect_gz, title_to_dense, redirect_id_to_title, max_wiki_id
    )
    del redirect_id_to_title

    lt_to_dense = parse_linktargets(linktarget_gz, title_to_dense, alias_to_dense)
    save_titles_sqlite(args.out_dir / "titles.sqlite", dense_to_title, alias_to_dense)

    num_nodes = len(dense_to_title)
    del title_to_dense, alias_to_dense, dense_to_title

    tmp_edges = args.out_dir / "edges_tmp.bin"
    edge_count, fwd_deg, rev_deg = stream_edges_to_binary(
        pagelinks_gz, wiki_to_dense, lt_to_dense, tmp_edges, num_nodes, args.max_edges
    )
    del wiki_to_dense, lt_to_dense

    build_csr_files(tmp_edges, args.out_dir, num_nodes, edge_count, fwd_deg, rev_deg)
    print(f"\nDone! Graph ready: {num_nodes:,} nodes, {edge_count:,} directed edges.")


if __name__ == "__main__":
    main()