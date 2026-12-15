#include "graph_engine.hpp"

#include <algorithm>
#include <atomic>
#include <cerrno>
#include <chrono>
#include <cstring>
#include <limits>
#include <stdexcept>
#include <utility>

#include <fcntl.h>
#include <sys/mman.h>
#include <sys/stat.h>
#include <unistd.h>

namespace nexus {

namespace {
constexpr uint32_t INVALID_NODE = std::numeric_limits<uint32_t>::max();
using Clock = std::chrono::steady_clock;
std::atomic<uint64_t> g_next_engine_id{1};

double elapsed_microseconds(Clock::time_point t0) {
    return std::chrono::duration<double, std::micro>(Clock::now() - t0).count();
}
}  // namespace

// -------------------- MappedFile<T> --------------------

template <typename T>
MappedFile<T>::~MappedFile() {
    close();
}

template <typename T>
MappedFile<T>::MappedFile(MappedFile&& other) noexcept
    : ptr_(other.ptr_), byte_size_(other.byte_size_), count_(other.count_) {
    other.ptr_ = nullptr;
    other.byte_size_ = 0;
    other.count_ = 0;
}

template <typename T>
MappedFile<T>& MappedFile<T>::operator=(MappedFile&& other) noexcept {
    if (this != &other) {
        close();
        ptr_ = other.ptr_;
        byte_size_ = other.byte_size_;
        count_ = other.count_;
        other.ptr_ = nullptr;
        other.byte_size_ = 0;
        other.count_ = 0;
    }
    return *this;
}

template <typename T>
void MappedFile<T>::open(const std::filesystem::path& path) {
    close();

    int fd = ::open(path.c_str(), O_RDONLY);
    if (fd < 0) {
        throw std::runtime_error("Failed to open " + path.string() + ": " +
                                 std::strerror(errno));
    }

    struct stat st {};
    if (::fstat(fd, &st) != 0) {
        int err = errno;
        ::close(fd);
        throw std::runtime_error("fstat failed for " + path.string() + ": " +
                                 std::strerror(err));
    }

    if (st.st_size < 0) {
        ::close(fd);
        throw std::runtime_error("Invalid negative file size for " + path.string());
    }

    size_t fsize = static_cast<size_t>(st.st_size);
    if (fsize % sizeof(T) != 0) {
        ::close(fd);
        throw std::runtime_error("File size of " + path.string() +
                                 " is not a multiple of element size (" +
                                 std::to_string(sizeof(T)) + " bytes)");
    }

    if (fsize == 0) {
        ::close(fd);
        ptr_ = nullptr;
        byte_size_ = 0;
        count_ = 0;
        return;
    }

    void* mapped = ::mmap(nullptr, fsize, PROT_READ, MAP_SHARED, fd, 0);
    int mmap_err = errno;
    ::close(fd);

    if (mapped == MAP_FAILED) {
        throw std::runtime_error("mmap failed for " + path.string() + ": " +
                                 std::strerror(mmap_err));
    }

    ::madvise(mapped, fsize, MADV_RANDOM);

    ptr_ = mapped;
    byte_size_ = fsize;
    count_ = fsize / sizeof(T);
}

template <typename T>
void MappedFile<T>::close() noexcept {
    if (ptr_ != nullptr && byte_size_ > 0) {
        ::munmap(ptr_, byte_size_);
    }
    ptr_ = nullptr;
    byte_size_ = 0;
    count_ = 0;
}

template class MappedFile<uint64_t>;
template class MappedFile<uint32_t>;

// -------------------- Lock-Free Thread-Local Workspace --------------------

void CSRGraphEngine::Workspace::init(uint32_t n) {
    epoch = 0;
    seen_fwd.assign(n, 0);
    seen_rev.assign(n, 0);
    parent_fwd.assign(n, INVALID_NODE);
    parent_rev.assign(n, INVALID_NODE);
    front_fwd.reserve(1024);
    front_rev.reserve(1024);
    next_front.reserve(1024);
}

uint32_t CSRGraphEngine::Workspace::next_epoch() {
    ++epoch;
    if (epoch == 0) {
        std::fill(seen_fwd.begin(), seen_fwd.end(), 0);
        std::fill(seen_rev.begin(), seen_rev.end(), 0);
        epoch = 1;
    }
    return epoch;
}

CSRGraphEngine::Workspace& CSRGraphEngine::get_workspace() const {
    thread_local uint64_t owner_id = 0;
    thread_local Workspace ws;
    if (owner_id != instance_id_ || ws.seen_fwd.size() != num_nodes_) {
        ws.init(num_nodes_);
        owner_id = instance_id_;
    }
    return ws;
}

// -------------------- CSRGraphEngine --------------------

CSRGraphEngine::CSRGraphEngine(const std::filesystem::path& compiled_graph_dir,
                               bool validate_edges)
    : instance_id_(g_next_engine_id.fetch_add(1, std::memory_order_relaxed)) {
    if (!std::filesystem::exists(compiled_graph_dir)) {
        throw std::runtime_error("Compiled graph directory does not exist: " +
                                 compiled_graph_dir.string());
    }

    fwd_offsets_.open(compiled_graph_dir / "fwd_offsets.bin");
    fwd_edges_.open(compiled_graph_dir / "fwd_edges.bin");
    rev_offsets_.open(compiled_graph_dir / "rev_offsets.bin");
    rev_edges_.open(compiled_graph_dir / "rev_edges.bin");

    if (fwd_offsets_.count() < 2 || rev_offsets_.count() < 2) {
        throw std::runtime_error("CSR offsets files are empty or corrupted.");
    }
    if (fwd_offsets_.count() != rev_offsets_.count()) {
        throw std::runtime_error("Forward and reverse offset counts do not match.");
    }

    const uint64_t raw_nodes = fwd_offsets_.count() - 1;
    if (raw_nodes >= INVALID_NODE) {
        throw std::runtime_error("Node count exceeds uint32_t addressable limit.");
    }
    num_nodes_ = static_cast<uint32_t>(raw_nodes);

    if (fwd_edges_.count() != rev_edges_.count()) {
        throw std::runtime_error("Forward and reverse edge counts do not match.");
    }
    num_edges_ = fwd_edges_.count();

    const uint64_t* f_off = fwd_offsets_.data();
    const uint64_t* r_off = rev_offsets_.data();

    if (f_off[0] != 0 || r_off[0] != 0) {
        throw std::runtime_error("CSR offsets must start at 0.");
    }
    if (f_off[num_nodes_] != num_edges_ || r_off[num_nodes_] != num_edges_) {
        throw std::runtime_error("Final CSR offset does not match edges binary length.");
    }

    for (uint32_t i = 0; i < num_nodes_; ++i) {
        if (f_off[i] > f_off[i + 1] || r_off[i] > r_off[i + 1]) {
            throw std::runtime_error("Non-monotonic CSR offsets detected at node " +
                                     std::to_string(i));
        }
    }

    if (validate_edges && num_edges_ > 0) {
        const uint32_t* f_e = fwd_edges_.data();
        const uint32_t* r_e = rev_edges_.data();
        for (uint64_t i = 0; i < num_edges_; ++i) {
            if (f_e[i] >= num_nodes_ || r_e[i] >= num_nodes_) {
                throw std::runtime_error("Out-of-bounds node ID in CSR edges at index " +
                                         std::to_string(i));
            }
        }
    }
}

size_t CSRGraphEngine::mapped_bytes() const noexcept {
    return fwd_offsets_.bytes() + fwd_edges_.bytes() +
           rev_offsets_.bytes() + rev_edges_.bytes();
}

void CSRGraphEngine::validate_node(uint32_t node_id) const {
    if (node_id >= num_nodes_) {
        throw std::out_of_range("Node ID " + std::to_string(node_id) +
                                " out of range [0, " + std::to_string(num_nodes_) + ")");
    }
}

uint64_t CSRGraphEngine::out_degree(uint32_t node_id) const {
    validate_node(node_id);
    const uint64_t* off = fwd_offsets_.data();
    return off[node_id + 1] - off[node_id];
}

uint64_t CSRGraphEngine::in_degree(uint32_t node_id) const {
    validate_node(node_id);
    const uint64_t* off = rev_offsets_.data();
    return off[node_id + 1] - off[node_id];
}

std::vector<uint32_t> CSRGraphEngine::out_neighbors(uint32_t node_id) const {
    validate_node(node_id);
    const uint64_t* off = fwd_offsets_.data();
    const uint32_t* edges = fwd_edges_.data();
    return std::vector<uint32_t>(edges + off[node_id], edges + off[node_id + 1]);
}

std::vector<uint32_t> CSRGraphEngine::in_neighbors(uint32_t node_id) const {
    validate_node(node_id);
    const uint64_t* off = rev_offsets_.data();
    const uint32_t* edges = rev_edges_.data();
    return std::vector<uint32_t>(edges + off[node_id], edges + off[node_id + 1]);
}

bool CSRGraphEngine::has_edge(uint32_t u, uint32_t v) const {
    if (u >= num_nodes_ || v >= num_nodes_ || num_edges_ == 0) {
        return false;
    }
    const uint64_t* off = fwd_offsets_.data();
    const uint32_t* edges = fwd_edges_.data();
    const uint64_t begin = off[u];
    const uint64_t end = off[u + 1];
    for (uint64_t i = begin; i < end; ++i) {
        if (edges[i] == v) {
            return true;
        }
    }
    return false;
}

bool CSRGraphEngine::verify_path(const std::vector<uint32_t>& path,
                                 uint32_t expected_start,
                                 uint32_t expected_target) const {
    if (path.empty()) return false;
    if (path.front() != expected_start || path.back() != expected_target) return false;
    if (expected_start >= num_nodes_ || expected_target >= num_nodes_) return false;
    for (size_t i = 0; i + 1 < path.size(); ++i) {
        if (!has_edge(path[i], path[i + 1])) {
            return false;
        }
    }
    return true;
}

std::vector<uint32_t> CSRGraphEngine::reconstruct_single(const Workspace& ws,
                                                         uint32_t start,
                                                         uint32_t target) const {
    std::vector<uint32_t> path;
    uint32_t curr = target;
    uint32_t guard = 0;
    while (curr != INVALID_NODE && guard <= num_nodes_) {
        path.push_back(curr);
        if (curr == start) break;
        curr = ws.parent_fwd[curr];
        ++guard;
    }
    std::reverse(path.begin(), path.end());
    return path;
}

std::vector<uint32_t> CSRGraphEngine::reconstruct_bidir(const Workspace& ws,
                                                        uint32_t start,
                                                        uint32_t target,
                                                        uint32_t meet_u,
                                                        uint32_t meet_v) const {
    std::vector<uint32_t> left;
    uint32_t curr = meet_u;
    uint32_t guard = 0;
    while (curr != INVALID_NODE && guard <= num_nodes_) {
        left.push_back(curr);
        if (curr == start) break;
        curr = ws.parent_fwd[curr];
        ++guard;
    }
    std::reverse(left.begin(), left.end());

    curr = meet_v;
    guard = 0;
    while (curr != INVALID_NODE && guard <= num_nodes_) {
        left.push_back(curr);
        if (curr == target) break;
        curr = ws.parent_rev[curr];
        ++guard;
    }
    return left;
}

// -------------------- Standard BFS (Lock-Free) --------------------

SearchResult CSRGraphEngine::bfs(uint32_t start,
                                 uint32_t target,
                                 uint32_t max_depth,
                                 uint64_t max_visited) const {
    validate_node(start);
    validate_node(target);

    const auto t0 = Clock::now();
    SearchResult res;
    res.algorithm = "bfs";

    if (start == target) {
        res.found = true;
        res.hops = 0;
        res.path = {start};
        res.visited_nodes = 1;
        res.status = "FOUND";
        res.verified = true;
        res.elapsed_us = elapsed_microseconds(t0);
        return res;
    }

    Workspace& ws = get_workspace();
    const uint32_t epoch = ws.next_epoch();

    const uint64_t* f_off = fwd_offsets_.data();
    const uint32_t* f_edges = fwd_edges_.data();

    ws.front_fwd.clear();
    ws.next_front.clear();

    ws.seen_fwd[start] = epoch;
    ws.parent_fwd[start] = INVALID_NODE;
    ws.front_fwd.push_back(start);
    res.visited_nodes = 1;

    uint32_t depth = 0;
    while (!ws.front_fwd.empty() && depth < max_depth) {
        ws.next_front.clear();

        for (uint32_t u : ws.front_fwd) {
            ++res.expanded_nodes;
            const uint64_t begin = f_off[u];
            const uint64_t end = f_off[u + 1];

            for (uint64_t i = begin; i < end; ++i) {
                ++res.examined_edges;
                const uint32_t v = f_edges[i];

                if (ws.seen_fwd[v] != epoch) {
                    ws.seen_fwd[v] = epoch;
                    ws.parent_fwd[v] = u;
                    ++res.visited_nodes;

                    if (v == target) {
                        res.found = true;
                        res.path = reconstruct_single(ws, start, target);
                        res.hops = static_cast<int32_t>(res.path.size()) - 1;
                        res.status = "FOUND";
                        res.verified = verify_path(res.path, start, target);
                        res.elapsed_us = elapsed_microseconds(t0);
                        return res;
                    }

                    if (max_visited > 0 && res.visited_nodes >= max_visited) {
                        res.status = "BUDGET_EXCEEDED";
                        res.elapsed_us = elapsed_microseconds(t0);
                        return res;
                    }
                    ws.next_front.push_back(v);
                }
            }
        }

        ws.front_fwd.swap(ws.next_front);
        ++depth;
    }

    res.status = (depth >= max_depth && !ws.front_fwd.empty()) ? "BUDGET_EXCEEDED" : "NOT_FOUND";
    res.elapsed_us = elapsed_microseconds(t0);
    return res;
}

// -------------------- Bidirectional BFS (Lock-Free) --------------------

SearchResult CSRGraphEngine::bidirectional_bfs(uint32_t start,
                                               uint32_t target,
                                               uint32_t max_depth,
                                               uint64_t max_visited) const {
    validate_node(start);
    validate_node(target);

    const auto t0 = Clock::now();
    SearchResult res;
    res.algorithm = "bidirectional_bfs";

    if (start == target) {
        res.found = true;
        res.hops = 0;
        res.path = {start};
        res.visited_nodes = 1;
        res.status = "FOUND";
        res.verified = true;
        res.elapsed_us = elapsed_microseconds(t0);
        return res;
    }

    Workspace& ws = get_workspace();
    const uint32_t epoch = ws.next_epoch();

    const uint64_t* f_off = fwd_offsets_.data();
    const uint32_t* f_edges = fwd_edges_.data();
    const uint64_t* r_off = rev_offsets_.data();
    const uint32_t* r_edges = rev_edges_.data();

    ws.front_fwd.clear();
    ws.front_rev.clear();
    ws.next_front.clear();

    ws.seen_fwd[start] = epoch;
    ws.parent_fwd[start] = INVALID_NODE;
    ws.front_fwd.push_back(start);

    ws.seen_rev[target] = epoch;
    ws.parent_rev[target] = INVALID_NODE;
    ws.front_rev.push_back(target);

    res.visited_nodes = 2;
    uint32_t total_depth = 0;

    while (!ws.front_fwd.empty() && !ws.front_rev.empty() && total_depth < max_depth) {
        ws.next_front.clear();

        const bool expand_forward = ws.front_fwd.size() <= ws.front_rev.size();

        if (expand_forward) {
            for (uint32_t u : ws.front_fwd) {
                ++res.expanded_nodes;
                const uint64_t begin = f_off[u];
                const uint64_t end = f_off[u + 1];

                for (uint64_t i = begin; i < end; ++i) {
                    ++res.examined_edges;
                    const uint32_t v = f_edges[i];

                    if (ws.seen_rev[v] == epoch) {
                        res.found = true;
                        res.path = reconstruct_bidir(ws, start, target, u, v);
                        res.hops = static_cast<int32_t>(res.path.size()) - 1;
                        res.status = "FOUND";
                        res.verified = verify_path(res.path, start, target);
                        res.elapsed_us = elapsed_microseconds(t0);
                        return res;
                    }

                    if (ws.seen_fwd[v] != epoch) {
                        ws.seen_fwd[v] = epoch;
                        ws.parent_fwd[v] = u;
                        ++res.visited_nodes;

                        if (max_visited > 0 && res.visited_nodes >= max_visited) {
                            res.status = "BUDGET_EXCEEDED";
                            res.elapsed_us = elapsed_microseconds(t0);
                            return res;
                        }
                        ws.next_front.push_back(v);
                    }
                }
            }
            ws.front_fwd.swap(ws.next_front);
        } else {
            for (uint32_t v : ws.front_rev) {
                ++res.expanded_nodes;
                const uint64_t begin = r_off[v];
                const uint64_t end = r_off[v + 1];

                for (uint64_t i = begin; i < end; ++i) {
                    ++res.examined_edges;
                    const uint32_t u = r_edges[i];

                    if (ws.seen_fwd[u] == epoch) {
                        res.found = true;
                        res.path = reconstruct_bidir(ws, start, target, u, v);
                        res.hops = static_cast<int32_t>(res.path.size()) - 1;
                        res.status = "FOUND";
                        res.verified = verify_path(res.path, start, target);
                        res.elapsed_us = elapsed_microseconds(t0);
                        return res;
                    }

                    if (ws.seen_rev[u] != epoch) {
                        ws.seen_rev[u] = epoch;
                        ws.parent_rev[u] = v;
                        ++res.visited_nodes;

                        if (max_visited > 0 && res.visited_nodes >= max_visited) {
                            res.status = "BUDGET_EXCEEDED";
                            res.elapsed_us = elapsed_microseconds(t0);
                            return res;
                        }
                        ws.next_front.push_back(u);
                    }
                }
            }
            ws.front_rev.swap(ws.next_front);
        }

        ++total_depth;
    }

    res.status = (total_depth >= max_depth && !ws.front_fwd.empty() && !ws.front_rev.empty())
                     ? "BUDGET_EXCEEDED"
                     : "NOT_FOUND";
    res.elapsed_us = elapsed_microseconds(t0);
    return res;
}

}  // namespace nexus