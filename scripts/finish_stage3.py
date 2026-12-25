#!/usr/bin/env python3
"""Resume bounded same-processor retries and reduce verified grouped IC production."""
import argparse
from collections import defaultdict
from datetime import datetime
import fcntl
import json
import re
from pathlib import Path
import subprocess
import time

from coffea_reference import PROJECT, digest, write_json
from finalize_production import discover

REPLICA_ROUTES = ('root://cmsxrootd.fnal.gov', 'root://cms-xrd-global.cern.ch', 'root://xrootd-cms.infn.it')


def scheduler(args, program, *options):
    result = subprocess.run([program, "-name", args.schedd, *options],
                            check=True, capture_output=True, text=True, timeout=60)
    return json.loads(result.stdout or "[]")


def terminal(args, cluster, expected):
    history = scheduler(args, "condor_history", "-constraint", f"ClusterId=={cluster}",
                        "-json", "-attributes", "ClusterId,ProcId,JobStatus,ExitCode,ExitBySignal")
    return len({row["ProcId"] for row in history if row["JobStatus"] in (3, 4)}) == expected


def job_id(args, attribute, checksum):
    constraint = f'{attribute} =?= "{checksum}"'
    candidates = []
    for request in ("condor_q", "condor_history"):
        candidates.extend(row["ClusterId"] for row in scheduler(
            args, request, "-constraint", constraint, "-json", "-attributes", "ClusterId",
        ))
    clusters = set(candidates)
    if len(clusters) > 1:
        raise ValueError("Duplicate scheduler clusters for one recovery plan")
    return next(iter(clusters), None)


def submissions(path):
    try:
        rows = path.read_text()
    except FileNotFoundError:
        return {}
    return {int(cluster): int(last) - int(first) + 1 for cluster, first, last in re.findall(
        r"^(\d+)\.(\d+) - \d+\.(\d+)$", rows, re.MULTILINE,
    )}


def wait(args, cluster, count):
    while active := scheduler(args, 'condor_q', str(cluster), '-json', '-attributes',
                             'ProcId,JobStatus,HoldReasonCode'):
        held = [row['ProcId'] for row in active if row['JobStatus'] == 5]
        if held:
            raise ValueError(f'Cluster {cluster} needs diagnosis before retrying held jobs {held}')
        time.sleep(45)
    if not terminal(args, cluster, count):
        raise ValueError(f'Incomplete Condor terminal history for cluster {cluster}')


def dispatch(args, template, spec, options):
    checksum = digest(spec)
    existing = job_id(args, 'ICStage3Dispatch', checksum)
    if existing is not None:
        return existing
    values = dict(project=PROJECT, runtime=args.runtime, root_home=args.root_home,
                  extra_libraries=args.extra_libraries, source=args.source, inventory=args.inventory,
                  run_dir=args.run, dispatch=checksum, **options)
    command = ['condor_submit', '-name', args.schedd, '-terse', PROJECT / 'batch' / template]
    statement = subprocess.run([*command, *(f'{k}={v}' for k, v in values.items())],
                               cwd=PROJECT, check=True, capture_output=True, text=True, timeout=60).stdout.strip()
    with (args.run/'controller-submissions.txt').open('a') as out:
        print(statement, file=out)
    return int(statement.split('.', 1)[0])


def ensure_spec(path, proposal):
    if not path.exists():
        write_json(path, proposal)
    return json.loads(path.read_text())


