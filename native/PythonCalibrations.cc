#include "PythonCalibrations.h"
#include "Physics.h"

#include <boost/property_tree/json_parser.hpp>

namespace ic {
namespace {

Settings readSettings(const std::string &path) {
  Tree tree;
  boost::property_tree::read_json(path, tree);
  return Settings(tree);
}

} // namespace

class PythonCalibrations::Impl {
public:
  explicit Impl(const std::string &path) : Impl(readSettings(path)) {}
  explicit Impl(const Settings &settings) : cuts(settings.selection), payloads(settings) {}
  Selection cuts;
  Calibrations payloads;
};

PythonCalibrations::PythonCalibrations(const std::string &path) : impl_(std::make_unique<Impl>(path)) {}
PythonCalibrations::~PythonCalibrations() = default;

ROOT::RVecD PythonCalibrations::nominalPt(const ROOT::RVecF &area, const ROOT::RVecF &eta,
                                           const ROOT::RVecF &pt, float rho) const {
  return impl_->payloads.jetPt(area, eta, pt, rho);
}

ROOT::RVecD PythonCalibrations::variedPt(const ROOT::RVecD &pt, const ROOT::RVecF &eta,
                                          const std::string &source, int sign) const {
  return impl_->payloads.shiftedJetPt(pt, eta, source, sign);
}

double PythonCalibrations::pileup(float interactions, const std::string &state) const {
  return impl_->payloads.pileup(interactions, state);
}

double PythonCalibrations::muon(const std::string &name, int index, const ROOT::RVecF &eta,
                                 const ROOT::RVecF &pt, const std::string &state) const {
  return impl_->payloads.muon(name, IndexArray{static_cast<unsigned>(index)}, eta, pt, state);
}

double PythonCalibrations::btag(const ROOT::RVecI &indices, const ROOT::RVecD &pt, const ROOT::RVecF &eta,
                                 const ROOT::RVecF &disc, const ROOT::RVecI &flavor,
                                 const std::string &state) const {
  return impl_->payloads.btag(IndexArray(indices.begin(), indices.end()), pt, eta, disc, flavor, state);
}

bool PythonCalibrations::triggerAndMet(bool trigger, float met) const {
  return impl_->cuts.skim(trigger, met);
}

int PythonCalibrations::muonIndex(const ROOT::RVecF &pt, const ROOT::RVecF &eta, const ROOT::RVecB &tight,
                                   const ROOT::RVec<unsigned char> &iso) const {
  const auto indices = impl_->cuts.muons(pt, eta, tight, iso);
  return indices.size() == 1 ? static_cast<int>(indices.front()) : -1;
}

int PythonCalibrations::fatJetIndex(const ROOT::RVecF &pt, const ROOT::RVecF &tag) const {
  const auto indices = impl_->cuts.fatJets(pt, tag);
  return indices.size() == 1 ? static_cast<int>(indices.front()) : -1;
}

bool PythonCalibrations::fixedSelection(int muon, int fatjet, const ROOT::RVecF &pt, float met) const {
  if (muon < 0 || fatjet < 0) return false;
  return impl_->cuts.fixedSelection(IndexArray{static_cast<unsigned>(muon)},
                                    IndexArray{static_cast<unsigned>(fatjet)}, pt, met);
}

ROOT::RVecI PythonCalibrations::jetIndices(const ROOT::RVecD &pt, const ROOT::RVecF &eta,
                                         const ROOT::RVecI &id) const {
  const auto indices = impl_->cuts.jets(pt, eta, id);
  return ROOT::RVecI(indices.begin(), indices.end());
}

bool PythonCalibrations::jetSelection(const ROOT::RVecI &jets, const ROOT::RVecF &tag) const {
  return impl_->cuts.jetSelection(IndexArray(jets.begin(), jets.end()), tag);
}

double PythonCalibrations::reconstructedMass(int muon, const ROOT::RVecI &jets, int fatJet,
                                             const ROOT::RVecF &muonPt, const ROOT::RVecF &muonEta,
                                             const ROOT::RVecF &muonPhi, const ROOT::RVecF &muonMass,
                                             const ROOT::RVecD &jetPt, const ROOT::RVecF &jetEta,
                                             const ROOT::RVecF &jetPhi, const ROOT::RVecF &jetMass,
                                             const ROOT::RVecF &fatPt, const ROOT::RVecF &fatEta,
                                             const ROOT::RVecF &fatPhi, const ROOT::RVecF &fatMass,
                                             float metPt, float metPhi) const {
  return massBinary64(IndexArray{static_cast<unsigned>(muon)}, IndexArray(jets.begin(), jets.end()),
                      IndexArray{static_cast<unsigned>(fatJet)}, muonPt, muonEta, muonPhi, muonMass,
                      jetPt, jetEta, jetPhi, jetMass, fatPt, fatEta, fatPhi, fatMass, metPt, metPhi);
}

} // namespace ic
