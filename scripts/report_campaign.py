#!/usr/bin/env python3
"""Report resources and useful rates from a fully verified native reduction."""

import argparse
import collections
import json
import math
from pathlib import Path

from coffea_reference import digest, write_json


def report(directory):
    merge_file = directory / "merged.json"
    accounting_file = directory / "accounting.json"
    merged = json.loads(merge_file.read_text())
    accounting = json.loads(accounting_file.read_text())
    accepted = (directory / "accepted.txt").read_text().splitlines()
    if len(set(accepted)) != merged["files"] or len(accepted) != merged["files"]:
        raise ValueError("Accepted receipt paths disagree with the completed merge")
    samples = collections.defaultdict(collections.Counter)
    generator_sums = collections.defaultdict(list)
    stats = collections.Counter()
    peak_rss = 0
    accepted_cpu = []
    for name in accepted:
        path = Path(name)
        row = json.loads(path.read_text())
        if row["status"] != "success":
            raise ValueError(f"Expected a successful receipt: {path}")
        local = samples[row["sample"]]
        generator_sums[row["sample"]].append(row["raw_generator_sum"])
        local.update({"files": 1, "input_events": row["processed_events"], "skimmed_events": row["skimmed_events"],
                      "nominal_selected": int(row["selected_by_variation"]["nominal"])})
        stats.update({"root_file_bytes_read": row["root_file_bytes_read"],
                      "root_file_read_calls": row["root_file_read_calls"],
                      "accepted_histogram_bytes": (path.parent / "native/histograms.root").stat().st_size,
                      "child_elapsed_seconds_sum": row["child_wall_seconds"],
                      "booking_wall_seconds_sum": row["booking_wall_seconds"],
                      "event_loop_wall_seconds_sum": row["loop_wall_seconds"],
                      "histogram_output_wall_seconds_sum": row["histogram_output_wall_seconds"],
                      "nominal_selected": int(row["selected_by_variation"]["nominal"]),
                      "skimmed_events": row["skimmed_events"], "events": row["processed_events"]})
        peak_rss = max(peak_rss, row["peak_rss_kib"])
        accepted_cpu.append(row["worker_cpu_seconds"])
    cpu = math.fsum(accepted_cpu)
    entries = stats.pop("events")
    if entries != merged["events"] or not math.isclose(cpu, merged["accepted_worker_cpu_seconds"], rel_tol=1e-14):
        raise ValueError("Per-range event or CPU measurements differ from the merged receipt")
    slots = accounting["allocated_cpu_slot_seconds"]
    active = accounting["union_active_seconds"]
    elapsed = accounting["submit_to_terminal_seconds"]
    condor_cpu = accounting["remote_cpu_seconds_from_event_log"]
    worker_count = max(row["workers"] for row in accounting["timeline"])
    histogram_slices = {name: len(slices) for name, slices in merged["histograms"].items()}
    return {
        "scope": merged["scope"], "workload": merged["runtime"]["workload"],
        "plan_sha256": merged["plan_sha256"], "merged_sha256": digest(merge_file),
        "accounting_sha256": digest(accounting_file), "runtime": merged["runtime"],
        "events": entries, "files": merged["files"], "slices_by_process": histogram_slices,
        "samples": samples, "peak_worker_rss_kib": peak_rss, "max_active_workers": worker_count,
        "raw_generator_sum_by_sample": {name: math.fsum(values) for name, values in generator_sums.items()},
        "allocated_slot_seconds": slots, "active_seconds": active, "submit_to_terminal_seconds": elapsed,
        "accepted_worker_cpu_seconds": cpu, "accepted_worker_cpu_hours": cpu / 3600,
        "events_per_accepted_cpu_second": entries / cpu,
        "events_per_allocated_slot_second": entries / slots,
        "events_per_active_second": entries / active,
        "events_per_submit_to_terminal_second": entries / elapsed,
        "accepted_cpu_hours_per_million_events": cpu / 3600 / (entries / 1e6),
        "root_bytes_read_per_event": stats["root_file_bytes_read"] / entries,
        "root_bytes_read_per_active_second": stats["root_file_bytes_read"] / active,
        "condor_rounded_worker_cpu_seconds": condor_cpu,
        "successful_job_attempts": sum(row["successful"] for row in accounting["attempts"]),
        "failed_job_attempts": sum(not row["successful"] for row in accounting["attempts"]),
        "condor_resource_observations": accounting.get("resource_observations"),
        "reduction_observations": merged.get("reduction"),
        "input_and_output_observations": stats,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    write_json(args.output, report(args.directory))


if __name__ == "__main__":
    main()
