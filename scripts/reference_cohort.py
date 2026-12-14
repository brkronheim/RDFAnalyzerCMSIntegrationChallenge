#!/usr/bin/env python3
"""Run independent upstream Coffea work items for a catalog-normalized cohort."""

import argparse
import json
import subprocess
import sys
from pathlib import Path

from coffea_reference import PROJECT, digest, write_json


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("plan", type=Path)
    parser.add_argument("sha256")
    parser.add_argument("index", type=int)
    parser.add_argument("source", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    if digest(args.plan) != args.sha256:
        raise ValueError("Coffea cohort plan checksum changed")
    plan = json.loads(args.plan.read_text())
    if not 0 <= args.index < len(plan["shards"]):
        raise ValueError("Unknown cohort shard")
    shard = plan["shards"][args.index]
    args.output.mkdir(parents=True, exist_ok=False)
    results = []
    for row in shard["ranges"]:
        out = args.output / row["identity"]
        command = [sys.executable, PROJECT / "scripts/coffea_reference.py",
                   "--pin", "chep-era", "--source", args.source, "--output", out,
                   "--sample", row["sample"], "--lfn", row["lfn"],
                   "--start", str(row["entry_start"]), "--stop", str(row["entry_stop"]),
                   "--normalization-events", str(row["normalization"]["entries"]),
                   "--normalization-scope", row["normalization"]["scope"],
                   "--workload", "configured-systematics"]
        result = subprocess.run(command)
        results.append({"identity": row["identity"], "status": result.returncode})
    write_json(args.output / "shard.json", {
        "shard_index": args.index, "plan_sha256": args.sha256, "files": results,
    })
    raise SystemExit(any(item["status"] for item in results))


if __name__ == "__main__":
    main()
