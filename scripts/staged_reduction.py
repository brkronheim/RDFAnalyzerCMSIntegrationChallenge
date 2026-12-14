#!/usr/bin/env python3
"""Prepare independent whole-file reductions and combine their verified histogram products."""

import argparse
import json
import math
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter, process_time

import numpy as np

from coffea_reference import digest, write_json


def read_json(path):
    return json.loads(path.read_text())


def prepare(plan_path, accepted_path, target, files_per_stage):
    parent = read_json(plan_path)
    accepted = accepted_path.read_text().splitlines()
    if len(accepted) != parent["files"] or len(set(accepted)) != len(accepted):
        raise ValueError("The accepted catalog must have each expected source exactly once")
    rows = sorted((row for shard in parent["shards"] for row in shard["ranges"]),
                  key=lambda row: (row["sample"], row["lfn"]))
    if len(rows) != len(accepted):
        raise ValueError("Accepted count and planned source count differ")
    pinned = {"plan_sha256": digest(plan_path), "accepted_sha256": digest(accepted_path),
              "files_per_stage": files_per_stage}
    if target.exists():
        schedule = read_json(target / "schedule.json")
        if any(schedule[key] != value for key, value in pinned.items()):
            raise ValueError("A prior reduction schedule uses different inputs")
        return schedule
    by_source = {}
    for path in accepted:
        resolved = Path(path).resolve(strict=True)
        receipt = read_json(resolved)
        key = receipt["sample"], receipt["lfn"]
        if key in by_source or receipt["status"] != "success":
            raise ValueError(f"Failed or duplicated accepted reduction input {key}")
        by_source[key] = resolved
    accepted = [by_source[row["sample"], row["lfn"]] for row in rows]
    stages = []
    with TemporaryDirectory(prefix=".reduction-plan-", dir=target.parent) as temporary:
        staging = Path(temporary) / "plan"
        staging.mkdir()
        for index, first in enumerate(range(0, len(rows), files_per_stage)):
            stop = min(first + files_per_stage, len(rows))
            shard_rows = rows[first:stop]
            events = sum(row["entry_stop"] - row["entry_start"] for row in shard_rows)
            shard_path, receipts_path = staging / f"stage-{index}.json", staging / f"stage-{index}.txt"
            write_json(shard_path, {"scope": f"reduction partition {index}", "files": stop - first, "events": events,
                                    "manifest_sha256": parent["manifest_sha256"],
                                    "parent_plan_sha256": pinned["plan_sha256"],
                                    "shards": [{"ranges": shard_rows}]})
            receipts_path.write_text("".join(f"{path}\n" for path in accepted[first:stop]))
            stages.append({"index": index, "first": first, "stop": stop, "events": events,
                           "plan_sha256": digest(shard_path), "accepted_sha256": digest(receipts_path)})
        schedule = {**pinned, "scope": parent["scope"], "files": len(rows), "events": parent["events"],
                    "partitions": stages}
        write_json(staging / "schedule.json", schedule)
        staging.rename(target)
    return schedule


def combine(schedule_path, pairs, output):
    start, cpu_start = perf_counter(), process_time()
    schedule = read_json(schedule_path)
    histograms = {}
    inventory = {}
    rows = []
    fingerprint = None
    previous_stop = 0
    for stage in schedule["partitions"]:
        index = stage["index"]
        if stage["first"] != previous_stop or stage["stop"] <= stage["first"]:
            raise ValueError("Reduction partitions do not tile the accepted source list")
        previous_stop = stage["stop"]
        path = pairs[index]
        row, seal = read_json(path / "merged.json"), read_json(path / "receipt.json")
        if (seal["status"] != "success" or seal["partition"] != index or seal["plan_sha256"] != stage["plan_sha256"]
            or seal["accepted_sha256"] != stage["accepted_sha256"] or seal["merged_sha256"] != digest(path / "merged.json")
            or row["plan_sha256"] != stage["plan_sha256"] or row["events"] != stage["events"]
            or row["files"] != stage["stop"] - stage["first"]):
            raise ValueError(f"Invalid or incomplete worker reduction for partition {index}")
        if fingerprint is not None and row["runtime"] != fingerprint:
            raise ValueError(f"Mixed analysis worker provenance in partition {index}")
        fingerprint = row["runtime"]
        process_histograms = row.pop("histograms")
        rows.append(row)
        for process, variations in process_histograms.items():
            if process in inventory and inventory[process] != variations.keys():
                raise ValueError(f"Histogram inventory differs across partitions for {process}")
            inventory[process] = set(variations)
            for name, h in variations.items():
                key = process, name
                if key not in histograms:
                    histograms[key] = (h["edges"], np.asarray(h["sumw"], dtype=np.longdouble),
                                       np.asarray(h["sumw2"], dtype=np.longdouble))
                else:
                    edges, sumw, sumw2 = histograms[key]
                    if edges != h["edges"]:
                        raise ValueError(f"Histogram edges differ across partitions for {key}")
                    sumw += np.asarray(h["sumw"], dtype=np.longdouble)
                    sumw2 += np.asarray(h["sumw2"], dtype=np.longdouble)
    files, events = sum(row["files"] for row in rows), sum(row["events"] for row in rows)
    if files != schedule["files"] or events != schedule["events"] or len(pairs) != len(rows):
        raise ValueError("Final reduction coverage differs from the accepted source plan")
    result = {}
    for (process, name), (edges, sumw, sumw2) in sorted(histograms.items()):
        result.setdefault(process, {})[name] = {"edges": edges, "sumw": sumw.astype(np.float64).tolist(),
                                               "sumw2": sumw2.astype(np.float64).tolist()}
    write_json(output, {
        "scope": schedule["scope"], "plan_sha256": schedule["plan_sha256"], "files": files, "events": events,
        "runtime": fingerprint, "independent_event_weight_audits": sum(row["independent_event_weight_audits"] for row in rows),
        "accepted_worker_cpu_seconds": math.fsum(row["accepted_worker_cpu_seconds"] for row in rows),
        "reduction": {"partition_schedule_sha256": digest(schedule_path), "partitions": len(rows),
                      "partition_cpu_seconds_before_json_write": math.fsum(row["reduction"]["coordinator_cpu_seconds_before_json_write"] for row in rows),
                      "coordinator_wall_seconds_before_json_write": perf_counter() - start,
                      "coordinator_cpu_seconds_before_json_write": process_time() - cpu_start,
                      "arithmetic": "deterministic sorted partition order, long-double accumulation, float64 JSON checkpoints"},
        "histograms": result,
    })


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("plan", type=Path)
    parser.add_argument("accepted", type=Path)
    parser.add_argument("target", type=Path)
    parser.add_argument("--files-per-stage", type=int, default=400)
    args = parser.parse_args()
    if args.files_per_stage < 1:
        raise ValueError("The partition size must be positive")
    prepare(args.plan, args.accepted, args.target, args.files_per_stage)


if __name__ == "__main__":
    main()
