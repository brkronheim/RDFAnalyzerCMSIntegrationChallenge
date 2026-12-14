#!/usr/bin/env python3
"""Summarize accepted cohort coverage and catalog-weighted resource projections."""
import argparse
from collections import Counter, defaultdict
import json
from pathlib import Path

from coffea_reference import digest, write_json


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('validation', type=Path)
    cli.add_argument('manifest', type=Path)
    cli.add_argument('catalog', type=Path)
    cli.add_argument('output', type=Path)
    args = cli.parse_args()
    validation = json.loads(args.validation.read_text())
    manifest = json.loads(args.manifest.read_text())
    official = json.loads(args.catalog.read_text())
    if official['manifest_sha256'] != digest(args.manifest):
        raise ValueError('Catalog differs from the accepted pinned manifest')

    def stratum(key):
        sample = manifest['samples'][key]['metadata']
        return sample['year'], sample['process']

    totals = defaultdict(Counter)
    for row in official['files']:
        group = totals[stratum(row['sample'])]
        group['official_files'] += 1
        group['official_events'] += row['entries']

    failures = []
    for row in validation['records']:
        group = totals[stratum(row['sample'])]
        group['compared_files'] += 1
        group['compared_events'] += row['entries']
        group['stock_runner_cpu_seconds'] += row['stock_cpu_seconds']
        group['optimized_runner_cpu_seconds'] += row['optimized_cpu_seconds']
        group['stock_requested_bytes'] += row['stock_requested_bytes'] or 0
        group['optimized_requested_bytes'] += row['optimized_requested_bytes'] or 0
        if not row['native_matches'] or not row['optimized_matches']:
            failures.append(row)

    by_files = Counter()
    by_entries = Counter()
    for group in totals.values():
        if not group['compared_files']:
            continue
        for field in ('stock_runner_cpu_seconds', 'optimized_runner_cpu_seconds',
                      'stock_requested_bytes', 'optimized_requested_bytes'):
            by_files[field] += group[field] * group['official_files'] / group['compared_files']
            by_entries[field] += group[field] * group['official_events'] / group['compared_events']
    estimates = None
    if validation['complete'] and all(group['compared_files'] for group in totals.values()):
        estimates = {'weighting_by_year_and_process_files': by_files,
                     'weighting_by_year_and_process_entries': by_entries,
                     'scope': 'estimated full source analysis, excludes scheduling, retries and merge',
                     'optimized_scope': 'mixture of the recorded whole-file and bounded work-item lanes'}

    write_json(args.output, {'plan_sha256': validation['plan_sha256'], 'complete': validation['complete'],
                             'counts': validation['counts'], 'sample_keys': validation['compared_sample_keys'],
                             'strata': [dict(year=era, process=process, **group)
                                        for (era, process), group in sorted(totals.items())],
                             'strict_file_comparison_failures': failures,
                             'projected_full_catalog_resources': estimates})


if __name__ == '__main__':
    main()