def finish(args):
    plan_path = args.plan / 'plan.json'
    plan = json.loads(plan_path.read_text())
    plan_sha = digest(plan_path)
    ledger = args.run / 'submissions.txt'
    original = submissions(ledger)
    if not original or sum(original.values()) < len(plan['shards']):
        raise ValueError('Missing source cluster submission ledger')
    terminal_clusters = set()
    while pending := {cluster: count for cluster, count in submissions(ledger).items()
                      if cluster not in terminal_clusters}:
        for cluster, count in pending.items():
            wait(args, cluster, count)
            terminal_clusters.add(cluster)
    endpoint = plan['policy']['redirector']
    retries = [route for route in REPLICA_ROUTES if endpoint != route]
    # The published converted path has been qualified through the CERN route.
    # Try it again after the regional witness before using another global route.
    if plan['policy']['product'] == 'rntuple':
        retries = ['root://cms-xrd-global.cern.ch', 'root://xrootd-cms.infn.it']
        if args.converted is None:
            raise ValueError('Native RNTuple recovery requires its sealed conversion ledger')
    convert = f' --converted {args.converted}' if args.converted else ''
    host_requirement = f'TARGET.Machine =!= "{args.exclude_machine}"' if args.exclude_machine else 'True'
    rows_by_index = {row['index']: row for row in plan['shards']}
    recovery_prefix = f'recovery-{plan_sha[:12]}' if 'parent_plan_sha256' in plan else 'recovery'
    for index, route in enumerate(retries):
        accepted = discover(plan, args.run)
        missing = [row['index'] for row in plan['shards'] if row['index'] not in accepted]
        if not missing:
            break
        spec = args.run / f'{recovery_prefix}-{index}.json'
        if args.skip_failed_redirectors and not spec.exists():
            attempted = defaultdict(set)
            for path in (args.run/'attempts').glob('*/status.json'):
                if json.loads(path.read_text())['status'] == 0:
                    continue
                outcome = json.loads((path.parent/'attempt.json').read_text())
                if outcome['actual_chunk_size'] == plan['policy']['chunk_size']:
                    attempted[outcome['plan_index']].add(outcome['actual_redirector'])
            missing = [item for item in missing if route not in attempted[item]]
            if not missing:
                continue
        record = ensure_spec(spec, dict(indices=missing, plan_sha256=plan_sha, route=route))
        if record['plan_sha256'] != plan_sha or record['route'] != route:
            raise ValueError('Recovery dispatch differs from the original source plan')
        rows = [rows_by_index[i] for i in record['indices']]
        queue = spec.with_suffix('.queue')
        queue.write_text(''.join(f"{row['index']} {row['job_sha256']}\n" for row in rows))
        cluster = dispatch(args, 'production_stage3.sub', spec, dict(
            plan=args.plan, queue_file=queue, options=f'--redirector {route}{convert}',
            cap=args.cap, wall_limit=args.wall_limit, memory=args.memory_mib,
            host_requirement=host_requirement))
        wait(args, cluster, len(rows))
    accepted = discover(plan, args.run)
    missing = [row['index'] for row in plan['shards'] if row['index'] not in accepted]
    if missing:
        write_json(args.run/'incomplete.json', dict(plan_sha256=plan_sha, missing_graphs=missing,
                                                   accepted_graphs=len(accepted)))
        raise ValueError(f'{len(missing)} planned work groups remain unresolved after recovery')

    reduction = args.run / 'reduction'
    reduction.mkdir(exist_ok=True)
    output = reduction / 'verified'
    spec = reduction / 'dispatch.json'
    ensure_spec(spec, dict(plan_sha256=plan_sha, output=str(output)))
    cluster = dispatch(args, 'reduce_stage3.sub', spec, dict(plan=plan_path, output_dir=output))
    wait(args, cluster, 1)
    summary = output / 'summary.json'
    if not summary.is_file():
        raise ValueError('Verified reduction output did not arrive')
    write_json(args.run / 'finalization.json', dict(status='success', plan_sha256=plan_sha,
               summary_sha256=digest(summary), reduction_cluster=cluster, finalized_at=datetime.now().isoformat()))


def main():
    p = argparse.ArgumentParser(description=__doc__)
    for name in ('plan', 'run', 'runtime', 'inventory', 'source', 'root_home'):
        p.add_argument(name, type=Path)
    p.add_argument('extra_libraries')
    p.add_argument('schedd')
    p.add_argument('--cap', type=int, default=8)
    p.add_argument('--wall-limit', type=int, default=3600)
    p.add_argument('--memory-mib', type=int, default=3584)
    p.add_argument('--converted', type=Path)
    p.add_argument('--exclude-machine')
    p.add_argument('--skip-failed-redirectors', action='store_true')
    args = p.parse_args()
    if args.memory_mib <= 0:
        p.error('Worker memory request must be positive')
    if args.exclude_machine and not re.fullmatch(r'[A-Za-z0-9.-]+', args.exclude_machine):
        p.error('Invalid excluded execute-node name')
    with (args.run/'controller.lock').open('w') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        finish(args)


if __name__ == '__main__':
    main()
