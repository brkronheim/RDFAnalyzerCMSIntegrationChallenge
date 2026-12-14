#!/usr/bin/env bash
set -euo pipefail
project=$1
reference=$2
inventory=$3
binary_dir=$4
root_environment=$5
extra_libraries=$6
matrix=$7

export PATH=/usr/bin:/bin
export LD_LIBRARY_PATH="$binary_dir/../lib:$extra_libraries"
export OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 NUMBA_NUM_THREADS=1
export XRD_LOGLEVEL=Error XRD_REQUESTTIMEOUT=20 XRD_CONNECTIONWINDOW=8 XRD_CONNECTIONRETRY=1
export MPLBACKEND=Agg MPLCONFIGDIR="$PWD/matplotlib"
test -r "${X509_USER_PROXY:?Missing delegated proxy}"
source "$root_environment"
hostname -f
awk -F': *' '/^model name/{print $2; exit}' /proc/cpuinfo
exec "$project/.cache/coffea-2026.4/bin/python" "$project/scripts/benchmark_range.py" \
    --binary-dir "$binary_dir" --source "$project/.cache/published/cms" \
    --inventory "$inventory" --reference "$reference" --matrix "$matrix" --output results
