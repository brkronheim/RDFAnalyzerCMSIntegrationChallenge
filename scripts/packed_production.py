"""Persistent production of packed Coffea snapshots from official NanoAOD sources."""
import argparse
from collections import Counter
import importlib.metadata
import json
import logging
import os
from pathlib import Path
import resource
import sys
from time import perf_counter, process_time

from coffea_reference import PROJECT, configuration, digest, verify_payloads, write_json
from variations import variation_plan


def memory_kib(field, file='/proc/self/status'):
    with open(file) as info:
        for line in info:
            if line.startswith(field + ':'):
                return int(line.split()[1])
    return None


class PackedWorker:
    def __init__(self, source, inventory, output, sample, denominator, chunk, profile=False):
        import numpy as np

        sys.path[:0] = [str(source), str(source / 'src')]
        os.chdir(source)
        from intccms.utils.output import OutputDirectoryManager
        from coffea_selective import SelectiveProcessor

        self.np = np
        self.chunk = chunk
        self.profile = profile
        self.output = output
        self.sample = sample
        manifest = json.loads((inventory / 'manifest.json').read_text())
        self.catalog = manifest['samples'][sample]
        self.metadata = self.catalog['metadata']
        self.data = self.metadata['is_data']
        self.process = self.metadata['process']
        self.payload_digest = digest(PROJECT / 'config/payloads-cvmfs.json')
        verify_payloads(source)
        args = argparse.Namespace(output=output, omit_unused_ghosts=True, derivative='packed',
                                  workload='configured-systematics', mass_contract='binary64')
        config = configuration(args)
        manager = OutputDirectoryManager(root_output_dir=output, cache_dir=output / 'cache')
        # Reuse the pinned dataset builder for the era-indexed lumimask settings.
        from coffea_reference import build_manifest
        _, datasets = build_manifest(config, manager, manifest['upstream_revision'])
        dataset = next(dataset for dataset in datasets if sample in dataset.fileset_keys)
        i = dataset.fileset_keys.index(sample)
        lookup = {**self.metadata, 'dataset': sample, 'nevts': denominator,
                  'lumi_mask_config': dataset.lumi_mask_configs[i] if dataset.lumi_mask_configs else None}
        self.processor = SelectiveProcessor(config, manager, {sample: lookup}, 'packed', profile)
        self.labels = ['nominal']
        self.foreign = []
        if not self.data:
            contract = json.loads((inventory / 'systematics.json').read_text())
            active, self.foreign = variation_plan(contract, self.metadata['year'], 'configured-systematics', 8)
            self.labels += [row['label'] for row in active] + self.foreign
        axis = json.loads((PROJECT / 'config/physics.json').read_text())['mass_axis']
        self.edges = np.linspace(axis['lower'], axis['upper'], axis['bins'] + 1)

    def run(self, row, redirector):
        import awkward as ak
        import uproot
        from coffea.nanoevents import NanoAODSchema, NanoEventsFactory
        from coffea.processor import accumulate
        from uproot.source.xrootd import XRootDSource

        if row['sample'] != self.sample or row['lfn'] not in self.catalog['lfns']:
            raise ValueError('Unexpected source sample or logical filename')
        cpu, wall = process_time(), perf_counter()
        url = redirector.rstrip('/') + '/' + row.get('converted_lfn', row['lfn'])
        self.processor.analysis.production_counts = Counter()
        chunks = []
        combined = None
        gen_sumw = 0.
        with uproot.open(url, handler=XRootDSource, timeout=35) as source:
            obj = source['Events']
            wanted_type = 'ROOT::RNTuple' if 'converted_lfn' in row else 'TTree'
            if obj.num_entries != row['file_entries'] or obj.classname != wanted_type:
                raise ValueError('Opened source shape differs from the sealed source range')
            opened = perf_counter()
            first, stop = row['entry_start'], row['entry_stop']
            for start in range(first, stop, self.chunk):
                end = min(start + self.chunk, stop)
                t0 = process_time()
                factory = NanoEventsFactory.from_root(source, treepath='Events', mode='virtual',
                    entry_start=start, entry_stop=end, schemaclass=NanoAODSchema,
                    metadata=dict(dataset=self.sample, filename=url, entrystart=start, entrystop=end))
                events = factory.events()
                if not self.data:
                    gen_sumw += float(self.np.sum(ak.to_numpy(events.genWeight), dtype=self.np.float64))
                result = self.processor.process(events)
                if result['processed_events'] != end-start:
                    raise ValueError('Packed processor returned an incomplete interval')
                details = result.pop('execution_profile', None)
                combined = result if combined is None else accumulate((combined, result))
                del events, factory, result
                record = {'entry_start': start, 'entry_stop': end, 'cpu_seconds': process_time()-t0,
                          'retained_rss_kib': memory_kib('VmRSS')}
                if self.profile:
                    record['execution_profile'] = details
                    record['retained_pss_kib'] = memory_kib('Pss', '/proc/self/smaps_rollup')
                chunks.append(record)
            requested = source.file.source.num_requested_bytes
            requests = source.file.source.num_requests
            file_uuid = str(source.file.uuid)
        counts = self.processor.analysis.production_counts
        counts.update({label: counts['nominal'] for label in self.foreign})
        selected = [counts[label] for label in self.labels]
        hist = combined['histograms']['CMS_WORKSHOP']['workshop_mtt']
        values = self.np.zeros((2, len(self.labels), len(self.edges) + 1))
        if not self.np.array_equal(hist.axes['observable'].edges, self.edges):
            raise ValueError('Unexpected mass axis')
        processes = list(hist.axes['process'])
        if processes and processes != [self.process]:
            raise ValueError('Unexpected process axis')
        for i, label in enumerate(hist.axes['variation']):
            target = self.labels.index(label)
            values[0, target] = hist.values(flow=True)[:, 0, i]
            values[1, target] = hist.variances(flow=True)[:, 0, i]
        self.processor.analysis.nD_hists_per_region = self.processor.analysis._init_histograms()
        path = self.output / f"{row['identity']}.npz"
        self.np.savez_compressed(path, values=values, edges=self.edges)
        receipt = dict(status='success', processor='packed', mass_contract='binary64', source=row,
                       file_uuid=file_uuid, processed_events=combined['processed_events'],
                       skimmed_events=combined['skimmed_events'], gen_sumw=gen_sumw,
                       selected_by_variation=dict(zip(self.labels, selected, strict=True)), labels=self.labels,
                       process=self.process, chunk_size=self.chunk, chunks=chunks,
                       root_requested_bytes=requested, root_read_calls=requests,
                       worker_cpu_seconds=process_time()-cpu, wall_seconds=perf_counter()-wall,
                       source_open_wall_seconds=opened-wall, histogram_sha256=digest(path),
                       calibration_sha256=self.payload_digest,
                       retained_rss_kib=memory_kib('VmRSS'),
                       peak_rss_kib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss)
        write_json(self.output / f"{row['identity']}.json", receipt)
        return receipt


