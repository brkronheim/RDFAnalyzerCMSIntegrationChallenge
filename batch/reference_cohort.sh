#!/usr/bin/env bash
set -euo pipefail
export PATH=/usr/bin:/bin OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 NUMBA_NUM_THREADS=1
export MPLBACKEND=Agg MPLCONFIGDIR="$PWD/matplotlib"
export XRD_LOGLEVEL=Error XRD_REQUESTTIMEOUT=20 XRD_CONNECTIONWINDOW=8 XRD_CONNECTIONRETRY=1
test -r "${X509_USER_PROXY:?Missing delegated proxy}"
project=$1
exec "$project/.cache/coffea-2026.4/bin/python" "$project/scripts/reference_cohort.py" \
    "$2" "$3" "$4" "$project/.cache/published/cms" results
