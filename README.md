---
title: Project Nexus
sdk: gradio
sdk_version: 6.33.0
python_version: "3.12"
app_file: app.py
---

# Nexus

A Wikipedia hyperlink routing simulator and memory-mapped graph engine built in C++17 and Python.

Nexus compiles raw Wikipedia SQL dumps into a Compressed Sparse Row (CSR) binary graph, partitions articles into Autonomous Systems (ASes) via community detection, and compares exact Bidirectional BFS against a hierarchical Gao-Rexford BGP + OSPF policy router with interactive link-cut failover.

**Live Demo:** `https://monusharma21-project-nexus.hf.space`

## Architecture

```mermaid
flowchart LR
    A[Wikipedia SQL Dumps] --> B[01_parse_dumps.py]
    B --> C[(CSR Binaries + titles.sqlite)]
    C --> D[02_build_as_topology.py]
    D --> E[(asn.bin + as_topology.json)]
    C --> F[C++17 CSRGraphEngine]
    E --> G[BGPPolicyRouter]
    F --> H[FastAPI + LRU FIB Cache]
    G --> H
    H --> I[HTML5 Canvas Frontend]

```

### Components

* **Dump Compiler (`ml_pipeline/01_parse_dumps.py`):** Streams `page`, `redirect`, `linktarget`, and `pagelinks` `.sql.gz` dumps (`isal.igzip`), resolves redirect chains, filters to namespace `0`, and emits forward/reverse CSR binaries (`uint64` offsets, `uint32` edges) alongside a SQLite title/alias index.
* **AS Partitioner (`ml_pipeline/02_build_as_topology.py`):** Runs hub-seeded, size-damped Label Propagation over the CSR graph to partition articles into balanced Autonomous Systems, extracts the Inter-AS peering graph, flags ASBRs and Tier-1 hubs, and classifies peering edges under the Gao-Rexford commercial model (`c2p`, `p2p`, `p2c`).
* **C++17 Graph Engine (`cpp_engine/`):** Memory-maps CSR files (`mmap`, `MAP_SHARED`, `MADV_RANDOM`) via RAII wrappers, validates offset monotonicity on load, and exposes level-synchronous Bidirectional BFS and Standard BFS to Python through `pybind11`. Uses `thread_local` workspaces with $O(1)$ epoch-stamped visited resets and edge-by-edge path verification (`verify_path`).
* **BGP + OSPF Policy Router (`backend/bgp_router.py`):** Computes loop-free candidate `AS_PATH`s (RIB) enforcing Gao-Rexford Valley-Free constraints (`c2p* -> p2p? -> p2c*`), `LOCAL_PREF`, and transit filtering, then stitches article-level hops inside each AS via weighted OSPF Dijkstra with IP `TTL` limits and automatic RIB failover on link cuts or router failures.
* **API & Frontend (`backend/app.py`, `frontend/index.html`):** FastAPI server with a thread-safe bounded LRU FIB route cache, on-demand Wikipedia REST API summary lookup, shareable URL state, and a zero-dependency HTML5 Canvas visualizer supporting wavefront animation and live outage injection.

## Benchmarks

Measured on a **500,000-article, 41,524,434-edge** compiled Wikipedia snapshot partitioned into **48 Autonomous Systems** (WSL2 Ubuntu, g++ 13.3 `-O3 -march=native`, Python 3.12).

* **Correctness:** `200/200` (100%) exact hop agreement between Bidirectional BFS and Standard BFS; `200/200` paths verified against `fwd_edges.bin`; `6/6` tests passing in `pytest`.

### Storage and Load Time

| Representation | Load / Build Time | Size / RSS Footprint | Relative Size |
| --- | --- | --- | --- |
| C++ `mmap` CSR (`MADV_RANDOM`) | 207.33 ms | 324.44 MB on disk (7.76 MB cold RSS) | 1.0x |
| Python `dict[int, list[int]]` | 3,681.1 ms | 1,634.75 MB RSS | 5.0x |

