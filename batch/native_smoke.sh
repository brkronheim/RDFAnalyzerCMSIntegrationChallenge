#!/usr/bin/env bash
set -euo pipefail
project=$1
reference=$2
inventory=$3
root_environment=$4
extra_libraries=$5
audit=${6:-no}

export PATH=/usr/bin:/bin
export LD_LIBRARY_PATH="$extra_libraries"
export OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 NUMBA_NUM_THREADS=1
export XRD_LOGLEVEL=Error XRD_REQUESTTIMEOUT=20 XRD_CONNECTIONWINDOW=8 XRD_CONNECTIONRETRY=1
test -r "${X509_USER_PROXY:?Missing delegated proxy}"
source "$root_environment"
hostname -f
awk -F': *' '/^model name/{print $2; exit}' /proc/cpuinfo
mkdir native-results
audit_args=()
if [[ "$audit" == yes ]]; then audit_args+=(--audit-events); fi
for backend in ic-bare ic-core; do
    "$project/.cache/coffea-2026.4/bin/python" "$project/scripts/native_range.py" \
        --executable "$project/build-stage2/$backend" --source "$project/.cache/published/cms" \
        --inventory "$inventory" --range-receipt "$reference" --output "native-results/$backend" "${audit_args[@]}"
done
