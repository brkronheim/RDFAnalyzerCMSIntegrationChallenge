"""Selective Awkward execution of the pinned CMS_WORKSHOP histogram contract."""

from collections import Counter
from contextlib import contextmanager, nullcontext
from time import process_time
from unittest.mock import patch

import awkward as ak
import numpy as np
from intccms.analysis.cms import CMSAnalysis
from intccms.analysis.processors import SkimAndAnalyseProcessor
from intccms.utils.functors import ObservableExecutor, SelectionExecutor

MODES = ('stock', 'ghosts', 'copies', 'invariant', 'reuse', 'selective', 'domain', 'ordered', 'batched', 'packed')
COLLECTIONS = ('Muon', 'Jet', 'FatJet', 'PuppiMET')
INVARIANT_WEIGHT_INPUTS = frozenset({'Muon', 'Pileup'})


class ExecutionProfile:
    """CPU below instrumented calls, exclusive of other instrumented calls."""

    def __init__(self, enabled):
        self.enabled = enabled
        self.counts = Counter()
        self.cpu = Counter()
        self.children = []

    def phase(self, name):
        return self._phase(name) if self.enabled else nullcontext()

    @contextmanager
    def _phase(self, name):
        self.children.append(0.)
        start = process_time()
        try:
            yield
        finally:
            duration = process_time() - start
            self.cpu[name] += duration - self.children.pop()
            if self.children:
                self.children[-1] += duration

    def record(self):
        return {'counts': dict(self.counts), 'exclusive_cpu_seconds': dict(self.cpu)}


def jets_count(jets):
    return int(ak.sum(ak.num(jets.pt)))


class ProfiledAnalysis(CMSAnalysis):
    """Instrument stock upstream operations, without changing their dispatch."""

    profile = None
    audit_labels = None

    def prepare_objects(self, events, *args, **kwargs):
        self.profile.counts['prepare.calls'] += 1
        self.profile.counts['prepare.events'] += len(events)
        with self.profile.phase('prepare'):
            return super().prepare_objects(events, *args, **kwargs)

    def _apply_correction_step(self, objects, correction, *args, **kwargs):
        if not self.profile.enabled:
            return super()._apply_correction_step(objects, correction, *args, **kwargs)
        name = ('nominal_jec' if kwargs.get('func') is correction.nominal_function else 'shifted_jes')
        count = jets_count(objects['Jet'])
        self.profile.counts[f'{name}.calls'] += 1
        self.profile.counts[f'{name}.jets'] += count
        self.profile.counts[f'{name}.scalar_evaluations'] += count * (2 if name == 'nominal_jec' else 1)
        with self.profile.phase(name):
            return super()._apply_correction_step(objects, correction, *args, **kwargs)

    def compute_ghost_observables(self, objects):
        if self.profile.enabled and self.config.ghost_observables:
            self.profile.counts['ghost.events'] += len(objects['Jet'])
            self.profile.counts['ghost.jets'] += jets_count(objects['Jet'])
            self.profile.counts['ghost.calls'] += 1
        with self.profile.phase('ghosts'):
            return super().compute_ghost_observables(objects)

    def apply_event_weight_correction(self, weights, correction, sys_value, events, *args, **kwargs):
        if not self.profile.enabled:
            return super().apply_event_weight_correction(weights, correction, sys_value, events, *args, **kwargs)
        name = correction.name
        self.profile.counts[f'weights.{name}.calls'] += 1
        self.profile.counts[f'weights.{name}.events'] += len(weights)
        self.profile.counts[f'weights.{name}.scalar_evaluations'] += (
            jets_count(events['Jet']) if name == 'btag' else len(weights))
        with self.profile.phase('event_corrections'):
            return super().apply_event_weight_correction(weights, correction, sys_value, events, *args, **kwargs)

    def histogramming(self, object_copies, events, process, variation, *args, **kwargs):
        self.profile.counts['histogram.candidate_events'] += len(events)
        self.profile.counts['histogram.calls'] += 1
        with self.profile.phase('histogram_path'):
            return super().histogramming(object_copies, events, process, variation, *args, **kwargs)

    @contextmanager
    def observe_executors(self):
        def wrap(original, name):
            def execute(executor, objects):
                self.profile.counts[f'{name}.calls'] += 1
                self.profile.counts[f'{name}.events'] += len(objects['Jet'])
                with self.profile.phase(name):
                    return original(executor, objects)
            return execute
        with patch.object(SelectionExecutor, 'execute', wrap(SelectionExecutor.execute, 'selection')):
            with patch.object(ObservableExecutor, 'execute', wrap(ObservableExecutor.execute, 'mass')):
                yield


