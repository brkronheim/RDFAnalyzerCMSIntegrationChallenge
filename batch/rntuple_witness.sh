#!/usr/bin/env bash
set -euo pipefail
export PATH=/usr/bin:/bin OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1
export XRD_LOGLEVEL=Error XRD_REQUESTTIMEOUT=20 XRD_CONNECTIONWINDOW=8 XRD_CONNECTIONRETRY=1
test -r "${X509_USER_PROXY:?Missing delegated proxy}"
trap 'status=$?; if [[ ! -f rntuple-witness.json ]]; then printf "{\"status\":\"failed\",\"exit_code\":%d}\n" "$status" > rntuple-witness.json; fi' EXIT
"$1/.cache/coffea-2026.4/bin/python" "$1/scripts/rntuple_witness.py" "$2" "$3" rntuple-witness.json
