#!/usr/bin/env python3
"""Retry an explicit logical range with the same sealed worker and a different redirector."""

import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import sys


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("repair", type=Path)
    parser.add_argument("checksum")
    parser.add_argument("index", type=int)
    parser.add_argument("attempt")
    parser.add_argument("native_driver", type=Path)
    parser.add_argument("binary", type=Path)
    parser.add_argument("source", type=Path)
    parser.add_argument("inventory", type=Path)
    parser.add_argument("redirector")
    args = parser.parse_args()
    content = args.repair.read_bytes()
    if hashlib.sha256(content).hexdigest() != args.checksum:
        raise ValueError("Repair plan checksum mismatch")
    repair = json.loads(content)
    if not 0 <= args.index < len(repair["ranges"]):
        raise ValueError("Repair index is out of range")
    source = repair["ranges"][args.index]
    base = Path("results")
    base.mkdir()
    source_file = base / "source.json"
    source_file.write_text(json.dumps(source, indent=2))
    result = subprocess.run([
        sys.executable, args.native_driver, "--executable", args.binary, "--source", args.source,
        "--inventory", args.inventory, "--range-receipt", source_file, "--redirector", args.redirector,
        "--output", base / source["identity"],
    ])
    receipt = {"shard_index": source["original_shard"], "attempt": args.attempt,
               "planned_events": source["entry_stop"] - source["entry_start"],
               "plan_sha256": repair["parent_plan_sha256"], "repair_sha256": args.checksum,
               "status": "failure" if result.returncode else "success",
               "failed_ranges": [source["identity"]] if result.returncode else [],
               "redirector": args.redirector}
    (base / "shard.json").write_text(json.dumps(receipt, indent=2) + "\n")
    raise SystemExit(result.returncode)


if __name__ == "__main__":
    main()
