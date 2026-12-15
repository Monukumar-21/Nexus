#pragma once

#include <cstddef>
#include <cstdint>
#include <filesystem>
#include <string>
#include <vector>

namespace nexus {

struct SearchResult {
    bool found = false;
    int32_t hops = -1;
    std::vector<uint32_t> path;
    uint64_t visited_nodes = 0;
    uint64_t expanded_nodes = 0;
    uint64_t examined_edges = 0;
    double elapsed_us = 0.0;
    std::string algorithm;
    std::string status;  // "FOUND", "NOT_FOUND", "BUDGET_EXCEEDED"
    bool verified = false;
};

template <typename T>
class MappedFile {
public:
    MappedFile() = default;
    ~MappedFile();

    MappedFile(const MappedFile&) = delete;
    MappedFile& operator=(const MappedFile&) = delete;

    MappedFile(MappedFile&& other) noexcept;
    MappedFile& operator=(MappedFile&& other) noexcept;

    void open(const std::filesystem::path& path);
    void close() noexcept;

    const T* data() const noexcept { return static_cast<const T*>(ptr_); }
    size_t count() const noexcept { return count_; }
    size_t bytes() const noexcept { return byte_size_; }
    bool is_open() const noexcept { return ptr_ != nullptr || byte_size_ == 0; }

private:
    void* ptr_ = nullptr;
    size_t byte_size_ = 0;
    size_t count_ = 0;
};

class CSRGraphEngine {
public:
    explicit CSRGraphEngine(const std::filesystem::path& compiled_graph_dir,
                            bool validate_edges = true);

    uint32_t num_nodes() const noexcept { return num_nodes_; }
    uint64_t num_edges() const noexcept { return num_edges_; }
    size_t mapped_bytes() const noexcept;

    uint64_t out_degree(uint32_t node_id) const;
    uint64_t in_degree(uint32_t node_id) const;
    std::vector<uint32_t> out_neighbors(uint32_t node_id) const;
    std::vector<uint32_t> in_neighbors(uint32_t node_id) const;

    bool has_edge(uint32_t u, uint32_t v) const;
    bool verify_path(const std::vector<uint32_t>& path,
                     uint32_t expected_start,
                     uint32_t expected_target) const;

    SearchResult bfs(uint32_t start,
                     uint32_t target,
                     uint32_t max_depth = 64,
                     uint64_t max_visited = 0) const;

    SearchResult bidirectional_bfs(uint32_t start,
                                   uint32_t target,
                                   uint32_t max_depth = 64,
                                   uint64_t max_visited = 0) const;

private:
    struct Workspace {
        uint32_t epoch = 0;
        std::vector<uint32_t> seen_fwd;
        std::vector<uint32_t> seen_rev;
        std::vector<uint32_t> parent_fwd;
        std::vector<uint32_t> parent_rev;
        std::vector<uint32_t> front_fwd;
        std::vector<uint32_t> front_rev;
        std::vector<uint32_t> next_front;

        void init(uint32_t n);
        uint32_t next_epoch();
    };

    Workspace& get_workspace() const;
    void validate_node(uint32_t node_id) const;
    std::vector<uint32_t> reconstruct_single(const Workspace& ws,
                                             uint32_t start,
                                             uint32_t target) const;
    std::vector<uint32_t> reconstruct_bidir(const Workspace& ws,
                                            uint32_t start,
                                            uint32_t target,
                                            uint32_t meet_u,
                                            uint32_t meet_v) const;

    MappedFile<uint64_t> fwd_offsets_;
    MappedFile<uint32_t> fwd_edges_;
    MappedFile<uint64_t> rev_offsets_;
    MappedFile<uint32_t> rev_edges_;

    uint32_t num_nodes_ = 0;
    uint64_t num_edges_ = 0;
    uint64_t instance_id_ = 0;
};

}  // namespace nexus