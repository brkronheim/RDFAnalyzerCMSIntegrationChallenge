#!/usr/bin/env bash
set -euo pipefail
project=$1
frozen=$2
root_home=$3
boost_dir=$4
onnx=$5
extra_libraries=$6

export PATH="$root_home/bin:/usr/bin:/bin" ROOTSYS="$root_home"
export LD_LIBRARY_PATH="$root_home/lib:$extra_libraries"
export OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1
worker="$project/.cache/coffea-2026.4/bin/python"
correction="$project/.cache/coffea-2026.4/lib/python3.12/site-packages/correctionlib/cmake"
test "$(git -C "$frozen/source" rev-parse HEAD)" = 423daba36b6ac02c39800c140e787e36ffc2845a
test -z "$(git -C "$frozen/source" status --porcelain --untracked-files=no)"

cmake -S "$frozen/source" -B "$frozen/build-sdk" \
    -DCMAKE_CXX_COMPILER=/usr/bin/g++ -DCMAKE_BUILD_TYPE=Release \
    -DROOT_DIR="$root_home/cmake" -DBoost_DIR="$boost_dir" -DPython_EXECUTABLE="$worker" \
    -DRDF_BUILD_ANALYZER_SDK=ON -DRDF_BUILD_EXTENSIONS=OFF -DRDF_ENABLE_XRD_ADAPTOR=OFF \
    -DUSE_CUDA=OFF -DONNXRUNTIME_USE_CUDA=OFF -DBUILD_TESTS=OFF -DBUILD_COMBINE=OFF \
    -DBUILD_COMBINE_HARVESTER=OFF -DONNXRUNTIME_ROOT_DIR="$onnx"
cmake --build "$frozen/build-sdk" --target analyzerSDKArtifacts --parallel 1
cmake --install "$frozen/build-sdk" --prefix "$frozen/sdk" --component AnalyzerSDK
cmake -S "$project" -B "$frozen/build-ic" \
    -DCMAKE_CXX_COMPILER=/usr/bin/g++ -DCMAKE_BUILD_TYPE=Release \
    -DROOT_DIR="$root_home/cmake" -DBoost_DIR="$boost_dir" \
    -DRDFAnalyzerCore_DIR="$frozen/sdk/lib64/cmake/RDFAnalyzerCore" -Dcorrectionlib_DIR="$correction"
cmake --build "$frozen/build-ic" --target ic-core --parallel 1
