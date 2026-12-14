#pragma once

#include <ROOT/RVec.hxx>
#include <boost/property_tree/ptree.hpp>
#include <correction.h>

#include <algorithm>
#include <array>
#include <atomic>
#include <cmath>
#include <map>
#include <memory>
#include <string>
#include <vector>

namespace ic {

using FloatArray = ROOT::VecOps::RVec<float>;
using DoubleArray = ROOT::VecOps::RVec<double>;
using IntArray = ROOT::VecOps::RVec<int>;
using BoolArray = ROOT::VecOps::RVec<bool>;
using ByteArray = ROOT::VecOps::RVec<unsigned char>;
using IndexArray = std::vector<unsigned int>;
using Tree = boost::property_tree::ptree;

struct Selection {
  float metMin, muonPtMin, muonAbsEtaMax;
  int muonMiniIsoMin;
  bool muonTightId;
  unsigned muonCount;
  float jetPtMin, jetAbsEtaMax;
  int jetIdMin;
  unsigned jetCountMin;
  float deepCSVMin, leptonicHtMin, fatJetPtMin, fatJetTagMin;
  unsigned fatJetCount;

  explicit Selection(const Tree &tree);
  bool skim(bool mu50, float met) const;
  IndexArray muons(const FloatArray &pt, const FloatArray &eta, const BoolArray &tight,
                   const ByteArray &miniIso) const;
  IndexArray fatJets(const FloatArray &pt, const FloatArray &tag) const;
  bool fixedSelection(const IndexArray &muons, const IndexArray &fatJets,
                      const FloatArray &muonPt, float met) const;
  IndexArray jets(const DoubleArray &pt, const FloatArray &eta, const IntArray &id) const;
  bool jetSelection(const IndexArray &jets, const FloatArray &tag) const;
};

class LumiMask {
public:
  explicit LumiMask(const std::string &path);
  bool accepts(unsigned run, unsigned lumi) const;
private:
  std::map<unsigned, std::vector<std::pair<unsigned, unsigned>>> intervals_;
};

struct Variation {
  std::string label;
  std::string correction;
  std::string jecSource;
  std::string evaluator;
  std::string linkedBTag;
  int sign = 0;
};

struct Settings {
  std::string source, sample, process, lfn, era, campaign, workload;
  std::string jec, pileup, muon, btag, lumiMask;
  unsigned long long start, stop;
  double normalization;
  bool data, corrections, auditEvents, wholeFile, profileGraph, binary64Mass;
  int bins;
  double lowEdge, highEdge;
  Selection selection;
  std::vector<Variation> active;
  std::vector<std::string> foreign, auditVariations;

  explicit Settings(const Tree &tree);
  bool audits(const std::string &label) const;
};

class Calibrations {
public:
  explicit Calibrations(const Settings &settings);

  DoubleArray jetPt(const FloatArray &area, const FloatArray &eta, const FloatArray &pt,
                    float rho) const;
  DoubleArray shiftedJetPt(const DoubleArray &pt, const FloatArray &eta,
                           const std::string &source, int sign) const;
  double pileup(float interactions, const std::string &state) const;
  double muon(const std::string &factor, const IndexArray &indices, const FloatArray &eta,
              const FloatArray &pt, const std::string &state) const;
  std::map<std::string, unsigned long long> evaluationCounts() const;
  double btag(const IndexArray &indices, const DoubleArray &pt, const FloatArray &eta,
              const FloatArray &disc, const IntArray &flavor, const std::string &state) const;
private:
  enum Counter { NominalJEC, ShiftedJEC, Pileup, Muon, BTag, CounterCount };
  void increment(Counter counter, unsigned long long value) const;
  bool profile_;
  mutable std::array<std::atomic<unsigned long long>, CounterCount> evaluations_{};
  std::string campaign_;
  std::unique_ptr<correction::CorrectionSet> jec_, pileup_, muon_, btag_;
  correction::Correction::Ref l1_, l2_, pileupValue_, btagValue_;
  std::map<std::string, correction::Correction::Ref> muonValues_, jesValues_;
};

double mass(const IndexArray &muon, const IndexArray &jet, const IndexArray &fatJet,
            const FloatArray &muonPt, const FloatArray &muonEta, const FloatArray &muonPhi,
            const FloatArray &muonMass, const DoubleArray &jetPt, const FloatArray &jetEta,
            const FloatArray &jetPhi, const FloatArray &jetMass, const FloatArray &fatJetPt,
            const FloatArray &fatJetEta, const FloatArray &fatJetPhi, const FloatArray &fatJetMass,
            float metPt, float metPhi);
double massBinary64(const IndexArray &muon, const IndexArray &jet, const IndexArray &fatJet,
            const FloatArray &muonPt, const FloatArray &muonEta, const FloatArray &muonPhi,
            const FloatArray &muonMass, const DoubleArray &jetPt, const FloatArray &jetEta,
            const FloatArray &jetPhi, const FloatArray &jetMass, const FloatArray &fatJetPt,
            const FloatArray &fatJetEta, const FloatArray &fatJetPhi, const FloatArray &fatJetMass,
            float metPt, float metPhi);

} // namespace ic