class SelectiveAnalysis(ProfiledAnalysis):
    """Keep upstream dispatch, numerical functions, calibration and output schema."""

    def __init__(self, config, output_manager, mode):
        super().__init__(config, output_manager)
        self.level = MODES.index(mode)
        self.channel, = self.channels
        if self.channel.name != 'CMS_WORKSHOP' or len(self.channel.observables) != 1:
            raise ValueError('Selective execution is qualified for the pinned workshop channel')
        self.channel_selection = SelectionExecutor(self.channel.selection)
        self.mass = ObservableExecutor(self.channel.observables[0])
        self.ordered = self.level >= MODES.index('ordered')
        self.batched = self.level >= MODES.index('batched')
        self.pack_mass_inputs = mode == 'packed'

    def process(self, events, metadata):
        self.nominal_geometry = None
        self.corrected = None
        self.fixed_objects = None
        self.shared_factors = {}
        self.mass_groups = []
        self.pending_fills = []
        self.pending_audits = []
        corrections = self.get_corrections_for_year(metadata['year'])
        active = self._collect_produced_variation_names(corrections)
        self.foreign = self._collect_all_variation_names() - active if self._year_keyed_corrections else set()
        super().process(events, metadata)
        if self.mass_groups:
            with self.profile.phase('histogram_path'):
                joined = {name: ak.concatenate([group[name] for group in self.mass_groups])
                          for name in COLLECTIONS}
                coordinates = self.mass.execute(joined)
                boundaries = np.cumsum([0, *(len(group['Jet']) for group in self.mass_groups)])
                for histogram, process, label, group, weights in self.pending_fills:
                    if group is None:
                        self.copy_nominal(histogram, process, label)
                    else:
                        first, stop = boundaries[group:group+2]
                        histogram.fill(observable=coordinates[first:stop], process=process,
                                       variation=label, weight=weights)
                for variation, selected, group, weights, components in self.pending_audits:
                    first, stop = boundaries[group:group+2]
                    self.audit_selected(variation, selected, coordinates[first:stop], weights, components)
        self.nominal_geometry = self.corrected = self.fixed_objects = None
        self.shared_factors.clear()
        self.mass_groups.clear()
        self.pending_fills.clear()
        self.pending_audits.clear()

    def copy_nominal(self, histogram, process, variation):
        if 'nominal' in histogram.axes['variation']:
            # Growth axes need one entry to allocate a label. Copy the weighted
            # bin pair (value, variance), including both flow bins, afterward.
            histogram.fill(observable=[0.], weight=[0.], process=process, variation=variation)
            axis = histogram.axes['variation']
            view = histogram.view(flow=True)
            index = histogram.axes['process'].index(process)
            view[:, index, axis.index(variation)] = view[:, index, axis.index('nominal')]
            self.profile.counts['histogram.foreign_copies'] += 1

    def fixed_selection(self, events):
        self.profile.counts['invariant.input_events'] += len(events)
        objects = self.get_good_objects({name: events[name] for name in ('Muon', 'FatJet')},
                                        [mask for mask in self.config.good_object_masks['analysis']
                                         if mask.object in ('Muon', 'FatJet')])
        met = events.PuppiMET.pt
        keep = ((ak.num(objects['Muon'].pt) == 1) & (ak.num(objects['FatJet'].pt) == 1)
                & (met > 50) & (ak.sum(objects['Muon'].pt + met > 150.0, axis=1) == 1))
        self.profile.counts['invariant.accepted_events'] += int(ak.sum(keep))
        return events[keep], {name: value[keep] for name, value in objects.items()}

    def _set_target_arrays(self, target_spec, objects, new_values):
        specs = target_spec if isinstance(target_spec, list) else [target_spec]
        values = new_values if isinstance(new_values, list) else [new_values]
        for spec, value in zip(specs, values, strict=True):
            # The upstream setter mutates the high-level Array wrapper. A
            # reused nominal wrapper must survive every shifted evaluation.
            objects[spec.obj] = ak.with_field(objects[spec.obj], value, spec.field)

    def prepare_objects(self, events, object_corrs, varied_corr=None, varied_source=None,
                        direction='nominal', is_data=False, lumi_mask_config=None, year=None):
        if self.level < 3 or is_data:
            return super().prepare_objects(events, object_corrs, varied_corr, varied_source,
                                           direction, is_data, lumi_mask_config, year)
        self.profile.counts['prepare.calls'] += 1
        self.profile.counts['prepare.events'] += len(events)
        with self.profile.phase('prepare'):
            if self.fixed_objects is None:
                events, fixed = self.fixed_selection(events)
                fields = (*COLLECTIONS, 'Pileup') if 'Pileup' in events.fields else COLLECTIONS
                objects = {name: events[name] for name in fields}
                objects.update(fixed)
                if self.ordered:
                    jets = objects['Jet']
                    eligible = jets[(jets.jetId >= 4) & (np.abs(jets.eta) < 2.5)]
                    # The channel needs two eligible jets and a DeepB tag.
                    # Neither property can be gained by a jet pT shift.
                    keep = (ak.num(eligible.pt) >= 2) & ak.any(eligible.btagDeepB > 0.5, axis=1)
                    self.profile.counts['invariant.jet_feasible_events'] += int(ak.sum(keep))
                    objects = {name: array[keep] for name, array in objects.items()}
                    objects['Jet'] = eligible[keep]
                    events = events[keep]
                if self.level >= 6:
                    objects['ic_domain_row'] = ak.Array(np.arange(len(events), dtype=np.int64))
                if self.audit_labels is not None:
                    for field in ('ic_source_entry', 'run', 'luminosityBlock', 'event'):
                        objects[field] = events[field]
                    for name in ('Muon', 'Jet', 'FatJet'):
                        if 'ic_source_index' not in objects[name].fields:
                            raise ValueError('No source indices on audited collection')
                if object_corrs:
                    rho = 'fixedGridRhoFastjetAll'
                    objects[rho] = events[rho]
                self.fixed_objects = events, objects
            events, raw = self.fixed_objects
            objects = raw.copy()
            if self.level >= 4 and object_corrs:
                correction, = object_corrs
                if correction.use_correctionlib or (varied_source and not varied_source.is_delta):
                    raise ValueError('Expected the pinned custom nominal JEC and multiplicative JES deltas')
                if self.corrected is None:
                    if self.level >= 5 and not self.ordered:
                        jets = objects['Jet']
                        objects['Jet'] = jets[(jets.jetId >= 4) & (np.abs(jets.eta) < 2.5)]
                    self.apply_object_corrections(objects, object_corrs, year=year)
                    self.corrected = objects['Jet']
                objects['Jet'] = self.corrected
                if varied_source is not None:
                    func = varied_source.up_function if direction == 'up' else varied_source.down_function
                    self._apply_correction_step(objects, correction, func=func,
                                                args_spec=varied_source.args, year=year)
            else:
                self.apply_object_corrections(objects, object_corrs, year=year, varied_corr=varied_corr,
                                              varied_source=varied_source, direction=direction)
            if self.ordered:
                jets = objects['Jet']
                objects['Jet'] = jets[jets.pt > 30]
                keep = ak.count(objects['Jet'].pt, axis=1) > 1
                self.count_selection('jet_baseline', objects)
            else:
                jet_mask, = (mask for mask in self.config.good_object_masks['analysis'] if mask.object == 'Jet')
                objects.update(self.get_good_objects(objects, [jet_mask]))
                keep = SelectionExecutor(self.config.baseline_selection).execute(objects)
            return {name: value[keep] for name, value in objects.items()}, events[keep]

    def histogramming(self, objects, events, process, variation, cross_weight, analysis,
                     is_data=False, corrections=None, sys_values=None, year=None):
        histogram = self.nD_hists_per_region[self.channel.name][self.channel.observables[0].name]
        if self.level >= 2 and variation in self.foreign and not is_data:
            if self.batched:
                self.pending_fills.append((histogram, process, variation, None, None))
            else:
                self.copy_nominal(histogram, process, variation)
            return
        if self.level < 4 or is_data:
            if getattr(self, 'production_counts', None) is not None and is_data and variation == 'nominal':
                self.production_counts[variation] += int(ak.sum(self.channel_selection.execute(objects)))
            return super().histogramming(objects, events, process, variation, cross_weight, analysis,
                                         is_data, corrections, sys_values, year)
        with self.profile.phase('histogram_path'):
            self.profile.counts['histogram.calls'] += 1
            self.profile.counts['histogram.candidate_events'] += len(events)
            if self.nominal_geometry is not None and self.nominal_geometry[0] is objects:
                _, selected, mass, generator, factors = self.nominal_geometry
                self.profile.counts['geometry.reused'] += len(generator)
            else:
                if self.ordered:
                    self.count_selection('jet_channel', objects)
                    keep = ak.any(objects['Jet'].btagDeepB > 0.5, axis=1)
                else:
                    keep = self.channel_selection.execute(objects)
                if not ak.any(keep):
                    return
                selected = {name: value[keep] for name, value in objects.items()}
                if self.batched:
                    mass = len(self.mass_groups)
                    narrowed = {name: selected[name][
                        ['pt', 'phi'] if name == 'PuppiMET' else ['pt', 'eta', 'phi', 'mass']]
                                for name in COLLECTIONS}
                    if self.pack_mass_inputs:
                        narrowed = {name: ak.to_packed(array) for name, array in narrowed.items()}
                    if self.profile.enabled:
                        self.profile.counts['mass.packed_input_bytes'] += sum(array.nbytes for array in narrowed.values())
                    self.mass_groups.append(narrowed)
                else:
                    mass = self.mass.execute(selected)
                weight_branch = self.config.general.weight_branch
                raw_weight = events[weight_branch][keep]
                generator = raw_weight * cross_weight / abs(raw_weight)
                factors = {}
                if variation == 'nominal':
                    self.nominal_geometry = objects, selected, mass, generator, factors
            if getattr(self, 'production_counts', None) is not None:
                self.production_counts[variation] += len(generator)
            weights = generator
            for correction in corrections or ():
                if correction.type != 'event':
                    continue
                value = sys_values[correction.name]
                key = correction.name, value
                if key not in factors:
                    factors[key] = self.weight_factor(generator, correction, value, selected, year)
                else:
                    self.profile.counts['weights.reused_events'] += len(generator)
                weights = weights * factors[key]
            if self.batched:
                self.pending_fills.append((histogram, process, variation, mass, weights))
            else:
                histogram.fill(observable=mass, process=process, variation=variation, weight=weights)
            if self.audit_labels is not None and (not self.audit_labels or variation in self.audit_labels):
                components = [generator, *(factors[correction.name, sys_values[correction.name]]
                                           for correction in corrections if correction.type == 'event')]
                while len(components) < 6:
                    components.append(ak.ones_like(generator, dtype=np.float64))
                if self.batched:
                    self.pending_audits.append((variation, selected, mass, weights, components))
                else:
                    self.audit_selected(variation, selected, mass, weights, components)

    def audit_selected(self, variation, selected, mass, weights, components):
        from coffea_audit import append_rows

        append_rows(self.audit_rows, variation, selected['ic_source_entry'], selected, selected,
                    mass, weights, components)

    def count_selection(self, name, objects):
        if self.profile.enabled:
            self.profile.counts[f'{name}.calls'] += 1
            self.profile.counts[f'{name}.events'] += len(objects['Jet'])
            self.profile.counts[f'{name}.jets'] += jets_count(objects['Jet'])

    def weight_factor(self, generator, correction, value, selected, year):
        inputs = {arg.obj for arg in correction.args if hasattr(arg, 'obj')}
        if (self.level < 6 or value != correction.nominal_idx or not correction.use_correctionlib
                or not inputs or not inputs <= INVARIANT_WEIGHT_INPUTS):
            return self.apply_event_weight_correction(
                ak.ones_like(generator, dtype=np.float64), correction, value, selected, year)

        # A JES-migrating event is evaluated on first use. Row keys are local
        # to the post-invariant source domain and preserve each state's order.
        if correction.name not in self.shared_factors:
            size = len(self.fixed_objects[0])
            self.shared_factors[correction.name] = np.zeros(size, dtype=bool), np.empty(size)
        ready, values = self.shared_factors[correction.name]
        rows = ak.to_numpy(selected['ic_domain_row'])
        missing = ~ready[rows]
        self.profile.counts[f'weights.{correction.name}.domain_reused_events'] += len(rows) - int(missing.sum())
        if missing.any():
            factors = self.apply_event_weight_correction(
                ak.ones_like(generator[missing], dtype=np.float64), correction, value,
                {name: selected[name][missing] for name in inputs}, year)
            values[rows[missing]] = ak.to_numpy(factors)
            ready[rows[missing]] = True
        return values[rows]