*Note: `mmap` only maps virtual address space at startup; pages fault into RAM on demand, which accounts for the 7.76 MB initial RSS versus the 324.44 MB on-disk binary.*

### Traversal and Policy Routing (200 Cross-AS Queries)

| Engine | p50 | p95 | p99 | Mean Visited | Notes |
| --- | --- | --- | --- | --- | --- |
| Python `dict` BFS (35 sample) | 106,860.6 us | 1,317,124.9 us | 1,653,297.5 us | - | Managed heap objects |
| C++ BFS (`mmap` CSR) | 7,042.1 us | 50,962.2 us | 270,045.3 us | 194,713 | Single-frontier baseline |
| C++ Bi-BFS (`mmap` CSR) | 42.6 us | 133.3 us | 170.6 us | 2,565 | 75.9x fewer nodes, 165x vs C++ BFS, 2,510x vs Python |
| BGP + OSPF Router (Python) | 54,714.0 us | 249,165.0 us | 364,299.0 us | 1,233 | Valley-free convergent: 198/200 (99%), avg stretch 1.41x |

### Multi-Threaded C++ Throughput (2,000 Chunked Queries)

| Threads | Throughput (QPS) | p99 Latency |
| --- | --- | --- |
| 1 | 20,754 | 174.1 us |
| 2 | 17,931 | 242.9 us |
| 4 | 24,866 | 1,655.4 us |
| 8 | 19,622 | 5,781.8 us |

*Throughput peaks at 4 threads (physical core count) before saturating DRAM bandwidth and Python/C++ boundary overhead on sub-50 us calls.*

## Repository Layout

```text
Nexus/
├── backend/
│   ├── app.py                     # FastAPI server, LRU FIB cache, Wikipedia REST proxy
│   └── bgp_router.py              # Gao-Rexford BGP RIB + OSPF Dijkstra + outage failover
├── benchmarks/
│   ├── bench_cache_misses.sh      # C++ CSR vs heap adjacency-list telemetry
│   ├── bench_memory_and_latency.py
│   └── cache_locality_bench.cpp
├── cpp_engine/
│   ├── bindings.cpp               # pybind11 module (nexus_engine)
│   ├── cli_test.cpp               # Standalone C++ verification binary
│   ├── graph_engine.cpp
│   └── graph_engine.hpp
├── frontend/
│   └── index.html                 # HTML5 Canvas UI (AS topology, spreading, outage controls)
├── ml_pipeline/
│   ├── 01_parse_dumps.py          # Streaming Wikipedia SQL dump -> CSR compiler
│   └── 02_build_as_topology.py    # LPA AS partitioner + Gao-Rexford classification
├── tests/
│   └── test_engine.py             # Correctness, policy, outage, TTL, and LRU tests
├── CMakeLists.txt
├── Dockerfile
├── pyproject.toml
└── requirements.txt

```

## Local Setup

### Prerequisites

* Linux or WSL2 with `g++` (C++17), `cmake >= 3.18`, and Python 3.12+
* Wikipedia SQL dumps (`page`, `redirect`, `linktarget`, `pagelinks`) placed in `data/raw_dumps/`, or a precompiled snapshot extracted into `data/compiled_graph/`

### Build and Run

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt isal pytest

# Compile C++17 engine and pybind11 extension
cmake -S . -B build -DCMAKE_BUILD_TYPE=Release
cmake --build build -j

# Build CSR binaries and AS topology (skip if using a precompiled snapshot)
python ml_pipeline/01_parse_dumps.py --max-articles 500000
python ml_pipeline/02_build_as_topology.py --num-as 48

# Verify and start server
pytest -v
uvicorn backend.app:app --reload

```

Open `http://127.0.0.1:8000`.

### Docker

```bash
docker build \
  --build-arg GRAPH_TAR_URL="[https://github.com/](https://github.com/)Monukumar-21/Nexus/releases/download/v1.0-data/nexus-500k-graph.tar.gz" \
  -t nexus .

docker run -p 7860:7860 nexus

```

