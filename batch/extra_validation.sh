#!/usr/bin/env bash
set -euo pipefail
project=$1
runtime=$2
root_home=$3
extra_libraries=$4
route=$5
input=$6
sdk_python=$7
export PATH="$root_home/bin:/usr/bin:/bin" ROOTSYS="$root_home"
export LD_LIBRARY_PATH="$runtime/lib:$root_home/lib:$extra_libraries"
export PYTHONPATH="$sdk_python:$root_home/lib:$project/.cache/numba-extra"
export OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 NUMBA_NUM_THREADS=1
export XRD_LOGLEVEL=Error XRD_REQUESTTIMEOUT=20 XRD_CONNECTIONWINDOW=8 XRD_CONNECTIONRETRY=1
test -r "${X509_USER_PROXY:?Missing delegated proxy}"
worker="$project/.cache/coffea-2026.4/bin/python"
hostname -f
case "$route" in
  read)
    exec "$worker" "$project/scripts/io_range.py" "$input" results --root-binary "$project/build-stage2/ic-read"
    ;;
  audit)
    exec "$worker" "$project/scripts/audit_range.py" "$input" "$project/.cache/published/cms" \
        "$project/runs/chep-source-contract" "$project/build-stage2" results
    ;;
  mass-precision)
    mkdir results
    exec "$worker" "$project/scripts/mass_precision_witness.py" "$input" results/mass-precision.json
    ;;
  numba)
    mkdir results
    for jobs in 1 2; do
      "$worker" "$project/python/nominal_data.py" "$input" "$project/.cache/published/cms" \
          "$PWD/results/numba-$jobs" --sample data_13 --entry-stop 80000 --jobs "$jobs"
    done
    ;;
  *) exit 2 ;;
esac
