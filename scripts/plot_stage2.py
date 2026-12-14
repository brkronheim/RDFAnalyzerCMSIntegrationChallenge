#!/usr/bin/env python3
"""Draw the paired CPU and instrumented systematic-work figures from receipts."""
import argparse
import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np


def read(directory, name):
    return json.loads((directory / f'{name}.json').read_text())


def make_figure(evidence, destination):
    paired = read(evidence, 'stage2-paired-local-cpu')['runs']
    packed = read(evidence, 'stage2-packed-paired-cpu')['runs']
    profile = read(evidence, 'stage2-coffea-work-profile')['runs']
    measured = next(run['trials'] for run in profile if run['batch_attempt'] == '5957.0')
    counts = {row['label']: row['execution_profile']['counts'] for row in measured}
    plt.rcParams.update({'font.size': 10, 'axes.spines.top': False, 'axes.spines.right': False,
                         'figure.dpi': 160, 'svg.hashsalt': 'cms-integration-challenge'})
    fig, (cpu, work) = plt.subplots(1, 2, figsize=(11.2, 4.25), layout='constrained')
    labels = ['Stock Coffea 2026.4', 'Stock Coffea 2026.11', 'Batched Coffea', 'Packed Coffea',
              'Bare RDF', 'RDFAnalyzerCore']
    keys = ['stock-2026.4', 'stock-2026.11', 'optimized', 'packed-whole', 'bare', 'core']
    for i, name in enumerate(keys):
        trials = []
        for run in (packed if name == 'packed-whole' else paired):
            trial = next(t for t in run['trials'] if t['label'] == name)
            trials.append(trial.get('runner_cpu_seconds', trial.get('worker_cpu_seconds')))
        cpu.scatter(trials, [i - 0.10, i + 0.10], edgecolors='white', linewidth=0.55, s=43,
                    color='#1b705c' if i >= 4 else '#37468d', zorder=3)
        cpu.plot([min(trials), max(trials)], [i, i], lw=2, color='#a1a9bb', zorder=2)
    cpu.set_yticks(range(len(labels)), labels)
    cpu.invert_yaxis()
    cpu.set_xlabel('Analysis CPU seconds')
    cpu.set_title('1 million tt̄ entries, 78 directions', loc='left', fontweight='bold')
    cpu.grid(axis='x', alpha=0.22)
    cpu.set_xlim(0, 145)

    fields = [('nominal_jec.scalar_evaluations', 'Nominal JEC'),
              ('shifted_jes.scalar_evaluations', 'Shifted JES'),
              ('weights.btag.scalar_evaluations', 'B-tag'),
              ('weights.pileup_2018.scalar_evaluations', 'Pileup'),
              ('mass.events', 'Mass event–state rows')]
    for mode, shift, color in [('stock', -0.17, '#37468d'), ('batched', 0.17, '#d68335')]:
        work.barh(np.arange(len(fields)) + shift, [counts[mode][field] for field, _ in fields],
                  height=0.28, color=color, label=mode.capitalize())
    work.set_xscale('log')
    work.set_yticks(range(len(fields)), [label for _, label in fields])
    work.invert_yaxis()
    work.set_xlabel('Scalar evaluations or accepted event–state rows')
    work.set_title('100,000 tt̄ entries, instrumented', loc='left', fontweight='bold')
    work.legend(frameon=False, loc='lower right')
    work.grid(axis='x', alpha=0.22)
    destination.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(destination, metadata={'Date': None})


def scaling_figure(evidence, destination):
    lanes = read(evidence, 'stage2-native-scaling')['lanes']
    figure, (throughput, slots) = plt.subplots(1, 2, figsize=(10.8, 3.8), layout='constrained')
    workers = [lane['max_active_workers'] for lane in lanes]
    throughput.plot(workers, [lane['active_events_per_second'] / 1000 for lane in lanes],
                    marker='o', linewidth=2.4, color='#1b705c')
    throughput.set_xticks(workers)
    throughput.set_xlabel('Peak allocated one-CPU workers')
    throughput.set_ylabel('Thousands of events per active second')
    throughput.set_title('48.6 million entries per lane', loc='left', fontweight='bold')
    throughput.grid(alpha=0.22)
    for count, color in [(4, '#757aaa'), (8, '#d68335'), (16, '#1b705c')]:
        receipt = read(evidence, f'stage2-native-scaling-{count}-slots')
        steps = receipt['timeline']
        slots.step([row['seconds_after_first_allocation'] for row in steps],
                   [row['allocated_cpus'] for row in steps], where='post', color=color,
                   label=f'{count}-worker cap')
    slots.set_xlim(left=0)
    slots.set_xlabel('Seconds after first allocation')
    slots.set_ylabel('Allocated CPU slots')
    slots.set_title('Actual allocation intervals', loc='left', fontweight='bold')
    slots.legend(frameon=False)
    slots.grid(alpha=0.22)
    figure.savefig(destination, metadata={'Date': None})


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('evidence', type=Path)
    parser.add_argument('output', type=Path)
    parser.add_argument('--scaling-output', type=Path)
    args = parser.parse_args()
    make_figure(args.evidence, args.output)
    if args.scaling_output:
        scaling_figure(args.evidence, args.scaling_output)


if __name__ == '__main__':
    main()
