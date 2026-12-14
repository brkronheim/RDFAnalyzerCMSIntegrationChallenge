#!/usr/bin/env python3
"""Book the official IC MC graph through Core with Numba selection and mass kernels."""
import argparse
import hashlib
import json
from pathlib import Path
import resource

import numpy as np
import ROOT
from rdfanalysis import AnalysisConfig, AnalysisSession

from nominal_data import (BTAG, JET_ETA, JET_ID, JET_PT, LEP_HT, fatjet_index, muon_index,
                          trigger_and_met, vector)

ROOT_DIRECTORY = Path(__file__).resolve().parents[1]
KERNEL_FINGERPRINT = hashlib.sha256(
    Path(__file__).read_bytes() + Path(__file__).with_name('nominal_data.py').read_bytes()
    + (ROOT_DIRECTORY / 'config/physics.json').read_bytes()).hexdigest()


def select_jets(pt, eta, jet_id):
    indices = np.empty(len(pt), dtype=np.int32)
    count = 0
    for index in range(len(pt)):
        if pt[index] > JET_PT and abs(eta[index]) < JET_ETA and jet_id[index] >= JET_ID:
            indices[count] = index
            count += 1
    return indices[:count]


def accept_jets(indices, tag):
    if len(indices) < 2:
        return False
    for index in indices:
        if tag[index] > BTAG:
            return True
    return False


def fixed_selection(muon, fatjet, pt, met):
    return muon >= 0 and fatjet >= 0 and pt[muon] + met > LEP_HT


def binary64_mass(muon, jets, fat, mu_pt, mu_eta, mu_phi, mu_mass, jet_pt, jet_eta, jet_phi, jet_mass,
                  fat_pt, fat_eta, fat_phi, fat_mass, met, met_phi):
    jet = jets[0]
    a = vector(np.float64(mu_pt[muon]), np.float64(mu_eta[muon]),
               np.float64(mu_phi[muon]), np.float64(mu_mass[muon]))
    b = vector(np.float64(fat_pt[fat]), np.float64(fat_eta[fat]),
               np.float64(fat_phi[fat]), np.float64(fat_mass[fat]))
    c = vector(jet_pt[jet], np.float64(jet_eta[jet]), np.float64(jet_phi[jet]), np.float64(jet_mass[jet]))
    d = vector(np.float64(met), np.float64(0), np.float64(met_phi), np.float64(0))
    px = ((a[0] + b[0]) + c[0]) + d[0]
    py = ((a[1] + b[1]) + c[1]) + d[1]
    pz = ((a[2] + b[2]) + c[2]) + d[2]
    energy = ((a[3] + b[3]) + c[3]) + d[3]
    m2 = energy * energy - ((px * px + py * py) + pz * pz)
    return np.copysign(np.sqrt(np.abs(m2)), m2)


