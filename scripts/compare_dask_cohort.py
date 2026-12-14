#!/usr/bin/env python3
"""Compare distributed histogram payloads by their explicit process and systematic labels."""
import argparse
import json
from pathlib import Path

import numpy as np

from coffea_reference import digest, write_json
from condor_accounting import account
from merge_campaign import read_receipts, reduce_histograms


def read(path):
    trial = json.loads((path / 'receipt.json').read_text())
    histogram = path / 'histograms.json'
    if digest(histogram) != trial['histogram_sha256']:
        raise ValueError(f'Invalid histogram checksum for {path.name}')
    return trial, json.loads(histogram.read_text())['CMS_WORKSHOP']['workshop_mtt']


def compare(expected, returned):
    if expected['edges'] != returned['edges']:
        raise ValueError('Different Dask observable binning')
    dimensions = ('process', 'variation')
    reorder = []
    for axis in dimensions:
        if set(expected[axis]) != set(returned[axis]):
            raise ValueError(f'Different Dask {axis} inventory')
        reorder.append([returned[axis].index(label) for label in expected[axis]])
    differences = {}
    for kind in ('sumw', 'sumw2'):
        left = np.asarray(expected[kind])
        right = np.asarray(returned[kind])[:, reorder[0], :][:, :, reorder[1]]
        differences[kind] = float(np.abs(right-left).max(initial=0.))
        differences[f'{kind}_matches'] = bool(np.allclose(left, right, rtol=2e-6, atol=1e-8))
    differences['axis_order_matches'] = {axis: expected[axis] == returned[axis] for axis in dimensions}
    return differences


def native_comparison(path, plan_file, manifest_file, reference, expected):
    plan = json.loads(plan_file.read_text())
    ranges = [row for shard in plan['shards'] for row in shard['ranges']]
    manifest = json.loads(manifest_file.read_text())
    plan.update(files=len(ranges), events=sum(row['entry_stop'] for row in ranges),
                manifest_sha256=digest(manifest_file))
    if reference['plan_sha256'] != digest(plan_file) or reference['input_events'] != plan['events']:
        raise ValueError('Native run and distributed worker cohort differ')
    paths = sorted(path.glob('*/receipt.json'))
    accepted, _ = read_receipts(paths, plan, {})
    native = reduce_histograms(accepted, manifest)
    candidate = {key: expected[key] for key in ('edges', 'process', 'variation')}
    shape = np.asarray(expected['sumw']).shape
    moments = {name: np.zeros(shape) for name in ('sumw', 'sumw2')}
    for process, slices in native.items():
        for label, weighted in slices.items():
            if weighted['edges'] != expected['edges']:
                raise ValueError('Native and distributed bins differ')
            if process not in expected['process'] or label not in expected['variation']:
                if any(np.any(weighted[moment]) for moment in moments):
                    raise ValueError(f'Distributed output omits populated slice {process}/{label}')
                continue
            for moment in moments:
                moments[moment][:, expected['process'].index(process),
                                expected['variation'].index(label)] = weighted[moment]
    rows = [receipt for _, receipt, _ in accepted.values()]
    return {'parity': compare(expected, candidate | moments),
            'files': len(rows), 'input_entries': reference['input_events'],
            'native_worker_cpu_seconds': sum(row['worker_cpu_seconds'] for row in rows),
            'native_TFile_bytes_read': sum(row['root_file_bytes_read'] for row in rows)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('output', type=Path)
    parser.add_argument('reference', type=Path)
    parser.add_argument('candidates', type=Path, nargs='*')
    parser.add_argument('--history', type=Path, action='append', default=[])
    parser.add_argument('--native', type=Path, nargs=3, metavar=('OUTPUTS', 'PLAN', 'MANIFEST'))
    args = parser.parse_args()
    ref, expected = read(args.reference)
    results = []
    for path in args.candidates:
        receipt, histogram = read(path)
        if any(ref[key] != receipt[key] for key in ('plan_sha256', 'input_events', 'source_files')):
            raise ValueError(f'Different logical workload for {path.name}')
        results.append({'receipt': receipt, 'parity': compare(expected, histogram)})
    native = native_comparison(*args.native, ref, expected) if args.native else None
    write_json(args.output, {'reference': ref, 'candidates': results, 'native_source_control': native,
                             'campaign_accounts': {path.stem: account(path) for path in args.history}})
    comparisons = [*results, native] if native else results
    raise SystemExit(any(not all(row['parity'][f'{name}_matches'] for name in ('sumw', 'sumw2'))
                         for row in comparisons))


if __name__ == '__main__':
    main()
