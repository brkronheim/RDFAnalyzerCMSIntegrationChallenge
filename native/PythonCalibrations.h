#pragma once

#include <ROOT/RVec.hxx>
#include <memory>
#include <string>

namespace ic {

class PythonCalibrations {
public:
  explicit PythonCalibrations(const std::string &jsonPath);
  ~PythonCalibrations();

  ROOT::RVecD nominalPt(const ROOT::RVecF &area, const ROOT::RVecF &eta,
                        const ROOT::RVecF &pt, float rho) const;
  ROOT::RVecD variedPt(const ROOT::RVecD &pt, const ROOT::RVecF &eta,
                       const std::string &source, int sign) const;
  double pileup(float interactions, const std::string &state) const;
  double muon(const std::string &name, int index, const ROOT::RVecF &eta,
              const ROOT::RVecF &pt, const std::string &state) const;
  double btag(const ROOT::RVecI &indices, const ROOT::RVecD &pt, const ROOT::RVecF &eta,
              const ROOT::RVecF &disc, const ROOT::RVecI &flavor, const std::string &state) const;
  bool triggerAndMet(bool trigger, float met) const;
  int muonIndex(const ROOT::RVecF &pt, const ROOT::RVecF &eta, const ROOT::RVecB &tight,
                const ROOT::RVec<unsigned char> &iso) const;
  int fatJetIndex(const ROOT::RVecF &pt, const ROOT::RVecF &tag) const;
  bool fixedSelection(int muon, int fatjet, const ROOT::RVecF &pt, float met) const;
  ROOT::RVecI jetIndices(const ROOT::RVecD &pt, const ROOT::RVecF &eta, const ROOT::RVecI &id) const;
  bool jetSelection(const ROOT::RVecI &jets, const ROOT::RVecF &tag) const;
  double reconstructedMass(int muon, const ROOT::RVecI &jets, int fatJet,
                           const ROOT::RVecF &muonPt, const ROOT::RVecF &muonEta,
                           const ROOT::RVecF &muonPhi, const ROOT::RVecF &muonMass,
                           const ROOT::RVecD &jetPt, const ROOT::RVecF &jetEta,
                           const ROOT::RVecF &jetPhi, const ROOT::RVecF &jetMass,
                           const ROOT::RVecF &fatPt, const ROOT::RVecF &fatEta,
                           const ROOT::RVecF &fatPhi, const ROOT::RVecF &fatMass,
                           float metPt, float metPhi) const;
private:
  class Impl;
  std::unique_ptr<const Impl> impl_;
};

} // namespace ic
