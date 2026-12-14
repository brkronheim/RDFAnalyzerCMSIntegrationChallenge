#!/usr/bin/env bash
set -euo pipefail
project=$1
shift
export OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1
mkdir -p results
exec "$project/.cache/coffea-2026.4/bin/python" "$project/scripts/reduce_partition.py" "$@" results
