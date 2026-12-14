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
private:
  class Impl;
  std::unique_ptr<const Impl> impl_;
};

} // namespace ic