class SelectiveProcessor(SkimAndAnalyseProcessor):
    def __init__(self, config, output_manager, metadata_lookup, mode='selective', profile=False, audit_labels=None):
        super().__init__(config, output_manager, metadata_lookup)
        self.collect_profile = profile
        self.analysis = (ProfiledAnalysis(config, output_manager) if mode == 'stock'
                         else SelectiveAnalysis(config, output_manager, mode))
        if audit_labels is not None and (MODES.index(mode) < MODES.index('reuse') or
                                         any(row['is_data'] for row in metadata_lookup.values())):
            raise ValueError('Derivative event audit requires reusable MC execution')
        self.analysis.audit_labels = audit_labels
        if mode != 'stock' and config.ghost_observables:
            raise ValueError('The derivative requires unused ghost outputs to be disabled explicitly')

    def process(self, events):
        self.analysis.nD_hists_per_region = self.analysis._init_histograms()
        profile = ExecutionProfile(self.collect_profile)
        self.analysis.profile = profile
        if self.analysis.audit_labels is not None:
            self.analysis.audit_rows = []
            for name in ('Muon', 'Jet', 'FatJet'):
                source = events[name]
                events = ak.with_field(events, ak.with_field(source, ak.local_index(source.pt), 'ic_source_index'), name)
            start = events.metadata['entrystart']
            events = ak.with_field(events, np.arange(start, start + len(events), dtype=np.uint64), 'ic_source_entry')
        if self.collect_profile:
            with profile.phase('processor'), self.analysis.observe_executors():
                result = super().process(events)
            result['execution_profile'] = profile.record()
        else:
            result = super().process(events)
        if self.analysis.audit_labels is not None:
            result['audit_rows'] = self.analysis.audit_rows
        return result
