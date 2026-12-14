#!/usr/bin/env python3
"""Run the pinned IC processor with an explicit NanoAOD fileset or source range."""

import argparse
import copy
import hashlib
import importlib.metadata
import json
import logging
import os
import resource
import sys
import time
from pathlib import Path

from variations import COHORT_WORKLOADS, variation_plan

PROJECT = Path(__file__).resolve().parents[1]
PINS = json.loads((PROJECT / "config/pins.json").read_text())
PAYLOADS = json.loads((PROJECT / "config/payloads-cvmfs.json").read_text())
REDIRECTOR = "root://cmsxrootd.fnal.gov"


def write_json(path, obj):
    path.parent.mkdir(parents=True, exist_ok=True)
    pending = path.with_suffix(path.suffix + ".pending")
    pending.write_text(json.dumps(obj, indent=2, sort_keys=True, allow_nan=False) + "\n")
    pending.replace(path)


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def verify_payloads(source):
    directory = source / "example_cms/corrections"
    expected = {key: val["sha256"] for key, val in PAYLOADS["payloads"].items()}
    expected.update(PAYLOADS["luminosity_masks"])
    for name, checksum in expected.items():
        if digest(directory / name) != checksum:
            raise ValueError(f"Unpinned calibration or luminosity mask: {name}")


def configuration(args):
    from example_cms.configs.configuration import config
    from intccms.schema import Config, load_config_with_restricted_cli

    settings = copy.deepcopy(config)
    general = settings["general"]
    if args.omit_unused_ghosts:
        if general.get("run_mva_training") or settings.get("mva"):
            raise ValueError("Ghost observables can only be omitted from the histogram-only route")
        settings["ghost_observables"] = []
    general.update(
        output_dir=str(args.output),
        cache_dir=str(args.output / "cache"),
        run_processor=True,
        run_metadata_generation=False,
        run_analysis=True,
        run_statistics=False,
        run_histogramming=True,
        save_skimmed_output=False,
        use_skimmed_input=False,
        run_systematics=args.workload not in ("nominal", "uncorrected-nominal"),
    )
    if args.workload == "uncorrected-nominal":
        general["run_corrections"] = False
    elif not general["run_corrections"]:
        raise ValueError("Upstream disabled corrections during configuration import")

    result = Config(**load_config_with_restricted_cli(settings, []))
    for dataset in result.datasets.datasets:
        dataset.redirector = REDIRECTOR + "/"
    return result


def build_manifest(config, output_manager, revision):
    from intccms.datasets import DatasetManager
    from intccms.metadata_extractor.builders import FilesetBuilder

    builder = FilesetBuilder(DatasetManager(config.datasets), output_manager)
    fileset, datasets = builder.build_fileset()
    manifest = {}
    seen = set()
    for entry, fileset_entry in fileset.items():
        metadata = fileset_entry["metadata"].copy()
        metadata.pop("dataset", None)
        paths = sorted(fileset_entry["files"])
        if not paths or not all(path.startswith(REDIRECTOR + "//store/") for path in paths):
            raise ValueError(f"Unexpected official file paths for {entry}")
        lfns = [path.removeprefix(REDIRECTOR + "/") for path in paths]
        overlap = seen.intersection(lfns)
        if overlap:
            raise ValueError(f"Source file appears in several configured samples: {min(overlap)}")
        seen.update(lfns)
        manifest[entry] = {"metadata": metadata, "lfns": lfns, "tree": "Events"}
    expected = sum(len(sample.directories) for sample in config.datasets.datasets)
    if len(manifest) != expected:
        raise ValueError(f"Configured {expected} sample keys but upstream built {len(manifest)}")
    return {"upstream_revision": revision, "files": len(seen), "samples": manifest}, datasets


def systematic_contract(config):
    eras = {}
    for year, corrections in config.corrections.items():
        sources = {}
        for correction in corrections:
            for source in correction.uncertainty_sources or []:
                sources[source.name] = {
                    "correction": correction.name,
                    "type": correction.type,
                    "labels": [f"{source.name}_up", f"{source.name}_down"],
                    "evaluators": list(source.up_and_down_idx or []),
                    "linked_to": list(source.varies_with or []),
                }
        independent = {name for name, state in sources.items() if not state["linked_to"]}
        eras[year] = {
            "sources": sources,
            "dispatch_order": [name for name in sources if name in independent],
            "active_object_labels": 2 * sum(sources[n]["type"] == "object" for n in independent),
            "active_weight_labels": 2 * sum(sources[n]["type"] == "event" for n in independent),
        }
    all_labels = {
        label
        for era in eras.values()
        for state in era["sources"].values()
        if not state["linked_to"]
        for label in state["labels"]
    }
    for era in eras.values():
        names = {name for name, state in era["sources"].items() if state["type"] == "object"}
        era["links_matched_in_dispatch"] = sum(
            any(name in names for name in state["linked_to"])
            for state in era["sources"].values()
        )
        era["foreign_nominal_fills"] = len(all_labels) - (
            era["active_object_labels"] + era["active_weight_labels"]
        )
    return {
        "eras": eras,
        "mc_global_variation_labels": sorted(all_labels),
        "mc_global_slices_including_nominal": 1 + len(all_labels),
        "data_filled_slices": ["nominal"],
    }


