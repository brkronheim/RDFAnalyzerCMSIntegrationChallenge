#!/bin/bash
# Submit an immutable source plan and optionally schedule full production recovery.
set -euo pipefail
base=$(realpath "$1")
cap=$2
queue=$(realpath "${3:-$base/queue.txt}")
options=${4:-}
project=$(cd "$(dirname "$0")/.." && pwd)
runtime=${IC_STAGE3_RUNTIME:?Set the sealed analysis runtime path}
root_home=${IC_STAGE3_ROOT:?Set the pinned ROOT installation path}
extra=${IC_STAGE3_EXTRA_LIBRARIES:?Set the compatible external library search path}
schedd=${IC_STAGE3_SCHEDD:-hepcms-rubin.privnet}
source=${IC_STAGE3_SOURCE:-$project/.cache/published/cms}
inventory=${IC_STAGE3_INVENTORY:-$project/runs/chep-source-contract}
excluded_machine=${IC_STAGE3_EXCLUDE_MACHINE:-}
memory_mib=${IC_STAGE3_MEMORY_MIB:-3584}
[[ "$memory_mib" =~ ^[1-9][0-9]*$ ]]
host_requirement=True
if [[ -n "$excluded_machine" ]]; then
    [[ "$excluded_machine" =~ ^[A-Za-z0-9.-]+$ ]]
    host_requirement="TARGET.Machine =!= \"$excluded_machine\""
fi
run="$base/jobs-run"
mkdir -p "$run"
cd "$project"
condor_submit -name "$schedd" -terse batch/production_stage3.sub \
    "project=$project" "runtime=$runtime" "root_home=$root_home" "extra_libraries=$extra" \
    "inventory=$inventory" "source=$source" "plan=$base" "run_dir=$run" "queue_file=$queue" \
    "options=$options" "cap=$cap" "memory=$memory_mib" "host_requirement=$host_requirement"     "job_priority=${IC_STAGE3_PRIORITY:-0}" | tee -a "$run/submissions.txt"
if [[ "${IC_STAGE3_FINISH:-}" = 1 ]]; then
    recovery=(--memory-mib "$memory_mib")
    if [[ -n "$excluded_machine" ]]; then
        recovery+=(--exclude-machine "$excluded_machine")
    fi
    if [[ -n "${IC_STAGE3_CONVERTED_LEDGER:-}" ]]; then
        recovery+=(--converted "$IC_STAGE3_CONVERTED_LEDGER")
    fi
    condor_submit -name "$schedd" -terse batch/finish_stage3.sub \
        "project=$project" "plan=$base" "run_dir=$run" "runtime=$runtime" \
        "inventory=$inventory" "source=$source" "root_home=$root_home" "extra_libraries=$extra" \
        "schedd=$schedd" "cap=$cap" "options=${recovery[*]}" | tee -a "$run/controller-submit.txt"
fi
