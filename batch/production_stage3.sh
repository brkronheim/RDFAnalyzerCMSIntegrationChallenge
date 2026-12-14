#!/bin/bash
set -euo pipefail
project=$1
runtime=$2
root_home=$3
extra_libraries=$4
inventory=$5
source=$6
plan=$7
run=$8
index=$9
shift 9
digest=$1
attempt=$2
shift 2
export PATH="$root_home/bin:/usr/bin:/bin" ROOTSYS="$root_home"
export LD_LIBRARY_PATH="$runtime/lib:$root_home/lib:$extra_libraries"
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 NUMBA_NUM_THREADS=1
export XRD_LOGLEVEL=Error XRD_REQUESTTIMEOUT=35 XRD_CONNECTIONWINDOW=12 XRD_CONNECTIONRETRY=1
test -r "${X509_USER_PROXY:?Missing delegated CMS proxy}"
(cd "$runtime" && sha256sum --check --status manifest.sha256)
export IC_ANALYSIS_REVISION
IC_ANALYSIS_REVISION=$(cat "$runtime/analysis-revision.txt")
export IC_RUNTIME_MANIFEST_SHA256
IC_RUNTIME_MANIFEST_SHA256=$(sha256sum "$runtime/manifest.sha256" | cut -d' ' -f1)
job=$(printf '%05d' "$index")
hostname -f
awk -F': *' '/^model name/{print $2; exit}' /proc/cpuinfo
exec "$project/.cache/coffea-2026.11/bin/python" "$runtime/project/scripts/production_worker.py" \
  "$plan/jobs/$job.json" "$source" "$inventory" "$runtime" "$run" "$digest" "$attempt" "$@"
