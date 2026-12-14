#!/usr/bin/env python3
"""Compare native multi-file graph amortization at fixed official source coverage."""
import argparse
from collections import defaultdict
import json
import math
from pathlib import Path

import numpy as np
import uproot

from coffea_reference import write_json
from compare_native_ranges import read


def summarize(run):
    grouped = defaultdict(list)
    incomplete = defaultdict(list)
    receipts = json.loads((run / 'matrix.json').read_text())['trials']
    for trial in receipts:
        size = int(trial['label'].split('-')[1])
        if trial.get('returncode', 0) != 0:
            incomplete[size].append(trial)
            continue
        worker, root = read(run / trial['label'])
        grouped[size].append((worker, root, trial))
    reference = None
    records = []
    for size, rows in sorted(grouped.items()):
        if size in incomplete:
            continue
        domains = []
        outputs = {}
        counts = defaultdict(int)
        file_cpu = file_wall = booking = 0.
        for receipt, root, trial in rows:
            domains.extend(tuple(row[key] for key in ('lfn', 'entry_start', 'entry_stop'))
                           for row in (receipt.get('grouped_source_ranges') or [receipt]))
            for label, selected in receipt['selected_by_variation'].items():
                counts[label] += selected
            file_cpu += trial['whole_process_cpu_seconds']
            file_wall += trial['whole_process_wall_seconds']
            booking += receipt['booking_wall_seconds']
            with uproot.open(root) as source:
                for label in source.keys(cycle=False):
                    weighted = source[label]
                    axes = weighted.axis().edges()
                    moments = np.stack((weighted.values(flow=True), weighted.variances(flow=True))).astype(np.longdouble)
                    if label not in outputs:
                        outputs[label] = axes, moments
                    else:
                        axis, accumulated = outputs[label]
                        if not np.array_equal(axis, axes):
                            raise ValueError('Grouped file changed the mass axis')
                        accumulated += moments
        if len(domains) != len(set(domains)):
            raise ValueError('Duplicate source range in grouped workload')
        if reference is None:
            reference = set(domains), outputs, counts
        ref_domains, ref_histograms, ref_counts = reference
        if set(domains) != ref_domains or outputs.keys() != ref_histograms.keys() or counts != ref_counts:
            raise ValueError('Different source coverage, labels or accepted entries')
        max_absolute = np.zeros(2)
        matched = True
        for label, (axis, moments) in outputs.items():
            ref_axis, ref_moments = ref_histograms[label]
            if not np.array_equal(axis, ref_axis):
                raise ValueError('Different axes across grouping configurations')
            max_absolute = np.maximum(max_absolute, np.abs(moments - ref_moments).max(axis=1))
            matched &= bool(np.allclose(moments, ref_moments, rtol=2e-6, atol=1e-8))
        records.append({
            'files_per_chain': size, 'source_files': len(domains), 'processes': len(rows),
            'entries': sum(row[2]-row[1] for row in domains), 'histogram_slices': len(outputs),
            'matched': matched, 'max_abs_sumw': float(max_absolute[0]), 'max_abs_sumw2': float(max_absolute[1]),
            'whole_process_cpu_seconds': file_cpu, 'serial_process_wall_seconds': file_wall,
            'native_booking_wall_seconds': booking,
            'raw_generator_sum': math.fsum(receipt['raw_generator_sum'] for receipt, _, _ in rows),
            'root_file_bytes_read': sum(receipt['root_file_bytes_read'] for receipt, _, _ in rows),
            'peak_rss_kib': max(receipt['peak_rss_kib'] for receipt, _, _ in rows),
        })
    return {'trial': run.name.removesuffix('.results'), 'records': records,
            'failed_configurations': dict(sorted(incomplete.items()))}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('output', type=Path)
    parser.add_argument('runs', type=Path, nargs='+')
    args = parser.parse_args()
    results = [summarize(path) for path in args.runs]
    write_json(args.output, {'runs': results})
    raise SystemExit(any(not record['matched'] for run in results for record in run['records']))


if __name__ == '__main__':
    main()
