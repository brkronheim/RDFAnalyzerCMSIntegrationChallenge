#!/usr/bin/env python3
"""Export benchmark trial receipts without execution-site filesystem paths."""
import argparse
import json
from pathlib import Path

from coffea_reference import digest, write_json


def trial_record(run, trial):
    path = run / trial['label'] / 'receipt.json'
    if not path.exists():
        floor = run / trial['label'] / 'read-only.json'
        return trial | ({'read_only': json.loads(floor.read_text())} if floor.exists() else {})
    receipt = json.loads(path.read_text())
    fields = (
        'sample', 'lfn', 'entry_start', 'entry_stop', 'normalization', 'workload',
        'status', 'derivative', 'stage', 'mass_contract', 'upstream_revision', 'core_revision',
        'reference_driver_sha256', 'derivative_sha256', 'binary_sha256', 'input_product',
        'grouped_source_ranges', 'input_delivery', 'environment', 'transport', 'xrd_adaptor_traffic',
        'active_variations', 'event_loops', 'correction_evaluations', 'histogram_actions',
        'processed_events', 'skimmed_events', 'selected_by_variation', 'largest_node_defined_columns',
        'coffea_metrics', 'runner_cpu_seconds', 'runner_wall_seconds', 'worker_cpu_seconds',
        'execution_profile', 'child_wall_seconds', 'booking_wall_seconds', 'loop_wall_seconds',
        'histogram_output_wall_seconds', 'metadata_wall_seconds', 'materialized_buffers',
        'projected_branches', 'process_peak_rss_kib', 'peak_rss_kib', 'root_file_bytes_read',
        'root_file_read_calls', 'histogram_root_sha256', 'histogram_json_sha256',
    )
    return trial | {key: receipt[key] for key in fields if key in receipt}


def matrix_receipt(run):
    data = json.loads((run / 'matrix.json').read_text())
    hardware = (run / 'hardware.txt').read_text().splitlines()
    hardware_keys = ('Architecture:', 'Model name:', 'Thread(s) per core:', 'Socket(s):',
                     'Core(s) per socket:', 'CPU(s) scaling MHz:', 'CPU max MHz:', 'CPU min MHz:',
                     'PRETTY_NAME=')
    return {
        'batch_attempt': run.name.removesuffix('.results'),
        'case_sha256': data['case_sha256'],
        'hardware': [line for line in hardware if line.startswith(hardware_keys)],
        'trials': [trial_record(run, trial) for trial in data['trials']],
        'local_delivery': json.loads((run / 'local-delivery.json').read_text())
        if (run / 'local-delivery.json').exists() else None,
        'matrix_sha256': digest(run / 'matrix.json'),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('output', type=Path)
    parser.add_argument('runs', type=Path, nargs='+')
    args = parser.parse_args()
    write_json(args.output, {'runs': [matrix_receipt(run) for run in args.runs]})


if __name__ == '__main__':
    main()
