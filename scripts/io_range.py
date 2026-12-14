#!/usr/bin/env python3
"""Measure raw TTree reads of the same analysis branch set using ROOT and Uproot."""

import argparse
import json
import resource
import subprocess
from pathlib import Path
from time import perf_counter, process_time

import uproot

from coffea_reference import PROJECT, write_json


def python_io(config, step):
    wall, cpu = perf_counter(), process_time()
    with uproot.open(config["source"], timeout=25) as file:
        tree = file["Events"]
        ready = perf_counter()
        entries = sum(len(array) for array in tree.iterate(
            expressions=config["branches"], entry_start=config["entry_start"],
            entry_stop=config["entry_stop"], step_size=step, library="ak",
        ))
        finished = perf_counter()
        return {
            "processed_events": entries, "uproot_requested_bytes": file.file.source.num_requested_bytes,
            "cpu_seconds": process_time() - cpu, "open_and_setup_wall_seconds": ready - wall,
            "loop_wall_seconds": finished - ready,
            "peak_rss_kib": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
            "uproot_step_size": step,
        }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("range_receipt", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--root-binary", type=Path, required=True)
    parser.add_argument("--redirector", default="root://cmsxrootd.fnal.gov")
    parser.add_argument("--data", action="store_true")
    parser.add_argument("--uproot-step", type=int, default=100000)
    args = parser.parse_args()
    args.output.mkdir(parents=True)
    source = json.loads(args.range_receipt.read_text())
    branches = json.loads((PROJECT / "config/read-branches.json").read_text())
    config = {
        "source": args.redirector.rstrip("/") + "/" + source["lfn"],
        "entry_start": source["entry_start"], "entry_stop": source["entry_stop"],
        "branches": branches["all"] + branches["data" if args.data else "corrected_mc"],
    }
    trials = []
    for index in range(2):
        engines = ("root-default", "uproot", "root-basket-cache") if index == 0 else (
            "root-basket-cache", "root-default", "uproot")
        for engine in engines:
            if engine == "uproot":
                result = python_io(config, args.uproot_step)
            else:
                config["basket_cache_mb"] = 32 if engine == "root-basket-cache" else -1
                runtime_config = args.output / f"{index}-{engine}.json"
                write_json(runtime_config, config)
                completed = subprocess.run([args.root_binary, runtime_config], capture_output=True, text=True)
                if completed.returncode:
                    raise RuntimeError(completed.stderr)
                result = json.loads(completed.stdout)
            if result["processed_events"] != source["entry_stop"] - source["entry_start"]:
                raise RuntimeError(f"{engine} did not read the assigned source range")
            trials.append({"trial": index, "backend": engine, **result})
            write_json(args.output / "read-only.json", {
                "lfn": source["lfn"], "entry_start": source["entry_start"],
                "entry_stop": source["entry_stop"], "branches": config["branches"],
                "workload": "raw TTree reads and branch materialization", "trials": trials,
            })


if __name__ == "__main__":
    main()
