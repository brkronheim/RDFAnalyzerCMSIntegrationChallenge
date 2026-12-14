#!/usr/bin/env python3
"""Summarize accepted IC source coverage from returned worker artifacts."""

import argparse
import json
from pathlib import Path

from coffea_reference import digest, write_json


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("plan", type=Path)
    parser.add_argument("run_directory", type=Path)
    parser.add_argument("--snapshot", type=Path)
    parser.add_argument("--accepted", type=Path)
    args = parser.parse_args()
    plan = json.loads(args.plan.read_text())
    plan_hash = digest(args.plan)
    jobs = {}
    expected = {}
    for shard in plan["shards"]:
        jobs[shard["index"]] = shard
        for row in shard["ranges"]:
            key = row["sample"], row["lfn"]
            if key in expected:
                raise ValueError(f"Duplicate source in plan: {key}")
            expected[key] = row

    coverage = {}
    failed = set()
    duplicates = []
    for summary in sorted(args.run_directory.glob("*.results/shard.json")):
        receipt = json.loads(summary.read_text())
        if receipt["plan_sha256"] != plan_hash:
            raise ValueError(f"Returned attempt uses an unexpected plan: {summary.parent.name}")
        shard = receipt["shard_index"]
        if shard not in jobs:
            raise ValueError(f"Unknown returned shard {shard}")
        if receipt["status"] == "failure":
            failed.add(shard)
        for path in sorted(summary.parent.glob("*/receipt.json")):
            source = json.loads(path.read_text())
            if source["status"] != "success":
                continue
            key = source["sample"], source["lfn"]
            planned = expected[key]
            if (planned["entry_start"] != source["entry_start"]
                or planned["entry_stop"] != source["entry_stop"]
                or source["processed_events"] != planned["entry_stop"] - planned["entry_start"]):
                raise ValueError(f"Returned attempt sampled a different source range: {key}")
            if key in coverage:
                duplicates.append(path.name)
            coverage[key] = (path, source)
    if duplicates:
        raise ValueError(f"Duplicate accepted range receipts ({len(duplicates)}); select one attempt per range")

    finished = {index for index, shard in jobs.items()
                if all((row["sample"], row["lfn"]) in coverage for row in shard["ranges"])}
    done_entries = sum(row["processed_events"] for path, row in coverage.values())
    report = {
        "scope": plan["scope"], "plan_sha256": plan_hash,
        "accepted_files": len(coverage), "expected_files": plan["files"],
        "accepted_events": done_entries, "expected_events": plan["events"],
        "successful_returned_shards": len(finished), "expected_shards": len(jobs),
        "failed_without_successful_attempt": sorted(failed - finished),
        "complete_accepted_coverage": len(coverage) == plan["files"] and done_entries == plan["events"],
    }
    if args.snapshot:
        write_json(args.snapshot, report)
    if args.accepted:
        args.accepted.write_text("".join(f"{coverage[key][0].resolve()}\n" for key in sorted(coverage)))
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
