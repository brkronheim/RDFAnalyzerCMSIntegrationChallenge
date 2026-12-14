"""Workload subsets from the executable upstream systematic inventory."""

COHORT_WORKLOADS = ("nominal", "weight-only", "kinematic-only", "mixed", "configured-systematics")


def variation_plan(contract, year, workload, limit):
    era = contract["eras"][year]
    sources = era["sources"]
    order = era["dispatch_order"]
    if workload == "nominal":
        return [], []
    if workload == "weight-only":
        order = [name for name in order if sources[name]["type"] == "event"]
    elif workload == "kinematic-only":
        order = [name for name in order if sources[name]["type"] == "object"]
    elif workload == "mixed":
        objects = [name for name in order if sources[name]["type"] == "object"]
        weights = [name for name in order if sources[name]["type"] == "event"]
        mixed = {name for name in [name for pair in zip(objects, weights) for name in pair][:limit // 2]}
        order = [name for name in order if name in mixed]
    linked = {parent: source for source in sources.values() for parent in source["linked_to"]}
    result = []
    for name in order:
        source = sources[name]
        for index, label in enumerate(source["labels"]):
            state = {"label": label, "correction": source["correction"]}
            if source["type"] == "object":
                state.update(jec_source=name.removeprefix("jes").split("_")[0],
                             sign=1 if index == 0 else -1)
                if name in linked:
                    state["linked_btag"] = linked[name]["evaluators"][index]
            else:
                state["evaluator"] = source["evaluators"][index]
            result.append(state)
    foreign = []
    if workload == "configured-systematics":
        foreign = sorted(set(contract["mc_global_variation_labels"]) - {row["label"] for row in result})
    return result, foreign



def restrict_coffea(config, contract, year, workload, limit):
    """Keep the stock Coffea dispatch with a controlled subset of active sources."""
    states, _ = variation_plan(contract, year, workload, limit)
    selected = {state["label"].rsplit("_", 1)[0] for state in states}
    for correction in config.corrections[year]:
        correction.uncertainty_sources = [
            source for source in (correction.uncertainty_sources or [])
            if source.name in selected or selected.intersection(source.varies_with or [])
        ]
    # Foreign-year nominal replicas are part of the complete workload only.
    config.corrections = {year: config.corrections[year]}
