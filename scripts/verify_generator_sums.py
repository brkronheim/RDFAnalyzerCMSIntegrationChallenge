#!/usr/bin/env python3
"""Read only the Events generator weight branch and independently audit native range sums."""

import argparse
import json
import math
from pathlib import Path

import numpy as np
import uproot

from coffea_reference import digest, write_json


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("plan", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--redirector", default="root://cmsxrootd.fnal.gov")
    args = parser.parse_args()
    plan = json.loads(args.plan.read_text())
    evidence = []
    for row in (row for shard in plan["shards"] for row in shard["ranges"]):
        if row["expected_generator_sum"] is None:
            continue
        source = args.redirector.rstrip("/") + "/" + row["lfn"]
        with uproot.open(source, timeout=25) as file:
            tree = file["Events"]
            if tree.num_entries != row["file_entries"]:
                raise ValueError(f"File entry count changed: {row['lfn']}")
            weights = tree["genWeight"].array(
                entry_start=row["entry_start"], entry_stop=row["entry_stop"], library="np")
            if len(weights) != row["entry_stop"] - row["entry_start"]:
                raise ValueError("Incomplete Events/genWeight read")
            events_sum = float(np.sum(weights, dtype=np.float64))
            evidence.append({
                "sample": row["sample"], "lfn": row["lfn"], "entry_start": row["entry_start"],
                "entry_stop": row["entry_stop"], "events_sumw": events_sum,
                "runs_sumw": row["expected_generator_sum"],
                "events_positive": int(np.sum(weights > 0)), "events_negative": int(np.sum(weights < 0)),
                "absolute_events_vs_runs": abs(events_sum - row["expected_generator_sum"]),
                "finite": math.isfinite(events_sum),
            })
    write_json(args.output, {"plan_sha256": digest(args.plan), "rows": evidence})


if __name__ == "__main__":
    main()
