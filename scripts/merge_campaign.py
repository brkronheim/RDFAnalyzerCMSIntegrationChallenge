#!/usr/bin/env python3
"""Reduce verified whole-file IC outputs with strict accepted coverage."""

import argparse
import json
import math
from pathlib import Path
from time import perf_counter, process_time

import numpy as np
import uproot

from coffea_reference import digest, write_json

SCOPE = ("sample", "lfn", "entry_start", "entry_stop", "normalization", "upstream_revision")
FINGERPRINT = ("backend", "workload", "binary_sha256", "core_revision",
               "payload_receipt_sha256", "physics_contract_sha256", "source_manifest_sha256",
               "analysis_revision", "runtime_manifest_sha256", "allocator")


def read_receipts(paths, plan, generator_audit):
    expected = {}
    for shard in plan["shards"]:
        for row in shard["ranges"]:
            key = row["sample"], row["lfn"]
            if key in expected or row["entry_start"] != 0 or row["entry_stop"] != row["file_entries"]:
                raise ValueError(f"Duplicate, overlapping, or partial whole-file plan entry: {key}")
            expected[key] = row
    if len(expected) != plan["files"] or sum(row["entry_stop"] for row in expected.values()) != plan["events"]:
        raise ValueError("Plan coverage counts do not match the sealed range list")

    accepted = {}
    fingerprint = None
    for path in paths:
        row = json.loads(path.read_text())
        key = row["sample"], row["lfn"]
        if row["status"] != "success" or key not in expected or key in accepted:
            raise ValueError(f"Receipt is failed, unexpected, or duplicated: {key}")
        planned = expected[key]
        if any(row[field] != planned[field] for field in SCOPE):
            raise ValueError(f"Receipt scope differs from plan: {key}")
        if row["processed_events"] != planned["entry_stop"] or row["event_loops"] != 1:
            raise ValueError(f"Incorrect event-loop count or source coverage: {key}")
        if row["source_manifest_sha256"] != plan["manifest_sha256"]:
            raise ValueError(f"Receipt uses a different source manifest: {key}")
        actual = tuple(row.get(field) for field in FINGERPRINT)
        if fingerprint is not None and fingerprint != actual:
            raise ValueError(f"Mixed runtime or workload in reduction: {key}")
        fingerprint = actual
        root_file = path.parent / "native/histograms.root"
        if digest(root_file) != row["histogram_root_sha256"]:
            raise ValueError(f"Corrupted histogram payload: {key}")
        config_path = path.parent / "config.json"
        if digest(config_path) != row["config_sha256"]:
            raise ValueError(f"Corrupted worker configuration: {key}")
        config = json.loads(config_path.read_text())
        expected_active = [state["label"] for state in config["active"]]
        if row["active_variations"] != expected_active:
            raise ValueError(f"Configuration and receipt systematic inventory differ: {key}")
        if row["histogram_actions"] != len(expected_active) + 1 or row["foreign_nominal_copies"] != len(config["foreign"]):
            raise ValueError(f"Incorrect booked or copied histogram count: {key}")
        reference_sum = planned["expected_generator_sum"]
        if key in generator_audit:
            audit = generator_audit[key]
            if (not audit["finite"] or audit["entry_start"] != row["entry_start"]
                or audit["entry_stop"] != row["entry_stop"] or audit["runs_sumw"] != reference_sum):
                raise ValueError(f"Generator audit scope differs from plan: {key}")
            if not math.isclose(row["raw_generator_sum"], audit["events_sumw"],
                                rel_tol=1e-12, abs_tol=1e-7):
                raise ValueError(f"Raw generator sum disagrees with independent Events sum: {key}")
        elif reference_sum is not None and not math.isclose(row["raw_generator_sum"], reference_sum,
                                                            rel_tol=2e-10, abs_tol=1e-4):
            raise ValueError(f"Runs and Events differ. Supply an independent Events sum audit for {key}")
        accepted[key] = (root_file, row, ["nominal", *expected_active, *config["foreign"]])
    if missing := expected.keys() - accepted.keys():
        raise ValueError(f"Missing {len(missing)} accepted source files, first: {min(missing)}")
    return accepted, fingerprint


