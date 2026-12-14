#!/usr/bin/env python3
"""Evaluate a sealed multi-file cohort with persistent, authenticated Dask workers."""
import argparse
import json
import logging
import os
from pathlib import Path
import resource
import sys
import time
from uuid import uuid4

from coffea_reference import (PINS, REDIRECTOR, audit_histograms, build_manifest, canonical_histogram_order, configuration,
                              digest, verify_payloads, write_json)


def worker_counters():
    import time
    import resource

    return {'process_cpu_seconds': time.process_time(),
            'process_lifetime_peak_rss_kib': resource.getrusage(resource.RUSAGE_SELF).ru_maxrss}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('manifest', type=Path)
    p.add_argument('source', type=Path)
    p.add_argument('output', type=Path)
    p.add_argument('scheduler_address')
    p.add_argument('--workers', type=int, required=True)
    p.add_argument('--chunk-size', type=int, default=250_000)
    p.add_argument('--task-retries', type=int, default=1)
    p.add_argument('--redirector', default=REDIRECTOR)
    p.add_argument('--xrootd-source', action='store_true', help='Use the Uproot XRootD plugin over fsspec')
    p.add_argument('--mass-contract', default='legacy', choices=('legacy', 'binary64'))
    p.add_argument('--lanes', nargs='+', default=('virtual-stock', 'awkward-stock', 'awkward-selective'))
    args = p.parse_args()
    args.output = args.output.resolve()
    args.output.mkdir(parents=True, exist_ok=False)
    args.manifest = args.manifest.resolve()
    args.source = args.source.resolve(strict=True)
    args.workload = 'configured-systematics'
    args.omit_unused_ghosts = False
    verify_payloads(args.source)
    os.chdir(args.source)
    sys.path[:0] = [str(args.source), str(args.source / 'src')]
    from coffea.nanoevents import NanoAODSchema, NanoEventsFactory
    from coffea.processor import DaskExecutor, accumulate
    from coffea.processor.executor import WorkItem
    import dask
    from distributed import Client, get_task_stream
    from intccms.analysis import run_processor_workflow
    from intccms.analysis.processors import SkimAndAnalyseProcessor
    from intccms.utils.output import OutputDirectoryManager
    from coffea_dask import ProcessorPlugin, process_partition, process_virtual_range, projected_branches
    from coffea_reference import workshop_source_branches
    import uproot

    logging.getLogger().setLevel(logging.WARNING)
    plan = json.loads(args.manifest.read_text())
    sources = [row for shard in plan['shards'] for row in shard['ranges']]
    if len(sources) != len({row['identity'] for row in sources}):
        raise ValueError('Duplicate planned source range')
    expected = sum(row['entry_stop'] - row['entry_start'] for row in sources)

    with Client(args.scheduler_address) as client:
        client.wait_for_workers(args.workers, timeout=180)
        trial_index = []
        for lane in args.lanes:
            start = time.perf_counter()
            cpu_start = time.process_time()
            before = client.run(worker_counters)
            directory = args.output / lane
            directory.mkdir()
            args.derivative = lane.split('-')[1]
            manager = OutputDirectoryManager(root_output_dir=directory, cache_dir=directory / 'cache')
            config = configuration(args)
            manifest, datasets = build_manifest(config, manager, PINS['upstream']['chep-era']['revision'])
            metadata = {}
            for row in sources:
                name = row['sample']
                dataset = next(d for d in datasets if name in d.fileset_keys)
                index = dataset.fileset_keys.index(name)
                sample = manifest['samples'][name]
                if row['lfn'] not in sample['lfns']:
                    raise ValueError('Input LFN is absent from the pinned sample')
                value = {**sample['metadata'], 'dataset': name,
                         'nevts': row['normalization']['entries'],
                         'lumi_mask_config': dataset.lumi_mask_configs[index] if dataset.lumi_mask_configs else None}
                if name in metadata and metadata[name]['nevts'] != value['nevts']:
                    raise ValueError('Inconsistent sample denominator')
                metadata[name] = value

            booking_start = time.perf_counter()
            plugin = None
            work = []
            for row in sources:
                url = args.redirector.rstrip('/') + '/' + row['lfn']
                sample = row['sample']
                first, stop = row['entry_start'], row['entry_stop']
                steps = [[entry, min(entry + args.chunk_size, stop)] for entry in range(first, stop, args.chunk_size)]
                if lane == 'virtual-packed':
                    work.extend((url, sample, a, b) for a, b in steps)
                elif lane.startswith('virtual'):
                    with uproot.open(url, timeout=25) as f:
                        uuid = f.file.uuid.bytes
                    work.extend(WorkItem(sample, url, 'Events', a, b, uuid) for a, b in steps)
                else:
                    is_data = metadata[sample]['is_data']
                    branches = (projected_branches(config, is_data) if args.derivative == 'stock'
                                else workshop_source_branches(is_data))
                    source_options = {'filter_name': sorted(branches), 'timeout': 45}
                    if args.xrootd_source:
                        source_options['handler'] = uproot.source.xrootd.XRootDSource
                    events = NanoEventsFactory.from_root(
                        {url: {'object_path': 'Events', 'steps': steps}}, mode='dask',
                        schemaclass=NanoAODSchema, metadata={'dataset': sample, 'filename': url},
                        uproot_options=source_options,
                    ).events()
                    if events.npartitions != len(steps):
                        raise RuntimeError('The Dask-Awkward graph changed the sealed entry ranges')
                    work.extend(events.to_delayed(optimize_graph=True))

            ready = time.perf_counter()
            with get_task_stream(client=client) as tasks:
                if lane == 'virtual-stock':
                    result, metrics = run_processor_workflow(
                        config=config, output_manager=manager, metadata_lookup=metadata, workitems=work,
                        executor=DaskExecutor(client=client, treereduction=8, retries=0, status=False),
                        skipbadfiles=False,
                    )
                else:
                    plugin = 'ic-stage2-' + uuid4().hex
                    client.register_plugin(ProcessorPlugin(config, manager, metadata, args.derivative), name=plugin)
                    try:
                        if lane == 'virtual-packed':
                            futures = [dask.delayed(process_virtual_range)(*chunk, plugin) for chunk in work]
                        else:
                            futures = [dask.delayed(process_partition)(chunk, plugin) for chunk in work]
                        while len(futures) > 1:
                            futures = [dask.delayed(accumulate)(futures[i:i+8]) for i in range(0, len(futures), 8)]
                        result = client.compute(futures[0], retries=args.task_retries).result()
                    finally:
                        client.unregister_worker_plugin(name=plugin)
                    result = SkimAndAnalyseProcessor(config, manager, metadata).postprocess(result)
                    metrics = {}
            if result['processed_events'] != expected:
                raise ValueError('Distributed result did not process all assigned ranges')
            after = client.run(worker_counters)
            if before.keys() != after.keys():
                raise ValueError('Persistent worker membership changed')
            timing_tasks = [row for row in tasks.data if str(row['key']).startswith(
                ('process_partition-', 'process_virtual_range-'))]
            histogram = directory / 'histograms.json'
            raw = audit_histograms(result['histograms'])
            write_json(histogram, raw)
            canonical = directory / 'histograms-canonical.json'
            write_json(canonical, canonical_histogram_order(raw))
            inner_metrics = metrics.get('metrics', metrics)
            receipt = {'lane': lane, 'input_events': expected, 'source_files': len(sources),
                       'plan_sha256': digest(args.manifest), 'partitions': len(work),
                       'range_chunk_size': args.chunk_size, 'workers': len(after),
                       'task_retry_budget': args.task_retries if lane != 'virtual-stock' else 0,
                       'mass_contract': args.mass_contract,
                       'redirector': args.redirector,
                       'explicit_xrootd_source': args.xrootd_source and lane.startswith('awkward'),
                       'processor_task_count': len(timing_tasks),
                       'processor_task_workers': len({row['worker'] for row in timing_tasks}),
                       'requested_bytes': inner_metrics.get('bytesread', result.get('source_requested_bytes')),
                       'coordinator_python_cpu_seconds': time.process_time() - cpu_start,
                       'worker_cpu_seconds_sum': sum(after[key]['process_cpu_seconds']
                                                     - before[key]['process_cpu_seconds'] for key in after),
                       'worker_lifetime_peak_rss_kib': max(row['process_lifetime_peak_rss_kib'] for row in after.values()),
                       'partition_creation_wall_seconds': ready - booking_start,
                       'compute_postprocess_wall_seconds': time.perf_counter() - ready,
                       'lane_elapsed_seconds': time.perf_counter() - start,
                       'histogram_sha256': digest(histogram),
                       'canonical_histogram_sha256': digest(canonical)}
            write_json(directory / 'receipt.json', receipt)
            trial_index.append(receipt)
            write_json(args.output / 'matrix.json', trial_index)
            print(receipt, flush=True)


if __name__ == '__main__':
    main()
