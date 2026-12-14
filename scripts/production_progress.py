#!/usr/bin/env python3
"""Report atomic stage-three production progress without reducing partial output."""
import argparse
import json
from pathlib import Path

from coffea_reference import write_json
from finalize_production import discover


def summarize(plan, run):
    completed = discover(plan, run)
    ranges = [source for row in plan['shards'] if row['index'] in completed for source in row['ranges']]
    pending = [row['index'] for row in plan['shards'] if row['index'] not in completed]
    failures = []
    known_failed_bytes = 0
    for path in sorted(run.glob('attempts/*/status.json')):
        status = json.loads(path.read_text())
        if status['status'] == 0:
            continue
        attempt = json.loads((path.parent/'attempt.json').read_text())
        failures.append(dict(attempt, worker_exit_status=status['status']))
        # Persistent workers may have finished earlier sources before a later WAN read failed.
        for source in (path.parent/'payload').glob('*.json'):
            receipt = json.loads(source.read_text())
            known_failed_bytes += receipt.get('root_requested_bytes', 0)
    return dict(scope=plan['scope'], planned_jobs=len(plan['shards']), planned_entries=plan['events'],
                planned_files=plan['files'], accepted_jobs=len(completed), accepted_files=len(ranges),
                accepted_entries=sum(row['entry_stop'] - row['entry_start'] for row in ranges),
                failed_worker_exits=len(failures), failed_attempts=failures,
                finished_source_requested_bytes_in_failed_jobs=known_failed_bytes,
                pending_job_indices=pending)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('plan', type=Path)
    p.add_argument('run', type=Path)
    p.add_argument('--output', type=Path)
    args = p.parse_args()
    snapshot = summarize(json.loads(args.plan.read_text()), args.run)
    if args.output:
        write_json(args.output, snapshot)
    print(json.dumps({key: value for key, value in snapshot.items()
                      if key not in ('pending_job_indices', 'failed_attempts')}))


if __name__ == '__main__':
    main()
