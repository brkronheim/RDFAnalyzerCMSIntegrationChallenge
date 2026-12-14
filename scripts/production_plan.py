#!/usr/bin/env python3
"""Seal compatible whole-file graphs or persistent Coffea batches."""
import argparse
import json
from pathlib import Path

from coffea_reference import PINS, digest, write_json
from plan_campaign import make_plan, source_records


def main():
    p = argparse.ArgumentParser(description=__doc__)
    for name in ('manifest', 'catalog', 'output'):
        p.add_argument(name, type=Path)
    p.add_argument('--backend', choices=('core', 'coffea', 'bare'), required=True)
    p.add_argument('--target-entries', type=int, required=True)
    p.add_argument('--max-files', type=int, required=True)
    p.add_argument('--chunk-size', type=int, default=1_000_000)
    p.add_argument('--transport', default='root')
    p.add_argument('--redirector', default='root://cms-xrd-global.cern.ch')
    p.add_argument('--core-pin', default='v1.2-candidate', choices=PINS['core'])
    p.add_argument('--select', type=Path, help='Existing sealed plan used solely as a source-selection list')
    p.add_argument('--converted', type=Path, help='Fully verified conversion ledger')
    p.add_argument('--profile', action='store_true')
    args = p.parse_args()
    if min(args.target_entries, args.max_files, args.chunk_size) <= 0:
        raise ValueError('Invalid graph or work-item bounds')
    manifest = json.loads(args.manifest.read_text())
    manifest_hash = digest(args.manifest)
    records = source_records(args.catalog, manifest, manifest_hash)
    selected = None
    if args.select:
        src = json.loads(args.select.read_text())
        selected = {(row['sample'], row['lfn']) for shard in src['shards'] for row in shard['ranges']}
        if not selected <= records.keys():
            raise ValueError('Requested selection includes unknown official logical sources')
    verified = None
    if args.converted:
        verified = json.loads(args.converted.read_text())['pairs']
        converted = {(row['sample'], lfn) for lfn, row in verified.items() if row['matched']
                     and (row['sample'], lfn) in records
                     and row['checked_entries'] == records[row['sample'], lfn]['entries']}
        selected = converted if selected is None else selected & converted
    keys = sorted({sample for sample, _ in (selected if selected is not None else records)})
    if not keys:
        raise ValueError('No qualified input sources')
    plan = make_plan(manifest, manifest_hash, records, keys, args.target_entries, False,
                     max_files_per_shard=args.max_files, selection=selected)
    plan['catalog_sha256'] = digest(args.catalog)
    plan['policy'] = dict(backend=args.backend, chunk_size=args.chunk_size, transport=args.transport,
                          core_pin=args.core_pin, redirector=args.redirector, profile=args.profile,
                          mass_contract='binary64', target_entries=args.target_entries,
                          max_files=args.max_files, product='rntuple' if verified else 'ttree')
    if verified:
        plan['converted_ledger_sha256'] = digest(args.converted)
    # Start measured large work early to reduce the final scheduler tail.
    plan['shards'].sort(key=lambda s: s['events'] + 65_000 * len(s['ranges']), reverse=True)
    args.output.mkdir(parents=True, exist_ok=False)
    for index, shard in enumerate(plan['shards']):
        shard['index'] = index
        if verified:
            for row in shard['ranges']:
                row['converted_lfn'] = verified[row['lfn']]['rntuple']
        descriptor = args.output / 'jobs' / f'{index:05}.json'
        write_json(descriptor, dict(shard, policy=plan['policy'], manifest_sha256=manifest_hash))
        shard['job_sha256'] = digest(descriptor)
    write_json(args.output / 'plan.json', plan)
    (args.output / 'queue.txt').write_text(''.join(f"{s['index']} {s['job_sha256']}\n" for s in plan['shards']))
    print(f"{plan['scope']}, {plan['events']} entries, {plan['files']} files, {len(plan['shards'])} jobs")


if __name__ == '__main__':
    main()
