#!/usr/bin/env bash
set -euo pipefail
project=$1
sample=$2
workload=$3
start=$4
stop=$5
pin=$6
version=$7
source=$8
executor=$9
audit=${10:-no}
chunksize=${11:-500000}
ghosts=${12:-stock}

export PATH=/usr/bin:/bin
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 NUMBA_NUM_THREADS=1
export MPLBACKEND=Agg MPLCONFIGDIR="$PWD/matplotlib"
export XRD_LOGLEVEL=Error XRD_REQUESTTIMEOUT=20 XRD_CONNECTIONWINDOW=8 XRD_CONNECTIONRETRY=1
test -r "${X509_USER_PROXY:?Missing delegated proxy}"
hostname -f
audit_args=()
if [[ "$audit" == yes ]]; then audit_args+=(--audit-events); fi
if [[ "$ghosts" == omit ]]; then audit_args+=(--omit-unused-ghosts); fi
exec "$project/.cache/coffea-$version/bin/python" "$project/scripts/coffea_reference.py" \
    --pin "$pin" --source "$source" --output "$PWD/reference" \
    --sample "$sample" --workload "$workload" --executor "$executor" --start "$start" --stop "$stop" --chunk-size "$chunksize" "${audit_args[@]}"
