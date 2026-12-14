#!/usr/bin/env python3
"""Finish a sealed IC allocation, retry missing ranges after terminal evidence, and merge."""

import argparse
import json
from pathlib import Path
import re
import subprocess
import sys
import time

from coffea_reference import PROJECT, digest, write_json

RETRIES = ("root://cms-xrd-global.cern.ch", "root://xrootd-cms.infn.it")


def scheduler(args, program, *options):
    result = subprocess.run([program, "-name", args.schedd, *options],
                            check=True, capture_output=True, text=True, timeout=60)
    return json.loads(result.stdout or "[]")


def terminal(args, cluster, expected):
    history = scheduler(args, "condor_history", "-constraint", f"ClusterId=={cluster}",
                        "-json", "-attributes", "ClusterId,ProcId,JobStatus,ExitCode,ExitBySignal")
    return len({row["ProcId"] for row in history if row["JobStatus"] in (3, 4)}) == expected


def job_id(args, repair_digest):
    constraint = f'ICRepairHash =?= "{repair_digest}"'
    candidates = []
    for request in ("condor_q", "condor_history"):
        candidates.extend(row["ClusterId"] for row in scheduler(
            args, request, "-constraint", constraint, "-json", "-attributes", "ClusterId",
        ))
    clusters = set(candidates)
    if len(clusters) > 1:
        raise ValueError("Duplicate scheduler clusters for one recovery plan")
    return next(iter(clusters), None)


def returned(args):
    completed = subprocess.run(
        [sys.executable, PROJECT / "scripts/campaign_progress.py", args.plan, args.directory,
         "--snapshot", args.directory / "progress.json", "--accepted", args.directory / "accepted.txt"],
        check=True, capture_output=True, text=True,
    )
    summary = json.loads(completed.stdout)
    accepted = set()
    for path in (args.directory / "accepted.txt").read_text().splitlines():
        if path:
            accepted.add(Path(path).parent.name)
    return summary, accepted


def submissions(path):
    try:
        rows = path.read_text()
    except FileNotFoundError:
        return {}
    return {int(cluster): int(last) - int(first) + 1 for cluster, first, last in re.findall(
        r"^(\d+)\.(\d+) - \d+\.(\d+)$", rows, re.MULTILINE,
    )}


def launch_repair(args, round_number, rows, plan_hash):
    path = args.directory / f"automatic-retry-{round_number}.json"
    queue = args.directory / f"automatic-retry-{round_number}.queue"
    if not path.exists():
        write_json(path, {"parent_plan_sha256": plan_hash, "ranges": rows})
    stored_rows = json.loads(path.read_text())["ranges"]
    queue.write_text("".join(f"{i}\n" for i in range(len(stored_rows))))
    checksum = digest(path)
    cluster = job_id(args, checksum)
    if cluster is None:
        options = {
            "project": PROJECT, "runtime": args.runtime, "root_home": args.root_home,
            "extra_libraries": args.extra_libraries, "repair": path,
            "repair_hash": checksum, "inventory": args.inventory,
            "redirector": RETRIES[round_number], "run_dir": args.directory, "queue_file": queue,
        }
        submitted = subprocess.run(
            ["condor_submit", "-name", args.schedd, "-terse", PROJECT / "batch/repair_campaign.sub",
             *(f"{key}={value}" for key, value in options.items())],
            check=True, capture_output=True, text=True, cwd=PROJECT, timeout=60,
        ).stdout.strip()
        with (args.directory / "repair-submit.txt").open("a") as ledger:
            ledger.write(submitted + "\n")
        cluster = int(submitted.split(".", 1)[0])
    return cluster, len(stored_rows)


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("plan", type=Path)
    cli.add_argument("directory", type=Path)
    cli.add_argument("original_cluster", type=int)
    cli.add_argument("schedd")
    cli.add_argument("runtime", type=Path)
    cli.add_argument("inventory", type=Path)
    cli.add_argument("root_home", type=Path)
    cli.add_argument("extra_libraries")
    args = cli.parse_args()
    plan = json.loads(args.plan.read_text())
    plan_hash = digest(args.plan)
    manual = submissions(args.directory / "repair-submit.txt")
    clusters = {args.original_cluster: len(plan["shards"]), **manual}
    rows = [{**row, "original_shard": shard["index"]}
            for shard in plan["shards"] for row in shard["ranges"]]

    def wait_for(clusters_to_watch):
        while not all(terminal(args, cluster, count) for cluster, count in clusters_to_watch.items()):
            time.sleep(55)

    wait_for(clusters)
    progress, seen = returned(args)
    for step in range(len(RETRIES)):
        if progress["complete_accepted_coverage"]:
            break
        cluster, count = launch_repair(args, step, [row for row in rows if row["identity"] not in seen], plan_hash)
        clusters[cluster] = count
        wait_for({cluster: count})
        progress, seen = returned(args)

    if not progress["complete_accepted_coverage"]:
        write_json(args.directory / "finalization.json", {
            "status": "incomplete", "clusters": clusters, "progress": progress,
            "missing_ranges": [row for row in rows if row["identity"] not in seen],
        })
        raise SystemExit(1)

    reducer = [sys.executable, PROJECT / "scripts/merge_campaign.py", args.inventory / "manifest.json",
               args.plan, args.directory / "accepted.txt", args.directory / "merged.json"]
    subprocess.run(reducer, check=True)
    logs = [args.directory / f"{cluster}.events" for cluster in clusters]
    subprocess.run(
        [sys.executable, PROJECT / "scripts/condor_accounting.py", logs[0],
         args.directory / "accounting.json",
         *(item for path in logs[1:] for item in ("--additional-log", path))],
        check=True,
    )
    write_json(args.directory / "finalization.json", {
        "status": "success", "clusters": clusters, "progress": progress,
        "merged_histograms_sha256": digest(args.directory / "merged.json"),
        "accounting_sha256": digest(args.directory / "accounting.json"),
    })


if __name__ == "__main__":
    main()