def audit_histograms(histograms):
    result = {}
    for channel, observables in histograms.items():
        result[channel] = {}
        for observable, weighted in observables.items():
            result[channel][observable] = {
                "edges": weighted.axes["observable"].edges.tolist(),
                "process": list(weighted.axes["process"]),
                "variation": list(weighted.axes["variation"]),
                "sumw": weighted.values(flow=True).tolist(),
                "sumw2": weighted.variances(flow=True).tolist(),
            }
    return result


def run_range(args, config, output_manager, datasets, manifest):
    import uproot
    from coffea.processor import IterativeExecutor
    from coffea.processor.executor import WorkItem
    from intccms.analysis import run_processor_workflow

    sample = manifest["samples"][args.sample]
    lfn = args.lfn or sample["lfns"][0]
    if lfn not in sample["lfns"]:
        raise ValueError(f"{lfn} is not in {args.sample}")
    url = args.redirector.rstrip("/") + "/" + lfn
    started = time.perf_counter()
    with uproot.open(url, timeout=25) as source:
        file_entries = source[sample["tree"]].num_entries
        file_uuid = source.file.uuid.bytes
    inspect_seconds = time.perf_counter() - started
    stop = file_entries if args.stop is None else args.stop
    if not 0 <= args.start < stop <= file_entries:
        raise ValueError("Invalid source range")
    denominator = args.normalization_events
    normalization_scope = args.normalization_scope or "supplied sample entry total"
    if denominator is None:
        denominator = file_entries
        normalization_scope = "single-file smoke normalization"
    if not sample["metadata"]["is_data"] and denominator < file_entries:
        raise ValueError("Sample entry total is smaller than this source file")

    dataset = next(dataset for dataset in datasets if args.sample in dataset.fileset_keys)
    index = dataset.fileset_keys.index(args.sample)
    metadata = {
        **sample["metadata"],
        "dataset": args.sample,
        "nevts": denominator,
        "lumi_mask_config": dataset.lumi_mask_configs[index] if dataset.lumi_mask_configs else None,
    }
    item = WorkItem(dataset=args.sample, filename=url, treename=sample["tree"],
                    entrystart=args.start, entrystop=stop, fileuuid=file_uuid)
    if args.workload in ("weight-only", "kinematic-only", "mixed"):
        from variations import restrict_coffea

        if not sample["metadata"]["is_data"]:
            restrict_coffea(config, systematic_contract(config), sample["metadata"]["year"],
                            args.workload, args.mixed_states)
    cpu_start = time.process_time()
    wall_start = time.perf_counter()
    runner = f"upstream-coffea-runner-{args.executor}"
    if args.executor == "iterative":
        processor = None
        if args.audit_events:
            from coffea_audit import AuditingProcessor
            processor = AuditingProcessor(config, output_manager, {args.sample: metadata}, args.audit_variation)
        output, report = run_processor_workflow(
            config=config, output_manager=output_manager,
            metadata_lookup={args.sample: metadata}, workitems=[item],
            executor=IterativeExecutor(status=False), processor=processor, skipbadfiles=False,
        )
    else:
        from coffea.processor import DaskExecutor
        from coffea_dask import client_for, execute_projected

        with client_for(args) as client:
            if args.executor == "dask-awkward":
                runner = "coffea-projected-dask-awkward-upstream-partitions"
                output, report = execute_projected(
                    args, config, output_manager, {args.sample: metadata}, item, client,
                )
            else:
                workitems = [WorkItem(dataset=item.dataset, filename=item.filename, treename=item.treename,
                                      entrystart=first, entrystop=min(first + args.chunk_size, item.entrystop),
                                      fileuuid=item.fileuuid)
                             for first in range(item.entrystart, item.entrystop, args.chunk_size)]
                output, report = run_processor_workflow(
                    config=config, output_manager=output_manager,
                    metadata_lookup={args.sample: metadata}, workitems=workitems,
                    executor=DaskExecutor(client=client, treereduction=8, retries=0, status=False),
                    skipbadfiles=False,
                )
    cpu_seconds = time.process_time() - cpu_start
    wall_seconds = time.perf_counter() - wall_start

    expected = stop - args.start
    if output["processed_events"] != expected:
        raise RuntimeError(f"Expected {expected} events, processed {output['processed_events']}")
    histograms = args.output / "histograms.json"
    write_json(histograms, audit_histograms(output.get("histograms", {})))
    event_digest = None
    if args.audit_events:
        event_file = args.output / "events.jsonl"
        with event_file.open("w") as destination:
            for row in output["audit_rows"]:
                destination.write(json.dumps(row, allow_nan=False, sort_keys=True) + "\n")
        event_digest = digest(event_file)
    metrics = report.get("metrics", report)
    write_json(args.output / "receipt.json", {
        "status": "success",
        "backend": runner,
        "executor_scope": "external-dask-workers" if args.scheduler_address else "one-process",
        "dask_worker_threads_requested": args.workers if args.executor != "iterative" else 0,
        "projected_branches": report.get("projected_branches", []),
        "workload": args.workload,
        "ghost_observables_enabled": not args.omit_unused_ghosts,
        "upstream_revision": manifest["upstream_revision"],
        "payload_receipt_sha256": digest(PROJECT / "config/payloads-cvmfs.json"),
        "environment": {
            name: importlib.metadata.version(name) for name in (
                "coffea", "awkward", "uproot", "dask-awkward", "correctionlib", "hist", "boost-histogram",
            )
        },
        "sample": args.sample,
        "lfn": lfn,
        "entry_start": args.start,
        "entry_stop": stop,
        "file_entries": file_entries,
        "normalization": {"entries": denominator, "scope": normalization_scope},
        "processed_events": output["processed_events"],
        "skimmed_events": output.get("skimmed_events", 0),
        "metadata_wall_seconds": inspect_seconds,
        "runner_cpu_seconds": cpu_seconds,
        "runner_wall_seconds": wall_seconds,
        "coffea_metrics": {
            name: metrics[name]
            for name in ("bytesread", "entries", "processtime", "chunks", "partition_tasks_observed",
                         "partition_workers_observed", "partition_compute_wall_seconds_sum")
            if name in metrics
        },
        "process_peak_rss_kib": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
        "histogram_json_sha256": digest(histograms),
        "event_audit_sha256": event_digest,
    })


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--pin", required=True, choices=("chep-era", "public-current"))
    parser.add_argument("--source", type=Path, required=True, help="Pinned upstream cms/ directory")
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--workload", choices=(*COHORT_WORKLOADS, "uncorrected-nominal"),
                        default="nominal")
    parser.add_argument("--sample", help="Dataset key, omit to extract the manifest and systematic inventory")
    parser.add_argument("--log-level", choices=("WARNING", "INFO"), default="WARNING")
    parser.add_argument("--executor", choices=("iterative", "dask", "dask-awkward"),
                        default="iterative")
    parser.add_argument("--workers", type=int, default=1)
    parser.add_argument("--scheduler-address")
    parser.add_argument("--chunk-size", type=int, default=500000)
    parser.add_argument("--mixed-states", type=int, choices=(8, 16, 32), default=8)
    parser.add_argument("--lfn")
    parser.add_argument("--audit-events", action="store_true")
    parser.add_argument("--audit-variation", action="append", default=[])
    parser.add_argument("--omit-unused-ghosts", action="store_true",
                        help="Controlled histogram-only derivative without inactive MVA ghost outputs")
    parser.add_argument("--start", type=int, default=0)
    parser.add_argument("--stop", type=int)
    parser.add_argument("--normalization-events", type=int)
    parser.add_argument("--normalization-scope", choices=("complete pinned sample", "explicit cohort normalization"))
    parser.add_argument("--redirector", default=REDIRECTOR)
    args = parser.parse_args()
    if args.normalization_scope and args.normalization_events is None:
        raise ValueError("Explicit normalization scope requires a denominator")
    if args.workers < 1 or args.chunk_size < 1:
        raise ValueError("Workers and chunk size must be positive")
    if args.audit_events and (not args.sample or args.executor != "iterative"):
        raise ValueError("Selected-event audit requires an iterative reference range")
    if args.audit_variation and not args.audit_events:
        raise ValueError("Explicit audit variations require --audit-events")
    if args.scheduler_address and args.executor == "iterative":
        raise ValueError("A Dask scheduler requires a Dask executor")
    args.source = args.source.resolve(strict=True)
    args.output = args.output.resolve()
    args.output.mkdir(parents=True, exist_ok=False)
    revision = PINS["upstream"][args.pin]["revision"]
    if args.workload != "uncorrected-nominal":
        verify_payloads(args.source)

    os.chdir(args.source)
    sys.path[:0] = [str(args.source), str(args.source / "src")]
    from intccms.utils.output import OutputDirectoryManager

    config = configuration(args)
    logging.getLogger().setLevel(args.log_level)
    logging.getLogger("intccms.analysis.base").setLevel(args.log_level)
    output_manager = OutputDirectoryManager(root_output_dir=args.output, cache_dir=args.output / "cache")
    manifest, datasets = build_manifest(config, output_manager, revision)
    if args.sample:
        run_range(args, config, output_manager, datasets, manifest)
    else:
        write_json(args.output / "manifest.json", manifest)
        write_json(args.output / "systematics.json", systematic_contract(config))


if __name__ == "__main__":
    main()
