#!/usr/bin/env python3
"""Compare weighted IC histogram slices, including both flow bins."""

import argparse
import json
from pathlib import Path

import numpy as np
import uproot

from coffea_reference import digest, write_json

IDENTITY = (
    "sample", "lfn", "entry_start", "entry_stop", "upstream_revision",
    "payload_receipt_sha256", "normalization", "processed_events", "skimmed_events",
)


def compare(reference_dir, candidate_dir, rtol=2e-6, atol=1e-8):
    reference = json.loads((reference_dir / "receipt.json").read_text())
    candidate = json.loads((candidate_dir / "receipt.json").read_text())
    for key in IDENTITY:
        if reference[key] != candidate[key]:
            raise ValueError(f"Unmatched receipt field {key}: {reference[key]} vs {candidate[key]}")
    if reference.get("mass_contract", "legacy") != candidate.get("mass_contract", "legacy"):
        raise ValueError("Histogram receipts use different numerical mass contracts")
    if reference["status"] != candidate["status"] or reference["status"] != "success":
        raise ValueError("Both workers must have succeeded")
    histogram_file = reference_dir / "histograms.json"
    if digest(histogram_file) != reference["histogram_json_sha256"]:
        raise ValueError("Reference histogram checksum failure")
    native_file = candidate_dir / "native/histograms.root"
    if digest(native_file) != candidate["histogram_root_sha256"]:
        raise ValueError("Native histogram checksum failure")

    histogram = json.loads(histogram_file.read_text())["CMS_WORKSHOP"]["workshop_mtt"]
    native_config = json.loads((candidate_dir / "config.json").read_text())
    labels = histogram["variation"]
    if histogram["process"]:
        if histogram["process"] != [native_config["process"]]:
            raise ValueError("The populated Coffea process does not match the native sample configuration")
        sumw = np.asarray(histogram["sumw"])[:, 0, :]
        sumw2 = np.asarray(histogram["sumw2"])[:, 0, :]
    else:
        if labels:
            raise ValueError("The Coffea process and variation axes have inconsistent emptiness")
        sumw = np.empty((len(histogram["edges"]) + 1, 0))
        sumw2 = np.empty_like(sumw)
    expected_order = ["nominal", *(state["label"] for state in native_config["active"]), *native_config["foreign"]]
    failures = []
    max_abs = {"sumw": 0.0, "sumw2": 0.0}
    max_relative = {"sumw": 0.0, "sumw2": 0.0}
    flows = {}
    with uproot.open(native_file) as source:
        actual_labels = source.keys(cycle=False)
        if actual_labels != expected_order:
            failures.append({"expected_native_order": expected_order, "actual_order": actual_labels})
        same_order = [label for label in actual_labels if label in labels] == labels
        if not same_order:
            failures.append({"coffea_order": labels, "native_order_for_coffea_labels": [
                label for label in actual_labels if label in labels]})
        if missing := set(labels) - set(actual_labels):
            failures.append({"missing": sorted(missing)})
        for label in set(actual_labels) - set(labels):
            h = source[label]
            if h.member("fEntries") != 0 or np.any(h.values(flow=True)) or np.any(h.variances(flow=True)):
                failures.append({"label": label, "type": "Coffea empty category disagrees with filled native slice"})
        for index, label in enumerate(labels):
            if label not in source:
                continue
            hist = source[label]
            if not np.array_equal(hist.axis().edges(), histogram["edges"]):
                failures.append({"label": label, "type": "bin edges"})
            for kind, expected, actual in (
                ("sumw", sumw[:, index], hist.values(flow=True)),
                ("sumw2", sumw2[:, index], hist.variances(flow=True)),
            ):
                diff = np.abs(actual - expected)
                max_abs[kind] = max(max_abs[kind], float(diff.max()))
                populated = expected != 0.0
                if np.any(populated):
                    max_relative[kind] = max(
                        max_relative[kind], float((diff[populated] / np.abs(expected[populated])).max()))
                matched = np.isclose(actual, expected, atol=atol, rtol=rtol)
                if not np.all(matched):
                    failures.append({
                        "label": label, "type": kind, "bins": np.flatnonzero(~matched).tolist(),
                        "max_absolute": float(diff.max()),
                    })
            if label == "nominal":
                flows = {"coffea": sumw[[0, -1], index].tolist(),
                         "native": hist.values(flow=True)[[0, -1]].tolist()}

    return {
        "matched": not failures,
        "backend": candidate["backend"],
        "workload": candidate["workload"],
        "source_range": {key: candidate[key] for key in IDENTITY},
        "slices": len(actual_labels),
        "coffea_materialized_slices": len(labels),
        "physical_bins_per_slice": len(histogram["edges"]) - 1,
        "includes_flow_bins_and_sumw2": True,
        "category_order_matches": same_order,
        "rtol": rtol,
        "atol": atol,
        "max_absolute": max_abs,
        "max_relative_for_nonzero": max_relative,
        "nominal_flows": flows,
        "failures": failures,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("reference", type=Path, help="Coffea result directory")
    parser.add_argument("candidate", type=Path, help="Native result directory")
    parser.add_argument("output", type=Path)
    parser.add_argument("--rtol", type=float, default=2e-6)
    parser.add_argument("--atol", type=float, default=1e-8)
    args = parser.parse_args()
    payload = compare(args.reference, args.candidate, rtol=args.rtol, atol=args.atol)
    write_json(args.output, payload)
    print(json.dumps({k: v for k, v in payload.items() if k != "failures"}, indent=2))
    raise SystemExit(0 if payload["matched"] else 1)


if __name__ == "__main__":
    main()
