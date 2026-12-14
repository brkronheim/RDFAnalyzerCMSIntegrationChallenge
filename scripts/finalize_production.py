#!/usr/bin/env python3
"""Verify exactly-once IC source coverage and reduce accepted weighted histograms."""
import argparse
from collections import Counter, defaultdict
from datetime import datetime
import json
import math
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter, process_time, time

import numpy as np
import uproot

from coffea_reference import digest, write_json
from condor_accounting import account
from inventory_probe import identity
from variations import variation_plan


def load(path):
    return json.loads(path.read_text())


def discover(plan, run):
    expected = {shard['index']: shard['job_sha256'] for shard in plan['shards']}
    attempts = {}
    if not (run / 'attempts').is_dir():
        return attempts
    for path in sorted((run / 'attempts').glob('*/accepted.json')):
        marker = load(path)
        index = marker['plan_index']
        if index in attempts or expected.get(index) != marker['job_digest']:
            raise ValueError(f'Duplicate or foreign accepted graph {index}')
        attempts[index] = path.parent, marker
    return attempts


def check_range(row, shard, manifest, existing):
    key = row['sample'], row['lfn']
    if (key in existing or row['sample'] != shard['sample']
            or key[1] not in manifest['samples'][key[0]]['lfns']
            or row['identity'] != identity(*key) or row['entry_start'] != 0
            or row['entry_stop'] != row['file_entries'] or row['file_entries'] <= 0):
        raise ValueError('Plan includes overlapping, duplicate, foreign or incomplete original sources')
    existing.add(key)


def expected_labels(contract, metadata):
    if metadata['is_data']:
        return ['nominal']
    active, foreign = variation_plan(contract, metadata['year'], 'configured-systematics', 8)
    return ['nominal', *(state['label'] for state in active), *foreign]


