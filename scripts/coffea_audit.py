"""Selected-event instrumentation for the pinned upstream Coffea processor."""

import awkward as ak
import numpy as np

from intccms.analysis.cms import CMSAnalysis
from intccms.analysis.processors import SkimAndAnalyseProcessor
from intccms.utils.functors import ObservableExecutor, SelectionExecutor


def append_rows(destination, variation, entries, selected, collections, masses, weights, components):
    fields = {
        "entry": entries, "event": selected["event"],
        "run": selected["run"], "lumi": selected["luminosityBlock"],
        "muons": collections["Muon"].ic_source_index,
        "jets": collections["Jet"].ic_source_index,
        "fatjets": collections["FatJet"].ic_source_index,
        "jet_pt": collections["Jet"].pt,
        "mass": masses, "weight": weights,
    }
    names = list(fields)
    arrays = [ak.to_list(fields[name]) for name in names]
    arrays.append(list(zip(*(ak.to_list(component) for component in components), strict=True)))
    for values in zip(*arrays, strict=True):
        destination.append(dict(zip([*names, "weights"], values, strict=True), variation=variation))


class AuditingAnalysis(CMSAnalysis):
    def get_object_copies(self, events):
        objects = super().get_object_copies(events)
        for key in ("Muon", "Jet", "FatJet"):
            collection = objects[key]
            objects[key] = ak.with_field(collection, ak.local_index(collection.pt), "ic_source_index")
        return objects

    def histogramming(self, object_copies, events, process, variation, xsec_weight, analysis,
                     is_data=False, corrections=None, sys_values=None, year=None):
        super().histogramming(
            object_copies, events, process, variation, xsec_weight, analysis,
            is_data=is_data, corrections=corrections, sys_values=sys_values, year=year,
        )
        if variation not in self.audit_labels:
            return
        channel = next(ch for ch in self.channels if ch.name == "CMS_WORKSHOP")
        mask = SelectionExecutor(channel.selection).execute(object_copies)
        if not ak.any(mask):
            return
        selected = events[mask]
        collections = {name: value[mask] for name, value in object_copies.items()}
        masses = ObservableExecutor(channel.observables[0]).execute(collections)
        generator = selected[self.config.general.weight_branch] if not is_data else None
        gen = generator * xsec_weight / abs(generator) if generator is not None else ak.ones_like(masses)
        components = [gen]
        weights = gen
        for correction in corrections or []:
            if is_data or correction.type != "event":
                continue
            result = self.apply_event_weight_correction(
                ak.ones_like(gen, dtype=np.float64), correction, sys_values[correction.name],
                collections, year,
            )
            components.append(result)
            weights = weights * result
        while len(components) < 6:
            components.append(ak.ones_like(gen, dtype=np.float64))

        append_rows(self.audit_rows, variation, selected.ic_source_entry, selected, collections,
                    masses, weights, components)



class AuditingProcessor(SkimAndAnalyseProcessor):
    def __init__(self, config, output_manager, metadata_lookup, labels=()):
        super().__init__(config, output_manager, metadata_lookup)
        self.analysis = AuditingAnalysis(config, output_manager)
        available = {"nominal"}
        for sample in metadata_lookup.values():
            corrections = self.analysis.get_corrections_for_year(sample["year"])
            available |= self.analysis._collect_produced_variation_names(corrections)
        if set(labels) - available:
            raise ValueError(f"Unknown selected-event audit variations {sorted(set(labels) - available)}")
        self.analysis.audit_labels = set(labels) if labels else available

    def process(self, events):
        start = events.metadata["entrystart"]
        self.analysis.audit_rows = []
        events = ak.with_field(
            events, np.arange(start, start + len(events), dtype=np.uint64), "ic_source_entry",
        )
        output = super().process(events)
        output["audit_rows"] = self.analysis.audit_rows
        return output
