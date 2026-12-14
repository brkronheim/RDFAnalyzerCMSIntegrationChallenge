#!/usr/bin/env python3
"""Choose official whole files using sealed metadata and no timing or yield observations."""
import argparse
from collections import Counter, defaultdict
import hashlib
import json
from pathlib import Path

from coffea_reference import digest, write_json
from plan_campaign import make_plan, source_records


def choose(manifest, records, target, seed):
    groups = defaultdict(list)
    by_sample = defaultdict(list)
    for key in records:
        sample, lfn = key
        info = manifest['samples'][sample]['metadata']
        group = info['year'], info['process']
        rank = hashlib.sha256(f'{seed}\0{sample}\0{lfn}'.encode()).digest()
        by_sample[sample].append((rank, key))
        groups[group].append((rank, key))
    selected = {min(rows)[1] for rows in by_sample.values()}
    total = sum(row['entries'] for row in records.values())
    sample_totals = Counter()
    for key in selected:
        sample_totals[key[0]] += records[key]['entries']
    for stratum, rows in sorted(groups.items()):
        population = sum(records[key]['entries'] for _, key in rows)
        goal = target * population / total
        covered = sum(sample_totals[sample] for sample in {key[0] for _, key in rows})
        for _, key in sorted(rows):
            if covered >= goal:
                break
            if key not in selected:
                selected.add(key)
                covered += records[key]['entries']
    return selected


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('manifest', type=Path)
    parser.add_argument('catalog', type=Path)
    parser.add_argument('output', type=Path)
    parser.add_argument('--target-events', type=int, default=105_000_000)
    parser.add_argument('--shard-events', type=int, default=1_700_000)
    parser.add_argument('--seed', default='ic-stage2-stratified-v1')
    args = parser.parse_args()
    manifest = json.loads(args.manifest.read_text())
    checksum = digest(args.manifest)
    records = source_records(args.catalog, manifest, checksum)
    selection = choose(manifest, records, args.target_events, args.seed)
    plan = make_plan(manifest, checksum, records, sorted(manifest['samples']), args.shard_events,
                     False, selection=selection)
    plan['sampling'] = {'seed': args.seed, 'target_events': args.target_events,
                        'scheme': 'one hash-ranked file per sample, then proportional year/process top-up',
                        'catalog_sha256': digest(args.catalog)}
    write_json(args.output, plan)
    print(json.dumps({field: plan[field] for field in ('files', 'events')}, indent=2))


if __name__ == '__main__':
    main()
