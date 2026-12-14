#!/usr/bin/env python3
"""Summarize accepted production measurements by worker CPU and scheduling epoch."""
import argparse
from collections import defaultdict
from datetime import datetime
import json
import math
from pathlib import Path

from coffea_reference import write_json


def read(path):
    return json.loads(path.read_text())


def placement(run, batches, attempts, boundaries):
    accepted = {row['job']: row for row in attempts if row['successful']}
    groups = defaultdict(list)
    stations = defaultdict(int)
    for batch in batches:
        job = batch['scheduler_attempt']
        trial = accepted[job]
        log = run / f'{job}.out'
        lines = log.read_text().splitlines() if log.is_file() else []
        host = lines[0] if lines else 'unrecorded-host'
        model = lines[1] if len(lines) >= 2 and lines[1] else 'Unrecorded CPU model'
        stations[host.split('.', 1)[0]] += 1
        start = datetime.fromisoformat(trial['start'])
        end = datetime.fromisoformat(trial['end'])
        epoch = 'baseline'
        for cutoff, name in boundaries:
            if start >= cutoff:
                epoch = name
        groups[epoch, model].append(dict(batch, slot_seconds=(end-start).total_seconds()*trial['cpus'],
                                         condor_cpu_seconds=trial['remote_cpu_seconds']))
    results = []
    for (epoch, model), rows in sorted(groups.items()):
        entries = sum(row['entries'] for row in rows)
        cpu = math.fsum(row['accepted_analysis_cpu_seconds'] for row in rows)
        slot_seconds = math.fsum(row['slot_seconds'] for row in rows)
        results.append(dict(epoch=epoch, cpu_model=model, accepted_jobs=len(rows), entries=entries,
                            accepted_analysis_cpu_seconds=cpu,
                            accepted_condor_cpu_seconds=sum(row['condor_cpu_seconds'] or 0 for row in rows),
                            accepted_slot_seconds=slot_seconds,
                            analysis_events_per_cpu_second=entries / cpu if cpu else None,
                            events_per_accepted_slot_second=entries / slot_seconds if slot_seconds else None,
                            peak_rss_kib=max(row['peak_rss_kib'] for row in rows)))
    return dict(strata=results, accepted_jobs_by_host=stations,
                allocation_boundary='Only execution attempts whose source output entered the verified merge',
                epoch_boundary='Assigned by the actual first allocation timestamp')


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('run_directory', type=Path)
    p.add_argument('verified', type=Path)
    p.add_argument('output', type=Path)
    p.add_argument('--epoch', action='append', default=[], metavar='LABEL=LOCAL-ISO-TIME')
    args = p.parse_args()
    boundaries = sorted((datetime.fromisoformat(stamp), name) for name, stamp in
                        (value.split('=', 1) for value in args.epoch))
    jobs = read(args.verified/'accepted-jobs.json')
    attempts = read(args.verified/'condor.json')['attempts']
    write_json(args.output, placement(args.run_directory, jobs, attempts, boundaries))


if __name__ == '__main__':
    main()
