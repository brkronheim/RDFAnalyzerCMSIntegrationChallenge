#!/usr/bin/env bash
set -euo pipefail
project=$1
runtime=$2
root_home=$3
extra_libraries=$4
reference=$5
inventory=$6
comparison=$7

export PATH="$root_home/bin:/usr/bin:/bin" ROOTSYS="$root_home"
export LD_LIBRARY_PATH="$runtime/lib:$root_home/lib:$extra_libraries"
export OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 NUMBA_NUM_THREADS=1
export XRD_LOGLEVEL=Error XRD_REQUESTTIMEOUT=25 XRD_CONNECTIONWINDOW=10 XRD_CONNECTIONRETRY=1
test -r "${X509_USER_PROXY:?Missing delegated proxy}"
hostname -f
awk -F': *' '/^model name/{print $2; exit}' /proc/cpuinfo
mkdir results

run() {
    local label=$1 binary=$2 core_pin=$3 transport=$4
    "$project/.cache/coffea-2026.4/bin/python" "$project/scripts/native_range.py" \
        --executable "$binary" --source "$project/.cache/published/cms" \
        --inventory "$inventory" --range-receipt "$reference" --output "results/$label" \
        --booking "${5:-interleaved}" --transport "$transport" --core-pin "$core_pin"
}
stage2="$runtime/bin/ic-core"
if [[ "$comparison" == frozen ]]; then
    frozen="$project/.cache/frozen-core/build-ic/ic-core"
    run stage2-1 "$stage2" stage-two root
    run frozen-1 "$frozen" frozen root
    run frozen-2 "$frozen" frozen root
    run stage2-2 "$stage2" stage-two root
elif [[ "$comparison" == v1.2 ]]; then
    candidate="$project/build-v12-candidate/ic-core"
    stage2="$project/build-stage2/ic-core"
    run stage2-1 "$stage2" stage-two root bank
    run candidate-1 "$candidate" v1.2-candidate root bank
    run candidate-2 "$candidate" v1.2-candidate root bank
    run stage2-2 "$stage2" stage-two root bank
elif [[ "$comparison" == allocator ]]; then
    bare="$project/build-stage2/ic-bare"
    stage2="$project/build-stage2/ic-core"
    run core-1 "$stage2" stage-two root bank
    run bare-1 "$bare" stage-two root bank
    run bare-2 "$bare" stage-two root bank
    run core-2 "$stage2" stage-two root bank
elif [[ "$comparison" == profile ]]; then
    for workload in nominal weight-only kinematic-only mixed-8 mixed-16 mixed-32 configured-systematics; do
        mode=(--workload "$workload")
        if [[ "$workload" == mixed-* ]]; then mode=(--workload mixed --mixed-states "${workload#mixed-}"); fi
        for lane in core bare; do
            "$project/.cache/coffea-2026.4/bin/python" "$project/scripts/native_range.py" \
                --executable "$project/build-stage2/ic-$lane" --source "$project/.cache/published/cms" \
                --inventory "$inventory" --range-receipt "$reference" --output "results/$workload-$lane" \
                --profile-graph "${mode[@]}"
        done
    done
else
    run root-1 "$stage2" stage-two root
    run adaptor-1 "$stage2" stage-two xrd-adaptor
    run basket-cache "$stage2" stage-two root-basket-cache
    run async-basket-cache "$stage2" stage-two root-async-basket-cache
    run adaptor-2 "$stage2" stage-two xrd-adaptor
    run root-2 "$stage2" stage-two root
fi
