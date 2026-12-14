#!/usr/bin/env bash
set -euo pipefail
project=$1
route=$2
shift 2
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 MKL_NUM_THREADS=1
mkdir results
case "$route" in
  cohort)
    exec "$project/.cache/coffea-2026.11/bin/python" "$project/scripts/validate_stratified.py" \
      "$1" "$2" results/stratified.json "${@:3}"
    ;;
  scaling)
    exec "$project/.cache/coffea-2026.11/bin/python" "$project/scripts/scaling_receipt.py" \
      "$1" "$2" results/scaling "${@:3}"
    ;;
  *) exit 2 ;;
esac
