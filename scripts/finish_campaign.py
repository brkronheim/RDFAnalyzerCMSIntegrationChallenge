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
from staged_reduction import combine, prepare

RETRIES = ("root://cms-xrd-global.cern.ch", "root://xrootd-cms.infn.it")


def scheduler(args, program, *options):
    result = subprocess.run([program, "-name", args.schedd, *options],
                            check=True, capture_output=True, text=True, timeout=60)
    return json.loads(result.stdout or "[]")


def terminal(args, cluster, expected):
    history = scheduler(args, "condor_history", "-constraint", f"ClusterId=={cluster}",
                        "-json", "-attributes", "ClusterId,ProcId,JobStatus,ExitCode,ExitBySignal")
    return len({row["ProcId"] for row in history if row["JobStatus"] in (3, 4)}) == expected


def job_id(args, attribute, checksum):
    constraint = f'{attribute} =?= "{checksum}"'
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
    cluster = job_id(args, "ICRepairHash", checksum)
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


def staged_merge(args, wait_for):
    root = args.directory / "reduction"
    root.mkdir(exist_ok=True)
    target = root / "plan"
    schedule = prepare(args.plan, args.directory / "accepted.txt", target, args.files_per_reduction_job)
    path = target / "schedule.json"
    expected = {stage["index"] for stage in schedule["partitions"]}
    manifest = args.inventory / "manifest.json"
    returned = {}
    clusters = {}
    for attempt in range(2):
        remaining = sorted(expected - returned.keys())
        if not remaining:
            break
        dispatch = root / f"dispatch-{attempt}.json"
        if not dispatch.exists():
            write_json(dispatch, {"schedule_sha256": digest(path), "indices": remaining})
        items = json.loads(dispatch.read_text())
        if items["schedule_sha256"] != digest(path):
            raise ValueError("The reduction dispatch uses another schedule")
        indices = items["indices"]
        queue = dispatch.with_suffix(".queue")
        queue.write_text("".join(f"{index}\n" for index in indices))
        dispatch_hash = digest(dispatch)
        cluster = job_id(args, "ICReductionHash", dispatch_hash)
        if cluster is None:
            options = {"project": PROJECT, "source_manifest": manifest, "partition_schedule": path,
                       "schedule_hash": digest(path),
                       "dispatch_hash": dispatch_hash, "run_dir": root, "queue_file": queue}
            submitted = subprocess.run(
                ["condor_submit", "-name", args.schedd, "-terse", PROJECT / "batch/reduce_partition.sub",
                 *(f"{key}={value}" for key, value in options.items())],
                check=True, capture_output=True, text=True, cwd=PROJECT, timeout=60,
            ).stdout.strip()
            with (root / "submit.txt").open("a") as ledger:
                ledger.write(submitted + "\n")
            cluster = int(submitted.split(".", 1)[0])
        clusters[cluster] = len(indices)
        wait_for({cluster: len(indices)})
        for suffix, index in enumerate(indices):
            directory = root / f"{cluster}.{suffix}.results"
            if (directory / "receipt.json").is_file():
                if index in returned:
                    raise ValueError(f"Duplicated verified reduction partition {index}")
                returned[index] = directory
    if set(returned) != expected:
        raise ValueError(f"Missing batch reductions {sorted(expected - returned.keys())}")
    combine(path, returned, args.directory / "merged.json")
    logs = [root / f"{cluster}.events" for cluster in clusters]
    subprocess.run(
        [sys.executable, PROJECT / "scripts/condor_accounting.py", logs[0], root / "accounting.json",
         *(item for log in logs[1:] for item in ("--additional-log", log))], check=True,
    )
    return {"clusters": clusters, "accounting_sha256": digest(root / "accounting.json"),
            "schedule_sha256": digest(path)}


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
    cli.add_argument("--files-per-reduction-job", type=int, default=400)
    args = cli.parse_args()
    if args.files_per_reduction_job < 1:
        raise ValueError("The reduction partition size must be positive")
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

    reduction = staged_merge(args, wait_for)
    logs = [args.directory / f"{cluster}.events" for cluster in clusters]
    subprocess.run(
        [sys.executable, PROJECT / "scripts/condor_accounting.py", logs[0],
         args.directory / "accounting.json",
         *(item for path in logs[1:] for item in ("--additional-log", path))],
        check=True,
    )
    subprocess.run([sys.executable, PROJECT / "scripts/report_campaign.py", args.directory,
                    args.directory / "resources.json"], check=True)
    write_json(args.directory / "finalization.json", {
        "status": "success", "clusters": clusters, "progress": progress,
        "merged_histograms_sha256": digest(args.directory / "merged.json"),
        "accounting_sha256": digest(args.directory / "accounting.json"),
        "resource_report_sha256": digest(args.directory / "resources.json"),
        "staged_reduction": reduction,
    })


if __name__ == "__main__":
    main()
