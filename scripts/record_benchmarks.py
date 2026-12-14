#!/usr/bin/env python3
"""Detach compact benchmark records and plot the interleaved native workload costs."""

import argparse
import json
import statistics
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

from coffea_reference import digest, write_json

STAGES = ("nominal", "weight-only", "kinematic-only", "mixed-8", "mixed-16", "mixed-32",
          "configured-systematics")


def load_matrix(path):
    matrix = json.loads((path / "matrix.json").read_text())
    observations = []
    for trial in matrix["trials"]:
        if trial["exit_code"] or "receipt" not in trial:
            raise ValueError(f"Benchmark trial failed or omitted a receipt: {trial['label']}")
        file = path / trial["receipt"]
        if digest(file) != trial["receipt_sha256"]:
            raise ValueError(f"Benchmark receipt checksum mismatch: {trial['label']}")
        payload = json.loads(file.read_text())
        observations.append({**trial, "physics_and_resources": payload})
    return {"matrix": matrix["matrix"], "system": matrix["system"], "machine": matrix["machine"],
            "source_range_sha256": matrix["source_range_sha256"], "trials": observations}


def native_figure(matrix, path):
    fig, axis = plt.subplots(figsize=(8.8, 4.5), layout="constrained")
    positions = list(range(len(STAGES)))
    for backend, legend, color, offset in (
        ("core-bank", "RDFAnalyzerCore bank", "#176b75", -0.16),
        ("direct-rdf", "Direct RDataFrame", "#b95030", 0.16),
    ):
        values = [
            [row["physics_and_resources"]["worker_cpu_seconds"] for row in matrix["trials"]
             if row["backend"] == backend and row["workload"] == stage]
            for stage in STAGES
        ]
        median = [statistics.median(x) for x in values]
        errors = [[y - min(x) for x, y in zip(values, median, strict=True)],
                  [max(x) - y for x, y in zip(values, median, strict=True)]]
        axis.bar([x + offset for x in positions], median, width=0.3, label=legend, color=color,
                 yerr=errors, capsize=3)
    axis.set_xticks(positions, ["Nominal", "Weights", "JES", "8 labels", "16 labels", "32 labels", "Full public"])
    axis.set_ylabel("Worker CPU seconds per million input events")
    axis.set_title("CMS IC tt̄, one UMD slot, raw NanoAOD")
    axis.legend(frameon=False)
    axis.set_axisbelow(True)
    axis.grid(axis="y", color="#d7dde1", linewidth=0.6)
    axis.spines[["top", "right"]].set_visible(False)
    axis.text(0, -0.17, "Full public: 78 active directions and 60 nominal copies. Error bars show trial ranges.",
              transform=axis.transAxes, fontsize=8)
    fig.savefig(path, dpi=160)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("native", type=Path)
    parser.add_argument("matched", type=Path)
    parser.add_argument("io", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    native = load_matrix(args.native)
    matched = load_matrix(args.matched)
    write_json(args.output / "native-systematic-trials.json", native)
    write_json(args.output / "matched-million-event-trials.json", matched)
    write_json(args.output / "raw-nanoaod-branch-read-trials.json", json.loads(args.io.read_text()))
    native_figure(native, args.output / "native-systematic-cost.png")


if __name__ == "__main__":
    main()
