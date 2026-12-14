#!/usr/bin/env bash
set -euo pipefail
export PATH=/usr/bin:/bin OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1
export XRD_LOGLEVEL=Error XRD_REQUESTTIMEOUT=18 XRD_CONNECTIONWINDOW=8 XRD_CONNECTIONRETRY=1
test -r "${X509_USER_PROXY:?Missing delegated proxy}"
project=$1
manifest=$2
shift 2
exec "$project/.cache/coffea-2026.4/bin/python" "$project/scripts/inventory_probe.py" "$manifest" inventory "$@"
