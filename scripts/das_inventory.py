#!/usr/bin/env python3
"""Resolve all pinned IC LFNs to CMS DBS file metadata through the authorized DAS client."""

import argparse
from collections import defaultdict
import hashlib
import json
from pathlib import Path
import subprocess
import time

from coffea_reference import digest, write_json


def dataset_name(lfn):
    _, store, domain, campaign, name, tier, processing, *_ = lfn.split("/")
    if store != "store" or domain not in ("data", "mc") or tier not in ("NANOAOD", "NANOAODSIM"):
        raise ValueError(f"Invalid NanoAOD path: {lfn}")
    return f"/{name}/{campaign}-{processing}/{tier}"


def query_dataset(dataset, args):
    key = hashlib.sha256(dataset.encode()).hexdigest()
    output = args.output / "queries" / f"{key}.json"
    if output.exists():
        saved = json.loads(output.read_text())
        if saved["dataset"] != dataset:
            raise ValueError("DAS cache identity mismatch")
        return saved["files"]
    raw = subprocess.run(
        [args.client, "-query", f"file dataset={dataset} instance=prod/global", "-json", "-limit", "0"],
        capture_output=True, text=True, check=True, timeout=60,
    )
    files = {}
    for entry in json.loads(raw.stdout):
        for item in entry.get("file", []):
            files[item["name"]] = {
                "entries": item["nevents"], "file_size_bytes": item["size"],
                "adler32": item["adler32"], "dbs_file_valid": item["is_file_valid"],
            }
    if not files:
        raise ValueError(f"No file records for {dataset}")
    write_json(output, {"dataset": dataset, "files": files})
    return files


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("manifest", type=Path)
    parser.add_argument("source", type=Path, help="Pinned upstream cms/ directory")
    parser.add_argument("output", type=Path)
    parser.add_argument("--client", default="/cvmfs/cms.cern.ch/common/dasgoclient")
    parser.add_argument("--pause", type=float, default=0.5, help="Minimum seconds between uncached queries")
    args = parser.parse_args()
    if args.pause < 0:
        raise ValueError("Pause must be nonnegative")

    pinned = json.loads(args.manifest.read_text())
    verified_dataset_names = {
        path
        for inp in (args.source / "example_cms/datasets").glob("*/resolved_nanoaod_queries.json")
        for values in json.loads(inp.read_text()).values()
        for path in values
    }
    wanted = defaultdict(dict)
    for sample, row in pinned["samples"].items():
        for lfn in row["lfns"]:
            dataset = dataset_name(lfn)
            if dataset not in verified_dataset_names:
                raise ValueError(f"LFN dataset is absent from pinned resolved queries: {dataset}")
            wanted[dataset][lfn] = sample

    source_digest = digest(args.manifest)
    rows = []
    missing = {}
    failures = {}
    for dataset, files in sorted(wanted.items()):
        try:
            database = query_dataset(dataset, args)
        except (ValueError, OSError, subprocess.SubprocessError) as failure:
            failures[dataset] = str(failure)
            time.sleep(args.pause)
            continue
        for lfn, sample in sorted(files.items()):
            if lfn not in database:
                missing[lfn] = dataset
                continue
            record = database[lfn]
            rows.append({"sample": sample, "lfn": lfn, "dataset": dataset, "tree": "Events",
                         "metadata_origin": "CMS DBS via DAS prod/global", **record})
        print(f"{dataset} {len(set(files) & database.keys())}/{len(files)}", flush=True)
        time.sleep(args.pause)

    receipt = {
        "revision": pinned["upstream_revision"], "manifest_sha256": source_digest,
        "datasets_queried": len(wanted), "metadata_failures": failures,
        "missing_lfns": missing, "pinned_lfns": pinned["files"], "matched_lfns": len(rows),
        "catalog_invalid_lfns": [row["lfn"] for row in rows if not row["dbs_file_valid"]],
        "events_for_matched_lfns": sum(row["entries"] for row in rows),
        "bytes_for_matched_lfns": sum(row["file_size_bytes"] for row in rows),
        "files": rows,
    }
    write_json(args.output / "dbs-inventory.json", receipt)
    raise SystemExit(bool(missing or failures))


if __name__ == "__main__":
    main()
