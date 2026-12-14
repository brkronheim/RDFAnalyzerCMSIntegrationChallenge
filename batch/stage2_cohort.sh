#!/usr/bin/env bash
set -euo pipefail
project=$1
version=$2
shift 2
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 NUMBA_NUM_THREADS=1
export MPLBACKEND=Agg MPLCONFIGDIR="$PWD/matplotlib"
export XRD_LOGLEVEL=Error XRD_REQUESTTIMEOUT=35 XRD_CONNECTIONWINDOW=12 XRD_CONNECTIONRETRY=1
test -r "${X509_USER_PROXY:?Missing delegated proxy}"
mkdir -p results
exec "$project/.cache/coffea-$version/bin/python" "$project/scripts/reference_cohort.py" "$@" "$project/.cache/published/cms" results
