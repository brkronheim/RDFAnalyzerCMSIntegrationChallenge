#!/usr/bin/env bash
set -euo pipefail
export PATH=/usr/bin:/bin OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1
export XRD_LOGLEVEL=Error XRD_CONNECTIONWINDOW=8 XRD_CONNECTIONRETRY=1
test -r "${X509_USER_PROXY:?Missing delegated proxy}"
exec "$1/.cache/coffea-2026.4/bin/python" "$1/scripts/verify_generator_sums.py" "$2" generator-audit.json
