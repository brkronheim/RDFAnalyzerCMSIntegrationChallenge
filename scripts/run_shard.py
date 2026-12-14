#!/usr/bin/env python3
"""Run one sealed sample-consistent IC shard and retain successful source receipts."""

import argparse
import json
import subprocess
import sys
import tempfile
from pathlib import Path

from coffea_reference import PROJECT, digest, write_json


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--plan", type=Path, required=True)
    parser.add_argument("--plan-sha256", required=True)
    parser.add_argument("--index", type=int, required=True)
    parser.add_argument("--inventory", type=Path, required=True)
    parser.add_argument("--source", type=Path, required=True)
    parser.add_argument("--executable", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--attempt", required=True)
    parser.add_argument("--core-pin", choices=("stage-two", "frozen"), default="stage-two")
    args = parser.parse_args()
    if digest(args.plan) != args.plan_sha256:
        raise ValueError("The submitted plan was modified")
    plan = json.loads(args.plan.read_text())
    if plan["manifest_sha256"] != digest(args.inventory / "manifest.json"):
        raise ValueError("The submitted manifest was modified")
    if not 0 <= args.index < len(plan["shards"]):
        raise ValueError("Unknown shard index")
    shard = plan["shards"][args.index]
    if shard["index"] != args.index:
        raise ValueError("The plan is not in index order")

    args.output.mkdir(parents=True, exist_ok=True)
    failed = []
    for source in shard["ranges"]:
        identity = source["identity"]
        row = args.output / f"{identity}.input.json"
        destination = args.output / identity
        if destination.exists():
            with (destination / "receipt.json").open() as record:
                completed = json.load(record)
            if (completed["status"] != "success" or completed["lfn"] != source["lfn"]
                or completed["entry_stop"] != source["entry_stop"]
                or digest(destination / "native/histograms.root") != completed["histogram_root_sha256"]):
                raise ValueError(f"Retained source receipt is inconsistent: {identity}")
            continue
        write_json(row, source)
        pending = args.output / "pending"
        pending.mkdir(exist_ok=True)
        attempt_output = Path(tempfile.mkdtemp(prefix=f"{identity[:12]}-", dir=pending))
        result_directory = attempt_output / "result"
        command = [sys.executable, PROJECT / "scripts/native_range.py",
                   "--executable", args.executable, "--source", args.source, "--inventory", args.inventory,
                   "--range-receipt", row, "--output", result_directory, "--core-pin", args.core_pin]
        if subprocess.run(command).returncode:
            failed.append(identity)
        else:
            result_directory.rename(destination)
            attempt_output.rmdir()
    write_json(args.output / "shard.json", {
        "shard_index": args.index, "attempt": args.attempt,
        "plan_sha256": args.plan_sha256, "status": "failure" if failed else "success",
        "failed_ranges": failed, "planned_events": shard["events"],
    })
    raise SystemExit(bool(failed))


if __name__ == "__main__":
    main()
