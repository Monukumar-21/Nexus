#include <iostream>
#include <string>

#include "graph_engine.hpp"

int main(int argc, char** argv) {
    if (argc < 4) {
        std::cerr << "Usage: nexus_cli <compiled_graph_dir> <start_id> <target_id>\n";
        return 1;
    }

    try {
        nexus::CSRGraphEngine engine(argv[1], true);
        uint32_t start = static_cast<uint32_t>(std::stoul(argv[2]));
        uint32_t target = static_cast<uint32_t>(std::stoul(argv[3]));

        std::cout << "Loaded CSR graph: " << engine.num_nodes() << " nodes, "
                  << engine.num_edges() << " edges ("
                  << (engine.mapped_bytes() / (1024.0 * 1024.0)) << " MB mmap)\n\n";

        auto r_bfs = engine.bfs(start, target);
        auto r_bi = engine.bidirectional_bfs(start, target);

        auto print = [](const nexus::SearchResult& r) {
            std::cout << "[" << r.algorithm << "] status=" << r.status
                      << " hops=" << r.hops
                      << " visited=" << r.visited_nodes
                      << " expanded=" << r.expanded_nodes
                      << " edges=" << r.examined_edges
                      << " time=" << r.elapsed_us << " us"
                      << " verified=" << (r.verified ? "true" : "false") << "\n";
            if (r.found) {
                std::cout << "  path: ";
                for (size_t i = 0; i < r.path.size(); ++i) {
                    if (i) std::cout << " -> ";
                    std::cout << r.path[i];
                }
                std::cout << "\n";
            }
        };

        print(r_bfs);
        print(r_bi);

        if (r_bfs.found != r_bi.found || r_bfs.hops != r_bi.hops) {
            std::cerr << "ERROR: Exactness mismatch between BFS and Bidirectional BFS!\n";
            return 2;
        }
        return 0;
    } catch (const std::exception& ex) {
        std::cerr << "Fatal error: " << ex.what() << "\n";
        return 1;
    }
}