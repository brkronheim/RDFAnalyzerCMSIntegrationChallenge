#!/usr/bin/env python3
"""Probe equivalent logical branch values in the published ROOT product pair."""

import argparse
import json
from pathlib import Path
from time import perf_counter, process_time

import awkward as ak
import uproot

from coffea_reference import PROJECT, write_json


def read_product(url, requested, start, stop):
    started, cpu = perf_counter(), process_time()
    with uproot.open(url, timeout=25) as source:
        obj = source["Events"]
        columns = sorted(set(requested) & set(obj.keys()))
        ready = perf_counter()
        events = obj.arrays(columns, entry_start=start, entry_stop=stop, library="ak")
        metadata = {
            "classname": obj.classname, "tree_entries": obj.num_entries, "loaded_fields": columns,
            "file_size_bytes": source.file.source.num_bytes,
            "requested_bytes": source.file.source.num_requested_bytes,
            "open_wall_seconds": ready - started, "elapsed_seconds": perf_counter() - started,
            "cpu_seconds": process_time() - cpu,
        }
    return metadata, events


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("raw_lfn")
    cli.add_argument("rntuple_lfn")
    cli.add_argument("output", type=Path)
    cli.add_argument("--entries", type=int, default=20000)
    cli.add_argument("--redirector", default="root://cmsxrootd.fnal.gov")
    args = cli.parse_args()
    if Path(args.raw_lfn).name != Path(args.rntuple_lfn).name:
        raise ValueError("The published pair must carry the same original file basename")
    contract = json.loads((PROJECT / "config/read-branches.json").read_text())
    # Collection lengths are represented by offsets in RNTuple. Compare the jagged arrays directly.
    requested = [name for name in contract["all"] if name not in {"nMuon", "nJet", "nFatJet"}]
    requested += contract["corrected_mc"] + ["event", "run", "luminosityBlock"]
    pairs = []
    arrays = {}
    for name, lfn in (("ttree", args.raw_lfn), ("rntuple", args.rntuple_lfn)):
        meta, arrays[name] = read_product(args.redirector.rstrip("/") + "//" + lfn.lstrip("/"),
                                          requested, 0, args.entries)
        pairs.append({"product": name, "lfn": lfn, **meta})
    left, right = arrays["ttree"], arrays["rntuple"]
    missing = sorted(set(requested) - set(left.fields).intersection(right.fields))
    differing = [key for key in requested if key not in missing
                 and not ak.almost_equal(left[key], right[key], rtol=0, atol=0)]
    result = {
        "workload": "published RNTuple versus matching original TTree branch read witness",
        "inputs": pairs, "requested_exact_entries": args.entries,
        "same_tree_entry_count": pairs[0]["tree_entries"] == pairs[1]["tree_entries"],
        "different_fields": differing, "missing_fields": missing,
        "observed_entries": {"ttree": len(left), "rntuple": len(right)},
    }
    write_json(args.output, result)
    raise SystemExit(bool(missing or differing or len(left) != args.entries or len(right) != args.entries))


if __name__ == "__main__":
    main()