def build(analysis, settings, calibration, compiled):
    # The driver retains the loaded payload owner until its lazy graph is destroyed.
    owner = f"reinterpret_cast<const ic::PythonCalibrations *>({ROOT.addressof(calibration)}ULL)"

    def correction(name, method, args, columns):
        analysis.define_nominal(name, f'{owner}->{method}({args})', columns)

    kernels = {trigger_and_met: 'triggerAndMet', muon_index: 'muonIndex', fatjet_index: 'fatJetIndex',
               fixed_selection: 'fixedSelection', select_jets: 'jetIndices', accept_jets: 'jetSelection',
               binary64_mass: 'reconstructedMass'}

    def define(name, kernel, fields, output):
        if compiled:
            correction(name, kernels[kernel], ', '.join(fields), fields)
        else:
            analysis.define_numba(name, kernel, fields, return_type=output, nominal=True,
                                  cache_version=KERNEL_FINGERPRINT, require_native=True)

    start, stop = settings['entry_start'], settings['entry_stop']
    analysis.filter('range', f'rdfentry_ >= {start}ULL && rdfentry_ < {stop}ULL')
    analysis.count('entries')
    analysis.define_nominal('stored_generator', 'double(genWeight)', ['genWeight'])
    analysis.sum('generator_sum', 'stored_generator')
    define('ic_skim', trigger_and_met, ['HLT_Mu50', 'PuppiMET_pt'], 'bool')
    analysis.filter_column('skim', 'ic_skim')
    analysis.count('skimmed')
    id_columns = ['Muon_tightId', 'Muon_miniIsoId']
    if not compiled:
        for name, branch in zip(('mu_tight', 'mu_iso'), id_columns, strict=True):
            analysis.define_nominal(name, f'ROOT::RVecI({branch}.begin(), {branch}.end())', [branch])
        id_columns = ['mu_tight', 'mu_iso']
    define('ic_muon', muon_index, ['Muon_pt', 'Muon_eta', *id_columns], 'int')
    define('ic_fat', fatjet_index, ['FatJet_pt', 'FatJet_particleNet_TvsQCD'], 'int')
    define('ic_fixed', fixed_selection, ['ic_muon', 'ic_fat', 'Muon_pt', 'PuppiMET_pt'], 'bool')
    analysis.filter_column('fixed', 'ic_fixed')
    denominator = settings['normalization']
    analysis.define_nominal('ic_gen', f'double(genWeight * float({denominator:.17g}) / std::abs(genWeight))',
                            ['genWeight'])
    correction('ic_jet_pt', 'nominalPt', 'Jet_area, Jet_eta, Jet_pt, fixedGridRhoFastjetAll',
               ['Jet_area', 'Jet_eta', 'Jet_pt', 'fixedGridRhoFastjetAll'])

    def geometry(suffix, pt):
        jets = 'ic_jets' + suffix
        accept = 'ic_accept' + suffix
        mass = 'ic_mass' + suffix
        define(jets, select_jets, [pt, 'Jet_eta', 'Jet_jetId'], 'RVec<int>')
        define(accept, accept_jets, [jets, 'Jet_btagDeepB'], 'bool')
        define(mass, binary64_mass, [
            'ic_muon', jets, 'ic_fat', 'Muon_pt', 'Muon_eta', 'Muon_phi', 'Muon_mass',
            pt, 'Jet_eta', 'Jet_phi', 'Jet_mass', 'FatJet_pt', 'FatJet_eta', 'FatJet_phi',
            'FatJet_mass', 'PuppiMET_pt', 'PuppiMET_phi',
        ], 'double')
        return jets, accept, mass

    def pileup(name, state):
        correction(name, 'pileup', f'Pileup_nTrueInt, {json.dumps(state)}', ['Pileup_nTrueInt'])

    def muon(name, factor, state):
        correction(name, 'muon', f'{json.dumps(factor)}, ic_muon, Muon_eta, Muon_pt, {json.dumps(state)}',
                   ['ic_muon', 'Muon_eta', 'Muon_pt'])

    def btag(name, indices, pt, state):
        inputs = [indices, pt, 'Jet_eta', 'Jet_btagDeepB', 'Jet_hadronFlavour']
        correction(name, 'btag', ', '.join(inputs + [json.dumps(state)]), inputs)

    def weight(name, columns):
        analysis.define_nominal(name, ' * '.join(columns), columns)

    nominal_jets, _, _ = geometry('', 'ic_jet_pt')
    pileup('ic_pileup', 'nominal')
    muon_factors = ['muon_id_sf', 'muon_iso_sf', 'muon_trigger_sf']
    for factor in muon_factors:
        muon('ic_' + factor, factor, 'nominal')
    btag('ic_btag', nominal_jets, 'ic_jet_pt', 'central')
    nominal_columns = ['ic_gen', 'ic_pileup', *('ic_' + m for m in muon_factors), 'ic_btag']
    weight('ic_weight', nominal_columns)

    labels = ['Nominal']
    for state in settings['active']:
        label = state['label']
        suffix = '_' + label
        labels.append(label)
        varied = 'ic_factor' + suffix
        columns = list(nominal_columns)
        if 'jec_source' in state:
            pt = 'ic_pt' + suffix
            correction(pt, 'variedPt', f'ic_jet_pt, Jet_eta, {json.dumps(state["jec_source"])}, {state["sign"]}',
                       ['ic_jet_pt', 'Jet_eta'])
            indices, acceptance, mass = geometry(suffix, pt)
            btag(varied, indices, pt, state.get('linked_btag', 'central'))
            columns[-1] = varied
            analysis.register_variation('ic_accept', label, acceptance)
            analysis.register_variation('ic_mass', label, mass)
        elif state['correction'] == 'btag':
            btag(varied, nominal_jets, 'ic_jet_pt', state['evaluator'])
            columns[-1] = varied
        elif state['correction'].startswith('pileup_'):
            pileup(varied, state['evaluator'])
            columns[1] = varied
        else:
            index = muon_factors.index(state['correction'])
            muon(varied, state['correction'], state['evaluator'])
            columns[index+2] = varied
        weight('ic_weight' + suffix, columns)
        analysis.register_variation('ic_weight', label, 'ic_weight' + suffix)

    axis = settings['mass_axis']
    analysis.histogram_batch([
        dict(name=('nominal' if label == 'Nominal' else label), variable='ic_mass',
             bins=axis['bins'], low=axis['lower'], high=axis['upper'], weight='ic_weight',
             selection='ic_accept', variation=label)
        for label in labels
    ])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('calibrations', type=Path)
    parser.add_argument('output', type=Path)
    parser.add_argument('configs', type=Path, nargs='+')
    parser.add_argument('--compiled-kernels', action='store_true')
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=False)
    if ROOT.gSystem.Load(str(args.calibrations.resolve(strict=True))) < 0:
        raise RuntimeError('Failed to load the pinned IC correction bindings')
    if not ROOT.gInterpreter.Declare(f'#include "{ROOT_DIRECTORY}/native/PythonCalibrations.h"'):
        raise RuntimeError('IC calibration declarations could not be loaded')
    with AnalysisSession(max_jobs=len(args.configs), max_numba_signatures=24) as session:
        for index, path in enumerate(args.configs):
            settings = json.loads(path.read_text())
            if settings['data'] or not settings['corrections'] or settings['mass_contract'] != 'binary64':
                raise ValueError('The Python MC witness expects corrected simulation and common binary64 arithmetic')
            calibration = ROOT.ic.PythonCalibrations(str(path.resolve()))
            folder = args.output / str(index)
            folder.mkdir()
            config = AnalysisConfig(files=[settings['source']], output=str(folder / 'unused.root'),
                                    skim=False, threads=1, systematics=True, strict_systematics=True,
                                    options={'batch': 'true', 'rootInputBackend': 'root',
                                             'treeCacheEnabled': 'false', 'metaFile': str(folder / 'metadata.root')})
            result = session.run(config, build, settings, calibration, args.compiled_kernels)
            if result.counts['entries'] != settings['entry_stop'] - settings['entry_start'] or result.event_loops != 1:
                raise ValueError('Python MC graph did not process the sealed range in one traversal')
            histograms = dict(result.histograms)
            for label in settings['foreign']:
                histograms[label] = histograms['nominal']
            receipt = {'timing': result.timing, 'compilation': result.compilation, 'counts': result.counts,
                       'sums': result.sums, 'session': session.cache_info, 'event_loops': result.event_loops,
                       'authoring_mode': 'compiled-kernels' if args.compiled_kernels else 'python-numba',
                       'source_range': {k: settings[k] for k in ('sample', 'lfn', 'entry_start', 'entry_stop')},
                       'histogram_order': ['nominal', *(s['label'] for s in settings['active']), *settings['foreign']],
                       'histograms': histograms,
                       'peak_rss_kib': resource.getrusage(resource.RUSAGE_SELF).ru_maxrss}
            (folder / 'result.json').write_text(json.dumps(receipt, indent=2, allow_nan=False) + '\n')
            print(f'Finished Python MC graph {index} with {len(histograms)} slices', flush=True)


if __name__ == '__main__':
    main()