def verified_payloads(path, shard, marker, policy, process, labels):
    payload = path / 'payload'
    if marker['worker'] != policy['backend'] or not 0 < marker['chunk_size'] <= policy['chunk_size']:
        raise ValueError('Worker acceptance marker differs from the production policy')
    recovery = load(path / 'attempt.json')
    if (recovery['attempt'] != marker['attempt'] or recovery['job_digest'] != marker['job_digest']
            or recovery['actual_chunk_size'] != marker['chunk_size']
            or recovery['actual_redirector'] != marker['redirector']
            or load(path / 'status.json')['status'] != 0):
        raise ValueError('Acceptance marker disagrees with the recorded worker execution')
    if policy['backend'] == 'coffea':
        worker = load(payload / 'worker.json')
        if worker['files'] != len(shard['ranges']) or worker['status'] != 'success':
            raise ValueError('Persistent process has incomplete coverage')
        requested = skim = 0
        gen = []
        counts = Counter()
        moments = None
        edges = None
        sources = []
        for source in shard['ranges']:
            key = source['identity']
            receipt = load(payload / f'{key}.json')
            item = payload / f'{key}.npz'
            if (receipt['source'] != source or receipt['labels'] != labels
                    or receipt['histogram_sha256'] != digest(item) or receipt['process'] != process
                    or receipt['status'] != 'success' or receipt['processor'] != 'packed'
                    or receipt['mass_contract'] != policy['mass_contract']
                    or receipt['chunk_size'] != marker['chunk_size']
                    or receipt['processed_events'] != source['entry_stop'] - source['entry_start']):
                raise ValueError(f'Packed Coffea source receipt disagrees with plan: {key}')
            if (list(sorted(receipt['selected_by_variation'])) != sorted(labels)
                    or not 0 <= receipt['skimmed_events'] <= receipt['processed_events']
                    or any(not 0 <= count <= receipt['skimmed_events']
                           for count in receipt['selected_by_variation'].values())):
                raise ValueError(f'Packed Coffea selection bookkeeping disagrees with the pinned axes: {key}')
            first = source['entry_start']
            for work in receipt['chunks']:
                if work['entry_start'] != first or not first < work['entry_stop'] <= first + receipt['chunk_size']:
                    raise ValueError(f'Gap, overlap or oversized Coffea work item {key}')
                first = work['entry_stop']
            if first != source['entry_stop']:
                raise ValueError(f'Incomplete Coffea work item sequence {key}')
            with np.load(item, allow_pickle=False) as snapshot:
                axis = snapshot['edges']
                values = snapshot['values'].astype(np.longdouble)
            if edges is not None and not np.array_equal(edges, axis):
                raise ValueError('Histogram axis changed within a sample')
            edges = axis
            moments = values if moments is None else moments + values
            counts.update(receipt['selected_by_variation'])
            skim += receipt['skimmed_events']
            gen.append(receipt['gen_sumw'])
            requested += receipt['root_requested_bytes']
            sources.append({'identity': key, 'entries': receipt['processed_events'],
                'skimmed': receipt['skimmed_events'], 'gen_sumw': receipt['gen_sumw'],
                'requested_bytes': receipt['root_requested_bytes'], 'chunks': len(receipt['chunks']),
                'input_requests': receipt['root_read_calls'], 'open_wall_seconds': receipt['source_open_wall_seconds'],
                'worker_cpu_seconds': receipt['worker_cpu_seconds'], 'wall_seconds': receipt['wall_seconds'],
                'peak_rss_kib': receipt['peak_rss_kib'], 'retained_rss_kib': receipt['retained_rss_kib'],
                'histogram_sha256': receipt['histogram_sha256']})
        metrics = dict(skimmed=skim, gen_sumw=math.fsum(gen), selected=counts, requested_bytes=requested,
                       tfile_counter_bytes=None, work_items=sum(row['chunks'] for row in sources),
                       complete_process_cpu_seconds=worker['cpu_seconds'],
                       accepted_analysis_cpu_seconds=math.fsum(row['worker_cpu_seconds'] for row in sources),
                       peak_rss_kib=max(row['peak_rss_kib'] for row in sources),
                       retained_rss_kib=max(row['retained_rss_kib'] for row in sources),
                       packages=worker['packages'], setup_wall_seconds=worker['setup_wall_seconds'],
                       child_wall_seconds=worker['wall_seconds'])
        return edges, moments, sources, metrics

    receipt = load(payload / 'receipt.json')
    config = load(payload / 'config.json')
    root = payload / 'native/histograms.root'
    rows = shard['ranges']
    claims = [{key: row[key] for key in ('lfn', 'entry_start', 'entry_stop', 'catalog_adler32')}
              for row in rows]
    if len(rows) == 1:
        claims = None
    expected_coverage = [{'path': row.get('converted_lfn', row['lfn']), 'entries': row['file_entries']} for row in rows]
    if (receipt.get('grouped_source_ranges') != claims or config.get('coverage') != expected_coverage
            or receipt['status'] != 'success' or receipt['processed_events'] != shard['events']
            or receipt['mass_contract'] != policy['mass_contract'] or receipt['event_loops'] != 1
            or receipt['analysis_revision'] != marker['analysis_revision']
            or receipt['runtime_manifest_sha256'] != marker['runtime_manifest_sha256']
            or receipt['transport'] != policy['transport'] or receipt['sample'] != shard['sample']
            or receipt['normalization'] != rows[0]['normalization']
            or receipt['histogram_root_sha256'] != digest(root)
            or receipt['config_sha256'] != digest(payload / 'config.json')
            or config['process'] != process
            or config['input_product'] != ('ROOT::RNTuple' if policy['product'] == 'rntuple' else 'TTree')
            or config['input_sources'] != [marker['redirector'].rstrip('/')+'/' + row.get('converted_lfn', row['lfn'])
                                          for row in rows]):
        raise ValueError('Native graph receipt differs from its sealed source group')
    observed = receipt['observed_sources']
    for row, actual in zip(rows, observed, strict=True):
        if actual['entries'] != row['file_entries'] or not 0 <= actual['skimmed'] <= actual['entries']:
            raise ValueError('Native visited file differs from its exact entry contract')
    if (sum(x['skimmed'] for x in observed) != receipt['skimmed_events']
            or not math.isclose(math.fsum(x['gen_sumw'] for x in observed), receipt['raw_generator_sum'],
                                rel_tol=1e-12, abs_tol=1e-7)):
        raise ValueError('Native graph and observed range bookkeeping disagree')
    with uproot.open(root) as file:
        if file.keys(cycle=False) != labels:
            raise ValueError('Native systematic axes disagree with the pinned order')
        edges = file[labels[0]].axis().edges()
        moments = np.empty((2, len(labels), len(edges)+1), dtype=np.longdouble)
        for index, label in enumerate(labels):
            hist = file[label]
            if not np.array_equal(hist.axis().edges(), edges):
                raise ValueError(f'Native mass axis changed across {label}')
            moments[0, index] = hist.values(flow=True)
            moments[1, index] = hist.variances(flow=True)
    counts = dict(receipt['selected_by_variation'])
    counts.update({label: counts['nominal'] for label in labels if label not in counts})
    sources = [dict(identity=row['identity'], **actual) for row, actual in zip(rows, observed, strict=True)]
    adaptor = receipt.get('xrd_adaptor_traffic') or {}
    metrics = dict(skimmed=receipt['skimmed_events'], gen_sumw=receipt['raw_generator_sum'],
                   selected=counts, work_items=1, requested_bytes=adaptor.get('full_requested_bytes'),
                   tfile_counter_bytes=receipt['root_file_bytes_read'],
                   accepted_analysis_cpu_seconds=receipt['worker_cpu_seconds'],
                   complete_process_cpu_seconds=None, peak_rss_kib=receipt['peak_rss_kib'],
                   retained_rss_kib=None, histogram_sha256=receipt['histogram_root_sha256'],
                   binary_sha256=receipt['binary_sha256'], core_revision=receipt['core_revision'],
                   child_wall_seconds=receipt['child_wall_seconds'],
                   booking_cpu_seconds=receipt['booking_cpu_seconds'],
                   booking_wall_seconds=receipt['booking_wall_seconds'],
                   loop_cpu_seconds=receipt['loop_cpu_seconds'], loop_wall_seconds=receipt['loop_wall_seconds'],
                   xrd_adaptor_traffic=adaptor or None)
    return edges, moments, sources, metrics


