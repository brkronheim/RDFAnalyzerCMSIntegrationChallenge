#!/usr/bin/env python3
"""Account for actual slot use and verify native scaling outputs over a sealed plan."""
import argparse
import json
import math
from pathlib import Path
from time import perf_counter, process_time

from coffea_reference import digest, write_json
from condor_accounting import account
from merge_campaign import read_receipts, reduce_histograms


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('plan', type=Path)
    parser.add_argument('manifest', type=Path)
    parser.add_argument('output', type=Path)
    parser.add_argument('run', type=Path, nargs='+')
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=False)
    plan = json.loads(args.plan.read_text())
    manifest = json.loads(args.manifest.read_text())
    if digest(args.manifest) != plan['manifest_sha256']:
        raise ValueError('Scaling plan was sealed to a different source catalog')
    lanes = []
    reference = None
    for run in args.run:
        wall, cpu = perf_counter(), process_time()
        paths = sorted(path for path in run.glob('*.results/*/receipt.json')
                       if json.loads(path.read_text())['status'] == 'success')
        accepted, fingerprint = read_receipts(paths, plan, {})
        measurements = [row for _, row, _ in accepted.values()]
        histograms = reduce_histograms(accepted, manifest)
        matches = histograms == reference if reference is not None else True
        if reference is None:
            reference = histograms
        name = run.name
        reduced = args.output / f'{name}.histograms.json'
        write_json(reduced, histograms)
        resources = account(sorted(run.glob('*.events')))
        active = resources['union_active_seconds']
        slots = resources['allocated_cpu_slot_seconds']
        submit = resources['submit_to_terminal_seconds']
        remote = resources['remote_cpu_seconds_from_event_log']
        cpu_all = remote['success'] + remote['failed']
        resources['output'] = {
            'workload': 'configured-systematics',
            'input_entries': plan['events'],
            'source_files': plan['files'],
            'sample_keys': len({sample for sample, _ in accepted}),
            'runtime_fingerprint': fingerprint,
            'histogram_sha256': digest(reduced),
            'native_reduction_matches_first_lane': matches,
            'peak_worker_rss_kib': max(row['peak_rss_kib'] for row in measurements),
            'accepted_root_bytes_read': sum(row['root_file_bytes_read'] for row in measurements),
            'accepted_worker_cpu_seconds': math.fsum(row['worker_cpu_seconds'] for row in measurements),
            'comparison_reduce_wall_seconds': perf_counter() - wall,
            'comparison_reduce_cpu_seconds': process_time() - cpu,
        }
        resources['rates'] = {
            'active_events_per_second': plan['events'] / active,
            'submit_to_terminal_events_per_second': plan['events'] / submit,
            'events_per_worker_cpu_second': plan['events'] / cpu_all,
            'events_per_allocated_slot_second': plan['events'] / slots,
            'worker_cpu_utilization': cpu_all / slots,
            'max_active_workers': max(row['workers'] for row in resources['timeline']),
        }
        write_json(args.output / f'{name}.accounting.json', resources)
        lanes.append({'lane': name, **resources['output'], **resources['rates'],
                      'union_active_seconds': active, 'submit_to_terminal_seconds': submit,
                      'allocated_cpu_slot_seconds': slots, 'worker_cpu_seconds': cpu_all})
    write_json(args.output / 'summary.json', {'plan_sha256': digest(args.plan), 'lanes': lanes})
    if any(not result['native_reduction_matches_first_lane'] for result in lanes):
        raise SystemExit(1)


if __name__ == '__main__':
    main()
