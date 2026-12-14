#!/usr/bin/env python3
"""Reconcile returned Coffea source ranges with actual Condor allocation."""
import argparse
import json
import math
from pathlib import Path

from coffea_reference import digest, write_json
from condor_accounting import account
from validate_stratified import index, reference_receipts


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('plan', type=Path)
    parser.add_argument('output', type=Path)
    parser.add_argument('runs', type=Path, nargs='+')
    args = parser.parse_args()
    plan = json.loads(args.plan.read_text())
    expected = {row['identity']: row for shard in plan['shards'] for row in shard['ranges']}
    accepted = index(reference_receipts(args.runs), expected)
    if accepted.keys() != expected.keys():
        raise ValueError(f'Missing {len(expected.keys() - accepted.keys())} accepted Coffea ranges')
    receipts = [json.loads((folder / 'receipt.json').read_text()) for folder in accepted.values()]
    accounting = account(sorted(path for run in args.runs for path in run.glob('*.events')))
    cpu = accounting['remote_cpu_seconds_from_event_log']
    total_cpu = cpu['success'] + cpu['failed']
    allocated = accounting['allocated_cpu_slot_seconds']
    analysis_cpu = math.fsum(row['runner_cpu_seconds'] for row in receipts)
    known_bytes = [row['coffea_metrics'].get('bytesread') for row in receipts]
    accounting['accepted'] = {
        'plan_sha256': digest(args.plan), 'events': plan['events'], 'ranges': len(accepted),
        'files_by_derivative': {mode: sum(row['derivative'] == mode for row in receipts)
                                for mode in sorted({row['derivative'] for row in receipts})},
        'peak_reported_rss_kib': max(row['process_peak_rss_kib'] for row in receipts),
        'runner_cpu_seconds': analysis_cpu,
        'requested_bytes': sum(known_bytes) if None not in known_bytes else None,
        'worker_cpu_seconds_per_million_entries': total_cpu / (plan['events']/1e6),
        'events_per_active_second': plan['events'] / accounting['union_active_seconds'],
        'events_per_end_to_end_second': plan['events'] / accounting['submit_to_terminal_seconds'],
        'events_per_worker_cpu_second': plan['events'] / total_cpu,
        'events_per_allocated_slot_second': plan['events'] / allocated,
        'worker_cpu_utilization': total_cpu / allocated,
        'max_active_workers': max(row['workers'] for row in accounting['timeline']),
    }
    write_json(args.output, accounting)


if __name__ == '__main__':
    main()
