#!/usr/bin/env bash
set -euo pipefail
project=$1
sdk=$2
runtime=$3
root_home=$4
extra_libraries=$5
configs=$6
route=${7:-qualify}
export PATH="$root_home/bin:/usr/bin:/bin" ROOTSYS="$root_home"
export LD_LIBRARY_PATH="$sdk/lib64:$runtime/lib:$root_home/lib:$extra_libraries"
export PYTHONPATH="$sdk/python:$root_home/lib:$project/.cache/numba-extra"
export OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 NUMBA_NUM_THREADS=1
export XRD_LOGLEVEL=Error XRD_REQUESTTIMEOUT=25 XRD_CONNECTIONWINDOW=10 XRD_CONNECTIONRETRY=1
test -r "${X509_USER_PROXY:?Missing delegated CMS proxy}"
python="$project/.cache/coffea-2026.4/bin/python"
mkdir results
hostname -f
lscpu > results/cpu-topology.txt
mapfile -t ranges < "$configs"
library="$project/build-v12-candidate/libic-python-calibrations.so"
if [[ "$route" == compiled ]]; then
    "$python" "$project/python/systematic_mc.py" "$library" "$PWD/results/numba" "${ranges[@]}"
    "$python" "$project/python/systematic_mc.py" "$library" "$PWD/results/compiled" "${ranges[@]}" --compiled-kernels
    exit
fi
"$python" "$project/python/probe_uint8.py" "$PWD/results/uint8-direct" direct
"$python" "$project/python/probe_uint8.py" "$PWD/results/uint8-widened" int
"$python" "$project/python/systematic_mc.py" "$library" "$PWD/results/fresh" "${ranges[0]}"
"$python" "$project/python/systematic_mc.py" "$library" "$PWD/results/persistent" "${ranges[@]}"
