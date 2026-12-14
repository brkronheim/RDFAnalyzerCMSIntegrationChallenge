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
    parser.add_argument("--local-input", type=Path, help="Verified scratch input receipt")
    args = parser.parse_args()
    args.output.mkdir(parents=True)
    source = json.loads(args.range_receipt.read_text())
    branches = json.loads((PROJECT / "config/read-branches.json").read_text())
    sources = source.get("ranges", [source])
    config = {"branches": branches["all"] + branches["data" if args.data else "corrected_mc"]}
    ranges = [{"source": args.redirector.rstrip("/") + "/" + row["lfn"],
               "entry_start": row["entry_start"], "entry_stop": row["entry_stop"]} for row in sources]
    if args.local_input:
        from input_delivery import local_path

        if len(ranges) != 1:
            raise ValueError("A local checksum witness covers one file")
        ranges[0]["source"] = local_path(args.local_input, sources[0]["lfn"])
    if len(ranges) > 1:
        config["ranges"] = ranges
        orders = (("root-basket-cache", "root-async-open"), ("root-async-open", "root-basket-cache"))
        source_scope = {"ranges": sources}
    elif len(ranges) == 1:
        config.update(ranges[0])
        orders = (("root-default", "uproot", "root-basket-cache"),
                  ("root-basket-cache", "root-default", "uproot"))
        source_scope = {field: sources[0][field] for field in ("lfn", "entry_start", "entry_stop")}
    else:
        raise ValueError("No I/O probe ranges")
    expected = sum(row["entry_stop"] - row["entry_start"] for row in ranges)
    trials = []
    for index, engines in enumerate(orders):
        for engine in engines:
            if engine == "uproot":
                result = python_io(config, args.uproot_step)
            else:
                config["basket_cache_mb"] = -1 if engine == "root-default" else 32
                config["async_open_next"] = engine == "root-async-open"
                runtime_config = args.output / f"{index}-{engine}.json"
                write_json(runtime_config, config)
                completed = subprocess.run([args.root_binary, runtime_config], capture_output=True, text=True)
                if completed.returncode:
                    raise RuntimeError(completed.stderr)
                result = json.loads(completed.stdout)
            if result["processed_events"] != expected:
                raise RuntimeError(f"{engine} did not read the assigned source range")
            trials.append({"trial": index, "backend": engine, **result})
            write_json(args.output / "read-only.json", {
                **source_scope, "branches": config["branches"],
                "workload": "raw TTree reads and branch materialization", "trials": trials,
            })


if __name__ == "__main__":
    main()
