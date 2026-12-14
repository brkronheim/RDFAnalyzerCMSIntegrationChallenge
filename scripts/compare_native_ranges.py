#!/usr/bin/env python3
"""Verify native control and transport histograms against the same logical inputs."""
import argparse
import json
from pathlib import Path

import numpy as np
import uproot

from coffea_reference import digest, write_json

FIELDS = ('sample', 'lfn', 'entry_start', 'entry_stop', 'normalization', 'workload',
          'upstream_revision', 'payload_receipt_sha256', 'physics_contract_sha256', 'mass_contract',
          'grouped_source_ranges', 'processed_events', 'skimmed_events', 'selected_by_variation',
          'raw_generator_sum')


def read(directory):
    receipt = json.loads((directory / 'receipt.json').read_text())
    path = directory / 'native/histograms.root'
    if receipt['status'] != 'success' or digest(path) != receipt['histogram_root_sha256']:
        raise ValueError(f'Incomplete or corrupted output for {directory.name}')
    return receipt, path


def compare(reference, candidate):
    expected, first = read(reference)
    actual, second = read(candidate)
    if mismatches := [key for key in FIELDS if expected.get(key) != actual.get(key)]:
        raise ValueError(f'Inconsistent native source or bookkeeping fields {mismatches}')
    failures = []
    with uproot.open(first) as left, uproot.open(second) as right:
        labels = left.keys(cycle=False)
        if labels != right.keys(cycle=False):
            raise ValueError('Native slice order differs')
        for label in labels:
            a, b = left[label], right[label]
            for name, x, y in [('axis', a.axis().edges(), b.axis().edges()),
                               ('sumw', a.values(flow=True), b.values(flow=True)),
                               ('sumw2', a.variances(flow=True), b.variances(flow=True))]:
                if not np.array_equal(x, y):
                    failures.append({'label': label, 'field': name})
    return {'matched': not failures, 'slices': len(labels), 'failures': failures,
            'reference_output_sha256': expected['histogram_root_sha256'],
            'candidate_output_sha256': actual['histogram_root_sha256']}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('reference', type=Path)
    parser.add_argument('output', type=Path)
    parser.add_argument('candidates', type=Path, nargs='+')
    args = parser.parse_args()
    results = []
    for candidate in args.candidates:
        results.append({'trial': candidate.parent.name, 'label': candidate.name,
                        **compare(args.reference, candidate)})
    write_json(args.output, {'results': results})
    raise SystemExit(any(not row['matched'] for row in results))


if __name__ == '__main__':
    main()
