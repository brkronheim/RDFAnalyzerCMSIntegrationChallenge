#!/usr/bin/env python3
"""Run targeted Coffea and native selected-event audits on a sealed source range."""

import argparse
import json
import subprocess
import sys
from pathlib import Path

from coffea_reference import PROJECT


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("range_receipt", type=Path)
    parser.add_argument("source", type=Path)
    parser.add_argument("inventory", type=Path)
    parser.add_argument("binaries", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    row = json.loads(args.range_receipt.read_text())
    args.output.mkdir(parents=True)
    audit = ["--audit-events"]
    for label in row.get("audit_variations", []):
        audit.extend(("--audit-variation", label))
    target = args.output / "coffea"
    subprocess.run([sys.executable, PROJECT / "scripts/coffea_reference.py",
                    "--pin", "chep-era", "--source", args.source, "--output", target,
                    "--workload", row["workload"], "--sample", row["sample"], "--lfn", row["lfn"],
                    "--start", str(row["entry_start"]), "--stop", str(row["entry_stop"]),
                    "--normalization-events", str(row["normalization"]["entries"]),
                    "--normalization-scope", row["normalization"]["scope"], *audit], check=True)
    for lane in ("ic-core", "ic-bare"):
        subprocess.run([sys.executable, PROJECT / "scripts/native_range.py", "--source", args.source,
                        "--inventory", args.inventory, "--output", args.output / lane,
                        "--workload", row["workload"], "--executable", args.binaries / lane,
                        "--range-receipt", target / "receipt.json", *audit], check=True)


if __name__ == "__main__":
    main()
