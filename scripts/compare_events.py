#!/usr/bin/env python3
"""Compare selected event identities, acceptance, objects, mass, and correction factors."""

import argparse
import json
from pathlib import Path

import numpy as np

from coffea_reference import digest, write_json
from compare_histograms import IDENTITY

KEY = ("variation", "entry", "run", "lumi", "event")
OBJECTS = ("muons", "jets", "fatjets")
LIMITS = {"jet_pt": (2e-10, 1e-8), "weights": (2e-7, 1e-9),
          "weight": (2e-7, 1e-9), "mass": (2e-6, 1e-4)}


def read_rows(path, receipt):
    if digest(path) != receipt["event_audit_sha256"]:
        raise ValueError(f"Event audit checksum failure: {path.name}")
    rows = {}
    with path.open() as source:
        for line in source:
            row = json.loads(line)
            key = tuple(row.pop(name) for name in KEY)
            if key in rows:
                raise ValueError(f"Duplicate event identity: {key}")
            rows[key] = row
    return rows


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("reference", type=Path)
    parser.add_argument("candidate", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--candidate-format", choices=("native", "coffea"), default="native")
    args = parser.parse_args()
    ref = json.loads((args.reference / "receipt.json").read_text())
    cand = json.loads((args.candidate / "receipt.json").read_text())
    if any(ref[key] != cand[key] for key in IDENTITY):
        raise ValueError("Receipts describe different source populations")
    reference = read_rows(args.reference / "events.jsonl", ref)
    if ref.get("mass_contract", "legacy") != cand.get("mass_contract", "legacy"):
        raise ValueError("Event receipts use different numerical mass contracts")
    candidate_path = "events.jsonl" if args.candidate_format == "coffea" else "native/events.jsonl"
    candidate = read_rows(args.candidate / candidate_path, cand)
    missing = sorted(reference.keys() - candidate.keys())
    extra = sorted(candidate.keys() - reference.keys())
    differences = []
    maxima = {field: 0.0 for field in LIMITS}
    for key in sorted(reference.keys() & candidate.keys()):
        expected, actual = reference[key], candidate[key]
        for field in OBJECTS:
            if expected[field] != actual[field]:
                differences.append([key, field])
        for field, (rtol, atol) in LIMITS.items():
            left, right = np.asarray(expected[field]), np.asarray(actual[field])
            if left.shape != right.shape:
                differences.append([key, field])
                continue
            maxima[field] = max(maxima[field], float(np.abs(left - right).max(initial=0.0)))
            if not np.allclose(left, right, rtol=rtol, atol=atol):
                differences.append([key, field])
    nominal = {key[1:] for key in reference if key[0] == "nominal"}
    by_variation = {}
    for key in reference:
        by_variation.setdefault(key[0], set()).add(key[1:])
    migration = {
        label: {"gain": len(rows - nominal), "loss": len(nominal - rows)}
        for label, rows in by_variation.items() if rows != nominal
    }
    matched = not missing and not extra and not differences
    write_json(args.output, {
        "matched": matched, "sample": ref["sample"], "lfn": ref["lfn"],
        "entry_start": ref["entry_start"], "entry_stop": ref["entry_stop"],
        "selected_nominal": len(nominal), "selected_rows_including_variations": len(reference),
        "acceptance_migration": migration, "largest_absolute_differences": maxima,
        "numeric_tolerances_rtol_atol": LIMITS, "missed_reference_rows": len(missing),
        "extra_candidate_rows": len(extra), "differences": len(differences),
        "difference_examples": differences[:20],
        "missing_examples": missing[:20], "extra_examples": extra[:20],
    })
    raise SystemExit(0 if matched else 1)


if __name__ == "__main__":
    main()
