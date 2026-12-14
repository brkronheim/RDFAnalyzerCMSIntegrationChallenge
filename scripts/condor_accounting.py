#!/usr/bin/env python3
"""Integrate occupied Condor slots from timestamps and allocated CPUs in the event log."""

import argparse
import collections
import datetime
import re
from pathlib import Path

from coffea_reference import write_json

HEADER = re.compile(r"^(\d{3}) \((\d+)\.(\d+)\.\d+\) (\d{4}-\d\d-\d\d \d\d:\d\d:\d\d) (.*)$")
CPUS = re.compile(r"^\s*Cpus\s*=\s*(\d+)\s*$", re.MULTILINE)
REMOTE = re.compile(
    r"Usr (\d+) (\d\d):(\d\d):(\d\d), Sys (\d+) (\d\d):(\d\d):(\d\d)\s+-\s+Run Remote Usage")
EXIT = re.compile(r"Normal termination \(return value (\d+)\)")
RSS = re.compile(r"^\s*(\d+)\s+-\s+ResidentSetSize of job \(KB\)\s*$", re.MULTILINE)


def parse_usage(block):
    if match := REMOTE.search(block):
        values = list(map(int, match.groups()))
        return sum(v * multiplier for v, multiplier in zip(values, (86400, 3600, 60, 1) * 2, strict=True))
    return None


def read_events(path):
    for record in path.read_text().split("\n...\n"):
        first, _, other = record.strip().partition("\n")
        if match := HEADER.match(first):
            code, cluster, process, stamp, message = match.groups()
            yield int(code), f"{cluster}.{int(process)}", datetime.datetime.fromisoformat(stamp), message, other


def account(paths):
    if isinstance(paths, Path):
        paths = [paths]
    attempts = []
    current = {}
    submits = {}
    held = set()
    transfers = {}
    live_rss = {}
    concurrent_sample_peak_rss = 0
    attempt_index = collections.Counter()
    events_by_time = sorted((event for path in paths for event in read_events(path)), key=lambda row: row[2])
    for code, job, stamp, message, block in events_by_time:
        if code == 0:
            submits[job] = stamp
        elif code == 40 and message.startswith("Started transferring input"):
            transfers[job] = stamp
        elif code == 1:
            if job in current:
                raise ValueError(f"Overlapping execution records for {job}")
            cores = CPUS.search(block)
            if not cores:
                raise ValueError(f"Execution record lacks allocated Cpus for {job}")
            attempt_index[job] += 1
            allocation_start = transfers.pop(job, stamp)
            current[job] = {
                "job": job, "start": allocation_start, "execute": stamp,
                "cpus": int(cores[1]), "attempt": attempt_index[job],
                "materialized_to_first_allocation_seconds": (allocation_start - submits[job]).total_seconds()
                if attempt_index[job] == 1 and job in submits else None,
                "peak_scheduler_rss_kib": None,
            }
        elif code == 6 and job in current and (rss := RSS.search(block)):
            live_rss[job] = int(rss[1])
            attempt = current[job]
            attempt["peak_scheduler_rss_kib"] = max(attempt["peak_scheduler_rss_kib"] or 0, live_rss[job])
            concurrent_sample_peak_rss = max(concurrent_sample_peak_rss, sum(live_rss.values()))
        elif code == 40 and message.startswith("Started transferring output") and job in current:
            current[job]["output_transfer_start"] = stamp
        elif code in (4, 5, 7, 9, 12) and job in current:
            attempt = current.pop(job)
            live_rss.pop(job, None)
            attempt["end"] = stamp
            attempt["event_code"] = code
            attempt["successful"] = bool(code == 5 and (match := EXIT.search(block)) and int(match[1]) == 0)
            attempt["remote_cpu_seconds"] = parse_usage(block)
            attempts.append(attempt)
        if code == 12:
            held.add(job)
        elif code in (5, 9, 13):
            held.discard(job)
    if current or held:
        raise ValueError(f"Incomplete campaign log. Open execution attempts {sorted(current)}, held {sorted(held)}")
    if not attempts:
        raise ValueError("No completed execution intervals in the campaign log")

    events = collections.defaultdict(lambda: [0, 0])
    for row in attempts:
        events[row["start"]][0] += 1
        events[row["start"]][1] += row["cpus"]
        events[row["end"]][0] -= 1
        events[row["end"]][1] -= row["cpus"]
    first = min(events)
    last = max(events)
    previous = first
    active = slots = slot_seconds = active_seconds = 0
    timeline = []
    for stamp, (worker_change, slot_change) in sorted(events.items()):
        dt = (stamp - previous).total_seconds()
        slot_seconds += slots * dt
        active_seconds += dt if active else 0
        active += worker_change
        slots += slot_change
        timeline.append({"seconds_after_first_allocation": (stamp - first).total_seconds(),
                         "workers": active, "allocated_cpus": slots})
        previous = stamp
    known_cpu = {
        "success": sum(row["remote_cpu_seconds"] or 0 for row in attempts if row["successful"]),
        "failed": sum(row["remote_cpu_seconds"] or 0 for row in attempts if not row["successful"]),
        "attempts_with_missing_cpu": sum(row["remote_cpu_seconds"] is None for row in attempts),
    }
    resources = {
        "materialized_to_first_allocation_seconds_sum": sum(
            row["materialized_to_first_allocation_seconds"] or 0 for row in attempts),
        "input_delivery_slot_seconds": sum(
            row["cpus"] * (row["execute"] - row["start"]).total_seconds() for row in attempts),
        "output_delivery_slot_seconds": sum(
            row["cpus"] * (row["end"] - row["output_transfer_start"]).total_seconds()
            for row in attempts if "output_transfer_start" in row),
        "attempts_with_scheduler_rss_observations": sum(row["peak_scheduler_rss_kib"] is not None for row in attempts),
        "peak_scheduler_rss_kib": max(row["peak_scheduler_rss_kib"] or 0 for row in attempts) or None,
        "sampled_concurrent_rss_kib": concurrent_sample_peak_rss or None,
        "concurrent_rss_boundary": "Last scheduler RSS sample per active worker, unknown workers excluded",
    }

    return {
        "submit_to_terminal_seconds": (last - min(submits.values())).total_seconds(),
        "first_allocation_to_last_end_seconds": (last - first).total_seconds(),
        "union_active_seconds": active_seconds,
        "allocated_cpu_slot_seconds": slot_seconds,
        "remote_cpu_seconds_from_event_log": known_cpu,
        "resource_observations": resources,
        "timeline": timeline,
        "attempts": [{key: (val.isoformat() if isinstance(val, datetime.datetime) else val)
                      for key, val in row.items()} for row in attempts],
        "boundary": "Input transfer start if recorded, otherwise Execute, through first execution end event",
        "resolution_seconds": 1,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("event_log", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--additional-log", type=Path, action="append", default=[])
    args = parser.parse_args()
    write_json(args.output, account([args.event_log, *args.additional_log]))


if __name__ == "__main__":
    main()
