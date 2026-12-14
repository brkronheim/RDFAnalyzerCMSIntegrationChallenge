#!/usr/bin/env bash
set -euo pipefail
project=$1
runtime=$2
root_home=$3
extra_libraries=$4
repair=$5
checksum=$6
index=$7
attempt=$8
inventory=$9
redirector=${10}
backend=${11:-ic-core}
case "$backend" in
  ic-core|ic-bare) ;;
  *) exit 2 ;;
esac
export PATH="$root_home/bin:/usr/bin:/bin" ROOTSYS="$root_home"
export LD_LIBRARY_PATH="$runtime/lib:$root_home/lib:$extra_libraries"
export OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 NUMBA_NUM_THREADS=1
export XRD_LOGLEVEL=Error XRD_REQUESTTIMEOUT=30 XRD_CONNECTIONWINDOW=12 XRD_CONNECTIONRETRY=1
test -r "${X509_USER_PROXY:?Missing delegated proxy}"
(cd "$runtime" && sha256sum --check --status manifest.sha256)
driver="$project"
if test -r "$runtime/analysis-revision.txt"; then
    export IC_ANALYSIS_REVISION
    IC_ANALYSIS_REVISION=$(cat "$runtime/analysis-revision.txt")
    driver="$runtime/project"
fi
export IC_RUNTIME_MANIFEST_SHA256
IC_RUNTIME_MANIFEST_SHA256=$(sha256sum "$runtime/manifest.sha256" | cut -d' ' -f1)
exec "$project/.cache/coffea-2026.4/bin/python" "$project/scripts/run_repair.py" \
    "$repair" "$checksum" "$index" "$attempt" "$driver/scripts/native_range.py" \
    "$runtime/bin/$backend" "$project/.cache/published/cms" "$inventory" "$redirector"
