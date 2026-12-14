#!/usr/bin/env python3
"""Reconcile source job allocations and accepted file-phase timers."""
import argparse
from collections import defaultdict
import json
from pathlib import Path
from statistics import median

from coffea_reference import digest, write_json


def summarize(rows):
    fields = ('processed_events', 'child_wall_seconds', 'booking_wall_seconds', 'loop_wall_seconds',
              'histogram_output_wall_seconds', 'worker_cpu_seconds', 'root_file_bytes_read',
              'root_file_read_calls')
    values = {field: [row[field] for row in rows] for field in fields}
    result = {field: sum(values[field]) for field in fields}
    result['files'] = len(rows)
    result['median_file_seconds'] = median(values['child_wall_seconds'])
    result['median_booking_seconds'] = median(values['booking_wall_seconds'])
    result['events_per_executable_cpu_second'] = result['processed_events'] / result['worker_cpu_seconds']
    result['events_per_summed_child_wall_second'] = result['processed_events'] / result['child_wall_seconds']
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('run', type=Path)
    parser.add_argument('output', type=Path)
    args = parser.parse_args()
    run = args.run
    final = json.loads((run / 'finalization.json').read_text())
    accounting = run / 'accounting.json'
    if final['status'] != 'success' or digest(accounting) != final['accounting_sha256']:
        raise ValueError('Expected finalized source accounting')
    totals = json.loads(accounting.read_text())
    size_groups = defaultdict(list)
    sample_groups = defaultdict(list)
    rows = []
    for receipt_path in (run / 'accepted.txt').read_text().splitlines():
        row = json.loads(Path(receipt_path).read_text())
        events = row['processed_events']
        size = ('under-50k' if events < 50_000 else '50k-to-249999' if events < 250_000
                else '250k-to-999999' if events < 1_000_000 else 'one-million-or-more')
        size_groups[size].append(row)
        sample_groups[row['sample'].split('_')[0]].append(row)
        rows.append(row)
    aggregate = summarize(rows)
    if (len(rows), aggregate['processed_events']) != (final['progress']['expected_files'],
                                                       final['progress']['expected_events']):
        raise ValueError('Source counts differ from finalization')
    allocation = totals['allocated_cpu_slot_seconds']
    cpu = totals['remote_cpu_seconds_from_event_log']
    write_json(args.output, {'finalization_sha256': digest(run / 'finalization.json'),
                             'allocation_seconds': allocation,
                             'condor_worker_cpu_seconds': cpu,
                             'accepted': aggregate,
                             'allocated_minus_summed_accepted_child_seconds': allocation - aggregate['child_wall_seconds'],
                             'condor_minus_accepted_executable_cpu_seconds':
                                 cpu['success'] + cpu['failed'] - aggregate['worker_cpu_seconds'],
                             'file_size_classes': {name: summarize(group) for name, group in size_groups.items()},
                             'sample_key_prefixes': {name: summarize(group) for name, group in sample_groups.items()},
                             'boundary': ('Phase timers are wall inside accepted child processes. Read waits and '
                                          'decompression can overlap analysis and cannot be separated from these receipts. '
                                          'Residuals include wrapper work, delivery, failures and measurement boundaries.')})


if __name__ == '__main__':
    main()
