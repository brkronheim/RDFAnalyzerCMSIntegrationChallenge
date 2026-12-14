#!/usr/bin/env python3
"""Compare accepted IC production coverage and weighted output under one arithmetic contract."""
import argparse
import json
import math
from pathlib import Path

import numpy as np

from coffea_reference import digest, write_json


def read_result(root):
    summary = json.loads((root / 'summary.json').read_text())
    data = {}
    for name, checksum in (('accepted-sources', 'accepted_sources_sha256'),
                           ('histograms', 'histogram_sha256'), ('axis-order', 'axis_order_sha256')):
        path = root / f'{name}.json'
        if digest(path) != summary[checksum]:
            raise ValueError(f'Finalized result checksum differs: {path}')
        data[name] = json.loads(path.read_text())
    return summary, data


def compare(reference, candidate, rtol=2e-6, atol=1e-8):
    left, a = read_result(reference)
    right, b = read_result(candidate)
    for key in ('files', 'entries', 'histogram_slices', 'skimmed'):
        if left[key] != right[key]:
            raise ValueError(f'Different accepted workload count for {key}')
    if left['policy']['mass_contract'] != right['policy']['mass_contract']:
        raise ValueError('Results use different mass arithmetic')
    if a['axis-order'] != b['axis-order']:
        raise ValueError('Pinned systematic-axis order differs by era')
    first = {row['identity']: row for row in a['accepted-sources']}
    second = {row['identity']: row for row in b['accepted-sources']}
    if first.keys() != second.keys() or len(first) != left['files']:
        raise ValueError('Accepted original source identities differ')
    gen_max = 0.
    source_residuals = []
    for key, row in first.items():
        peer = second[key]
        for field in ('entries', 'skimmed'):
            if row[field] != peer[field]:
                source_residuals.append(dict(identity=key, field=field, left=row[field], right=peer[field]))
        gen_max = max(gen_max, abs(row['gen_sumw'] - peer['gen_sumw']))
        if not math.isclose(row['gen_sumw'], peer['gen_sumw'], rel_tol=1e-10, abs_tol=1e-6):
            source_residuals.append(dict(identity=key, field='gen_sumw', left=row['gen_sumw'],
                                         right=peer['gen_sumw']))
    select_residuals = []
    for process in sorted(left['selected_by_process'].keys() | right['selected_by_process'].keys()):
        one = left['selected_by_process'].get(process, {})
        two = right['selected_by_process'].get(process, {})
        for label in sorted(one.keys() | two.keys()):
            if one.get(label, 0) != two.get(label, 0):
                select_residuals.append(dict(process=process, variation=label,
                                             left=one.get(label, 0), right=two.get(label, 0)))
    moments, failures = compare_histograms(a['histograms'], b['histograms'], rtol, atol)
    return dict(matched=not (source_residuals or select_residuals or failures),
                mass_contract=left['policy']['mass_contract'], files=left['files'], entries=left['entries'],
                histogram_slices=left['histogram_slices'], moments=moments,
                reference_histogram_sha256=left['histogram_sha256'],
                candidate_histogram_sha256=right['histogram_sha256'], histogram_rtol=rtol, histogram_atol=atol,
                max_absolute_source_gen_sumw=gen_max, source_residuals=source_residuals,
                selection_residuals=select_residuals, histogram_residuals=failures)


def compare_histograms(first_hist, second_hist, rtol, atol):
    if first_hist.keys() != second_hist.keys():
        raise ValueError('Output processes differ')
    moments = {key: dict(max_absolute=0., sum_absolute=0., unequal_bins=0, outside_tolerance=0)
               for key in ('sumw', 'sumw2')}
    failures = []
    for process, states in first_hist.items():
        if states.keys() != second_hist[process].keys():
            raise ValueError(f'Variation axes differ for {process}')
        for label, hist in states.items():
            other = second_hist[process][label]
            if hist['edges'] != other['edges']:
                raise ValueError(f'Bin edges differ for {process}/{label}')
            for field, summary in moments.items():
                x, y = np.array(hist[field]), np.array(other[field])
                if x.shape != y.shape:
                    raise ValueError(f'Bin inventory differs for {process}/{label}/{field}')
                delta = abs(x-y)
                outside = delta > (atol + rtol * np.maximum(abs(x), abs(y)))
                summary['max_absolute'] = max(summary['max_absolute'], float(delta.max()))
                summary['sum_absolute'] += float(delta.sum())
                summary['unequal_bins'] += int(np.count_nonzero(delta))
                summary['outside_tolerance'] += int(np.count_nonzero(outside))
                for i in np.flatnonzero(outside):
                    failures.append(dict(process=process, variation=label, moment=field, flow_index=int(i),
                                         left=float(x[i]), right=float(y[i])))
    return moments, failures


def compare_historical(reference, candidate, rtol=2e-6, atol=1e-8):
    legacy = json.loads(reference.read_text())
    current, results = read_result(candidate)
    if (legacy['scope'] != 'complete pinned manifest' or current['scope'] != legacy['scope']
            or legacy['files'] != current['files'] or legacy['events'] != current['entries']):
        raise ValueError('Historical and common-contract production coverage differs')
    moments, residuals = compare_histograms(legacy['histograms'], results['histograms'], rtol, atol)
    return dict(historical=True, files=current['files'], entries=current['entries'],
                histogram_slices=current['histogram_slices'], current_mass_contract=current['policy']['mass_contract'],
                historical_merge_sha256=digest(reference), candidate_histogram_sha256=current['histogram_sha256'],
                histogram_rtol=rtol, histogram_atol=atol, moments=moments, histogram_residuals=residuals)

def main():
    p = argparse.ArgumentParser(description=__doc__)
    for name in ('reference', 'candidate', 'output'):
        p.add_argument(name, type=Path)
    p.add_argument('--historical', action='store_true',
                   help='Record differences from the legacy full native merge separately from same-contract parity')
    args = p.parse_args()
    result = (compare_historical if args.historical else compare)(args.reference, args.candidate)
    write_json(args.output, result)
    if args.historical:
        print(f"{result['files']} legacy sources, {len(result['histogram_residuals'])} weighted-bin residuals")
        return
    print(f"{result['files']} files, {result['entries']} entries, {result['histogram_slices']} slices,"
          f" matched={result['matched']}")
    raise SystemExit(not result['matched'])


if __name__ == '__main__':
    main()
