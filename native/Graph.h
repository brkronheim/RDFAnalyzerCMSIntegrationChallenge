#pragma once

#include "Physics.h"
#include <ROOT/RDataFrame.hxx>
#include <TH1D.h>
#include <array>
#include <filesystem>

namespace ic {

using Node = ROOT::RDF::RNode;
using Histogram = ROOT::RDF::RResultPtr<TH1D>;
using Count = ROOT::RDF::RResultPtr<ULong64_t>;

struct Inputs {
  Node range, skim, fixed;
  Count entries, skimmed;
  ROOT::RDF::RResultPtr<double> generatorSum;
};

struct AuditRow {
  unsigned run, lumi;
  unsigned long long event, entry;
  IndexArray muons, jets, fatJets;
  std::vector<double> selectedJetPt;
  std::array<double, 6> factors;
  double mass, weight;
};

using AuditAction = ROOT::RDF::RResultPtr<std::vector<AuditRow>>;

AuditAction bookAudit(Node selected, const std::string &label, const std::string &jets,
                      const std::string &jetPt, const std::string &mass, const std::string &weight,
                      const std::vector<std::string> &factors, bool calibrated);
void saveAudits(const std::vector<std::string> &labels, std::vector<AuditAction> &audits,
                const std::filesystem::path &path);

struct Results {
  std::vector<std::string> labels;
  std::vector<Histogram> histograms;
  std::vector<std::string> auditLabels;
  std::vector<AuditAction> audits;
  std::size_t columns = 0;
};

inline const std::vector<std::string> massInputs{
    "ic_muons", "ic_jets", "ic_fatjets", "Muon_pt", "Muon_eta", "Muon_phi", "Muon_mass",
    "ic_jet_pt", "Jet_eta", "Jet_phi", "Jet_mass", "FatJet_pt", "FatJet_eta", "FatJet_phi",
    "FatJet_mass", "PuppiMET_pt", "PuppiMET_phi"};
inline const std::vector<std::string> jetInputs{"ic_jet_pt", "Jet_eta", "Jet_jetId"};
inline const std::vector<std::string> btagInputs{
    "ic_jets", "ic_jet_pt", "Jet_eta", "Jet_btagDeepB", "Jet_hadronFlavour"};
inline const std::vector<std::string> weightInputs{
    "ic_gen_norm", "ic_pileup", "ic_muon_id_sf", "ic_muon_iso_sf", "ic_muon_trigger_sf", "ic_btag"};

Inputs prepareInputs(Node source, const Settings &settings);
ROOT::RDF::TH1DModel model(const Settings &settings, const std::string &label);
Node nominalFactors(Node node, const std::shared_ptr<const Calibrations> &calibrations);
Results bareGraph(Node base, const Settings &settings, const std::shared_ptr<const Calibrations> &calibrations);

inline double weight(double gen, double pileup, double id, double iso, double trigger, double btag) {
  return gen * pileup * id * iso * trigger * btag;
}
inline auto pileupFactor(std::shared_ptr<const Calibrations> c, std::string state) {
  return [c, state = std::move(state)](float interactions) { return c->pileup(interactions, state); };
}
inline auto muonFactor(std::shared_ptr<const Calibrations> c, std::string factor, std::string state) {
  return [c, factor = std::move(factor), state = std::move(state)](
      const IndexArray &indices, const FloatArray &eta, const FloatArray &pt) {
    return c->muon(factor, indices, eta, pt, state);
  };
}
inline auto btagFactor(std::shared_ptr<const Calibrations> c, std::string state) {
  return [c, state = std::move(state)](
      const IndexArray &indices, const DoubleArray &pt, const FloatArray &eta,
      const FloatArray &disc, const IntArray &flavor) {
    return c->btag(indices, pt, eta, disc, flavor, state);
  };
}
inline auto shiftedJets(std::shared_ptr<const Calibrations> c, const Variation &variation) {
  return [c, source = variation.jecSource, sign = variation.sign](
      const DoubleArray &pt, const FloatArray &eta) {
    return c->shiftedJetPt(pt, eta, source, sign);
  };
}
inline auto selectedJets(Selection selection) {
  return [selection](const DoubleArray &pt, const FloatArray &eta, const IntArray &id) {
    return selection.jets(pt, eta, id);
  };
}
inline auto passesJets(Selection selection) {
  return [selection](const IndexArray &jets, const FloatArray &tag) {
    return selection.jetSelection(jets, tag);
  };
}

} // namespace ic
