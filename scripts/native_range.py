#!/usr/bin/env python3
"""Run an installed-SDK or direct RDF worker on a verified IC source range."""

import argparse
import json
import os
import re
import subprocess
from pathlib import Path
from time import perf_counter

from coffea_reference import PINS, PROJECT, digest, rntuple_product, verify_payloads, write_json
from variations import COHORT_WORKLOADS, variation_plan

PHYSICS = json.loads((PROJECT / "config/physics.json").read_text())
TRANSPORTS = ("root", "root-basket-cache", "root-async-basket-cache", "root-async-open",
              "xrd-adaptor", "xrd-adaptor-lookahead")

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--executable", type=Path, required=True)
    parser.add_argument("--source", type=Path, required=True)
    parser.add_argument("--inventory", type=Path, required=True)
    parser.add_argument("--range-receipt", type=Path, required=True)
    parser.add_argument("--additional-range-receipt", type=Path, action="append", default=[])
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--workload", choices=COHORT_WORKLOADS, default="configured-systematics")
    parser.add_argument("--mass-contract", choices=("legacy", "binary64"), default="legacy")
    parser.add_argument("--mixed-states", type=int, choices=(8, 16, 32), default=8)
    parser.add_argument("--booking", choices=("bank", "interleaved"), default="bank")
    parser.add_argument("--transport", choices=TRANSPORTS, default="root")
    parser.add_argument("--threads", type=int, default=1)
    parser.add_argument("--audit-events", action="store_true")
    parser.add_argument("--audit-variation", action="append", default=[])
    parser.add_argument("--profile-graph", action="store_true")
    parser.add_argument("--local-input", type=Path, help="Verified scratch input receipt")
    parser.add_argument("--rntuple-pair", type=Path, help="Read the qualified converted product through direct RDF")
    parser.add_argument("--converted-ledger", type=Path, help="Exactly verified logical source to RNTuple map")
    parser.add_argument("--verify-chain", action="store_true", help="Check file identity and entries in the RDF traversal")
    parser.add_argument("--redirector", default="root://cmsxrootd.fnal.gov")
    parser.add_argument("--core-pin", choices=("stage-two", "frozen", "v1.2-candidate"), default="stage-two")
    args = parser.parse_args()

    args.output = args.output.resolve()
    if args.transport != "root" and args.executable.name != "ic-core":
        raise ValueError("Special transport profiles apply to the Core control only")
    adaptor = args.transport.startswith("xrd-adaptor")
    if adaptor and args.threads != 1:
        raise ValueError("The adaptor comparison uses single-threaded workers")
    if args.threads < 1:
        raise ValueError("At least one CPU is required")
    if args.audit_variation and not args.audit_events:
        raise ValueError("Explicit audit variations require --audit-events")
    verify_payloads(args.source.resolve())
    reference = json.loads(args.range_receipt.read_text())
    ranges = [reference, *(json.loads(path.read_text()) for path in args.additional_range_receipt)]
    grouped = len(ranges) > 1
    if args.rntuple_pair and (grouped or args.local_input or args.converted_ledger):
        raise ValueError("The individual format witness uses one remote converted input")
    converted_format = bool(args.rntuple_pair or args.converted_ledger)
    if converted_format and (args.transport != "root" or args.local_input):
        raise ValueError("The RNTuple ROOT data source uses its own remote transport")
    manifest = json.loads((args.inventory / "manifest.json").read_text())
    systematics = json.loads((args.inventory / "systematics.json").read_text())
    if reference["upstream_revision"] != manifest["upstream_revision"]:
        raise ValueError("Reference and manifest revision differ")

    sample = manifest["samples"][reference["sample"]]
    lfn = reference["lfn"]
    if lfn not in sample["lfns"]:
        raise ValueError(f"{lfn} is absent from the pinned sample")
    if grouped:
        if args.audit_events or args.local_input:
            raise ValueError("Grouped sources require a full-file histogram worker")
        if len({row["lfn"] for row in ranges}) != len(ranges):
            raise ValueError("Grouped transport range repeats an input file")
        for row in ranges:
            if (any(reference[key] != row[key] for key in ("upstream_revision", "sample", "normalization", "workload"))
                    or row["lfn"] not in sample["lfns"]
                    or row["entry_start"] != 0 or row["entry_stop"] != row["file_entries"]):
                raise ValueError("Grouped transport requires unique, same-sample official whole files")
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
    if args.rntuple_pair:
        converted = rntuple_product(args.rntuple_pair, lfn)
        if reference["entry_stop"] > converted["tree_entries"]:
            raise ValueError("The source range exceeds the qualified RNTuple")
        source = args.redirector.rstrip("/") + "/" + converted["lfn"]
    if args.local_input:
        from input_delivery import local_path

        source = local_path(args.local_input, lfn)
    sources = [source, *(args.redirector.rstrip("/") + "/" + row["lfn"] for row in ranges[1:])]
    opened_paths = [converted["lfn"]] if args.rntuple_pair else [row["lfn"] for row in ranges]
    if args.converted_ledger:
        pairs = json.loads(args.converted_ledger.read_text())["pairs"]
        opened_paths = []
        for row in ranges:
            pair = pairs[row["lfn"]]
            if (not pair["matched"] or pair["checked_entries"] != row["file_entries"]
                    or pair["sample"] != row["sample"]):
                raise ValueError("Converted source lacks full-range equivalence evidence")
            opened_paths.append(pair["rntuple"])
        sources = [args.redirector.rstrip("/") + "/" + path for path in opened_paths]
        source = sources[0]
    stop = sum(row["entry_stop"] for row in ranges) if grouped else reference["entry_stop"]
    normalization_entries = reference["normalization"]["entries"]
    normalization = 1.0 if data else metadata["xsec"] * PHYSICS["lumi_pb_inverse"] / normalization_entries
    use_basket_cache = args.transport in (*TRANSPORTS[1:4], "xrd-adaptor-lookahead")

    args.output.mkdir(parents=True)
    core_config = args.output / "core.yaml"
    # The standard ROOT TTree route is the matched baseline for both executables.
    core_config.write_text(
        f"fileList: {json.dumps(sources)}\n"
        "treeList: Events\n"
        f"rootInputBackend: {'xrd-adaptor' if adaptor else 'root'}\n"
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
                       f"treeCacheAsyncPrefetch: {int(args.transport != 'root-basket-cache')}\n"
                       f"treeCacheAsyncOpenNext: {int(args.transport == 'root-async-open')}\n")
    if adaptor:
        with core_config.open("a") as file:
            lookahead = args.transport == "xrd-adaptor-lookahead"
            file.write("xrdMaxReadSources: 1\nxrdReadSiteConcurrency: 2\nxrdReadPipelineDepth: 2\n"
                       f"treeCachePrefetchNextFile: {int(lookahead)}\n"
                       "treeCacheOpenAheadFiles: 2\n"
                       "xrdReadDiagnostics: 1\n")
    config = {
        "source": source, "sample": reference["sample"], "process": metadata["process"],
        "input_product": "ROOT::RNTuple" if converted_format else "TTree",
        "input_sources": sources,
        "lfn": lfn, "era": year, "campaign": PHYSICS["jec_campaign"][year],
        "workload": args.workload, "mass_contract": args.mass_contract, "data": data, "corrections": corrected,
        "entry_start": reference["entry_start"], "entry_stop": stop,
        "whole_file": grouped or (reference["entry_start"] == 0 and stop == reference.get("file_entries")),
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
    if args.verify_chain:
        if args.local_input:
            raise ValueError("Source identity audit requires official logical remote filenames")
        config["coverage"] = [{"path": path, "entries": row["file_entries"]}
                              for path, row in zip(opened_paths, ranges, strict=True)]
    config_file = args.output / "config.json"
    write_json(config_file, config)
    binary = args.executable.resolve(strict=True)
    started = perf_counter()
    command = [binary, config_file, args.output / "native"]
    if adaptor:
        with (args.output / "transport.log").open("w") as diagnostics:
            completed = subprocess.run(command, cwd=args.output, stdout=diagnostics, stderr=subprocess.STDOUT)
    else:
        completed = subprocess.run(command, cwd=args.output)
    child_wall = perf_counter() - started
    receipt = {
        "status": "failure" if completed.returncode else "success",
        "exit_code": completed.returncode,
        "sample": reference["sample"], "lfn": lfn,
        "entry_start": reference["entry_start"], "entry_stop": stop,
        "upstream_revision": reference["upstream_revision"],
        "analysis_revision": os.environ.get("IC_ANALYSIS_REVISION"),
        "runtime_manifest_sha256": os.environ.get("IC_RUNTIME_MANIFEST_SHA256"),
        "input_delivery": "verified-local-copy" if args.local_input else "remote",
        "input_product": config["input_product"],
        "rntuple_pair_sha256": digest(args.rntuple_pair) if args.rntuple_pair else None,
        "payload_receipt_sha256": digest(PROJECT / "config/payloads-cvmfs.json"),
        "normalization": reference["normalization"],
        "catalog_adler32": reference.get("catalog_adler32"),
        "source_file_uuid": reference.get("file_uuid"),
        "workload": args.workload, "mass_contract": args.mass_contract,
        "transport": args.transport,
        "physics_contract_sha256": digest(PROJECT / "config/physics.json"),
        "config_sha256": digest(config_file),
        "binary_sha256": digest(binary),
        "source_manifest_sha256": digest(args.inventory / "manifest.json"),
        "child_wall_seconds": child_wall,
        "active_variations": [item["label"] for item in active],
    }
    if grouped:
        receipt["grouped_source_ranges"] = [
            {key: row[key] for key in ("lfn", "entry_start", "entry_stop", "catalog_adler32")}
            for row in ranges]
    if adaptor:
        summaries = [line for line in (args.output / "transport.log").read_text().splitlines()
                     if "[XrdAdaptor] read-traffic" in line]
        receipt["xrd_adaptor_traffic"] = ({key: int(value) for key, value in
                                           re.findall(r"(\w+)=(\d+)\b", summaries[-1])}
                                          if summaries else None)
    if completed.returncode == 0:
        receipt.update(json.loads((args.output / "native/metrics.json").read_text()))
        receipt["histogram_root_sha256"] = digest(args.output / "native/histograms.root")
        if args.audit_events:
            receipt["event_audit_sha256"] = digest(args.output / "native/events.jsonl")
    write_json(args.output / "receipt.json", receipt)
    raise SystemExit(completed.returncode)


if __name__ == "__main__":
    main()
