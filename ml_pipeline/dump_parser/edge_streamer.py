import struct
import time
from pathlib import Path

import numpy as np

from .sql_stream import PAGELINK_NS0_RE, gz_lib


def stream_edges_to_binary(
    pagelinks_gz: Path,
    wiki_to_dense: dict[int, int],
    lt_to_dense: dict[int, int],
    tmp_edges_path: Path,
    num_nodes: int,
    max_edges: int | None,
) -> tuple[int, np.ndarray, np.ndarray]:
    """
    Stream pagelinks.sql.gz without assuming pl_from ordering.
    Matches only pl_from_namespace == 0 directly in C regex.
    """
    t0 = time.time()
    last_log = t0
    print(f"[4/5] Streaming {pagelinks_gz.name} -> {tmp_edges_path.name} ...")

    fwd_deg = np.zeros(num_nodes, dtype=np.uint64)
    rev_deg = np.zeros(num_nodes, dtype=np.uint64)

    get_u = wiki_to_dense.get
    get_v = lt_to_dense.get
    pack_edge = struct.Struct("<II").pack
    flush_bytes = 8 * 1024 * 1024

    edge_count = 0
    lines_read = 0
    buf = bytearray()
    in_insert = False
    reached_cap = False

    with (
        gz_lib.open(pagelinks_gz, "rt", encoding="utf-8", errors="replace") as f_in,
        open(tmp_edges_path, "wb") as f_out,
    ):
        for line in f_in:
            lines_read += 1
            if not in_insert:
                if not line.startswith("INSERT INTO"):
                    continue
                in_insert = True

            for u_str, lt_str in PAGELINK_NS0_RE.findall(line):
                u = get_u(int(u_str))
                if u is None:
                    continue
                v = get_v(int(lt_str))
                if v is None or u == v:
                    continue

                buf.extend(pack_edge(u, v))
                fwd_deg[u] += 1
                rev_deg[v] += 1
                edge_count += 1

                if len(buf) >= flush_bytes:
                    f_out.write(buf)
                    buf.clear()

                if max_edges is not None and edge_count >= max_edges:
                    reached_cap = True
                    break

            if reached_cap:
                break
            if line.endswith(";\n") or line.rstrip().endswith(";"):
                in_insert = False

            now = time.time()
            if now - last_log >= 3.0:
                print(
                    f"\r      Lines: {lines_read:,} | Valid edges: {edge_count:,}",
                    end="",
                    flush=True,
                )
                last_log = now

        if buf:
            f_out.write(buf)
            buf.clear()

    print(
        f"\r      Valid directed edges: {edge_count:,} ({time.time() - t0:.1f}s)          "
    )
    return edge_count, fwd_deg, rev_deg