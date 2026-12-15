#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
GRAPH_DIR="${1:-$ROOT_DIR/data/compiled_graph}"
NUM_QUERIES="${2:-500}"
BIN_OUT="$ROOT_DIR/benchmarks/cache_locality_bench"

g++ -std=c++17 -O3 -march=native \
    -I"$ROOT_DIR/cpp_engine" \
    "$ROOT_DIR/cpp_engine/graph_engine.cpp" \
    "$ROOT_DIR/benchmarks/cache_locality_bench.cpp" \
    -o "$BIN_OUT"

if command -v perf >/dev/null 2>&1 && perf stat -e cycles true >/dev/null 2>&1; then
    for mode in csr adjlist; do
        echo "mode=$mode"
        perf stat -e cycles,instructions,cache-references,cache-misses,L1-dcache-loads,L1-dcache-load-misses,minor-faults \
            "$BIN_OUT" "$GRAPH_DIR" "$mode" "$NUM_QUERIES"
    done
else
    for mode in csr adjlist; do
        echo "mode=$mode"
        /usr/bin/time -f "wall=%es max_rss=%MKB minor_faults=%R major_faults=%F" \
            "$BIN_OUT" "$GRAPH_DIR" "$mode" "$NUM_QUERIES"
    done
fi