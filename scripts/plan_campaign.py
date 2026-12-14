#!/usr/bin/env python3
"""Create disjoint, sample-consistent IC work from verified source file metadata."""

import argparse
import json
from pathlib import Path

from coffea_reference import digest, write_json
from inventory_probe import identity


def source_records(directory, manifest, checksum):
    if directory.is_file():
        catalog = json.loads(directory.read_text())
        if (catalog["manifest_sha256"] != checksum or catalog["revision"] != manifest["upstream_revision"]
            or catalog["metadata_failures"] or catalog["missing_lfns"] or catalog["catalog_invalid_lfns"]):
            raise ValueError("The DBS catalog is incomplete, invalid, or pinned to another manifest")
        records = {(row["sample"], row["lfn"]): row for row in catalog["files"]}
        if len(records) != manifest["files"]:
            raise ValueError("The DBS catalog coverage is not unique and complete")
        return records
    records = {}
    for path in sorted(directory.rglob("*.json")):
        row = json.loads(path.read_text())
        if row["status"] != "success":
            continue
        if row["manifest_sha256"] != checksum or row["upstream_revision"] != manifest["upstream_revision"]:
            raise ValueError(f"Source metadata pinned to another manifest: {path.name}")
        sample = manifest["samples"][row["sample"]]
        if row["lfn"] not in sample["lfns"] or row["tree"] != sample["tree"] or row["entries"] <= 0:
            raise ValueError(f"Wrong logical input in source metadata: {path.name}")
        key = row["sample"], row["lfn"]
        if key in records:
            raise ValueError(f"Duplicate successful metadata for {key}")
        records[key] = row
    return records


def make_plan(manifest, checksum, records, sample_keys, target, allow_cohort, files_per_sample=None,
              max_files_per_shard=60, selection=None):
    shards = []
    coverage = []
    for key in sample_keys:
        sample = manifest["samples"][key]
        expected_paths = sample["lfns"]
        accepted = sorted(records[key, lfn]["lfn"] for lfn in expected_paths if (key, lfn) in records)
        if not accepted:
            raise ValueError(f"No usable source metadata for {key}")
        scope = "complete pinned sample"
        if len(accepted) != len(expected_paths):
            if not allow_cohort:
                raise ValueError(f"Verified metadata for {len(accepted)}/{len(expected_paths)} files in {key}")
            scope = "explicit cohort normalization"
        normalization_entries = sum(records[key, lfn]["entries"] for lfn in accepted)
        if selection is not None:
            accepted = [lfn for lfn in accepted if (key, lfn) in selection]
            if not accepted:
                raise ValueError(f"Stratified cohort omitted {key}")
        if files_per_sample is not None and len(accepted) > files_per_sample:
            accepted = accepted[:files_per_sample]
        entries = sum(records[key, lfn]["entries"] for lfn in accepted)
        coverage.append({"sample": key, "accepted_files": len(accepted),
                         "manifest_files": len(expected_paths), "entries": entries, "scope": scope})
        ranges = []
        size = 0
        for lfn in accepted:
            meta = records[key, lfn]
            count = meta["entries"]
            if ranges and (size + count > target or len(ranges) >= max_files_per_shard):
                shards.append({"sample": key, "events": size, "ranges": ranges})
                ranges, size = [], 0
            ranges.append({
                "identity": identity(key, lfn), "upstream_revision": manifest["upstream_revision"],
                "entry_start": 0, "entry_stop": count, "file_entries": count,
                "file_uuid": meta.get("file_uuid"), "catalog_adler32": meta.get("adler32"),
                "lfn": lfn, "sample": key,
                "normalization": {"entries": normalization_entries, "scope": scope},
                "expected_generator_sum": meta.get("gen_sumw"),
                "workload": "configured-systematics",
            })
            size += count
        if ranges:
            shards.append({"sample": key, "events": size, "ranges": ranges})
    for index, shard in enumerate(shards):
        shard["index"] = index
    return {
        "manifest_sha256": checksum, "revision": manifest["upstream_revision"],
        "scope": "complete pinned manifest" if (
            set(sample_keys) == set(manifest["samples"]) and
            all(row["accepted_files"] == row["manifest_files"] for row in coverage)
        ) else "explicit cohort",
        "files": sum(row["accepted_files"] for row in coverage),
        "events": sum(row["entries"] for row in coverage),
        "samples": coverage, "shards": shards,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("manifest", type=Path)
    parser.add_argument("metadata", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--sample", action="append", help="Explicit cohort sample key. Default is all.")
    parser.add_argument("--target-events", type=int, required=True)
    parser.add_argument("--allow-cohort-normalization", action="store_true")
    parser.add_argument("--files-per-sample", type=int)
    parser.add_argument("--max-files-per-shard", type=int, default=60)
    args = parser.parse_args()
    if (args.target_events < 1 or args.max_files_per_shard < 1
        or (args.files_per_sample is not None and args.files_per_sample < 1)):
        raise ValueError("The shard target must be positive")
    manifest = json.loads(args.manifest.read_text())
    checksum = digest(args.manifest)
    keys = args.sample or sorted(manifest["samples"])
    if len(set(keys)) != len(keys):
        raise ValueError("A sample was requested more than once")
    records = source_records(args.metadata, manifest, checksum)
    plan = make_plan(manifest, checksum, records, keys, args.target_events, args.allow_cohort_normalization,
                     args.files_per_sample, args.max_files_per_shard)
    write_json(args.output, plan)


if __name__ == "__main__":
    main()
