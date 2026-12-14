#!/usr/bin/env python3
"""Validate one returned Coffea and native output for every range in a sealed cohort."""

import argparse
import json
import math
from pathlib import Path

from coffea_reference import digest, write_json
from compare_histograms import compare


def outputs(directory, expected):
    found = {}
    for path in directory.glob("*.results/*/receipt.json"):
        identity = path.parent.name
        if identity not in expected or identity in found:
            raise ValueError(f"Unexpected or duplicated output identity: {identity}")
        found[identity] = path.parent
    if set(found) != expected:
        raise ValueError(f"Missing {len(expected - found.keys())} range receipts in {directory}")
    return found


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("plan", type=Path)
    parser.add_argument("coffea", type=Path)
    parser.add_argument("native", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    plan = json.loads(args.plan.read_text())
    ranges = {row["identity"]: row for shard in plan["shards"] for row in shard["ranges"]}
    if len(ranges) != plan["files"]:
        raise ValueError("The plan does not contain the expected distinct source identities")
    reference = outputs(args.coffea, set(ranges))
    candidate = outputs(args.native, set(ranges))
    records = []
    for identity, row in sorted(ranges.items()):
        parity = compare(reference[identity], candidate[identity])
        for field in ("sample", "lfn", "entry_start", "entry_stop", "normalization", "upstream_revision"):
            if row[field] != parity["source_range"][field]:
                raise ValueError(f"Cohort and result receipt differ on {field}: {identity}")
        coffea = json.loads((reference[identity] / "receipt.json").read_text())
        native = json.loads((candidate[identity] / "receipt.json").read_text())
        records.append({"identity": identity, "parity": parity,
                        "coffea_cpu_seconds": coffea["runner_cpu_seconds"],
                        "coffea_runner_wall_seconds": coffea["runner_wall_seconds"],
                        "coffea_requested_bytes": coffea["coffea_metrics"]["bytesread"],
                        "native_cpu_seconds": native["worker_cpu_seconds"]})
    entries = sum(record["parity"]["source_range"]["processed_events"] for record in records)
    if entries != plan["events"]:
        raise ValueError("Returned entry counts differ from the sealed plan")
    matched = all(record["parity"]["matched"] for record in records)
    write_json(args.output, {"matched": matched, "plan_sha256": digest(args.plan), "files": len(records),
                             "events": entries, "comparisons": records,
                             "coffea_cpu_seconds": math.fsum(row["coffea_cpu_seconds"] for row in records),
                             "coffea_requested_bytes": sum(row["coffea_requested_bytes"] for row in records),
                             "native_cpu_seconds": math.fsum(row["native_cpu_seconds"] for row in records)})
    raise SystemExit(0 if matched else 1)


if __name__ == "__main__":
    main()
