#!/usr/bin/env python3
"""Run a fixed remote range in a single allocation with interleaved native trials."""

import argparse
import json
import os
import platform
import resource
import subprocess
import sys
from pathlib import Path
from time import perf_counter

from coffea_reference import PROJECT, digest, write_json


NATIVE_FULL = ("core-bank", "direct-rdf", "core-interleaved")
SUBSETS = ("nominal", "weight-only", "kinematic-only", "mixed-8", "mixed-16", "mixed-32")


def invocations(matrix):
    if matrix == "native":
        for trial in range(3):
            for backend in NATIVE_FULL[trial:] + NATIVE_FULL[:trial]:
                yield f"full-{trial}-{backend}", backend, "configured-systematics"
        for index, workload in enumerate(SUBSETS):
            backends = ("core-bank", "direct-rdf") if index % 2 == 0 else ("direct-rdf", "core-bank")
            for backend in backends:
                yield f"{workload}-{backend}", backend, workload
    else:
        for workload in ("nominal", "configured-systematics"):
            for backend in ("direct-rdf", "official-coffea", "core-bank"):
                yield f"{workload}-{backend}", backend, workload


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--binary-dir", type=Path, required=True)
    parser.add_argument("--inventory", type=Path, required=True)
    parser.add_argument("--reference", type=Path, required=True)
    parser.add_argument("--source", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--matrix", choices=("native", "matched"), required=True)
    args = parser.parse_args()

    args.output.mkdir(parents=True, exist_ok=False)
    source = json.loads(args.reference.read_text())
    data = {"matrix": args.matrix, "source_range_sha256": digest(args.reference),
            "system": platform.platform(), "machine": platform.machine(), "cpu_affinity": sorted(os.sched_getaffinity(0)),
            "python": sys.version, "trials": []}
    failed = 0
    for label, backend, workload in invocations(args.matrix):
        output = (args.output / label).resolve()
        if backend == "official-coffea":
            command = [sys.executable, PROJECT / "scripts/coffea_reference.py",
                       "--pin", "chep-era", "--source", args.source, "--output", output,
                       "--workload", workload, "--sample", source["sample"], "--lfn", source["lfn"],
                       "--start", str(source["entry_start"]), "--stop", str(source["entry_stop"])]
            if source["normalization"]["scope"] != "single-file smoke normalization":
                command += ["--normalization-events", str(source["normalization"]["entries"])]
        else:
            executable = "ic-bare" if backend == "direct-rdf" else "ic-core"
            booking = "interleaved" if backend == "core-interleaved" else "bank"
            command = [sys.executable, PROJECT / "scripts/native_range.py",
                       "--executable", args.binary_dir / executable,
                       "--source", args.source, "--inventory", args.inventory,
                       "--range-receipt", args.reference, "--output", output, "--booking", booking]
            if workload.startswith("mixed-"):
                command += ["--workload", "mixed", "--mixed-states", workload.split("-")[1]]
            else:
                command += ["--workload", workload]
        print(f"begin {label}", flush=True)
        started = perf_counter()
        cpu_before = resource.getrusage(resource.RUSAGE_CHILDREN)
        with (args.output / f"{label}.log").open("w") as log:
            result = subprocess.run(command, stdout=log, stderr=subprocess.STDOUT, timeout=900)
        cpu_after = resource.getrusage(resource.RUSAGE_CHILDREN)
        trial = {"label": label, "backend": backend, "workload": workload,
                 "wall_seconds_including_process_startup": perf_counter() - started,
                 "child_cpu_seconds": (cpu_after.ru_utime + cpu_after.ru_stime
                                       - cpu_before.ru_utime - cpu_before.ru_stime),
                 "exit_code": result.returncode}
        if (output / "receipt.json").is_file():
            trial.update(receipt=str(Path(label) / "receipt.json"),
                         receipt_sha256=digest(output / "receipt.json"))
        data["trials"].append(trial)
        write_json(args.output / "matrix.json", data)
        failed += bool(result.returncode)
    raise SystemExit(bool(failed))


if __name__ == "__main__":
    main()