def main():
    p = argparse.ArgumentParser(description=__doc__)
    for name in ('source', 'inventory', 'rows', 'output'):
        p.add_argument(name, type=Path)
    p.add_argument('--chunk-size', type=int, required=True)
    p.add_argument('--redirector', required=True)
    p.add_argument('--profile', action='store_true')
    args = p.parse_args()
    args.source = args.source.resolve(strict=True)
    args.inventory = args.inventory.resolve(strict=True)
    args.output = args.output.resolve()
    rows = json.loads(args.rows.read_text())
    if not rows or args.chunk_size <= 0:
        raise ValueError('Empty batch or invalid work-item size')
    if len({(row['sample'], row['normalization']['entries']) for row in rows}) != 1:
        raise ValueError('Persistent process requires one compatible sample and denominator')
    logging.disable(logging.WARNING)
    args.output.mkdir(parents=True, exist_ok=False)
    start, cpu = perf_counter(), process_time()
    worker = PackedWorker(args.source, args.inventory, args.output, rows[0]['sample'],
                          rows[0]['normalization']['entries'], args.chunk_size, args.profile)
    setup = perf_counter()
    for row in rows:
        receipt = worker.run(row, args.redirector)
        print(f"{row['identity']} entries={receipt['processed_events']} cpu={receipt['worker_cpu_seconds']:.3f}",
              flush=True)
    write_json(args.output / 'worker.json', dict(status='success', files=len(rows),
        cpu_seconds=process_time()-cpu, wall_seconds=perf_counter()-start,
        setup_wall_seconds=setup-start,
        packages={name: importlib.metadata.version(name) for name in
                  ('coffea', 'awkward', 'uproot', 'correctionlib', 'hist', 'dask-awkward')}))


if __name__ == '__main__':
    main()
