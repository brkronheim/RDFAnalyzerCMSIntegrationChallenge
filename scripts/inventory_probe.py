#!/usr/bin/env python3
"""Verify official NanoAOD file metadata with no Events payload scan."""

import argparse
import hashlib
import json
import math
import time
from pathlib import Path

import uproot

from coffea_reference import digest, write_json


def identity(sample, lfn):
    return hashlib.sha256(f"{sample}\0{lfn}".encode()).hexdigest()


def inspect(source, tree_name, is_data):
    started = time.perf_counter()
    with uproot.open(source, timeout=25) as file:
        tree = file[tree_name]
        row = {"entries": tree.num_entries, "file_uuid": str(file.file.uuid),
               "root_file_end": file.file.fEND, "tree": tree_name}
        if not is_data:
            runs = file["Runs"]
            row.update(
                gen_event_count=sum(map(int, runs["genEventCount"].array(library="np"))),
                gen_sumw=math.fsum(runs["genEventSumw"].array(library="np")),
                gen_sumw2=math.fsum(runs["genEventSumw2"].array(library="np")),
            )
        row["uproot_requested_bytes"] = file.file.source.num_requested_bytes
        row["file_size_bytes"] = file.file.source.num_bytes
    row["wall_seconds"] = time.perf_counter() - started
    return row


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("manifest", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--sample", action="append", required=True, help="Repeat an upstream sample key")
    parser.add_argument("--files-per-sample", type=int, default=1)
    parser.add_argument("--redirector", default="root://cmsxrootd.fnal.gov")
    args = parser.parse_args()
    if args.files_per_sample < 1:
        raise ValueError("A positive per-sample probe count is required")
    manifest = json.loads(args.manifest.read_text())
    args.output.mkdir(parents=True, exist_ok=True)
    provenance = digest(args.manifest)
    failures = {}
    for key in args.sample:
        sample = manifest["samples"][key]
        for lfn in sample["lfns"][:args.files_per_sample]:
            path = args.output / f"{identity(key, lfn)}.json"
            if path.exists():
                old = json.loads(path.read_text())
                if old["manifest_sha256"] != provenance:
                    raise ValueError(f"Existing source evidence is from a different manifest: {lfn}")
                if old["status"] == "success":
                    continue
            record = {"manifest_sha256": provenance, "upstream_revision": manifest["upstream_revision"],
                      "sample": key, "lfn": lfn, "root_redirector": args.redirector}
            try:
                row = inspect(args.redirector.rstrip("/") + "/" + lfn, sample["tree"],
                              sample["metadata"]["is_data"])
                record.update(status="success", **row)
            except (OSError, ValueError, KeyError) as failure:
                failures[lfn] = str(failure)
                record.update(status="failure", error=str(failure))
            write_json(path, record)
    if failures:
        print(json.dumps(failures, indent=2))
        raise SystemExit(1)


if __name__ == "__main__":
    main()
