#!/usr/bin/env python3
"""Validate the Python-authored MC graph and independent persistent-source slices."""
import argparse
import json
import math
from pathlib import Path

import numpy as np
import uproot

from coffea_reference import digest, write_json

RTOL = 2e-6
ATOL = 1e-8


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('native', type=Path)
    parser.add_argument('python', type=Path)
    parser.add_argument('output', type=Path)
    args = parser.parse_args()
    native = json.loads((args.native / 'receipt.json').read_text())
    root = args.native / 'native/histograms.root'
    if native['mass_contract'] != 'binary64' or digest(root) != native['histogram_root_sha256']:
        raise ValueError('A verified binary64 native result is required')
    reads = [
        json.loads((args.python / name / str(index) / 'result.json').read_text())
        for name, index in [('fresh', 0), ('persistent', 0), ('persistent', 1)]
    ]
    fresh, *persistent = reads
    if fresh['histograms'] != persistent[0]['histograms'] or fresh['counts'] != persistent[0]['counts']:
        raise ValueError('The repeated first range changed with persistent execution')
    if sum(row['counts']['entries'] for row in persistent) != native['processed_events']:
        raise ValueError('Incorrect persistent source coverage')
    if sum(row['counts']['skimmed'] for row in persistent) != native['skimmed_events']:
        raise ValueError('Initial skim count differs')
    if math.fsum(row['sums']['generator_sum'] for row in persistent) != native['raw_generator_sum']:
        raise ValueError('Stored Events generator-weight sums differ')
    differences = []
    max_absolute = {'sumw': 0., 'sumw2': 0.}
    with uproot.open(root) as reference:
        labels = reference.keys(cycle=False)
        for row in reads:
            if row['histogram_order'] != labels or row['event_loops'] != 1:
                raise ValueError('Invalid Python histogram ordering or event-loop count')
        for label in labels:
            active = label if label in native['active_variations'] else 'nominal'
            selected = sum(row['counts'][active] for row in persistent)
            if selected != native['selected_by_variation'].get(label, native['selected_by_variation']['nominal']):
                differences.append({'label': label, 'field': 'selected_count', 'python': selected})
            original = reference[label]
            if any(not np.array_equal(row['histograms'][label]['edges'], original.axis().edges()) for row in reads):
                differences.append({'label': label, 'field': 'edges'})
            for name, expected in [('sumw', original.values(flow=True)), ('sumw2', original.variances(flow=True))]:
                values = sum(np.asarray(row['histograms'][label][name]) for row in persistent)
                max_absolute[name] = max(max_absolute[name], float(np.abs(values - expected).max()))
                if not np.allclose(values, expected, rtol=RTOL, atol=ATOL):
                    differences.append({'label': label, 'field': name})
    report = {'matched': not differences, 'differences': differences, 'maximum_absolute': max_absolute,
              'rtol': RTOL, 'atol': ATOL, 'native_source': {k: native[k] for k in
              ('sample', 'lfn', 'entry_start', 'entry_stop', 'normalization', 'processed_events')},
              'histogram_slices': len(labels), 'flow_and_variance': True,
              'fixed_input_fresh_repeat_is_exact': True,
              'python_executions': [{key: row[key] for key in ('timing', 'compilation', 'session', 'peak_rss_kib')}
                                    for row in reads],
              'byte_bridge': {
                  mode: json.loads((args.python / f'uint8-{mode}' / 'result.json').read_text())
                  for mode in ('direct', 'widened')
              }}
    write_json(args.output, report)
    raise SystemExit(not report['matched'])


if __name__ == '__main__':
    main()
