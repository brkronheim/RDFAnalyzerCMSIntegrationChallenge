#!/usr/bin/env python3
"""Map the published converted catalog and verify its analysis inputs against NanoAOD."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import subprocess
from time import perf_counter, process_time

from coffea_reference import PROJECT, digest, write_json


def inventory(catalog_path, mapping_path):
    catalog = json.loads(catalog_path.read_text())
    mapping = json.loads(mapping_path.read_text())
    indexed = {}
    for row in catalog['files']:
        key = row['sample'], Path(row['lfn']).name
        if key in indexed:
            raise ValueError(f'Ambiguous original file under published sample {key}')
        indexed[key] = row
    matched = {}
    unmatched = []
    paths = set()
    for sample, converted in mapping.items():
        for lfn in converted:
            path = '/' + lfn.lstrip('/')
            key = sample, Path(path).name
            if path in paths:
                raise ValueError(f'Duplicate converted file {path}')
            paths.add(path)
            raw = indexed.pop(key, None)
            if raw is None:
                unmatched.append(path)
            else:
                matched[raw['lfn']] = dict(ttree=raw['lfn'], rntuple=path, sample=sample,
                                           expected_entries=raw['entries'], source_bytes=raw['file_size_bytes'])
    return dict(upstream_fileset_sha256=digest(mapping_path), source_catalog_sha256=digest(catalog_path),
                candidate_files=len(matched), candidate_entries=sum(r['expected_entries'] for r in matched.values()),
                absent_original_files=len(indexed), absent_original_entries=sum(r['entries'] for r in indexed.values()),
                absent_original_lfns=sorted(row['lfn'] for row in indexed.values()),
                unmatched_converted=unmatched, pairs=matched)


def discover(catalog_path, fileset_path, endpoint, concurrency):
    published = json.loads(fileset_path.read_text())
    directories = {}
    for sample, files in published.items():
        parents = {str(Path('/' + path.lstrip('/')).parent) for path in files}
        if len(parents) != 1:
            raise ValueError(f'Unexpected published RNTuple namespace for {sample}')
        directories[sample], = parents

    def scan(item):
        sample, directory = item
        command = ['xrdfs', endpoint, 'ls', directory]
        try:
            result = subprocess.run(command, capture_output=True, text=True, check=False, timeout=18)
        except subprocess.TimeoutExpired:
            return sample, dict(directory=directory, files=[], status='timeout')
        paths = sorted(set(path for path in result.stdout.splitlines()
                           if str(Path(path).parent) == directory and Path(path).suffix == '.root'))
        return sample, dict(directory=directory, files=paths,
                            status='listed' if result.returncode == 0 else 'failed',
                            returncode=result.returncode)
    with ThreadPoolExecutor(max_workers=concurrency) as workers:
        listings = dict(workers.map(scan, sorted(directories.items())))
    catalog = json.loads(catalog_path.read_text())
    original = {(row['sample'], Path(row['lfn']).name): row for row in catalog['files']}
    discovered = {}
    found_originals = []
    for sample, listing in listings.items():
        if listing['status'] != 'listed':
            continue
        named = {'/' + path.lstrip('/') for path in published[sample]}
        for path in listing['files']:
            key = sample, Path(path).name
            if path not in named and key in original:
                row = original[key]
                discovered[row['lfn']] = dict(ttree=row['lfn'], rntuple=path, sample=sample,
                                               expected_entries=row['entries'], source_bytes=row['file_size_bytes'])
            if key in original:
                found_originals.append(original[key])
    return dict(endpoint=endpoint, published_fileset_sha256=digest(fileset_path),
                source_catalog_sha256=digest(catalog_path), listings=listings,
                listed_directories=sum(row['status'] == 'listed' for row in listings.values()),
                listed_original_files=len(found_originals), discovered_files=len(discovered),
                discovered_entries=sum(row['expected_entries'] for row in discovered.values()), pairs=discovered)


def seal(registry_paths, receipt_dirs):
    catalog = {}
    for path in registry_paths:
        for lfn, pair in json.loads(path.read_text())['pairs'].items():
            if lfn in catalog and catalog[lfn]['rntuple'] != pair['rntuple']:
                raise ValueError(f'Conflicting converted product for {lfn}')
            catalog[lfn] = pair
    accepted = {}
    failures = 0
    for directory in receipt_dirs:
        for path in sorted(directory.glob('[0-9]*.json')):
            row = json.loads(path.read_text())
            if not row['matched']:
                failures += 1
                continue
            lfn = row['ttree']
            source = catalog[lfn]
            if (any(row[key] != source[key] for key in ('sample', 'rntuple', 'expected_entries'))
                    or row['checked_entries'] != source['expected_entries']
                    or not {'run', 'luminosityBlock', 'event'} <= set(row['checked_columns'])):
                raise ValueError(f'Verification result failed its logical source contract: {path.name}')
            if lfn in accepted and any(row[key] != accepted[lfn][key]
                                      for key in ('ttree_uuid', 'rntuple_uuid', 'checked_columns')):
                raise ValueError(f'Qualified source changed across format verification attempts: {lfn}')
            accepted.setdefault(lfn, row)
    return dict(registry_sha256=[digest(path) for path in registry_paths],
                verified_files=len(accepted), verified_entries=sum(row['checked_entries'] for row in accepted.values()),
                verification_failures=failures, not_yet_verified=len(catalog) - len(accepted), pairs=accepted)


def compare_columns(pair, manifest, redirector, block, ttree_redirector=None, scalar_rntuple=False):
    import awkward as ak
    import numpy as np
    import uproot

    columns = json.loads((PROJECT / 'config/read-branches.json').read_text())
    data = manifest['samples'][pair['sample']]['metadata']['is_data']
    fields = sorted((set(columns['all']) - {'nMuon', 'nJet', 'nFatJet'}) |
                    set(columns['data' if data else 'corrected_mc']) |
                    {'run', 'luminosityBlock', 'event', 'Muon_charge'})

    def same(a, b):
        if a.layout.purelist_depth != b.layout.purelist_depth:
            return False
        if a.layout.purelist_depth == 2 and not np.array_equal(ak.num(a), ak.num(b)):
            return False
        if a.layout.purelist_depth > 2:
            raise ValueError('Unexpected nested analysis column')
        x = ak.to_numpy(ak.flatten(a, axis=None))
        y = ak.to_numpy(ak.flatten(b, axis=None))
        return x.dtype == y.dtype and np.array_equal(x.view('u1'), y.view('u1'))

    started, cpu = perf_counter(), process_time()
    urls = [(ttree_redirector or redirector).rstrip('/') + '/' + pair['ttree'],
            redirector.rstrip('/') + '/' + pair['rntuple']]
    from uproot.source.xrootd import MultithreadedXRootDSource, XRootDSource
    converted_handler = MultithreadedXRootDSource if scalar_rntuple else XRootDSource
    with uproot.open(urls[0], timeout=35, handler=XRootDSource) as left, uproot.open(
            urls[1], timeout=35, handler=converted_handler, num_workers=1) as right:
        before = perf_counter()
        ttree, rntuple = left['Events'], right['Events']
        count = pair['expected_entries']
        if (ttree.classname != 'TTree' or rntuple.classname != 'ROOT::RNTuple'
                or count != ttree.num_entries or count != rntuple.num_entries):
            raise ValueError('Unexpected input format or source entry counts')
        missing = sorted(set(fields) - (set(ttree.keys()) & set(rntuple.keys())))
        if missing:
            raise ValueError(f'Missing required columns: {missing}')
        for start in range(0, count, block):
            stop = min(count, start + block)
            a, b = [obj.arrays(fields, entry_start=start, entry_stop=stop) for obj in (ttree, rntuple)]
            bad = [field for field in fields if not same(a[field], b[field])]
            if bad:
                raise ValueError(f'Non-equivalent branches on entries [{start},{stop}): {bad}')
        return dict(pair, matched=True, checked_entries=count, checked_columns=fields,
                    ttree_file_bytes=left.file.source.num_bytes, rntuple_file_bytes=right.file.source.num_bytes,
                    ttree_requested_bytes=left.file.source.num_requested_bytes,
                    rntuple_requested_bytes=right.file.source.num_requested_bytes,
                    ttree_fields=len(ttree.keys()), rntuple_fields=len(rntuple.keys()),
                    ttree_file_compression=str(left.file.compression),
                    rntuple_file_compression=str(right.file.compression),
                    ttree_uuid=str(left.file.uuid), rntuple_uuid=str(right.file.uuid),
                    ttree_redirector=ttree_redirector or redirector, rntuple_redirector=redirector,
                    rntuple_source_handler=converted_handler.__name__,
                    open_wall_seconds=before-started, wall_seconds=perf_counter()-started,
                    cpu_seconds=process_time()-cpu)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    modes = p.add_subparsers(dest='mode', required=True)
    mapping = modes.add_parser('inventory')
    for name in ('catalog', 'fileset', 'output'):
        mapping.add_argument(name, type=Path)
    listing = modes.add_parser('discover')
    for name in ('catalog', 'fileset', 'output'):
        listing.add_argument(name, type=Path)
    listing.add_argument('--endpoint', required=True)
    listing.add_argument('--concurrency', type=int, choices=range(1, 5), default=2)
    ledger = modes.add_parser('seal')
    ledger.add_argument('output', type=Path)
    ledger.add_argument('--registry', type=Path, required=True, action='append')
    ledger.add_argument('--receipts', type=Path, required=True, action='append')
    check = modes.add_parser('verify')
    for name in ('pair', 'manifest', 'output'):
        check.add_argument(name, type=Path)
    check.add_argument('--redirector', default='root://cms-xrd-global.cern.ch')
    check.add_argument('--scalar-rntuple', action='store_true', help='Read contiguous ranges on the converted source')
    check.add_argument('--ttree-redirector', help='Optional original NanoAOD endpoint')
    check.add_argument('--block', type=int, default=100_000)
    args = p.parse_args()
    if args.mode == 'inventory':
        write_json(args.output, inventory(args.catalog, args.fileset))
        return
    if args.mode == 'seal':
        write_json(args.output, seal(args.registry, args.receipts))
        return
    if args.mode == 'discover':
        write_json(args.output, discover(args.catalog, args.fileset, args.endpoint, args.concurrency))
        return
    pair = json.loads(args.pair.read_text())
    try:
        result = compare_columns(pair, json.loads(args.manifest.read_text()), args.redirector, args.block,
                                 args.ttree_redirector, args.scalar_rntuple)
    except (ValueError, OSError, KeyError) as error:
        result = dict(pair, matched=False, error=str(error))
    write_json(args.output, result)
    raise SystemExit(not result['matched'])


if __name__ == '__main__':
    main()
