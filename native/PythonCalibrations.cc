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
  explicit Impl(const std::string &path) : payloads(readSettings(path)) {}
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

} // namespace ic
