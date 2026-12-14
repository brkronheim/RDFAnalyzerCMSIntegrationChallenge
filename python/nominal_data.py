#!/usr/bin/env python3
"""Qualify Python-authored IC data selection and reconstruction through Core Numba."""

import argparse
import hashlib
import json
from pathlib import Path
from time import perf_counter, process_time

import numpy as np
import rdfanalyzer
from numba import njit
from rdfanalysis import Analysis, AnalysisConfig, AnalysisSession

PROJECT = Path(__file__).resolve().parents[1]
KERNEL_SOURCE = hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
PHYSICS = json.loads((PROJECT / "config/physics.json").read_text())
CUTS = PHYSICS["selection"]
MU_PT = np.float32(CUTS["muon_pt_min"])
MU_ETA = np.float32(CUTS["muon_abs_eta_max"])
MU_ISO = CUTS["muon_mini_iso_id_min_exclusive"]
JET_PT = np.float32(CUTS["jet_pt_min"])
JET_ETA = np.float32(CUTS["jet_abs_eta_max"])
JET_ID = CUTS["jet_id_min_inclusive"]
BTAG = np.float32(CUTS["deepcsv_min"])
FAT_PT = np.float32(CUTS["fatjet_pt_min"])
FAT_TAG = np.float32(CUTS["fatjet_particle_net_min"])
MET = np.float32(CUTS["puppi_met_min"])
LEP_HT = np.float32(CUTS["leptonic_ht_min"])


def muon_index(pt, eta, tight, mini_iso):
    first = -1
    for index in range(len(pt)):
        if pt[index] > MU_PT and abs(eta[index]) < MU_ETA and tight[index] and mini_iso[index] > MU_ISO:
            if first >= 0:
                return -1
            first = index
    return first


def jet_index(pt, eta, jet_id, tag):
    first = -1
    count = 0
    tagged = False
    for index in range(len(pt)):
        if pt[index] > JET_PT and abs(eta[index]) < JET_ETA and jet_id[index] >= JET_ID:
            if first < 0:
                first = index
            count += 1
            tagged = tagged or tag[index] > BTAG
    return first if count >= 2 and tagged else -1


def fatjet_index(pt, tag):
    first = -1
    for index in range(len(pt)):
        if pt[index] > FAT_PT and tag[index] > FAT_TAG:
            if first >= 0:
                return -1
            first = index
    return first


def trigger_and_met(trigger, met):
    return trigger and met > MET


def selected(muon, jet, fatjet, muon_pt, met):
    return muon >= 0 and jet >= 0 and fatjet >= 0 and muon_pt[muon] + met > LEP_HT


@njit
def vector(pt, eta, phi, mass):
    px = pt * np.cos(phi)
    py = pt * np.sin(phi)
    pz = pt * np.sinh(eta)
    energy = np.sqrt(pt * pt + pz * pz + mass * mass)
    return px, py, pz, energy


def mass(muon, jet, fatjet, mu_pt, mu_eta, mu_phi, mu_mass, jet_pt, jet_eta, jet_phi, jet_mass,
         fat_pt, fat_eta, fat_phi, fat_mass, met, met_phi):
    a = vector(mu_pt[muon], mu_eta[muon], mu_phi[muon], mu_mass[muon])
    b = vector(fat_pt[fatjet], fat_eta[fatjet], fat_phi[fatjet], fat_mass[fatjet])
    c = vector(np.float64(jet_pt[jet]), jet_eta[jet], jet_phi[jet], jet_mass[jet])
    d = vector(met, np.float32(0), met_phi, np.float32(0))
    px = (a[0] + b[0]) + c[0] + d[0]
    py = (a[1] + b[1]) + c[1] + d[1]
    pz = (a[2] + b[2]) + c[2] + d[2]
    energy = (a[3] + b[3]) + c[3] + d[3]
    m2 = energy * energy - (px * px + py * py + pz * pz)
    return np.copysign(np.sqrt(np.abs(m2)), m2)


def lumi_mask(path):
    content = json.loads(path.read_text())
    intervals = sorted((int(run), lo, hi) for run, ranges in content.items() for lo, hi in ranges)
    runs = np.array([row[0] for row in intervals], dtype=np.uint32)
    low = np.array([row[1] for row in intervals], dtype=np.uint32)
    high = np.array([row[2] for row in intervals], dtype=np.uint32)

    def certified(run, lumi):
        index = np.searchsorted(runs, run)
        while index < len(runs) and runs[index] == run:
            if low[index] <= lumi <= high[index]:
                return True
            index += 1
        return False
    return certified


