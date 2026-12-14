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
    profile = read(evidence, 'stage2-coffea-work-profile')['runs']
    measured = next(run['trials'] for run in profile if run['batch_attempt'] == '5957.0')
    counts = {row['label']: row['execution_profile']['counts'] for row in measured}
    plt.rcParams.update({'font.size': 10, 'axes.spines.top': False, 'axes.spines.right': False,
                         'figure.dpi': 160, 'svg.hashsalt': 'cms-integration-challenge'})
    fig, (cpu, work) = plt.subplots(1, 2, figsize=(11.2, 4.25), layout='constrained')
    labels = ['Stock Coffea 2026.4', 'Stock Coffea 2026.11', 'Batched Coffea',
              'Bare RDF', 'RDFAnalyzerCore']
    keys = ['stock-2026.4', 'stock-2026.11', 'optimized', 'bare', 'core']
    for i, name in enumerate(keys):
        trials = []
        for run in paired:
            trial = next(t for t in run['trials'] if t['label'] == name)
            trials.append(trial.get('runner_cpu_seconds', trial.get('worker_cpu_seconds')))
        cpu.scatter(trials, [i - 0.10, i + 0.10], edgecolors='white', linewidth=0.55, s=43,
                    color='#1b705c' if i >= 3 else '#37468d', zorder=3)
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


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('evidence', type=Path)
    parser.add_argument('output', type=Path)
    args = parser.parse_args()
    make_figure(args.evidence, args.output)


if __name__ == '__main__':
    main()
