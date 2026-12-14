#!/usr/bin/env python3
"""Localize legacy weighted-bin differences to exact stage-three source groups."""
import argparse
import json
from pathlib import Path

import numpy as np
import uproot

from coffea_reference import digest, write_json


def load(path):
    return json.loads(path.read_text())


def moments(file, label):
    hist = file[label]
    return np.stack((hist.values(flow=True), hist.variances(flow=True))).astype(np.longdouble)


def localize(args):
    manifest = load(args.manifest)
    plan = load(args.plan)
    summary = load(args.run/'reduction/verified/summary.json')
    finalization = load(args.run/'finalization.json')
    contrast = load(args.contrast)
    if (digest(args.plan) != finalization['plan_sha256']
            or contrast['candidate_histogram_sha256'] != summary['histogram_sha256']):
        raise ValueError('Audit inputs differ from the finalized comparison')
    labels = sorted({row['variation'] for row in contrast['histogram_residuals']
                     if row['process'] == args.process})
    samples = {sample for sample, spec in manifest['samples'].items()
               if spec['metadata']['process'] == args.process}
    expected = {(row['sample'], row['lfn']) for shard in plan['shards'] for row in shard['ranges']
                if row['sample'] in samples}
    old = {}
    for name in args.legacy_accepted.read_text().splitlines():
        path = Path(name)
        row = load(path)
        key = row['sample'], row['lfn']
        if key in expected:
            if key in old or row['status'] != 'success':
                raise ValueError('Duplicate or unsuccessful historical source')
            old[key] = path.parent/'native/histograms.root', row['histogram_root_sha256']
    if old.keys() != expected:
        raise ValueError('Historical coverage is missing some source ranges')
    roots = {}
    for path in (args.run/'attempts').glob('*/accepted.json'):
        marker = load(path)
        if marker['plan_index'] in roots:
            raise ValueError('Duplicate accepted graph')
        roots[marker['plan_index']] = path.parent/'payload/native/histograms.root'
    result = []
    totals = {label: None for label in labels}
    for shard in plan['shards']:
        if shard['sample'] not in samples:
            continue
        index = shard['index']
        keys = [(row['sample'], row['lfn']) for row in shard['ranges']]
        with uproot.open(roots[index]) as new:
            differences = {label: moments(new, label) for label in labels}
        for key in keys:
            path, checksum = old[key]
            if digest(path) != checksum:
                raise ValueError(f'Historical histogram checksum changed for {key}')
            with uproot.open(path) as original:
                for label in labels:
                    differences[label] -= moments(original, label)
        states = []
        for label, delta in differences.items():
            totals[label] = delta.copy() if totals[label] is None else totals[label] + delta
            for j, column in enumerate(('sumw', 'sumw2')):
                for i in np.flatnonzero(abs(delta[j]) > (1e-9 if j == 0 else 1e-12)):
                    states.append(dict(label=label, moment=column, flow_index=int(i), delta=float(delta[j, i])))
        if states:
            result.append(dict(graph_index=index, sample=shard['sample'], source_lfns=[k[1] for k in keys],
                               differences=states))
    return dict(process=args.process, audited_source_files=len(expected), affected_groups=result,
                differential_bins={k: v.astype(float).tolist() for k, v in totals.items()})


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('manifest', 'plan', 'run', 'legacy_accepted', 'contrast', 'output'):
        parser.add_argument(name, type=Path)
    parser.add_argument('process')
    args = parser.parse_args()
    write_json(args.output, localize(args))


if __name__ == '__main__':
    main()
