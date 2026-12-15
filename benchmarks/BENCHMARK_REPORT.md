# Benchmark Report

- **Graph:** 500,000 nodes, 41,524,434 directed edges, 48 Autonomous Systems
- **Environment:** Python 3.12.3, Linux x86_64
- **Verification:** 200/200 exact hop matches (Bi-BFS vs. BFS), 200/200 edge-verified paths

## Storage and Load Time

| Representation | Load / Build Time | Size / RSS Footprint | Relative Size |
| :--- | :---: | :---: | :---: |
| C++ `mmap` CSR (`MADV_RANDOM`) | 207.43 ms | 324.44 MB on disk (7.76 MB cold RSS) | 1.0x |
| Python `dict[int, list[int]]` | 3343.8 ms | 1624.02 MB RSS | 5.0x |

## Traversal and Routing Latency (200 Cross-AS Queries)

| Engine | p50 | p95 | p99 | Mean Visited | Notes |
| :--- | :---: | :---: | :---: | :---: | :--- |
| Python `dict` BFS (35 sample) | 95,133.1 us | 1,129,882.2 us | 1,623,997.9 us | - | Managed heap objects |
| C++ BFS (`mmap` CSR) | 6,930.1 us | 55,270.6 us | 200,610.2 us | 194,713 | Single-frontier baseline |
| C++ Bi-BFS (`mmap` CSR) | 43.8 us | 141.5 us | 226.2 us | 2,565 | 75.9x fewer nodes, 158x vs C++ BFS, 2,173x vs Python |
| BGP + OSPF Router (Python) | 52,892.0 us | 240,282.0 us | 348,305.0 us | 1,233 | Valley-free convergent: 198/200, avg stretch 1.41x |

## Multi-Threaded C++ Throughput (2,000 Chunked Queries)

| Threads | Throughput (QPS) | p99 Latency |
| :---: | :---: | :---: |
| 1 | 27,715 | 138.2 us |
| 2 | 42,170 | 172.7 us |
| 4 | 42,375 | 274.2 us |
| 8 | 31,206 | 609.3 us |
