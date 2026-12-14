#!/bin/bash
set -euo pipefail
project=$1
reference=$2
candidate=$3
output=$4
legacy=${5:-}
export OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1
mkdir -p "$output"
for run in "$reference" "$candidate"; do
    while [[ ! -s "$run/finalization.json" ]]; do
        if [[ -s "$run/incomplete.json" ]]; then
            printf 'Unresolved source recovery in %s\n' "$run" >&2
            exit 1
        fi
        sleep 45
    done
done
python="$project/.cache/coffea-2026.11/bin/python"
"$python" - "$reference" "$candidate" <<'PY'
import hashlib
import json
from pathlib import Path
import sys

for directory in map(Path, sys.argv[1:]):
    stamp = json.loads((directory/'finalization.json').read_text())
    summary = directory/'reduction'/'verified'/'summary.json'
    if stamp['status'] != 'success' or hashlib.sha256(summary.read_bytes()).hexdigest() != stamp['summary_sha256']:
        raise SystemExit(f'Finalization receipt does not certify {summary}')
PY
"$python" "$project/scripts/compare_production.py" \
    "$reference/reduction/verified" "$candidate/reduction/verified" "$output/common-contract.json"
if [[ -n "$legacy" ]]; then
    "$python" "$project/scripts/compare_production.py" --historical \
        "$legacy" "$reference/reduction/verified" "$output/historical-contrast.json"
fi
