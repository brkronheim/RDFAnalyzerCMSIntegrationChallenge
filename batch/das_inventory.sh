#!/usr/bin/env bash
set -euo pipefail
export PATH=/usr/bin:/bin OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1
test -r "${X509_USER_PROXY:?Missing delegated proxy}"
project=$1
manifest=$2
source=$3
mkdir -p "$4"
exec /usr/bin/python3 "$project/scripts/das_inventory.py" "$manifest" "$source" "$4"