def reduce_histograms(accepted, manifest):
    outputs = {}
    process_axes = {}
    for key, (path, receipt, expected_labels) in sorted(accepted.items()):
        process = manifest["samples"][key[0]]["metadata"]["process"]
        with uproot.open(path) as root:
            labels = root.keys(cycle=False)
            if labels != expected_labels:
                raise ValueError(f"Histogram labels or ordering disagree with the sealed configuration for {key}")
            if process not in process_axes:
                process_axes[process] = set(labels)
            elif set(labels) != process_axes[process]:
                raise ValueError(f"Incompatible histogram labels for {key}")
            for label in labels:
                h = root[label]
                edges = h.axis().edges().tolist()
                sumw = h.values(flow=True)
                sumw2 = h.variances(flow=True)
                if sumw2 is None or not np.all(np.isfinite(sumw)) or not np.all(np.isfinite(sumw2)):
                    raise ValueError(f"Missing variances or non-finite contents for {key}, {label}")
                token = process, label
                if token not in outputs:
                    outputs[token] = (edges, sumw.astype(np.longdouble), sumw2.astype(np.longdouble))
                else:
                    all_edges, totals, variances = outputs[token]
                    if edges != all_edges:
                        raise ValueError(f"Bin edge mismatch for {key}, {label}")
                    totals += sumw
                    variances += sumw2
    histograms = {}
    for (process, label), (edges, sumw, sumw2) in sorted(outputs.items()):
        histograms.setdefault(process, {})[label] = {
            "edges": edges, "sumw": sumw.astype(np.float64).tolist(),
            "sumw2": sumw2.astype(np.float64).tolist(),
        }
    return histograms


def main():
    start, cpu_start = perf_counter(), process_time()
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("manifest", type=Path)
    parser.add_argument("plan", type=Path)
    parser.add_argument("accepted", type=Path, help="Text file listing exactly one accepted receipt per source")
    parser.add_argument("output", type=Path)
    parser.add_argument("--generator-audit", type=Path)
    args = parser.parse_args()
    plan = json.loads(args.plan.read_text())
    if plan["manifest_sha256"] != digest(args.manifest):
        raise ValueError("Plan and manifest differ")
    manifest = json.loads(args.manifest.read_text())
    paths = [Path(row) for row in args.accepted.read_text().splitlines() if row]
    audit = {}
    if args.generator_audit:
        evidence = json.loads(args.generator_audit.read_text())
        if evidence["plan_sha256"] != digest(args.plan):
            raise ValueError("Generator audit and sealed plan differ")
        for row in evidence["rows"]:
            key = row["sample"], row["lfn"]
            if key in audit:
                raise ValueError(f"Duplicate generator audit entry: {key}")
            audit[key] = row
    accepted, fingerprint = read_receipts(paths, plan, audit)
    verified = perf_counter()
    histograms = reduce_histograms(accepted, manifest)
    write_json(args.output, {
        "scope": plan["scope"], "plan_sha256": digest(args.plan), "files": len(accepted),
        "events": plan["events"], "runtime": dict(zip(FINGERPRINT, fingerprint, strict=True)),
        "independent_event_weight_audits": len(audit),
        "accepted_worker_cpu_seconds": math.fsum(row["worker_cpu_seconds"] for _, row, _ in accepted.values()),
        "reduction": {"verification_wall_seconds": verified - start,
                      "histogram_reduction_wall_seconds": perf_counter() - verified,
                      "coordinator_cpu_seconds_before_json_write": process_time() - cpu_start},
        "histograms": histograms,
    })


if __name__ == "__main__":
    main()
