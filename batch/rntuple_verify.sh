#!/bin/bash
set -euo pipefail
test -r "$X509_USER_PROXY"
export OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 OMP_NUM_THREADS=1
export XRD_REQUESTTIMEOUT=45 XRD_CONNECTIONWINDOW=12 XRD_CONNECTIONRETRY=1 XRD_LOGLEVEL=Error
"$1/.cache/coffea-2026.11/bin/python" "$1/scripts/rntuple_inventory.py" verify \
    "$2" "$1/runs/chep-source-contract/manifest.json" pair.json \
    --ttree-redirector "$3" --redirector "$4" "${@:5}"
