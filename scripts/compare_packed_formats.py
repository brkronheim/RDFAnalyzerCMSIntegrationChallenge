#!/usr/bin/env python3
"""Compare exact packed Coffea source outputs on TTree and RNTuple."""
import argparse
import json
import math
from pathlib import Path

import numpy as np

from coffea_reference import digest, write_json
from compare_production import read_result
from finalize_production import discover


def ledger(plan_path, run, verified):
    plan = json.loads(plan_path.read_text())
    summary, data = read_result(verified or run/'reduction/verified')
    if summary['policy']['backend'] != 'coffea':
        raise ValueError('The format comparison requires the packed Coffea producer')
    completed = discover(plan, run)
    jobs = {row['index']: row for row in plan['shards']}
    sources = {}
    for index, (attempt, marker) in completed.items():
        output = attempt/'payload'
        expected = jobs[index]['ranges']
        stdout = run/f"{marker['attempt']}.out"
        host = stdout.read_text().splitlines() if stdout.is_file() else []
        for row in expected:
            sources[row['identity']] = output, host[0] if host else None, marker['chunk_size']
    expected = {row['identity']: row for row in data['accepted-sources']}
    if sources.keys() != expected.keys():
        raise ValueError('Packed source snapshots disagree with finalized acceptance')
    return summary, expected, sources


def compare(ttree, rntuple):
    first, left, first_paths = ttree
    second, right, second_paths = rntuple
    if (first['policy']['product'], second['policy']['product']) != ('ttree', 'rntuple'):
        raise ValueError('Supply original TTree and verified RNTuple output in that order')
    if not right.keys() <= left.keys():
        raise ValueError('RNTuple output contains sources absent from the TTree comparison')
    cpu = {'ttree': [], 'rntuple': []}
    matched_cpu = {'ttree': [], 'rntuple': []}
    payload = {'ttree': 0, 'rntuple': 0}
    errors = []
    zero_residual_sources = matched_host = matched_entries = different_work_item_policy = 0
    maximum = [0., 0.]
    for key, r in right.items():
        l = left[key]
        pa, ha, ca = first_paths[key]
        pb, hb, cb = second_paths[key]
        different_work_item_policy += int(ca != cb)
        if (l['entries'] != r['entries'] or l['skimmed'] != r['skimmed']
                or not math.isclose(l['gen_sumw'], r['gen_sumw'], rel_tol=1e-10, abs_tol=1e-6)):
            errors.append(dict(identity=key, reason='source event bookkeeping differs'))
        files = [path/f'{key}.npz' for path in (pa, pb)]
        if any(digest(path) != row['histogram_sha256'] for path, row in zip(files, (l, r), strict=True)):
            raise ValueError(f'Packed histogram checksum changed for {key}')
        a, b = [json.loads(path.with_suffix('.json').read_text()) for path in files]
        if (a['labels'] != b['labels'] or a['selected_by_variation'] != b['selected_by_variation']
                or a['source']['normalization'] != b['source']['normalization']):
            errors.append(dict(identity=key, reason='systematic axes or selected event counts differ'))
        with np.load(files[0], allow_pickle=False) as va, np.load(files[1], allow_pickle=False) as vb:
            if not np.array_equal(va['edges'], vb['edges']):
                raise ValueError(f'Packed format bin edges differ for {key}')
            x, y = va['values'], vb['values']
        residual = np.abs(x-y)
        maxima = residual.max(axis=(1, 2))
        maximum = np.maximum(maximum, maxima).tolist()
        if np.any(residual > 1e-8 + 2e-6*np.maximum(abs(x), abs(y))):
            errors.append(dict(identity=key, reason='weighted output differs', max_absolute=maxima.tolist()))
        zero_residual_sources += int(np.array_equal(x, y))
        for kind, row in (('ttree', l), ('rntuple', r)):
            cpu[kind].append(row['worker_cpu_seconds'])
            payload[kind] += row['requested_bytes']
        if ha == hb and ha is not None and ca == cb:
            matched_host += 1
            matched_entries += r['entries']
            matched_cpu['ttree'].append(l['worker_cpu_seconds'])
            matched_cpu['rntuple'].append(r['worker_cpu_seconds'])
    return dict(matched=not errors, files=len(right), entries=second['entries'],
                exactly_equal_source_histograms=zero_residual_sources, max_absolute=maximum, errors=errors,
                sources_with_different_work_item_limits=different_work_item_policy,
                matched_source_cpu_seconds={k:math.fsum(v) for k,v in cpu.items()}, requested_bytes=payload,
                same_host_subset=dict(files=matched_host, entries=matched_entries,
                                      matched_source_cpu_seconds={k:math.fsum(v) for k,v in matched_cpu.items()}),
                boundary='Per-source process CPU and Uproot requested bytes, excluding shared worker setup')


def main():
    p = argparse.ArgumentParser(description=__doc__)
    for name in ('ttree_plan', 'ttree_run', 'rntuple_plan', 'rntuple_run', 'output'):
        p.add_argument(name, type=Path)
    p.add_argument('--ttree-verified', type=Path)
    p.add_argument('--rntuple-verified', type=Path)
    args = p.parse_args()
    result = compare(ledger(args.ttree_plan, args.ttree_run, args.ttree_verified),
                     ledger(args.rntuple_plan, args.rntuple_run, args.rntuple_verified))
    write_json(args.output, result)
    print(f"{result['files']} sources, {result['entries']} entries, matched={result['matched']}")
    raise SystemExit(not result['matched'])


if __name__ == '__main__':
    main()
