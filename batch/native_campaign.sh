#!/usr/bin/env bash
set -euo pipefail
project=$1
runtime=$2
inventory=$3
plan=$4
plan_hash=$5
shard=$6
attempt=$7
root_environment=$8
extra_libraries=$9
backend=${10}
core_pin=${11}

export PATH=/usr/bin:/bin
export LD_LIBRARY_PATH="$runtime/lib:$extra_libraries"
export OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 NUMBA_NUM_THREADS=1
export XRD_LOGLEVEL=Error XRD_REQUESTTIMEOUT=20 XRD_CONNECTIONWINDOW=8 XRD_CONNECTIONRETRY=1
test -r "${X509_USER_PROXY:?Missing delegated proxy}"
source "$root_environment"
mkdir -p results
(cd "$runtime" && sha256sum --check --status manifest.sha256)
driver="$project"
if test -r "$runtime/analysis-revision.txt"; then
    driver="$runtime/project"
    export IC_ANALYSIS_REVISION
    IC_ANALYSIS_REVISION=$(cat "$runtime/analysis-revision.txt")
fi
export IC_RUNTIME_MANIFEST_SHA256
IC_RUNTIME_MANIFEST_SHA256=$(sha256sum "$runtime/manifest.sha256" | cut -d' ' -f1)
hostname -f
awk -F': *' '/^model name/{print $2; exit}' /proc/cpuinfo
exec "$project/.cache/coffea-2026.4/bin/python" "$driver/scripts/run_shard.py" \
    --executable "$runtime/bin/$backend" --source "$project/.cache/published/cms" \
    --inventory "$inventory" --plan "$plan" --plan-sha256 "$plan_hash" --index "$shard" \
    --output results --attempt "$attempt" --core-pin "$core_pin"
