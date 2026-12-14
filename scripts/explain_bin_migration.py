#!/usr/bin/env python3
"""Attribute a histogram mismatch to independently recorded events crossing bin edges."""

import argparse
import json
from pathlib import Path

import numpy as np
import uproot

from coffea_reference import digest, write_json
from compare_events import LIMITS, read_rows
from compare_histograms import IDENTITY


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("reference", type=Path)
    parser.add_argument("candidate", type=Path)
    parser.add_argument("variation")
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    ref = json.loads((args.reference / "receipt.json").read_text())
    cand = json.loads((args.candidate / "receipt.json").read_text())
    if any(ref[key] != cand[key] for key in IDENTITY):
        raise ValueError("Receipts describe different source populations")
    reference = read_rows(args.reference / "events.jsonl", ref)
    candidate = read_rows(args.candidate / "native/events.jsonl", cand)
    left = {key: row for key, row in reference.items() if key[0] == args.variation}
    right = {key: row for key, row in candidate.items() if key[0] == args.variation}
    if not left or left.keys() != right.keys():
        raise ValueError("Variation event identities are empty or differ")

    ref_hist = args.reference / "histograms.json"
    cand_hist = args.candidate / "native/histograms.root"
    if digest(ref_hist) != ref["histogram_json_sha256"] or digest(cand_hist) != cand["histogram_root_sha256"]:
        raise ValueError("Histogram bytes disagree with the corresponding receipt")
    h = json.loads(ref_hist.read_text())["CMS_WORKSHOP"]["workshop_mtt"]
    position = h["variation"].index(args.variation)
    edges = h["edges"]
    with uproot.open(cand_hist) as root:
        native = root[args.variation]
        if not np.array_equal(edges, native.axis().edges()):
            raise ValueError("Histogram bin edges differ")
        observed = np.stack((native.values(flow=True), native.variances(flow=True))) - np.stack(
            [np.asarray(h[field])[:, 0, position] for field in ("sumw", "sumw2")])

    migration = []
    recon = np.zeros_like(observed)
    rtol, atol = LIMITS["mass"]
    for key in left:
        previous, current = left[key], right[key]
        if previous["weight"] != current["weight"]:
            raise ValueError(f"Bin-migration attribution requires identical event weights: {key}")
        old_bin, new_bin = np.searchsorted(edges, [previous["mass"], current["mass"]], side="right")
        if old_bin != new_bin:
            if not np.isclose(previous["mass"], current["mass"], rtol=rtol, atol=atol):
                raise ValueError(f"Crossing masses differ outside the event audit tolerance: {key}")
            if abs(old_bin - new_bin) != 1:
                raise ValueError(f"Event crossed more than one bin edge: {key}")
            weight = previous["weight"]
            recon[:, old_bin] -= (weight, weight * weight)
            recon[:, new_bin] += (weight, weight * weight)
            migration.append({"identity": key, "coffea_mass": previous["mass"], "native_mass": current["mass"],
                              "weight": weight, "bin_edge": edges[min(old_bin, new_bin)],
                              "coffea_bin_with_flow": int(old_bin), "native_bin_with_flow": int(new_bin)})
    residual = float(np.abs(recon - observed).max())
    write_json(args.output, {"matched_after_accounting_for_documented_edge_crossings": bool(residual <= 1e-11),
                             "source": {key: ref[key] for key in IDENTITY}, "variation": args.variation,
                             "selected_events": len(left), "crossings": migration,
                             "maximum_absolute_unexplained_bin_difference": residual,
                             "edge_bin_residual_atol": 1e-11})
    raise SystemExit(0 if residual <= 1e-11 else 1)


if __name__ == "__main__":
    main()
