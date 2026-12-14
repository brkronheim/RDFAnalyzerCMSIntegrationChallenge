#!/usr/bin/env python3
"""Repartition only terminal, unresolved analysis groups without changing source coverage."""
import argparse
import json
from pathlib import Path

from coffea_reference import digest, write_json
from finalize_production import discover


def prepare(plan_path, run, output, max_files):
    plan = json.loads(plan_path.read_text())
    terminal = json.loads((run/'incomplete.json').read_text())
    checksum = digest(plan_path)
    if terminal['plan_sha256'] != checksum or plan['policy']['backend'] not in ('core', 'bare', 'coffea'):
        raise ValueError('A terminal recovery receipt for this exact plan is required')
    accepted = discover(plan, run)
    missing = {row['index'] for row in plan['shards']} - accepted.keys()
    if not missing or missing != set(terminal['missing_graphs']):
        raise ValueError('Terminal recovery status differs from accepted coverage')
    fixed = [row for row in plan['shards'] if row['index'] in accepted]
    next_index = max(row['index'] for row in plan['shards']) + 1
    replacement = []
    output.mkdir(parents=True, exist_ok=False)
    for row in plan['shards']:
        if row['index'] not in missing:
            continue
        sources = row['ranges']
        for first in range(0, len(sources), max_files):
            batch = sources[first:first+max_files]
            job = dict(index=next_index, sample=row['sample'], ranges=batch, replaces=row['index'],
                       events=sum(source['entry_stop'] - source['entry_start'] for source in batch))
            descriptor = output/'jobs'/f'{next_index:05}.json'
            write_json(descriptor, dict(job, policy=plan['policy'], manifest_sha256=plan['manifest_sha256']))
            replacement.append(dict(job, job_sha256=digest(descriptor)))
            next_index += 1
    schedule = [*fixed, *replacement]
    identity = lambda s: sorted((r['identity'], r['entry_start'], r['entry_stop'])
                                for item in s for r in item['ranges'])
    if identity(schedule) != identity(plan['shards']):
        raise ValueError('Replacement changed the official logical source coverage')
    write_json(output/'plan.json', dict(plan, shards=schedule, parent_plan_sha256=checksum,
                                       repair_max_files=max_files, original_missing_jobs=sorted(missing)))
    (output/'queue.txt').write_text(''.join(f"{job['index']} {job['job_sha256']}\n" for job in replacement))
    print(f'{len(missing)} unresolved graphs replaced by {len(replacement)} exact source groups')


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('plan', type=Path)
    p.add_argument('run', type=Path)
    p.add_argument('output', type=Path)
    p.add_argument('--max-files', type=int, default=1)
    args = p.parse_args()
    if args.max_files < 1:
        p.error('Recovery groups must contain at least one planned file')
    prepare(args.plan, args.run, args.output, args.max_files)


if __name__ == '__main__':
    main()
