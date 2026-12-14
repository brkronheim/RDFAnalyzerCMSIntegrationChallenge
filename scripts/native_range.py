#!/usr/bin/env python3
"""Run an installed-SDK or direct RDF worker on a verified IC source range."""

import argparse
import json
import os
import subprocess
from pathlib import Path
from time import perf_counter

from coffea_reference import PINS, PROJECT, digest, verify_payloads, write_json
from variations import COHORT_WORKLOADS, variation_plan

PHYSICS = json.loads((PROJECT / "config/physics.json").read_text())

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--executable", type=Path, required=True)
    parser.add_argument("--source", type=Path, required=True)
    parser.add_argument("--inventory", type=Path, required=True)
    parser.add_argument("--range-receipt", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--workload", choices=COHORT_WORKLOADS, default="configured-systematics")
    parser.add_argument("--mixed-states", type=int, choices=(8, 16, 32), default=8)
    parser.add_argument("--booking", choices=("bank", "interleaved"), default="bank")
    parser.add_argument("--transport", choices=("root", "root-basket-cache", "root-async-basket-cache", "xrd-adaptor"),
                        default="root")
    parser.add_argument("--threads", type=int, default=1)
    parser.add_argument("--audit-events", action="store_true")
    parser.add_argument("--audit-variation", action="append", default=[])
    parser.add_argument("--profile-graph", action="store_true")
    parser.add_argument("--redirector", default="root://cmsxrootd.fnal.gov")
    parser.add_argument("--core-pin", choices=("stage-two", "frozen", "v1.2-candidate"), default="stage-two")
    args = parser.parse_args()

    args.output = args.output.resolve()
    if args.transport != "root" and args.executable.name != "ic-core":
        raise ValueError("Special transport profiles apply to the Core control only")
    if args.transport == "xrd-adaptor" and args.threads != 1:
        raise ValueError("The adaptor comparison uses single-threaded workers")
    if args.threads < 1:
        raise ValueError("At least one CPU is required")
    if args.audit_variation and not args.audit_events:
        raise ValueError("Explicit audit variations require --audit-events")
    verify_payloads(args.source.resolve())
    reference = json.loads(args.range_receipt.read_text())
    manifest = json.loads((args.inventory / "manifest.json").read_text())
    systematics = json.loads((args.inventory / "systematics.json").read_text())
    if reference["upstream_revision"] != manifest["upstream_revision"]:
        raise ValueError("Reference and manifest revision differ")

    sample = manifest["samples"][reference["sample"]]
    lfn = reference["lfn"]
    if lfn not in sample["lfns"]:
        raise ValueError(f"{lfn} is absent from the pinned sample")
    metadata = sample["metadata"]
    year = metadata["year"]
    data = metadata["is_data"]
    corrected = reference["workload"] != "uncorrected-nominal"
    active, foreign = [], []
    if corrected and not data:
        active, foreign = variation_plan(systematics, year, args.workload, args.mixed_states)
    directory = args.source.resolve() / "example_cms/corrections"
    suffix = "_preVFP" if year == "2016preVFP" else ""
    assets = directory / "DONT_EXPOSE_CMS_INTERNAL" / year[:4]
    source = args.redirector.rstrip("/") + "/" + lfn
    normalization_entries = reference["normalization"]["entries"]
    normalization = 1.0 if data else metadata["xsec"] * PHYSICS["lumi_pb_inverse"] / normalization_entries
    use_basket_cache = args.transport in ("root-basket-cache", "root-async-basket-cache")

    args.output.mkdir(parents=True)
    core_config = args.output / "core.yaml"
    # The standard ROOT TTree route is the matched baseline for both executables.
    core_config.write_text(
        f"fileList: [{json.dumps(source)}]\n"
        "treeList: Events\n"
        f"rootInputBackend: {'xrd-adaptor' if args.transport == 'xrd-adaptor' else 'root'}\n"
        f"treeCacheEnabled: {str(use_basket_cache).lower()}\n"
        "treeCacheStats: false\n"
        f"threads: {args.threads}\n"
        "enableSkim: false\n"
        "enableCounters: false\n"
        f"enableSystematics: {str(bool(active)).lower()}\n"
        "strictSystematics: true\n"
        "batch: true\n"
    )
    if use_basket_cache:
        with core_config.open("a") as file:
            file.write("treeCacheSizeMB: 32\n"
                       f"treeCacheAsyncPrefetch: {int(args.transport == 'root-async-basket-cache')}\n")
    elif args.transport == "xrd-adaptor":
        with core_config.open("a") as file:
            file.write("xrdMaxReadSources: 1\nxrdReadSiteConcurrency: 2\n")
    config = {
        "source": source, "sample": reference["sample"], "process": metadata["process"],
        "lfn": lfn, "era": year, "campaign": PHYSICS["jec_campaign"][year],
        "workload": args.workload, "data": data, "corrections": corrected,
        "entry_start": reference["entry_start"], "entry_stop": reference["entry_stop"],
        "whole_file": reference["entry_start"] == 0 and reference["entry_stop"] == reference.get("file_entries"),
        "normalization": normalization, "threads": args.threads, "audit_events": args.audit_events,
        "profile_graph": args.profile_graph, "audit_variations": args.audit_variation,
        "jec": str(assets / f"JEC{suffix}.json.gz"),
        "pileup": str(assets / f"pileup{suffix}.json.gz"),
        "muon": str(assets / f"muon_Z{suffix}.json.gz"),
        "btag": str(assets / f"btagging{suffix}.json.gz"),
        "lumi_mask": str(directory / PHYSICS["data_lumi_mask"][year]),
        "mass_axis": PHYSICS["mass_axis"], "selection": PHYSICS["selection"],
        "active": active, "foreign": foreign,
        "core_config": str(core_config), "histogram_bank": args.booking == "bank",
        "expected_core_revision": PINS["core"][args.core_pin],
    }
    config_file = args.output / "config.json"
    write_json(config_file, config)
    binary = args.executable.resolve(strict=True)
    started = perf_counter()
    completed = subprocess.run([binary, config_file, args.output / "native"], cwd=args.output)
    child_wall = perf_counter() - started
    receipt = {
        "status": "failure" if completed.returncode else "success",
        "exit_code": completed.returncode,
        "sample": reference["sample"], "lfn": lfn,
        "entry_start": reference["entry_start"], "entry_stop": reference["entry_stop"],
        "upstream_revision": reference["upstream_revision"],
        "analysis_revision": os.environ.get("IC_ANALYSIS_REVISION"),
        "runtime_manifest_sha256": os.environ.get("IC_RUNTIME_MANIFEST_SHA256"),
        "payload_receipt_sha256": digest(PROJECT / "config/payloads-cvmfs.json"),
        "normalization": reference["normalization"],
        "catalog_adler32": reference.get("catalog_adler32"),
        "source_file_uuid": reference.get("file_uuid"),
        "workload": args.workload,
        "transport": args.transport,
        "physics_contract_sha256": digest(PROJECT / "config/physics.json"),
        "config_sha256": digest(config_file),
        "binary_sha256": digest(binary),
        "source_manifest_sha256": digest(args.inventory / "manifest.json"),
        "child_wall_seconds": child_wall,
        "active_variations": [item["label"] for item in active],
    }
    if completed.returncode == 0:
        receipt.update(json.loads((args.output / "native/metrics.json").read_text()))
        receipt["histogram_root_sha256"] = digest(args.output / "native/histograms.root")
        if args.audit_events:
            receipt["event_audit_sha256"] = digest(args.output / "native/events.jsonl")
    write_json(args.output / "receipt.json", receipt)
    raise SystemExit(completed.returncode)


if __name__ == "__main__":
    main()
