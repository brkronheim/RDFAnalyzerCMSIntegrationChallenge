#!/usr/bin/env python3
"""Summarize matched Coffea work-item trials, retaining failures and weighted parity."""
import argparse
import json
from pathlib import Path

from coffea_reference import write_json
from compare_coffea import compare


def summarize(run):
    trials = json.loads((run/'matrix.json').read_text())['trials']
    successful = [trial for trial in trials if trial['returncode'] == 0]
    cpu = next((line.split(':', 1)[1].strip() for line in (run/'hardware.txt').read_text().splitlines()
                if line.startswith('Model name:')), None)
    reference = max(successful, key=lambda t: float('inf') if t['label'] == 'whole' else int(t['label']),
                    default=None)
    measured = []
    for trial in trials:
        row = dict(trial)
        if trial['returncode'] == 0:
            directory = run / trial['label']
            result = compare(run / reference['label'], directory)
            returned = result['candidate_receipt']
            row.update(result['source_range'], matched=result['matched'], max_absolute=result['max_absolute'],
                       runner_cpu_seconds=returned['runner_cpu_seconds'], runner_wall_seconds=returned['runner_wall_seconds'],
                       peak_rss_kib=returned['process_peak_rss_kib'], metrics=returned['coffea_metrics'],
                       chunk_size=returned['iterative_chunk_size'], environment=returned['environment'])
        measured.append(row)
    return {'case': run.name, 'cpu_model': cpu, 'trials': measured}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('directory', type=Path)
    p.add_argument('output', type=Path)
    args = p.parse_args()
    summaries = [summarize(run) for run in sorted(args.directory.glob('*.results'))]
    write_json(args.output, summaries)
    raise SystemExit(any(not row.get('matched', False) for case in summaries for row in case['trials']))


if __name__ == '__main__':
    main()
