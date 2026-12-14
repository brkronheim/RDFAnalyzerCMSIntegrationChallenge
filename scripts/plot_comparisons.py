#!/usr/bin/env python3
"""Plot the measured same-machine framework and same-cohort scaling comparisons."""

import argparse
import json
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt


def framework(directory):
    rows = json.loads((directory / "matched-million-event-trials.json").read_text())["trials"]
    by_trial = {(row["workload"], row["backend"]): row["physics_and_resources"] for row in rows}
    stages = ("nominal", "configured-systematics")
    fig, axis = plt.subplots(figsize=(7, 4.5), layout="constrained")
    for label, backend, color, offset in (
        ("Core histogram bank", "core-bank", "#176b75", -0.24),
        ("Direct RDataFrame", "direct-rdf", "#b95030", 0.0),
        ("Upstream Coffea 2026.4", "official-coffea", "#72718b", 0.24),
    ):
        metric = "runner_cpu_seconds" if backend == "official-coffea" else "worker_cpu_seconds"
        values = [by_trial[stage, backend][metric] for stage in stages]
        bars = axis.bar([i + offset for i, _ in enumerate(stages)], values, width=0.22, color=color, label=label)
        axis.bar_label(bars, fmt="%.1f", fontsize=9, padding=3)
    axis.set_ylim(0, 190)
    axis.set_xticks([0, 1], ["Nominal", "All public states"])
    axis.set_ylabel("Measured CPU seconds per million entries")
    axis.set_title("CMS IC 2018 tt̄ on one UMD slot")
    axis.text(0, -0.16, "Native executable CPU and Coffea Runner CPU. Each bar shows one trial.",
              transform=axis.transAxes, fontsize=8)
    axis.legend(frameon=False)
    axis.spines[["top", "right"]].set_visible(False)
    fig.savefig(directory / "matched-framework-cpu.png", dpi=160)
    plt.close(fig)


def scaling(directory):
    rows = json.loads((directory / "catalog-cohort-scaling.json").read_text())["trials"]
    workers = [row["max_active_workers"] for row in rows]
    rates = [row["events_per_active_second"] / 1000 for row in rows]
    fig, axis = plt.subplots(figsize=(6.6, 4.3), layout="constrained")
    axis.plot(workers, [rates[0] * n for n in workers], linestyle="--", color="#808087", label="Linear from one slot")
    axis.plot(workers, rates, "o-", color="#176b75", label="Measured")
    for number, rate in zip(workers, rates, strict=True):
        axis.annotate(f"{rate:.0f}", (number, rate), xytext=(0, -16), textcoords="offset points", ha="center")
    axis.set_ylim(0, max(rates[0] * max(workers), max(rates)) * 1.11)
    axis.set_xticks(workers)
    axis.set_xlabel("Peak simultaneously allocated one-core workers")
    axis.set_ylabel("Input entries per active second (thousands)")
    axis.set_title("Core on the same 28-file, 22.16-million-entry cohort")
    axis.legend(frameon=False)
    axis.spines[["top", "right"]].set_visible(False)
    fig.savefig(directory / "catalog-cohort-scaling.png", dpi=160)
    plt.close(fig)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("evidence", type=Path)
    args = parser.parse_args()
    framework(args.evidence)
    scaling(args.evidence)


if __name__ == "__main__":
    main()