def build(analysis, start, stop, certified):
    def define(name, kernel, columns, result):
        analysis.define_numba(name, kernel, columns, return_type=result, nominal=True,
                              require_native=True, cache_version=KERNEL_SOURCE)

    analysis.filter("ic_range", f"rdfentry_ >= {start}ULL && rdfentry_ < {stop}ULL")
    analysis.count("input")
    define("ic_skim", trigger_and_met, ["HLT_Mu50", "PuppiMET_pt"], "bool")
    analysis.filter("ic_pass_skim", "ic_skim")
    analysis.count("skimmed")
    define("ic_good_lumi", certified, ["run", "luminosityBlock"], "bool")
    analysis.filter("ic_pass_lumi", "ic_good_lumi")

    # Expose vector<bool> through a contiguous value type for ROOT.Numba.
    analysis.define_nominal("ic_mu_tight", "ROOT::VecOps::RVec<int>(Muon_tightId.begin(), Muon_tightId.end())",
                            ["Muon_tightId"])
    analysis.define_nominal("ic_mu_mini_iso",
                            "ROOT::VecOps::RVec<int>(Muon_miniIsoId.begin(), Muon_miniIsoId.end())",
                            ["Muon_miniIsoId"])
    define("ic_mu", muon_index, ["Muon_pt", "Muon_eta", "ic_mu_tight", "ic_mu_mini_iso"], "int")
    define("ic_jet", jet_index, ["Jet_pt", "Jet_eta", "Jet_jetId", "Jet_btagDeepB"], "int")
    define("ic_fat", fatjet_index, ["FatJet_pt", "FatJet_particleNet_TvsQCD"], "int")
    define("ic_pass", selected, ["ic_mu", "ic_jet", "ic_fat", "Muon_pt", "PuppiMET_pt"], "bool")
    analysis.filter("ic_pass_channel", "ic_pass")
    analysis.count("selected")
    define("ic_mtt", mass, [
        "ic_mu", "ic_jet", "ic_fat", "Muon_pt", "Muon_eta", "Muon_phi", "Muon_mass",
        "Jet_pt", "Jet_eta", "Jet_phi", "Jet_mass", "FatJet_pt", "FatJet_eta", "FatJet_phi",
        "FatJet_mass", "PuppiMET_pt", "PuppiMET_phi",
    ], "double")
    analysis.define_nominal("ic_unit_weight", "1.0", [])
    axis = PHYSICS["mass_axis"]
    analysis.histogram("workshop_mtt", "ic_mtt", axis["bins"], axis["lower"], axis["upper"],
                       weight="ic_unit_weight")


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("manifest", type=Path)
    cli.add_argument("source", type=Path)
    cli.add_argument("output", type=Path)
    cli.add_argument("--sample", required=True)
    cli.add_argument("--entry-stop", type=int, required=True)
    cli.add_argument("--jobs", type=int, default=1, choices=(1, 2))
    args = cli.parse_args()
    row = json.loads(args.manifest.read_text())["samples"][args.sample]
    if not row["metadata"]["is_data"]:
        raise ValueError("This Python qualification targets the nominal data workload")
    lfn = row["lfns"][0]
    remote = "root://cmsxrootd.fnal.gov/" + lfn
    year = row["metadata"]["year"]
    certified = lumi_mask(args.source / "example_cms/corrections" / PHYSICS["data_lumi_mask"][year])
    args.output.mkdir(parents=True, exist_ok=False)
    report = {"scope": "nominal data", "sample": args.sample, "lfn": lfn, "jobs": []}
    with AnalysisSession(max_jobs=args.jobs, max_numba_signatures=16) as session:
        for job in range(args.jobs):
            first = args.entry_stop * job // args.jobs
            stop = args.entry_stop * (job + 1) // args.jobs
            folder = args.output / f"job-{job}"
            folder.mkdir()
            config = AnalysisConfig(files=[remote], output=str(folder / "unused.root"), skim=False,
                                    threads=1, systematics=False, strict_systematics=True,
                                    options={"batch": "true", "rootInputBackend": "root",
                                             "treeCacheEnabled": "false", "treeCacheStats": "false",
                                             "metaFile": str(folder / "metadata.root")})
            if args.jobs == 1:
                start, cpu = perf_counter(), process_time()
                analysis = Analysis(config)
                build(analysis, first, stop, certified)
                ready = perf_counter()
                analysis.run()
                elapsed = {"setup_s": ready - start, "execute_s": perf_counter() - ready,
                           "process_cpu_s": process_time() - cpu}
                outputs, counts, loops = analysis.histograms, analysis.counts, analysis.native.event_loops
                bridges = analysis.numba_bridges
            else:
                result = session.run(config, build, first, stop, certified)
                elapsed, outputs, counts, loops = result.timing, result.histograms, result.counts, result.event_loops
                bridges = []
            if counts["input"] != stop - first or loops != 1:
                raise RuntimeError("Incomplete source-range processing")
            report["jobs"].append({
                "entry_start": first, "entry_stop": stop, "counts": counts, "event_loops": loops,
                "timings": elapsed, "histograms": outputs, "numba_bridges": bridges,
                "session": session.cache_info if args.jobs > 1 else {},
            })
    report["installed_binding_name"] = Path(rdfanalyzer.__file__).name
    (args.output / "result.json").write_text(json.dumps(report, indent=2, allow_nan=False) + "\n")


if __name__ == "__main__":
    main()
