cmake_minimum_required(VERSION 3.18)
project(NexusEngine LANGUAGES CXX)

set(CMAKE_CXX_STANDARD 17)
set(CMAKE_CXX_STANDARD_REQUIRED ON)
set(CMAKE_CXX_EXTENSIONS OFF)

if(NOT CMAKE_BUILD_TYPE)
    set(CMAKE_BUILD_TYPE Release)
endif()

# Core static library shared by CLI and Python bindings
add_library(nexus_core STATIC
    cpp_engine/graph_engine.cpp
)
target_include_directories(nexus_core PUBLIC
    ${CMAKE_CURRENT_SOURCE_DIR}/cpp_engine
)
target_compile_options(nexus_core PRIVATE
    -Wall -Wextra -Wpedantic
    $<$<CONFIG:Release>:-O3 -march=native>
)
set_target_properties(nexus_core PROPERTIES POSITION_INDEPENDENT_CODE ON)

# 1. Standalone C++ CLI executable (ideal for perf stat & quick verification)
add_executable(nexus_cli
    cpp_engine/cli_test.cpp
)
target_link_libraries(nexus_cli PRIVATE nexus_core)
set_target_properties(nexus_cli PROPERTIES
    RUNTIME_OUTPUT_DIRECTORY "${CMAKE_CURRENT_SOURCE_DIR}/cpp_engine"
)

# 2. Python extension via pybind11
find_package(Python3 REQUIRED COMPONENTS Interpreter Development.Module)

# Automatically locate pybind11 from the active Python environment if installed via pip
execute_process(
    COMMAND "${Python3_EXECUTABLE}" -m pybind11 --cmakedir
    OUTPUT_VARIABLE PYBIND11_CMAKE_DIR
    OUTPUT_STRIP_TRAILING_WHITESPACE
    ERROR_QUIET
)
if(PYBIND11_CMAKE_DIR)
    list(APPEND CMAKE_PREFIX_PATH "${PYBIND11_CMAKE_DIR}")
endif()

find_package(pybind11 CONFIG QUIET)
if(NOT pybind11_FOUND)
    include(FetchContent)
    FetchContent_Declare(
        pybind11
        GIT_REPOSITORY https://github.com/pybind/pybind11.git
        GIT_TAG v2.13.6
    )
    FetchContent_MakeAvailable(pybind11)
endif()

pybind11_add_module(nexus_engine
    cpp_engine/bindings.cpp
)
target_link_libraries(nexus_engine PRIVATE nexus_core)
set_target_properties(nexus_engine PROPERTIES
    LIBRARY_OUTPUT_DIRECTORY "${CMAKE_CURRENT_SOURCE_DIR}/cpp_engine"
)