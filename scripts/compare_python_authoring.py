#!/usr/bin/env python3
"""Compare Python-booked compiled kernels with the Python/Numba authoring lane."""
import argparse
import json
from pathlib import Path

import numpy as np

from coffea_reference import write_json


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('run', type=Path)
    parser.add_argument('output', type=Path)
    args = parser.parse_args()
    records = []
    for source in sorted((args.run / 'numba').glob('*/result.json')):
        target = args.run / 'compiled' / source.parent.name / 'result.json'
        numba, native = (json.loads(path.read_text()) for path in (source, target))
        for key in ('source_range', 'histogram_order', 'counts', 'sums', 'event_loops'):
            if numba[key] != native[key]:
                raise ValueError(f'Python authoring modes disagree on {key}')
        maxima = {'sumw': 0., 'sumw2': 0.}
        matched = True
        for label in numba['histogram_order']:
            left, right = numba['histograms'][label], native['histograms'][label]
            if left['edges'] != right['edges']:
                raise ValueError(f'Changed axis for {label}')
            for moment in maxima:
                a, b = np.asarray(left[moment]), np.asarray(right[moment])
                maxima[moment] = max(maxima[moment], float(np.abs(a-b).max(initial=0)))
                matched &= bool(np.allclose(a, b, rtol=2e-6, atol=1e-8))
        fields = ('authoring_mode', 'timing', 'compilation', 'session', 'peak_rss_kib')
        records.append({'source': numba['source_range'], 'matched': matched,
                        'max_absolute': maxima, 'histogram_slices': len(numba['histogram_order']),
                        'numba': {key: numba[key] for key in fields},
                        'compiled': {key: native[key] for key in fields}})
    if not records:
        raise ValueError('No matched Python authoring outputs found')
    write_json(args.output, {'source_ranges': records})
    raise SystemExit(any(not row['matched'] for row in records))


if __name__ == '__main__':
    main()
