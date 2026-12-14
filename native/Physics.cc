#include "Physics.h"

#include <boost/property_tree/json_parser.hpp>
#include <stdexcept>

namespace ic {

Selection::Selection(const Tree &tree)
    : metMin(tree.get<float>("puppi_met_min")), muonPtMin(tree.get<float>("muon_pt_min")),
      muonAbsEtaMax(tree.get<float>("muon_abs_eta_max")),
      muonMiniIsoMin(tree.get<int>("muon_mini_iso_id_min_exclusive")),
      muonTightId(tree.get<bool>("muon_tight_id")), muonCount(tree.get<unsigned>("muon_count")),
      jetPtMin(tree.get<float>("jet_pt_min")), jetAbsEtaMax(tree.get<float>("jet_abs_eta_max")),
      jetIdMin(tree.get<int>("jet_id_min_inclusive")), jetCountMin(tree.get<unsigned>("jet_count_min")),
      deepCSVMin(tree.get<float>("deepcsv_min")), leptonicHtMin(tree.get<float>("leptonic_ht_min")),
      fatJetPtMin(tree.get<float>("fatjet_pt_min")),
      fatJetTagMin(tree.get<float>("fatjet_particle_net_min")), fatJetCount(tree.get<unsigned>("fatjet_count")) {}

bool Selection::skim(bool mu50, float met) const { return mu50 && met > metMin; }

IndexArray Selection::muons(const FloatArray &pt, const FloatArray &eta, const BoolArray &tight,
                            const ByteArray &miniIso) const {
  IndexArray result;
  for (unsigned i = 0; i < pt.size(); ++i)
    if (pt[i] > muonPtMin && std::abs(eta[i]) < muonAbsEtaMax && tight[i] == muonTightId &&
        miniIso[i] > muonMiniIsoMin)
      result.push_back(i);
  return result;
}

IndexArray Selection::fatJets(const FloatArray &pt, const FloatArray &tag) const {
  IndexArray result;
  for (unsigned i = 0; i < pt.size(); ++i)
    if (pt[i] > fatJetPtMin && tag[i] > fatJetTagMin) result.push_back(i);
  return result;
}

bool Selection::fixedSelection(const IndexArray &mu, const IndexArray &fat,
                               const FloatArray &muPt, float met) const {
  return mu.size() == muonCount && fat.size() == fatJetCount &&
      muPt[mu.front()] + met > leptonicHtMin;
}

IndexArray Selection::jets(const DoubleArray &pt, const FloatArray &eta, const IntArray &id) const {
  IndexArray result;
  for (unsigned i = 0; i < pt.size(); ++i)
    if (id[i] >= jetIdMin && std::abs(eta[i]) < jetAbsEtaMax && pt[i] > jetPtMin)
      result.push_back(i);
  return result;
}

bool Selection::jetSelection(const IndexArray &jets, const FloatArray &tag) const {
  return jets.size() >= jetCountMin &&
      std::any_of(jets.begin(), jets.end(), [&](unsigned i) { return tag[i] > deepCSVMin; });
}

LumiMask::LumiMask(const std::string &path) {
  Tree tree;
  boost::property_tree::read_json(path, tree);
  for (const auto &[run, ranges] : tree) {
    auto &intervals = intervals_[std::stoul(run)];
    for (const auto &[unused, range] : ranges) {
      auto first = range.begin();
      auto second = std::next(first);
      intervals.emplace_back(first->second.get_value<unsigned>(), second->second.get_value<unsigned>());
    }
  }
}

bool LumiMask::accepts(unsigned run, unsigned lumi) const {
  const auto found = intervals_.find(run);
  if (found == intervals_.end()) return false;
  return std::any_of(found->second.begin(), found->second.end(), [&](const auto &range) {
    return range.first <= lumi && lumi <= range.second;
  });
}

Settings::Settings(const Tree &tree)
    : source(tree.get<std::string>("source")), sample(tree.get<std::string>("sample")),
      process(tree.get<std::string>("process")), lfn(tree.get<std::string>("lfn")),
      era(tree.get<std::string>("era")), campaign(tree.get<std::string>("campaign")),
      workload(tree.get<std::string>("workload")), jec(tree.get<std::string>("jec")),
      pileup(tree.get<std::string>("pileup")), muon(tree.get<std::string>("muon")),
      btag(tree.get<std::string>("btag")), lumiMask(tree.get<std::string>("lumi_mask")),
      start(tree.get<unsigned long long>("entry_start")), stop(tree.get<unsigned long long>("entry_stop")),
      normalization(tree.get<double>("normalization")), data(tree.get<bool>("data")),
      corrections(tree.get<bool>("corrections")), auditEvents(tree.get<bool>("audit_events", false)),
      wholeFile(tree.get<bool>("whole_file", false)),
      profileGraph(tree.get<bool>("profile_graph", false)),
      binary64Mass(tree.get<std::string>("mass_contract", "legacy") == "binary64"),
      bins(tree.get<int>("mass_axis.bins")),
      lowEdge(tree.get<double>("mass_axis.lower")), highEdge(tree.get<double>("mass_axis.upper")),
      selection(tree.get_child("selection")) {
  if (stop <= start || bins < 1 || lowEdge >= highEdge || selection.muonCount != 1 ||
      selection.fatJetCount != 1 || selection.jetCountMin < 1)
    throw std::invalid_argument("Invalid source range, histogram axis, or IC multiplicity");
  for (const auto &[unused, varied] : tree.get_child("active"))
    active.push_back({varied.get<std::string>("label"), varied.get<std::string>("correction"),
                      varied.get<std::string>("jec_source", ""), varied.get<std::string>("evaluator", ""),
                      varied.get<std::string>("linked_btag", ""), varied.get<int>("sign", 0)});
  for (const auto &[unused, state] : tree.get_child("foreign"))
    foreign.push_back(state.get_value<std::string>());
  if (const auto requested = tree.get_child_optional("audit_variations")) {
    for (const auto &[unused, state] : *requested) {
      const auto label = state.get_value<std::string>();
      if (label != "nominal" && std::none_of(active.begin(), active.end(), [&](const auto &variation) {
            return variation.label == label;
          })) throw std::invalid_argument("Unknown selected-event audit variation " + label);
      auditVariations.push_back(label);
    }
  }
}

bool Settings::audits(const std::string &label) const {
  return auditEvents && (auditVariations.empty() ||
      std::find(auditVariations.begin(), auditVariations.end(), label) != auditVariations.end());
}

Calibrations::Calibrations(const Settings &settings)
    : profile_(settings.profileGraph), campaign_(settings.campaign),
      jec_(correction::CorrectionSet::from_file(settings.jec)),
      pileup_(correction::CorrectionSet::from_file(settings.pileup)),
      muon_(correction::CorrectionSet::from_file(settings.muon)),
      btag_(correction::CorrectionSet::from_file(settings.btag)) {
  l1_ = jec_->at(campaign_ + "_L1FastJet_AK4PFchs");
  l2_ = jec_->at(campaign_ + "_L2Relative_AK4PFchs");
  const auto year = settings.era.substr(2, 2);
  pileupValue_ = pileup_->at("Collisions" + year + "_UltraLegacy_goldenJSON");
  btagValue_ = btag_->at("deepJet_shape");
  muonValues_.emplace("muon_id_sf", muon_->at("NUM_MediumID_DEN_TrackerMuons"));
  muonValues_.emplace("muon_iso_sf", muon_->at("NUM_TightRelIso_DEN_MediumID"));
  const std::string trigger = year == "16" ? "NUM_Mu50_or_TkMu50" : "NUM_Mu50_or_OldMu100_or_TkMu100";
  muonValues_.emplace("muon_trigger_sf",
      muon_->at(trigger + "_DEN_CutBasedIdGlobalHighPt_and_TkIsoLoose"));
  for (const auto &variation : settings.active)
    if (!variation.jecSource.empty())
      jesValues_.emplace(variation.jecSource,
                         jec_->at(campaign_ + "_" + variation.jecSource + "_AK4PFchs"));
}

DoubleArray Calibrations::jetPt(const FloatArray &area, const FloatArray &eta, const FloatArray &pt,
                                float rho) const {
  DoubleArray result;
  result.reserve(pt.size());
  for (std::size_t i = 0; i < pt.size(); ++i) {
    const double l1 = l1_->evaluate({double(area[i]), double(eta[i]), double(pt[i]), double(rho)});
    const double l2 = l2_->evaluate({double(eta[i]), pt[i] * l1});
    result.push_back(pt[i] * (l1 * l2));
  }
  increment(NominalJEC, pt.size() * 2);
  return result;
}

DoubleArray Calibrations::shiftedJetPt(const DoubleArray &pt, const FloatArray &eta,
                                      const std::string &source, int sign) const {
  const auto &evaluator = jesValues_.at(source);
  DoubleArray result;
  result.reserve(pt.size());
  for (std::size_t i = 0; i < pt.size(); ++i) {
    const double delta = evaluator->evaluate({double(eta[i]), pt[i]});
    result.push_back(pt[i] * (1.0 + sign * delta));
  }
  increment(ShiftedJEC, pt.size());
  return result;
}

void Calibrations::increment(Counter counter, unsigned long long value) const {
  if (profile_) evaluations_[counter].fetch_add(value, std::memory_order_relaxed);
}

std::map<std::string, unsigned long long> Calibrations::evaluationCounts() const {
  return {{"jec_nominal", evaluations_[NominalJEC].load()},
          {"jec_shift", evaluations_[ShiftedJEC].load()},
          {"pileup", evaluations_[Pileup].load()}, {"muon", evaluations_[Muon].load()},
          {"btag", evaluations_[BTag].load()}};
}

double Calibrations::pileup(float interactions, const std::string &state) const {
  increment(Pileup, 1);
  return pileupValue_->evaluate({double(interactions), state});
}

double Calibrations::muon(const std::string &factor, const IndexArray &indices,
                          const FloatArray &eta, const FloatArray &pt, const std::string &state) const {
  const auto index = indices.front();
  increment(Muon, 1);
  return muonValues_.at(factor)->evaluate({double(std::abs(eta[index])), double(pt[index]), state});
}

double Calibrations::btag(const IndexArray &indices, const DoubleArray &pt, const FloatArray &eta,
                          const FloatArray &disc, const IntArray &flavor, const std::string &state) const {
  const bool central = state == "central";
  const bool charm = state.find("cferr") != std::string::npos;
  double result = 1.0;
  unsigned count = 0;
  for (unsigned i : indices) {
    if (!(pt[i] > 30.0 && std::abs(eta[i]) < 2.5 && disc[i] > 0.0)) continue;
    if (!central && charm != (flavor[i] == 4)) continue;
    ++count;
    result *= btagValue_->evaluate({state, flavor[i], double(std::abs(eta[i])), pt[i], double(disc[i])});
  }
  increment(BTag, count);
  return result;
}

namespace {
template <typename T>
struct P4 {
  T px, py, pz, energy;
};

template <typename T>
P4<T> vector(T pt, float eta, float phi, float mass) {
  const T px = pt * std::cos(phi);
  const T py = pt * std::sin(phi);
  const T pz = pt * std::sinh(eta);
  const T p2 = pt * pt + pz * pz;
  return {px, py, pz, std::sqrt(p2 + T(mass * mass))};
}
} // namespace

double mass(const IndexArray &muon, const IndexArray &jet, const IndexArray &fatJet,
            const FloatArray &muonPt, const FloatArray &muonEta, const FloatArray &muonPhi,
            const FloatArray &muonMass, const DoubleArray &jetPt, const FloatArray &jetEta,
            const FloatArray &jetPhi, const FloatArray &jetMass, const FloatArray &fatJetPt,
            const FloatArray &fatJetEta, const FloatArray &fatJetPhi, const FloatArray &fatJetMass,
            float metPt, float metPhi) {
  const auto m = muon.front(), f = fatJet.front(), j = jet.front();
  const auto a = vector(muonPt[m], muonEta[m], muonPhi[m], muonMass[m]);
  const auto b = vector(fatJetPt[f], fatJetEta[f], fatJetPhi[f], fatJetMass[f]);
  const auto c = vector(jetPt[j], jetEta[j], jetPhi[j], jetMass[j]);
  const auto d = vector(metPt, 0.f, metPhi, 0.f);
  const double px = (a.px + b.px) + c.px + d.px;
  const double py = (a.py + b.py) + c.py + d.py;
  const double pz = (a.pz + b.pz) + c.pz;
  const double energy = (a.energy + b.energy) + c.energy + d.energy;
  const double squared = energy * energy - (px * px + py * py + pz * pz);
  return std::copysign(std::sqrt(std::abs(squared)), squared);
}

double massBinary64(const IndexArray &muon, const IndexArray &jet, const IndexArray &fatJet,
            const FloatArray &muonPt, const FloatArray &muonEta, const FloatArray &muonPhi,
            const FloatArray &muonMass, const DoubleArray &jetPt, const FloatArray &jetEta,
            const FloatArray &jetPhi, const FloatArray &jetMass, const FloatArray &fatJetPt,
            const FloatArray &fatJetEta, const FloatArray &fatJetPhi, const FloatArray &fatJetMass,
            float metPt, float metPhi) {
  const auto m = muon.front(), f = fatJet.front(), j = jet.front();
  const auto make = [](double pt, double eta, double phi, double mass) {
    const double z = pt * std::sinh(eta);
    return P4<double>{pt * std::cos(phi), pt * std::sin(phi), z,
                      std::sqrt(pt * pt + z * z + mass * mass)};
  };
  const auto a = make(muonPt[m], muonEta[m], muonPhi[m], muonMass[m]);
  const auto b = make(fatJetPt[f], fatJetEta[f], fatJetPhi[f], fatJetMass[f]);
  const auto c = make(jetPt[j], jetEta[j], jetPhi[j], jetMass[j]);
  const auto d = make(metPt, 0., metPhi, 0.);
  const double px = (a.px + b.px) + c.px + d.px;
  const double py = (a.py + b.py) + c.py + d.py;
  const double pz = (a.pz + b.pz) + c.pz;
  const double energy = (a.energy + b.energy) + c.energy + d.energy;
  const double squared = energy * energy - (px * px + py * py + pz * pz);
  return std::copysign(std::sqrt(std::abs(squared)), squared);
}

} // namespace ic
