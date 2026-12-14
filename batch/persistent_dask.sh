#!/usr/bin/env bash
set -euo pipefail
umask 077
project=$1
private=$2
role=$3
sample=$4
worker_count=$5
matrix=$6
test -r "${X509_USER_PROXY:?Missing delegated CMS proxy}"
test -r "$private/ca.pem"
environment="$project/.cache/coffea-2026.11/bin"
source="$project/.cache/upstream/cms"
worker_lifetime=14m
if [[ "$matrix" == stage2* ]]; then
    source="$project/.cache/published/cms"
    worker_lifetime=29m
fi
export PATH="$environment:/usr/bin:/bin" PYTHONPATH="$project/scripts:$source:$source/src"
export OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 NUMBA_NUM_THREADS=1
export XRD_LOGLEVEL=Error XRD_REQUESTTIMEOUT=25 XRD_CONNECTIONWINDOW=10 XRD_CONNECTIONRETRY=1
export DASK_DISTRIBUTED__COMM__REQUIRE_ENCRYPTION=true
export DASK_DISTRIBUTED__COMM__TLS__CA_FILE="$private/ca.pem"
export DASK_DISTRIBUTED__COMM__TLS__CLIENT__CERT="$private/client.pem"
export DASK_DISTRIBUTED__COMM__TLS__CLIENT__KEY="$private/client-key.pem"
scheduler_file="$private/scheduler.json"
scratch=$PWD
mkdir "$scratch/results"
cd "$source"
hostname -f
lscpu > "$scratch/results/cpu-topology.txt"
if [[ "$role" == worker ]]; then
    for attempt in {1..90}; do
        if [[ -s "$scheduler_file" ]]; then break; fi
        sleep 2
    done
    test -s "$scheduler_file"
    exec dask worker --scheduler-file "$scheduler_file" --protocol tls \
        --tls-ca-file "$private/ca.pem" --tls-cert "$private/worker.pem" --tls-key "$private/worker-key.pem" \
        --nworkers 1 --nthreads 1 --no-nanny --no-dashboard --dashboard-address 127.0.0.1:0 \
        --memory-limit 2800MiB --death-timeout 180 --lifetime "$worker_lifetime" --local-directory "$scratch"
fi

[[ "$role" == scheduler ]]
host=$(getent ahostsv4 "$(hostname -s).privnet" | awk 'NR == 1 {print $1}')
[[ "$host" == 10.* || "$host" == 192.168.* || "$host" == 172.1[6-9].* || "$host" == 172.2[0-9].* || "$host" == 172.3[0-1].* ]]
dask scheduler --host "$host" --port 0 --protocol tls \
    --tls-ca-file "$private/ca.pem" --tls-cert "$private/scheduler.pem" --tls-key "$private/scheduler-key.pem" \
    --no-dashboard --dashboard-address 127.0.0.1:0 --scheduler-file "$scheduler_file" --idle-timeout 7m &
scheduler_pid=$!
trap 'kill "$scheduler_pid" 2>/dev/null || true; wait "$scheduler_pid" || true' EXIT
for attempt in {1..40}; do
    if [[ -s "$scheduler_file" ]]; then break; fi
    sleep 1
done
address=$(python -c 'import json, sys; print(json.load(open(sys.argv[1]))["address"])' "$scheduler_file")
[[ "$address" == tls://* ]]
case "$matrix" in
  stage2*)
    lanes=(virtual-stock awkward-stock awkward-ordered)
    source_args=()
    checkpoint="${7:-$scratch/results/lanes}"
    if [[ "$matrix" == stage2-awkward ]]; then
        lanes=(awkward-stock awkward-ordered)
    fi
    if [[ "$matrix" == stage2-direct-xrootd ]]; then
        lanes=(awkward-stock awkward-ordered)
        source_args=(--redirector root://cms-xrd-global.cern.ch --xrootd-source)
    fi
    if [[ "$matrix" == stage2-optimized ]]; then
        lanes=(awkward-packed)
        source_args=(--redirector root://cms-xrd-global.cern.ch --xrootd-source --chunk-size 500000)
    fi
    if [[ "$matrix" == stage2-stage3-packed ]]; then
        lanes=(virtual-packed awkward-packed)
        source_args=(--redirector root://cms-xrd-global.cern.ch --xrootd-source --chunk-size 1000000 --mass-contract binary64)
    fi
    python "$project/scripts/stage2_dask.py" "$sample" "$source" "$checkpoint" "$address" \
        --workers "$worker_count" "${source_args[@]}" --lanes "${lanes[@]}"
    trials=()
    ;;
  workloads) trials=(nominal:dask-awkward configured-systematics:dask-awkward) ;;
  executors) trials=(configured-systematics:dask-awkward configured-systematics:dask) ;;
  virtual) trials=(configured-systematics:dask) ;;
  *) exit 2 ;;
esac
for trial in "${trials[@]}"; do
    workload=${trial%:*}
    executor=${trial#*:}
    python "$project/scripts/coffea_reference.py" --pin public-current --source "$source" \
        --output "$scratch/results/$workload-$executor" --sample "$sample" --start 0 --stop 1000000 \
        --executor "$executor" --chunk-size 250000 --workers "$worker_count" \
        --scheduler-address "$address" --workload "$workload"
done
python - "$address" <<'PY'
import sys
from distributed import Client

with Client(sys.argv[1]) as client:
    client.shutdown()
PY
