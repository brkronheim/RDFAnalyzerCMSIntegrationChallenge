cmake_minimum_required(VERSION 3.20)
project(CMSIntegrationChallenge LANGUAGES CXX)

set(CMAKE_CXX_STANDARD 17)
set(CMAKE_CXX_STANDARD_REQUIRED ON)
set(CMAKE_CXX_EXTENSIONS OFF)
option(IC_BUILD_CORE "Build the installed Analyzer SDK control" ON)
set(IC_MIMALLOC_OBJECT "" CACHE FILEPATH "Allocator-only object for the bare RDF control")

find_package(ROOT 6.40.04 EXACT CONFIG REQUIRED COMPONENTS ROOTDataFrame ROOTVecOps Hist RIO)
find_package(Boost 1.88.0 EXACT CONFIG REQUIRED)
find_package(correctionlib 2.9 EXACT CONFIG REQUIRED)

add_library(ic_physics STATIC native/Physics.cc native/Graph.cc native/Audit.cc)
target_link_libraries(ic_physics PUBLIC ROOT::ROOTDataFrame ROOT::ROOTVecOps ROOT::Hist ROOT::RIO
                                       Boost::headers correctionlib)
target_compile_options(ic_physics PRIVATE -ffp-contract=off)

add_library(ic-python-calibrations SHARED EXCLUDE_FROM_ALL native/PythonCalibrations.cc native/Physics.cc)
target_link_libraries(ic-python-calibrations PRIVATE ROOT::ROOTVecOps Boost::headers correctionlib)
target_compile_options(ic-python-calibrations PRIVATE -ffp-contract=off)

add_executable(ic-bare native/main.cc)
target_link_libraries(ic-bare PRIVATE ic_physics)

if(IC_BUILD_CORE)
  find_package(RDFAnalyzerCore CONFIG REQUIRED)
  add_executable(ic-core native/main.cc native/CoreGraph.cc)
  target_compile_definitions(ic-core PRIVATE IC_CORE)
  get_target_property(IC_SDK_PREFIX RDFAnalyzer::Core RDF_SDK_PREFIX)
  set(IC_SDK_ALLOCATOR "${IC_SDK_PREFIX}/lib64/rdfanalyzer/native/static.c.o")
  if(EXISTS "${IC_SDK_ALLOCATOR}")
    target_compile_definitions(ic-core PRIVATE IC_MIMALLOC)
    if(NOT IC_MIMALLOC_OBJECT)
      set(IC_MIMALLOC_OBJECT "${IC_SDK_ALLOCATOR}")
    endif()
  endif()
  file(STRINGS "${IC_SDK_PREFIX}/include/rdfanalyzer/HistogramVariations.h" IC_HIST_BANK
       REGEX "BookHistogramVariationBank")
  if(IC_HIST_BANK)
    target_compile_definitions(ic-core PRIVATE IC_HAVE_HISTOGRAM_BANK)
  endif()
  target_link_libraries(ic-core PRIVATE ic_physics RDFAnalyzer::Core)
endif()

if(IC_MIMALLOC_OBJECT)
  target_sources(ic-bare PRIVATE "${IC_MIMALLOC_OBJECT}")
  target_compile_definitions(ic-bare PRIVATE IC_MIMALLOC)
endif()

add_executable(ic-read native/Read.cc)
target_link_libraries(ic-read PRIVATE ROOT::Core ROOT::RIO ROOT::Tree Boost::headers)

set(IC_EXECUTABLES ic-bare ic-read)
if(IC_BUILD_CORE)
  list(APPEND IC_EXECUTABLES ic-core)
endif()
set_target_properties(${IC_EXECUTABLES} PROPERTIES INSTALL_RPATH "$ORIGIN/../lib")
install(TARGETS ${IC_EXECUTABLES} RUNTIME DESTINATION bin)
