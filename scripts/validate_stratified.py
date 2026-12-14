#!/usr/bin/env python3
"""Verify exact planned coverage and compare stock, optimized and finalized native outputs."""
import argparse
from collections import Counter
import json
from pathlib import Path

from coffea_reference import digest, write_json
from compare_coffea import compare as compare_coffea
from compare_histograms import compare as compare_native

SOURCE_FIELDS = ('sample', 'lfn', 'entry_start', 'entry_stop', 'normalization', 'upstream_revision')


def read(path):
    return json.loads(path.read_text())


def reference_receipts(directories):
    for directory in directories:
        yield from directory.glob('*.results/*/receipt.json')


def index(paths, ranges):
    found = {}
    for path in paths:
        identity = path.parent.name
        if identity not in ranges:
            continue
        receipt = read(path)
        if receipt['status'] != 'success':
            continue
        if identity in found:
            raise ValueError(f'Duplicate successful receipt for {identity}')
        if any(receipt[field] != ranges[identity][field] for field in SOURCE_FIELDS):
            raise ValueError(f'Source or denominator differs from the plan for {identity}')
        found[identity] = path.parent
    return found


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('plan', type=Path)
    parser.add_argument('full_native', type=Path)
    parser.add_argument('output', type=Path)
    parser.add_argument('--stock', type=Path, action='append', required=True)
    parser.add_argument('--optimized', type=Path, action='append', required=True)
    parser.add_argument('--coverage-only', action='store_true')
    args = parser.parse_args()
    plan = read(args.plan)
    ranges = {row['identity']: row for shard in plan['shards'] for row in shard['ranges']}
    if len(ranges) != plan['files'] or len({row['lfn'] for row in ranges.values()}) != plan['files']:
        raise ValueError('Plan must contain one range per official whole file')
    final = read(args.full_native / 'finalization.json')
    if (final['status'] != 'success' or not final['progress']['complete_accepted_coverage']
            or digest(args.full_native / 'accounting.json') != final['accounting_sha256']
            or digest(args.full_native / 'merged.json') != final['merged_histograms_sha256']):
        raise ValueError('Native source outputs are not from a verified full merge')
    accepted = args.full_native / 'accepted.txt'
    native = index((Path(line) for line in accepted.read_text().splitlines()), ranges)
    stock = index(reference_receipts(args.stock), ranges)
    optimized = index(reference_receipts(args.optimized), ranges)
    receipt = {
        'plan_sha256': digest(args.plan),
        'finalized_native_list_sha256': digest(accepted),
        'source_files': len(ranges),
        'planned_entries': plan['events'],
        'planned_sample_keys': len(plan['samples']),
        'missing': {name: sorted(ranges.keys() - results.keys()) for name, results
                    in [('stock', stock), ('optimized', optimized), ('native', native)]},
    }
    if args.coverage_only:
        write_json(args.output, receipt)
        return
    counts = Counter()
    records = []
    for identity in sorted(stock.keys() & optimized.keys() & native.keys()):
        row = ranges[identity]
        result = compare_coffea(stock[identity], optimized[identity])
        native_result = compare_native(stock[identity], native[identity])
        stock_receipt, optimized_receipt = result['reference_receipt'], result['candidate_receipt']
        counts['compared_entries'] += row['entry_stop'] - row['entry_start']
        counts['compared_files'] += 1
        counts['optimized_python_parity_files'] += result['matched']
        counts['native_parity_files'] += native_result['matched']
        counts['native_histogram_slices'] += native_result['slices']
        counts['stock_materialized_slices'] += native_result['coffea_materialized_slices']
        counts['files_with_nominal_yield'] += bool(read(native[identity] / 'receipt.json')
                                                  ['selected_by_variation']['nominal'])
        records.append({
            'identity': identity, 'sample': row['sample'], 'entries': row['entry_stop'] - row['entry_start'],
            'optimized_derivative': optimized_receipt['derivative'],
            'optimized_matches': result['matched'], 'optimized_max_absolute': result['max_absolute'],
            'native_matches': native_result['matched'], 'native_max_absolute': native_result['max_absolute'],
            'native_failures': native_result['failures'],
            'stock_cpu_seconds': stock_receipt['runner_cpu_seconds'],
            'optimized_cpu_seconds': optimized_receipt['runner_cpu_seconds'],
            'stock_requested_bytes': stock_receipt['coffea_metrics'].get('bytesread'),
            'optimized_requested_bytes': optimized_receipt['coffea_metrics'].get('bytesread'),
        })
    receipt.update(counts=counts, records=records)
    receipt['compared_sample_keys'] = len({row['sample'] for row in records})
    receipt['complete'] = not any(receipt['missing'].values())
    write_json(args.output, receipt)
    if not receipt['complete'] or any(not row['optimized_matches'] or not row['native_matches'] for row in records):
        raise SystemExit(1)


if __name__ == '__main__':
    main()
