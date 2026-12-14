#!/usr/bin/env python3
"""Run independent upstream Coffea work items for a catalog-normalized cohort."""

import argparse
import json
import os
import subprocess
import sys
from pathlib import Path
from time import perf_counter, process_time

from coffea_reference import PROJECT, digest, main as run_reference, write_json


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("plan", type=Path)
    parser.add_argument("sha256")
    parser.add_argument("index", type=int)
    parser.add_argument("source", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--derivative", default="stock")
    parser.add_argument("--redirector", default="root://cmsxrootd.fnal.gov")
    parser.add_argument("--iterative-chunk-size", type=int)
    parser.add_argument("--persistent-python", action="store_true",
                        help="Run explicit source ranges in one Python process")
    parser.add_argument("--skip-accepted", type=Path, help="JSON list of accepted source identities")
    parser.add_argument("--only", action="append", help="Retry only these sealed source identities")
    args = parser.parse_args()
    args.output = args.output.resolve()
    args.source = args.source.resolve(strict=True)
    if digest(args.plan) != args.sha256:
        raise ValueError("Coffea cohort plan checksum changed")
    plan = json.loads(args.plan.read_text())
    if not 0 <= args.index < len(plan["shards"]):
        raise ValueError("Unknown cohort shard")
    shard = plan["shards"][args.index]
    args.output.mkdir(parents=True, exist_ok=True)
    results = []
    accepted = set(json.loads(args.skip_accepted.read_text())) if args.skip_accepted else set()
    for row in shard["ranges"]:
        if row["identity"] in accepted or (args.only and row["identity"] not in args.only):
            continue
        out = args.output / row["identity"]
        command = [sys.executable, PROJECT / "scripts/coffea_reference.py",
                   "--pin", "chep-era", "--source", args.source, "--output", out,
                   "--sample", row["sample"], "--lfn", row["lfn"],
                   "--start", str(row["entry_start"]), "--stop", str(row["entry_stop"]),
                   "--normalization-events", str(row["normalization"]["entries"]),
                   "--normalization-scope", row["normalization"]["scope"],
                   "--workload", "configured-systematics", "--derivative", args.derivative,
                   "--redirector", args.redirector]
        if args.iterative_chunk_size is not None:
            command.extend(("--iterative-chunk-size", str(args.iterative_chunk_size)))
        wall, cpu = perf_counter(), process_time()
        if args.persistent_python:
            working_directory = Path.cwd()
            try:
                run_reference([str(value) for value in command[2:]])
                status = 0
            except Exception:
                import traceback

                traceback.print_exc()
                status = 1
            finally:
                os.chdir(working_directory)
        else:
            status = subprocess.run(command).returncode
        results.append({"identity": row["identity"], "status": status,
                        "driver_wall_seconds": perf_counter() - wall,
                        "controller_process_cpu_seconds": process_time() - cpu})
    write_json(args.output / "shard.json", {
        "shard_index": args.index, "plan_sha256": args.sha256, "files": results,
        "execution_model": ("persistent Python" if args.persistent_python else "independent Python processes"),
    })
    raise SystemExit(any(item["status"] for item in results))


if __name__ == "__main__":
    main()
