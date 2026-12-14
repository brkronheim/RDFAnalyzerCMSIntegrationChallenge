"""Run the upstream processor on explicitly projected Dask-Awkward partitions."""

from contextlib import contextmanager


@contextmanager
def client_for(args):
    from distributed import Client, LocalCluster

    if args.scheduler_address:
        with Client(args.scheduler_address) as client:
            yield client
    else:
        with LocalCluster(
            n_workers=args.workers, threads_per_worker=1, processes=False,
            dashboard_address=None, memory_limit=0, silence_logs="ERROR",
        ) as cluster, Client(cluster) as client:
            yield client


def process_partition(events, config, output_manager, metadata):
    from intccms.analysis.processors import SkimAndAnalyseProcessor

    # The processor owns mutable histogram state, so each task receives a fresh instance.
    return SkimAndAnalyseProcessor(config, output_manager, metadata).process(events)


def execute_projected(args, config, output_manager, metadata, item, client):
    import dask
    import dask_awkward as dak
    from coffea.nanoevents import NanoAODSchema, NanoEventsFactory
    from coffea.processor import accumulate
    from intccms.analysis.processors import SkimAndAnalyseProcessor

    sample = metadata[item.dataset]
    # Upstream declares the narrow NanoAOD data dependencies in the preprocess config.
    # Include the counts needed by NanoAODSchema to construct each jagged collection.
    branches = set()
    for collection, names in config.preprocess.branches.items():
        excluded = config.preprocess.mc_branches.get(collection, []) if sample["is_data"] else []
        for field in names:
            if field not in excluded:
                branches.add(field if collection == "event" else f"{collection}_{field}")
        if collection in ("Muon", "Jet", "FatJet"):
            branches.add(f"n{collection}")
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

    shared = client.scatter((config, output_manager, metadata), broadcast=True)
    parts = [
        dask.delayed(process_partition)(partition, *shared)
        for partition in events.to_delayed(optimize_graph=True)
    ]
    while len(parts) > 1:
        parts = [dask.delayed(accumulate)(parts[index:index + 8]) for index in range(0, len(parts), 8)]
    result = client.compute(parts[0]).result()
    result = SkimAndAnalyseProcessor(config, output_manager, metadata).postprocess(result)
    return result, {"metrics": {"entries": result["processed_events"], "chunks": len(steps)},
                    "projected_branches": sorted(branches)}
