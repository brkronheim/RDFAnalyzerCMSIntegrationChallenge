#!/usr/bin/env python3
"""Select only ranges explicitly failed by completed shard attempts."""

import argparse
import json
from pathlib import Path

from coffea_reference import digest, write_json


def build_repair(plan_path, run_dir, existing=None):
    original = json.loads(plan_path.read_text())
    plan_hash = digest(plan_path)
    ranges = {row["identity"]: {**row, "original_shard": shard["index"]}
              for shard in original["shards"] for row in shard["ranges"]}
    accepted = set()
    failures = set()
    for summary in sorted(run_dir.glob("*.results/shard.json")):
        result = json.loads(summary.read_text())
        if result["plan_sha256"] != plan_hash:
            raise ValueError(f"Unexpected originating plan: {summary.parent.name}")
        failures.update(result.get("failed_ranges", []))
        for receipt in summary.parent.glob("*/receipt.json"):
            row = json.loads(receipt.read_text())
            if row["status"] == "success":
                accepted.add(receipt.parent.name)
    already_retried = set()
    if existing:
        already_retried = {row["identity"] for row in json.loads(existing.read_text())["ranges"]}
    planned = [ranges[key] for key in sorted(failures - accepted - already_retried)]
    return {"parent_plan_sha256": plan_hash, "ranges": planned}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("plan", type=Path)
    parser.add_argument("run_directory", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--exclude", type=Path, help="Existing repair plan still in flight")
    args = parser.parse_args()
    repair = build_repair(args.plan, args.run_directory, args.exclude)
    if not repair["ranges"]:
        raise SystemExit("No newly failed source ranges to retry")
    write_json(args.output, repair)


if __name__ == "__main__":
    main()
