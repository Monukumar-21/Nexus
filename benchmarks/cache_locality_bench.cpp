#include <chrono>
#include <cstdint>
#include <fstream>
#include <iostream>
#include <queue>
#include <random>
#include <string>
#include <vector>

#include "graph_engine.hpp"

using Clock = std::chrono::steady_clock;

int main(int argc, char** argv) {
    if (argc < 3) {
        std::cerr << "Usage: cache_locality_bench <compiled_graph_dir> <csr|adjlist> [num_queries]\n";
        return 1;
    }

    const std::string graph_dir = argv[1];
    const std::string mode = argv[2];
    const int num_queries = (argc >= 4) ? std::stoi(argv[3]) : 500;

    nexus::CSRGraphEngine csr(graph_dir, false);
    const uint32_t n = csr.num_nodes();

    // Deterministic query pairs with active out-degree
    std::vector<uint32_t> active;
    active.reserve(n);
    for (uint32_t i = 0; i < n; ++i) {
        if (csr.out_degree(i) >= 8) active.push_back(i);
    }

    std::mt19937 rng(42);
    std::uniform_int_distribution<size_t> dist(0, active.size() - 1);
    std::vector<std::pair<uint32_t, uint32_t>> queries;
    queries.reserve(num_queries);
    for (int i = 0; i < num_queries; ++i) {
        queries.emplace_back(active[dist(rng)], active[dist(rng)]);
    }

    if (mode == "csr") {
        // Warmup
        for (int i = 0; i < 20; ++i) {
            csr.bfs(queries[i].first, queries[i].second);
        }

        uint64_t total_edges = 0;
        int found = 0;
        auto t0 = Clock::now();
        for (const auto& [s, t] : queries) {
            auto r = csr.bfs(s, t);
            total_edges += r.examined_edges;
            if (r.found) ++found;
        }
        double ms = std::chrono::duration<double, std::milli>(Clock::now() - t0).count();
        std::cout << "[CSR mmap] queries=" << num_queries << " found=" << found
                  << " edges_scanned=" << total_edges
                  << " total_ms=" << ms << " avg_us=" << (ms * 1000.0 / num_queries) << "\n";
        return 0;
    }

    if (mode == "adjlist") {
        // Build fragmented heap-allocated std::vector<std::vector<uint32_t>>
        std::vector<std::vector<uint32_t>> adj(n);
        for (uint32_t u = 0; u < n; ++u) {
            adj[u] = csr.out_neighbors(u);
        }

        std::vector<uint32_t> seen(n, 0);
        uint32_t epoch = 0;
        std::vector<uint32_t> q;
        q.reserve(16384);

        auto run_bfs = [&](uint32_t start, uint32_t target) -> std::pair<bool, uint64_t> {
            if (start == target) return {true, 0};
            ++epoch;
            q.clear();
            seen[start] = epoch;
            q.push_back(start);
            uint64_t edges = 0;
            size_t head = 0;
            while (head < q.size()) {
                uint32_t u = q[head++];
                const auto& nbrs = adj[u];
                for (uint32_t v : nbrs) {
                    ++edges;
                    if (seen[v] != epoch) {
                        if (v == target) return {true, edges};
                        seen[v] = epoch;
                        q.push_back(v);
                    }
                }
            }
            return {false, edges};
        };

        // Warmup
        for (int i = 0; i < 20; ++i) {
            run_bfs(queries[i].first, queries[i].second);
        }

        uint64_t total_edges = 0;
        int found = 0;
        auto t0 = Clock::now();
        for (const auto& [s, t] : queries) {
            auto [ok, e] = run_bfs(s, t);
            total_edges += e;
            if (ok) ++found;
        }
        double ms = std::chrono::duration<double, std::milli>(Clock::now() - t0).count();
        std::cout << "[Heap AdjList] queries=" << num_queries << " found=" << found
                  << " edges_scanned=" << total_edges
                  << " total_ms=" << ms << " avg_us=" << (ms * 1000.0 / num_queries) << "\n";
        return 0;
    }

    std::cerr << "Unknown mode: " << mode << "\n";
    return 1;
}