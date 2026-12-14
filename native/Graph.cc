#include "Graph.h"

#include <stdexcept>

namespace ic {

Inputs prepareInputs(Node source, const Settings &settings) {
  const auto cuts = settings.selection;
  Node range = source;
  if (settings.wholeFile) {
    if (settings.start != 0) throw std::invalid_argument("A whole-file source must start at entry zero");
  } else if (ROOT::IsImplicitMTEnabled()) {
    range = source.Filter(
        [first = settings.start, last = settings.stop](ULong64_t entry) {
          return first <= entry && entry < last;
        }, {"rdfentry_"}, "source range");
  } else {
    range = source.Range(settings.start, settings.stop);
  }
  if (settings.data) {
    range = range.Define("ic_generator", [] { return 0.0; })
                 .Define("ic_gen_norm", [] { return 1.0; });
  } else {
    range = range.Define("ic_generator", [](float value) { return double(value); }, {"genWeight"})
        .Define("ic_gen_norm", [scale = float(settings.normalization)](float value) {
          return double(value * scale / std::abs(value));
        }, {"genWeight"});
  }
  auto skim = range.Filter([cuts](bool mu50, float met) { return cuts.skim(mu50, met); },
                           {"HLT_Mu50", "PuppiMET_pt"}, "trigger and MET skim");
  Node fixed = skim
      .Define("ic_muons", [cuts](const FloatArray &pt, const FloatArray &eta,
                               const BoolArray &tight, const ByteArray &miniIso) {
        return cuts.muons(pt, eta, tight, miniIso);
      }, {"Muon_pt", "Muon_eta", "Muon_tightId", "Muon_miniIsoId"})
      .Define("ic_fatjets", [cuts](const FloatArray &pt, const FloatArray &tag) {
        return cuts.fatJets(pt, tag);
      }, {"FatJet_pt", "FatJet_particleNet_TvsQCD"})
      .Filter([cuts](const IndexArray &muons, const IndexArray &fatJets,
                     const FloatArray &muonPt, float met) {
        return cuts.fixedSelection(muons, fatJets, muonPt, met);
      }, {"ic_muons", "ic_fatjets", "Muon_pt", "PuppiMET_pt"}, "shift-invariant channel selection");
  if (settings.data) {
    auto mask = std::make_shared<const LumiMask>(settings.lumiMask);
    fixed = fixed.Filter([mask](unsigned run, unsigned lumi) { return mask->accepts(run, lumi); },
                         {"run", "luminosityBlock"}, "certified luminosity");
  }
  return {range, skim, fixed, range.Count(), skim.Count(), range.Sum<double>("ic_generator")};
}

ROOT::RDF::TH1DModel model(const Settings &settings, const std::string &label) {
  return {label.c_str(), "CMS_WORKSHOP/workshop_mtt", settings.bins,
          settings.lowEdge, settings.highEdge};
}

Node nominalFactors(Node node, const std::shared_ptr<const Calibrations> &calibrations) {
  if (!calibrations) {
    return node.Define("ic_jet_pt", [](const FloatArray &pt) { return DoubleArray(pt.begin(), pt.end()); },
                       {"Jet_pt"});
  }
  node = node.Define("ic_jet_pt", [calibrations](const FloatArray &area, const FloatArray &eta,
                                               const FloatArray &pt, float rho) {
    return calibrations->jetPt(area, eta, pt, rho);
  }, {"Jet_area", "Jet_eta", "Jet_pt", "fixedGridRhoFastjetAll"});
  node = node.Define("ic_pileup", pileupFactor(calibrations, "nominal"), {"Pileup_nTrueInt"});
  for (const std::string factor : {"muon_id_sf", "muon_iso_sf", "muon_trigger_sf"})
    node = node.Define("ic_" + factor, muonFactor(calibrations, factor, "nominal"),
                       {"ic_muons", "Muon_eta", "Muon_pt"});
  return node;
}

Results bareGraph(Node base, const Settings &settings,
                  const std::shared_ptr<const Calibrations> &calibrations) {
  auto addGeometry = [&](Node node, const std::string &pt, const std::string &jets,
                         const std::string &observable) {
    node = node.Define(jets, selectedJets(settings.selection), {pt, "Jet_eta", "Jet_jetId"})
        .Filter(passesJets(settings.selection), {jets, "Jet_btagDeepB"}, "selected jets");
    auto inputs = massInputs;
    inputs[1] = jets;
    inputs[7] = pt;
    return node.Define(observable, settings.binary64Mass ? massBinary64 : mass, inputs);
  };
  auto nominal = addGeometry(base, "ic_jet_pt", "ic_jets", "ic_mass");
  if (calibrations)
    nominal = nominal.Define("ic_btag", btagFactor(calibrations, "central"), btagInputs);
  Results result;
  const auto addHistogram = [&](Node node, const std::string &label, const std::string &observable,
                                const std::vector<std::string> &factors,
                                const std::string &jets, const std::string &pt) {
    const auto weightColumn = calibrations ? "ic_weight_" + label : "ic_gen_norm";
    if (calibrations) node = node.Define(weightColumn, weight, factors);
    result.labels.push_back(label);
    result.histograms.push_back(node.Histo1D<double, double>(
        model(settings, label), observable, weightColumn));
    if (settings.audits(label)) {
      result.auditLabels.push_back(label);
      result.audits.push_back(bookAudit(node, label, jets, pt, observable, weightColumn, factors,
                                        bool(calibrations)));
    }
    result.columns = std::max(result.columns, node.GetDefinedColumnNames().size());
  };
  addHistogram(nominal, "nominal", "ic_mass", weightInputs, "ic_jets", "ic_jet_pt");
  for (const auto &variation : settings.active) {
    const auto &label = variation.label;
    const auto physical = "ic_var_" + label;
    auto factors = weightInputs;
    if (!variation.jecSource.empty()) {
      const auto jets = physical + "_jets", observable = physical + "_mass";
      auto node = base.Define(physical, shiftedJets(calibrations, variation), {"ic_jet_pt", "Jet_eta"});
      node = addGeometry(node, physical, jets, observable);
      auto inputs = btagInputs;
      inputs[0] = jets;
      inputs[1] = physical;
      node = node.Define(physical + "_btag",
                         btagFactor(calibrations, variation.linkedBTag.empty() ? "central" : variation.linkedBTag),
                         inputs);
      factors[5] = physical + "_btag";
      addHistogram(node, label, observable, factors, jets, physical);
    } else if (variation.correction == "btag") {
      factors[5] = physical;
      addHistogram(nominal.Define(physical, btagFactor(calibrations, variation.evaluator), btagInputs),
                   label, "ic_mass", factors, "ic_jets", "ic_jet_pt");
    } else if (variation.correction.rfind("pileup_", 0) == 0) {
      factors[1] = physical;
      addHistogram(nominal.Define(physical, pileupFactor(calibrations, variation.evaluator), {"Pileup_nTrueInt"}),
                   label, "ic_mass", factors, "ic_jets", "ic_jet_pt");
    } else {
      const auto affected = std::find(factors.begin(), factors.end(), "ic_" + variation.correction);
      if (affected == factors.end()) throw std::invalid_argument("Unknown variation " + label);
      *affected = physical;
      addHistogram(nominal.Define(physical, muonFactor(calibrations, variation.correction, variation.evaluator),
                                 {"ic_muons", "Muon_eta", "Muon_pt"}),
                   label, "ic_mass", factors, "ic_jets", "ic_jet_pt");
    }
  }
  return result;
}

} // namespace ic
