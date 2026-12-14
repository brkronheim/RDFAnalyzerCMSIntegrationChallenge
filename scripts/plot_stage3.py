#!/usr/bin/env python3
"""Plot the measured IC tuning evidence for a benchmark report."""
import argparse
import json
from pathlib import Path

import matplotlib

matplotlib.use('Agg')
import matplotlib.pyplot as plt


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('evidence', type=Path)
    p.add_argument('output', type=Path)
    args = p.parse_args()
    data = json.loads(args.evidence.read_text())
    fig, axes = plt.subplots(1, 3, figsize=(12.5, 3.65), layout='constrained')
    native, coffea, formats = axes
    blue, green, yellow = '#1B577B', '#327C64', '#D99B45'
    grouping = data['wjets_grouping']['runs']
    for i, run in enumerate(grouping):
        rows = run['records']
        sizes = [row['files_per_chain'] for row in rows]
        native.plot(sizes, [row['whole_process_cpu_seconds'] for row in rows], marker='o',
                    color=(blue, green)[i], label=('Forward order', 'Reverse order')[i])
    native.set(xscale='log', title='W+jets, 4.36 million entries', xlabel='Files per Core graph',
               ylabel='Complete process CPU (s)', ylim=(0, 86))
    native.set_xticks(sizes, [str(n) for n in sizes])
    native.legend(frameon=False, fontsize=8)

    case = next(c for c in data['coffea_chunk_trials']
                if any(r.get('sample') == 'ttbar_semilep_2__nominal' for r in c['trials']))
    trials = sorted((r for r in case['trials'] if r.get('matched')),
                    key=lambda r: r['chunk_size'] or r['processed_events'])
    labels = ['Whole file' if row['label'] == 'whole' else f"{int(row['label'])/1e6:g} M" for row in trials]
    coffea.bar(labels, [row['runner_cpu_seconds'] for row in trials], color=green)
    coffea.set(title='Packed Coffea, 2018 tt̄', xlabel='Work-item entry limit',
               ylabel='Runner CPU (s)', ylim=(0, 76))

    comparison = data['first_format_control']
    lanes = [comparison['ttree'], comparison['rntuple']]
    labels = ['TTree', 'RNTuple']
    booking = [lane['booking_cpu_seconds'] for lane in lanes]
    loops = [lane['event_loop_cpu_seconds'] for lane in lanes]
    formats.bar(labels, booking, label='Booking and setup', color=yellow)
    formats.bar(labels, loops, bottom=booking, label='Event loop', color=blue)
    formats.set(title='Core, 27.75 million matched entries', ylabel='CPU (s)', ylim=(0, 265))
    formats.legend(frameon=False, fontsize=8)
    for ax in axes:
        ax.spines[['top', 'right']].set_visible(False)
        ax.grid(axis='y', alpha=0.20)
        ax.set_axisbelow(True)
    fig.savefig(args.output)


if __name__ == '__main__':
    main()