def reduce(plan, run, inventory, output):
    start = perf_counter()
    cpu = process_time()
    if output.exists():
        raise FileExistsError(output)
    attempts = discover(plan, run)
    missing = sorted({row['index'] for row in plan['shards']} - attempts.keys())
    if missing:
        raise ValueError(f'{len(missing)} jobs lack atomic acceptance')
    manifest_path = inventory / 'manifest.json'
    if digest(manifest_path) != plan['manifest_sha256']:
        raise ValueError('Reduction manifest differs from sealed plan')
    manifest = load(manifest_path)
    contract = load(inventory / 'systematics.json')
    existing = set()
    summed = {}
    selected = defaultdict(Counter)
    axes = {}
    metrics = []
    accepted_sources = []
    revision = None
    for shard in plan['shards']:
        index = shard['index']
        expected = shard['ranges']
        for row in expected:
            check_range(row, shard, manifest, existing)
        path, marker = attempts[index]
        pin = marker['analysis_revision'], marker['runtime_manifest_sha256']
        if revision is not None and pin != revision:
            raise ValueError('Mixed analysis or runtime revisions')
        revision = pin
        metadata = manifest['samples'][shard['sample']]['metadata']
        process = metadata['process']
        labels = expected_labels(contract, metadata)
        axis_key = 'data' if metadata['is_data'] else metadata['year']
        if axis_key in axes and labels != axes[axis_key]:
            raise ValueError('Histogram label order changed within an analysis era')
        axes[axis_key] = labels
        axis, values, sources, measured = verified_payloads(path, shard, marker, plan['policy'], process, labels)
        if values.shape != (2, len(labels), len(axis)+1) or not np.all(np.isfinite(values)) or np.any(values[1] < 0):
            raise ValueError(f'Invalid weighted histogram contents on job {index}')
        for i, label in enumerate(labels):
            key = process, label
            if key not in summed:
                summed[key] = (axis, values[:, i, :].copy())
            else:
                edges, moments = summed[key]
                if not np.array_equal(edges, axis):
                    raise ValueError('Mass axis changed during merging')
                moments += values[:, i, :]
        selected[process].update(measured['selected'])
        metrics.append(dict(measured, job_index=index, scheduler_attempt=marker['attempt'],
                            redirector=marker['redirector'], chunk_size=marker['chunk_size'],
                            attempt_wall_seconds=marker['wall_seconds'], entries=shard['events']))
        accepted_sources.extend(sources)
    entries = sum(row['entries'] for row in accepted_sources)
    if len(existing) != plan['files'] or entries != plan['events'] or len(accepted_sources) != len(existing):
        raise ValueError('Actual accepted source coverage differs from the declared inventory')
    if plan['scope'] == 'complete pinned manifest' and (len(existing) != manifest['files'] or len(summed) != 1252):
        raise ValueError('Full public workload inventory or weighted histogram slice count is incomplete')
    histogram = {}
    for (process, label), (axis, values) in sorted(summed.items()):
        histogram.setdefault(process, {})[label] = {
            'edges': axis.tolist(), 'sumw': values[0].astype(np.float64).tolist(),
            'sumw2': values[1].astype(np.float64).tolist(),
        }
    output.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(prefix=f'.{output.name}-', dir=output.parent) as temporary:
        staging = Path(temporary)
        write_json(staging/'histograms.json', histogram)
        write_json(staging/'accepted-sources.json', accepted_sources)
        write_json(staging/'axis-order.json', axes)
        write_json(staging/'accepted-jobs.json', metrics)
        logs = sorted(path for path in run.glob('*.events') if path.stem.isdecimal())
        htcondor = account(logs) if logs else None
        if htcondor:
            write_json(staging/'condor.json', htcondor)
        summary = dict(command='verified IC atomic production reduction', policy=plan['policy'],
            analysis_revision=revision[0], runtime_manifest_sha256=revision[1],
            files=len(existing), entries=entries, accepted_workers=len(attempts),
            graphs=len(attempts) if plan['policy']['backend'] != 'coffea' else None,
            samples=len(plan['samples']), scope=plan['scope'],
            histogram_slices=len(summed), processes=len(histogram), selected_by_process=selected,
            skimmed=sum(w['skimmed'] for w in metrics), gen_sumw=math.fsum(w['gen_sumw'] for w in metrics),
            work_items=sum(w['work_items'] for w in metrics),
            peak_worker_rss_kib=max(w['peak_rss_kib'] for w in metrics),
            peak_retained_worker_rss_kib=max(w['retained_rss_kib'] or 0 for w in metrics) or None,
            accepted_packed_process_cpu_seconds=math.fsum(w['complete_process_cpu_seconds'] or 0 for w in metrics)
                if plan['policy']['backend'] == 'coffea' else None,
            booking_cpu_seconds=math.fsum(w.get('booking_cpu_seconds') or 0 for w in metrics)
                if plan['policy']['backend'] != 'coffea' else None,
            event_loop_cpu_seconds=math.fsum(w.get('loop_cpu_seconds') or 0 for w in metrics)
                if plan['policy']['backend'] != 'coffea' else None,
            axis_order_sha256=digest(staging/'axis-order.json'),
            accepted_analysis_cpu_seconds=math.fsum(w['accepted_analysis_cpu_seconds'] for w in metrics),
            requested_bytes=sum(w['requested_bytes'] or 0 for w in metrics) if any(
                                w['requested_bytes'] is not None for w in metrics) else None,
            tfile_counter_bytes=sum(w['tfile_counter_bytes'] or 0 for w in metrics) if any(
                                    w['tfile_counter_bytes'] is not None for w in metrics) else None,
            histogram_sha256=digest(staging/'histograms.json'), accepted_sources_sha256=digest(staging/'accepted-sources.json'),
            accepted_jobs_sha256=digest(staging/'accepted-jobs.json'), reduction_cpu_seconds=process_time()-cpu,
            reduction_wall_seconds=perf_counter()-start)
        if htcondor:
            summary['submit_to_finalization_wall_seconds'] = max(
                0., time() - min(
                    datetime.fromisoformat(row['start']).timestamp()
                    for row in htcondor['attempts'])) + (
                        htcondor['submit_to_terminal_seconds']-htcondor['first_allocation_to_last_end_seconds'])
            summary['allocated_cpu_slot_seconds'] = htcondor['allocated_cpu_slot_seconds']
            summary['active_seconds'] = htcondor['union_active_seconds']
            cpu_usage = htcondor['remote_cpu_seconds_from_event_log']
            summary['total_actual_condor_cpu_seconds'] = cpu_usage['success'] + cpu_usage['failed']
            summary['failed_condor_cpu_seconds'] = cpu_usage['failed']
            summary['attempts_with_missing_cpu'] = cpu_usage['attempts_with_missing_cpu']
            summary['peak_allocated_workers'] = max(row['workers'] for row in htcondor['timeline'])
            summary['attempts'] = len(htcondor['attempts'])
            summary['failed_attempts'] = sum(not row['successful'] for row in htcondor['attempts'])
            summary['events_per_allocated_cpu_second'] = (entries / summary['allocated_cpu_slot_seconds']
                                                          if summary['allocated_cpu_slot_seconds'] > 0 else None)
            cpu_total = summary['total_actual_condor_cpu_seconds']
            slots = summary['allocated_cpu_slot_seconds']
            summary['events_per_actual_condor_cpu_second'] = entries / cpu_total if cpu_total > 0 else None
            summary['allocated_cpu_utilization'] = cpu_total / slots if slots > 0 else None
            summary['active_campaign_events_per_second'] = (entries / summary['active_seconds']
                                                             if summary['active_seconds'] > 0 else None)
        summary['events_per_accepted_analysis_cpu_second'] = entries / summary['accepted_analysis_cpu_seconds']

        write_json(staging/'summary.json', summary)
        staging.rename(output)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('plan', type=Path)
    p.add_argument('run', type=Path)
    p.add_argument('--inventory', type=Path)
    p.add_argument('--output', type=Path)
    p.add_argument('--retry-queue', type=Path)
    args = p.parse_args()
    plan = load(args.plan)
    if args.retry_queue:
        attempts = discover(plan, args.run)
        missing = [row for row in plan['shards'] if row['index'] not in attempts]
        args.retry_queue.write_text(''.join(f"{r['index']} {r['job_sha256']}\n" for r in missing))
        print(f"{len(attempts)} accepted, {len(missing)} outstanding of {len(plan['shards'])}")
        return
    if args.inventory is None or args.output is None:
        p.error('Reduction requires --inventory and --output')
    reduce(plan, args.run, args.inventory, args.output)


if __name__ == '__main__':
    main()
