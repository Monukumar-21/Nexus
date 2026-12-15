from dataclasses import dataclass
from pathlib import Path
import time

import numpy as np


@dataclass(slots=True)
class CSRGraph:
    fwd_off: np.ndarray
    fwd_edges: np.ndarray
    rev_off: np.ndarray
    rev_edges: np.ndarray
    num_nodes: int
    out_deg: np.ndarray
    in_deg: np.ndarray
    total_deg: np.ndarray


def build_csr_files(
    tmp_edges_path: Path,
    out_dir: Path,
    num_nodes: int,
    edge_count: int,
    fwd_deg: np.ndarray,
    rev_deg: np.ndarray,
) -> None:
    t0 = time.time()
    print("[5/5] Compiling Forward & Reverse CSR binaries ...")
    if edge_count == 0:
        raise RuntimeError("0 edges found — skipping empty CSR write.")

    fwd_offsets = np.zeros(num_nodes + 1, dtype=np.uint64)
    rev_offsets = np.zeros(num_nodes + 1, dtype=np.uint64)
    np.cumsum(fwd_deg, out=fwd_offsets[1:])
    np.cumsum(rev_deg, out=rev_offsets[1:])

    fwd_offsets.tofile(out_dir / "fwd_offsets.bin")
    rev_offsets.tofile(out_dir / "rev_offsets.bin")

    # Fast vectorized path for dev/medium graphs (<= 30M edges, ~240 MB RAM)
    if edge_count <= 30_000_000:
        pairs = np.fromfile(tmp_edges_path, dtype=np.uint32).reshape(-1, 2)
        fwd_order = np.argsort(pairs[:, 0], kind="quicksort")
        pairs[fwd_order, 1].tofile(out_dir / "fwd_edges.bin")
        del fwd_order

        rev_order = np.argsort(pairs[:, 1], kind="quicksort")
        pairs[rev_order, 0].tofile(out_dir / "rev_edges.bin")
        del rev_order, pairs
    else:
        # Streaming out-of-core fallback for full Wikipedia dump
        fwd_edges = np.memmap(
            out_dir / "fwd_edges.bin", dtype=np.uint32, mode="w+", shape=(edge_count,)
        )
        rev_edges = np.memmap(
            out_dir / "rev_edges.bin", dtype=np.uint32, mode="w+", shape=(edge_count,)
        )
        fwd_cursor = fwd_offsets[:-1].copy()
        rev_cursor = rev_offsets[:-1].copy()

        chunk_edges = 2_000_000
        with open(tmp_edges_path, "rb") as f:
            while True:
                chunk = np.fromfile(f, dtype=np.uint32, count=chunk_edges * 2)
                if chunk.size == 0:
                    break
                for u, v in chunk.reshape(-1, 2).tolist():
                    fwd_edges[fwd_cursor[u]] = v
                    fwd_cursor[u] += 1
                    rev_edges[rev_cursor[v]] = u
                    rev_cursor[v] += 1

        fwd_edges.flush()
        rev_edges.flush()
        del fwd_edges, rev_edges

    tmp_edges_path.unlink(missing_ok=True)
    print(f"      CSR binaries saved to {out_dir} ({time.time() - t0:.1f}s)")


def load_csr_graph(graph_dir: Path) -> CSRGraph:
    fwd_off = np.fromfile(graph_dir / "fwd_offsets.bin", dtype=np.uint64)
    fwd_edges = np.fromfile(graph_dir / "fwd_edges.bin", dtype=np.uint32)
    rev_off = np.fromfile(graph_dir / "rev_offsets.bin", dtype=np.uint64)
    rev_edges = np.fromfile(graph_dir / "rev_edges.bin", dtype=np.uint32)

    num_nodes = len(fwd_off) - 1
    out_deg = np.diff(fwd_off)
    in_deg = np.diff(rev_off)
    total_deg = out_deg + in_deg

    return CSRGraph(
        fwd_off=fwd_off,
        fwd_edges=fwd_edges,
        rev_off=rev_off,
        rev_edges=rev_edges,
        num_nodes=num_nodes,
        out_deg=out_deg,
        in_deg=in_deg,
        total_deg=total_deg,
    )