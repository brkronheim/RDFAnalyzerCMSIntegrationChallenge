#!/usr/bin/env python3
"""Verify and reduce a sealed batch partition."""

import argparse
import subprocess
import sys
from pathlib import Path

from coffea_reference import digest, write_json
from staged_reduction import read_json


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("manifest", type=Path)
    parser.add_argument("schedule_path", type=Path)
    parser.add_argument("schedule_sha256")
    parser.add_argument("index", type=int)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    if digest(args.schedule_path) != args.schedule_sha256:
        raise ValueError("Reduction schedule was modified")
    stages = read_json(args.schedule_path)["partitions"]
    if not 0 <= args.index < len(stages) or stages[args.index]["index"] != args.index:
        raise ValueError("Unknown partition index")
    stage = stages[args.index]
    plan, accepted = (args.schedule_path.parent / f"stage-{args.index}.{ext}" for ext in ("json", "txt"))
    if digest(plan) != stage["plan_sha256"] or digest(accepted) != stage["accepted_sha256"]:
        raise ValueError("The partition's input identity differs from its schedule")
    args.output.mkdir(exist_ok=True)
    output = args.output / "merged.json"
    subprocess.run([sys.executable, Path(__file__).with_name("merge_campaign.py"), args.manifest,
                    plan, accepted, output], check=True)
    write_json(args.output / "receipt.json", {"status": "success", "partition": args.index,
                "plan_sha256": stage["plan_sha256"], "accepted_sha256": stage["accepted_sha256"],
                "merged_sha256": digest(output)})


if __name__ == "__main__":
    main()
