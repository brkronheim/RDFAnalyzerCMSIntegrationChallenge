"""Run the upstream processor on explicitly projected Dask-Awkward partitions."""

from contextlib import contextmanager
from threading import Lock
from uuid import uuid4

from distributed import WorkerPlugin, get_worker


@contextmanager
def client_for(args):
    from distributed import Client, LocalCluster

    if args.scheduler_address:
        with Client(args.scheduler_address) as client:
            client.wait_for_workers(args.workers, timeout=180)
            yield client
    else:
        with LocalCluster(
            n_workers=args.workers, threads_per_worker=1, processes=False,
            dashboard_address=None, memory_limit=0, silence_logs="ERROR",
        ) as cluster, Client(cluster) as client:
            yield client


class ProcessorPlugin(WorkerPlugin):
    def __init__(self, config, output_manager, metadata, derivative="stock"):
        self.config = config
        self.output_manager = output_manager
        self.metadata = metadata
        self.derivative = derivative

    def setup(self, worker):
        from intccms.analysis.processors import SkimAndAnalyseProcessor

        if self.derivative == "stock":
            self.processor = SkimAndAnalyseProcessor(self.config, self.output_manager, self.metadata)
        else:
            from coffea_selective import SelectiveProcessor

            self.processor = SelectiveProcessor(self.config, self.output_manager, self.metadata, self.derivative)
        self.lock = Lock()


def process_partition(events, plugin_name):
    plugin = get_worker().plugins[plugin_name]
    with plugin.lock:
        processor = plugin.processor
        processor.analysis.nD_hists_per_region = processor.analysis._init_histograms()
        return processor.process(events)


def process_virtual_range(url, sample, first, stop, plugin_name):
    import uproot
    from coffea.nanoevents import NanoAODSchema, NanoEventsFactory
    from uproot.source.xrootd import XRootDSource

    with uproot.open(url, handler=XRootDSource, timeout=45) as source:
        events = NanoEventsFactory.from_root(source, treepath="Events", entry_start=first,
            entry_stop=stop, mode="virtual", schemaclass=NanoAODSchema,
            metadata={"dataset": sample, "filename": url, "entrystart": first, "entrystop": stop}).events()
        result = process_partition(events, plugin_name)
        result["source_requested_bytes"] = source.file.source.num_requested_bytes
    if result["processed_events"] != stop-first:
        raise ValueError("Incomplete virtual-array source range")
    return result


def projected_branches(config, data):
    # Upstream declares the narrow NanoAOD data dependencies in the preprocess config.
    # Include the counts needed by NanoAODSchema to construct each jagged collection.
    branches = set()
    for collection, names in config.preprocess.branches.items():
        excluded = config.preprocess.mc_branches.get(collection, []) if data else []
        for field in names:
            if field not in excluded:
                branches.add(field if collection == "event" else f"{collection}_{field}")
        if collection in ("Muon", "Jet", "FatJet"):
            branches.add(f"n{collection}")
    return branches


def execute_projected(args, config, output_manager, metadata, item, client):
    import dask
    import dask_awkward as dak
    from coffea.nanoevents import NanoAODSchema, NanoEventsFactory
    from coffea.processor import accumulate
    from intccms.analysis.processors import SkimAndAnalyseProcessor

    sample = metadata[item.dataset]
    branches = projected_branches(config, sample["is_data"])
    steps = [
        [entry, min(entry + args.chunk_size, item.entrystop)]
        for entry in range(item.entrystart, item.entrystop, args.chunk_size)
    ]
    files = {item.filename: {"object_path": item.treename, "steps": steps}}
    events = NanoEventsFactory.from_root(
        files, mode="dask", schemaclass=NanoAODSchema,
        metadata={"dataset": item.dataset, "filename": item.filename},
        uproot_options={"filter_name": sorted(branches), "timeout": 25},
    ).events()
    if not isinstance(events, dak.Array) or events.npartitions != len(steps):
        raise RuntimeError("The pinned Dask-Awkward source ranges were not materialized in the graph")

    name = "ic-reference-" + uuid4().hex
    client.register_plugin(ProcessorPlugin(config, output_manager, metadata, args.derivative), name=name)
    try:
        from distributed import get_task_stream

        with get_task_stream(client=client) as tasks:
            parts = [
                dask.delayed(process_partition)(partition, name)
                for partition in events.to_delayed(optimize_graph=True)
            ]
            while len(parts) > 1:
                parts = [dask.delayed(accumulate)(parts[index:index + 8]) for index in range(0, len(parts), 8)]
            result = client.compute(parts[0]).result()
    finally:
        client.unregister_worker_plugin(name=name)
    result = SkimAndAnalyseProcessor(config, output_manager, metadata).postprocess(result)
    partition_tasks = [row for row in tasks.data if str(row["key"]).startswith("process_partition-")]
    worker_count = len({row["worker"] for row in partition_tasks})
    compute_wall = sum(step["stop"] - step["start"] for row in partition_tasks
                       for step in row["startstops"] if step["action"] == "compute")
    return result, {"metrics": {"entries": result["processed_events"], "chunks": len(steps),
                                "partition_tasks_observed": len(partition_tasks),
                                "partition_workers_observed": worker_count,
                                "partition_compute_wall_seconds_sum": compute_wall},
                    "projected_branches": sorted(branches)}
