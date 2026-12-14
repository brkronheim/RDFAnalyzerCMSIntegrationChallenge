#!/usr/bin/env python3
"""Map the published converted catalog and verify its analysis inputs against NanoAOD."""
import argparse
import json
from pathlib import Path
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


def compare_columns(pair, manifest, redirector, block, ttree_redirector=None):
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
    from uproot.source.xrootd import XRootDSource
    with uproot.open(urls[0], timeout=35, handler=XRootDSource) as left, uproot.open(
            urls[1], timeout=35, handler=XRootDSource) as right:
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
                    open_wall_seconds=before-started, wall_seconds=perf_counter()-started,
                    cpu_seconds=process_time()-cpu)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    modes = p.add_subparsers(dest='mode', required=True)
    mapping = modes.add_parser('inventory')
    for name in ('catalog', 'fileset', 'output'):
        mapping.add_argument(name, type=Path)
    check = modes.add_parser('verify')
    for name in ('pair', 'manifest', 'output'):
        check.add_argument(name, type=Path)
    check.add_argument('--redirector', default='root://cms-xrd-global.cern.ch')
    check.add_argument('--ttree-redirector', help='Optional original NanoAOD endpoint')
    check.add_argument('--block', type=int, default=100_000)
    args = p.parse_args()
    if args.mode == 'inventory':
        write_json(args.output, inventory(args.catalog, args.fileset))
        return
    pair = json.loads(args.pair.read_text())
    try:
        result = compare_columns(pair, json.loads(args.manifest.read_text()), args.redirector, args.block,
                                 args.ttree_redirector)
    except (ValueError, OSError, KeyError) as error:
        result = dict(pair, matched=False, error=str(error))
    write_json(args.output, result)
    raise SystemExit(not result['matched'])


if __name__ == '__main__':
    main()
