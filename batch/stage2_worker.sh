#!/usr/bin/env bash
set -euo pipefail
project=$1
matrix=$2
root_environment=$3
extra_libraries=$4
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 NUMBA_NUM_THREADS=1
export MPLBACKEND=Agg MPLCONFIGDIR="$PWD/matplotlib"
export XRD_LOGLEVEL=Error XRD_REQUESTTIMEOUT=30 XRD_CONNECTIONWINDOW=12 XRD_CONNECTIONRETRY=1
test -r "${X509_USER_PROXY:?Missing delegated proxy}"
if [[ "$root_environment" != none ]]; then
  export LD_LIBRARY_PATH="$extra_libraries"
  source "$root_environment"
fi
mkdir -p results
{
  hostname -f
  lscpu
  cat /etc/os-release
  free -m
  taskset -pc "$$"
} > results/hardware.txt
exec "$project/.cache/coffea-2026.11/bin/python" "$project/scripts/stage2_worker.py" "$project" "$matrix" "$PWD/results"
