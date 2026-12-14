#!/usr/bin/env python3
"""Compare the emitted axes and bins from distinct pinned Coffea execution plans."""

import argparse
import json
from pathlib import Path

import numpy as np

from coffea_reference import digest, write_json

IDENTITY = ("sample", "lfn", "entry_start", "entry_stop", "normalization", "workload",
            "upstream_revision", "payload_receipt_sha256", "processed_events", "skimmed_events")


def read_result(directory):
    receipt = json.loads((directory / "receipt.json").read_text())
    output = directory / "histograms.json"
    if receipt["status"] != "success" or digest(output) != receipt["histogram_json_sha256"]:
        raise ValueError(f"Failed receipt or checksum mismatch in {directory}")
    return receipt, json.loads(output.read_text())


def compare(reference_path, candidate_path, rtol=2e-6, atol=1e-8):
    reference, expected = read_result(reference_path)
    candidate, returned = read_result(candidate_path)
    for field in IDENTITY:
        if reference[field] != candidate[field]:
            raise ValueError(f"Mismatched source or workload field {field}")
    if reference.get("mass_contract", "legacy") != candidate.get("mass_contract", "legacy"):
        raise ValueError("Histogram receipts use different numerical mass contracts")
    if expected.keys() != returned.keys():
        raise ValueError("Histogram regions differ")
    differences = {"sumw": 0.0, "sumw2": 0.0}
    matched = True
    for region, histograms in expected.items():
        if histograms.keys() != returned[region].keys():
            raise ValueError(f"Histogram inventory differs in region {region}")
        for name, histogram in histograms.items():
            other = returned[region][name]
            for axis in ("edges", "process", "variation"):
                if histogram[axis] != other[axis]:
                    raise ValueError(f"Histogram axis {axis} differs for {region}/{name}")
            for field in differences:
                left, right = np.asarray(histogram[field]), np.asarray(other[field])
                if left.shape != right.shape:
                    raise ValueError(f"Bin array shape differs for {region}/{name}/{field}")
                differences[field] = max(differences[field], float(np.abs(left - right).max(initial=0)))
                matched &= bool(np.allclose(left, right, rtol=rtol, atol=atol))
    return {"matched": matched, "max_absolute": differences, "rtol": rtol, "atol": atol,
            "source_range": {field: reference[field] for field in IDENTITY},
            "reference_receipt": reference, "candidate_receipt": candidate}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("reference", type=Path)
    parser.add_argument("candidate", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    payload = compare(args.reference, args.candidate)
    write_json(args.output, payload)
    raise SystemExit(0 if payload["matched"] else 1)


if __name__ == "__main__":
    main()
