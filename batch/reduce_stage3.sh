#!/bin/bash
set -euo pipefail
project=$1
shift
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 MKL_NUM_THREADS=1
exec "$project/.cache/coffea-2026.11/bin/python" "$project/scripts/finalize_production.py" "$@"
