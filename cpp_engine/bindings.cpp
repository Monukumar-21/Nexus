#include <pybind11/pybind11.h>
#include <pybind11/stl.h>

#include "graph_engine.hpp"

namespace py = pybind11;

PYBIND11_MODULE(nexus_engine, m) {
    m.doc() = "Project Nexus: Memory-mapped CSR Graph & Exact Bidirectional BFS Engine";

    py::class_<nexus::SearchResult>(m, "SearchResult")
        .def_readonly("found", &nexus::SearchResult::found)
        .def_readonly("hops", &nexus::SearchResult::hops)
        .def_readonly("path", &nexus::SearchResult::path)
        .def_readonly("visited_nodes", &nexus::SearchResult::visited_nodes)
        .def_readonly("expanded_nodes", &nexus::SearchResult::expanded_nodes)
        .def_readonly("examined_edges", &nexus::SearchResult::examined_edges)
        .def_readonly("elapsed_us", &nexus::SearchResult::elapsed_us)
        .def_readonly("algorithm", &nexus::SearchResult::algorithm)
        .def_readonly("status", &nexus::SearchResult::status)
        .def_readonly("verified", &nexus::SearchResult::verified)
        .def("__repr__", [](const nexus::SearchResult& r) {
            return "<SearchResult algo=" + r.algorithm +
                   " status=" + r.status +
                   " hops=" + std::to_string(r.hops) +
                   " visited=" + std::to_string(r.visited_nodes) +
                   " time_us=" + std::to_string(r.elapsed_us) + ">";
        });

    py::class_<nexus::CSRGraphEngine>(m, "CSRGraphEngine")
        .def(py::init<const std::string&, bool>(),
             py::arg("compiled_graph_dir"),
             py::arg("validate_edges") = true)
        .def_property_readonly("num_nodes", &nexus::CSRGraphEngine::num_nodes)
        .def_property_readonly("num_edges", &nexus::CSRGraphEngine::num_edges)
        .def_property_readonly("mapped_bytes", &nexus::CSRGraphEngine::mapped_bytes)
        .def("out_degree", &nexus::CSRGraphEngine::out_degree)
        .def("in_degree", &nexus::CSRGraphEngine::in_degree)
        .def("out_neighbors", &nexus::CSRGraphEngine::out_neighbors)
        .def("in_neighbors", &nexus::CSRGraphEngine::in_neighbors)
        .def("has_edge", &nexus::CSRGraphEngine::has_edge)
        .def("verify_path", &nexus::CSRGraphEngine::verify_path)
        .def("bfs",
             &nexus::CSRGraphEngine::bfs,
             py::arg("start"),
             py::arg("target"),
             py::arg("max_depth") = 64,
             py::arg("max_visited") = 0,
             py::call_guard<py::gil_scoped_release>())
        .def("bidirectional_bfs",
             &nexus::CSRGraphEngine::bidirectional_bfs,
             py::arg("start"),
             py::arg("target"),
             py::arg("max_depth") = 64,
             py::arg("max_visited") = 0,
             py::call_guard<py::gil_scoped_release>());
}