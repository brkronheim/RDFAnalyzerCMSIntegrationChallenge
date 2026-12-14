#include "CoreGraph.h"

#include <HistogramVariations.h>
#include <analyzer.h>
#include <stdexcept>

namespace ic {

Results coreGraph(Analyzer &analyzer, const Settings &settings,
                  const std::shared_ptr<const Calibrations> &calibrations, bool bankBooking) {
  auto &systematics = analyzer.getSystematicManager();
  for (const auto &variation : settings.active) {
    if (variation.jecSource.empty()) continue;
    const auto physical = "ic_jet_pt_shift_" + variation.label;
    analyzer.DefineNominal(physical, shiftedJets(calibrations, variation), {"ic_jet_pt", "Jet_eta"});
    systematics.registerVariationColumn("ic_jet_pt", variation.label, physical);
  }
  analyzer.Define("ic_jets", selectedJets(settings.selection), jetInputs);
  analyzer.Define("ic_acceptance", passesJets(settings.selection), {"ic_jets", "Jet_btagDeepB"});
  analyzer.Define("ic_mass", settings.binary64Mass ? massBinary64 : mass, massInputs);

  std::string weightColumn = "ic_gen_norm";
  if (calibrations) {
    analyzer.DefineNominal("ic_btag", btagFactor(calibrations, "central"), btagInputs);
    for (const auto &variation : settings.active) {
      const auto &label = variation.label;
      const auto physical = "ic_weight_shift_" + label;
      if (!variation.jecSource.empty()) {
        auto inputs = btagInputs;
        for (auto &col : inputs) col = systematics.getVariationColumnName(col, label);
        const auto state = variation.linkedBTag.empty() ? "central" : variation.linkedBTag;
        analyzer.DefineNominal(physical, btagFactor(calibrations, state), inputs);
        systematics.registerVariationColumn("ic_btag", label, physical);
      } else if (variation.correction == "btag") {
        analyzer.DefineNominal(physical, btagFactor(calibrations, variation.evaluator), btagInputs);
        systematics.registerVariationColumn("ic_btag", label, physical);
      } else if (variation.correction.rfind("pileup_", 0) == 0) {
        analyzer.DefineNominal(physical, pileupFactor(calibrations, variation.evaluator), {"Pileup_nTrueInt"});
        systematics.registerVariationColumn("ic_pileup", label, physical);
      } else {
        analyzer.DefineNominal(physical, muonFactor(calibrations, variation.correction, variation.evaluator),
                               {"ic_muons", "Muon_eta", "Muon_pt"});
        systematics.registerVariationColumn("ic_" + variation.correction, label, physical);
      }
    }
    analyzer.Define("ic_weight", weight, weightInputs);
    weightColumn = "ic_weight";
  }

  Results result;
  const auto histogramModel = model(settings, "nominal");
  if (bankBooking) {
#ifdef IC_HAVE_HISTOGRAM_BANK
    auto bank = rdf::BookHistogramVariationBank<double, double>(
        analyzer, {{histogramModel, "ic_mass", weightColumn, "ic_acceptance"}});
    result.labels = std::move(bank.labels);
    result.histograms = std::move(bank.histograms.front());
#else
    throw std::invalid_argument("The selected Core SDK only supports interleaved booking");
#endif
  } else {
    result.labels = systematics.getVariationLabels();
    result.histograms = rdf::BookHistogramVariations<double, double>(
        analyzer, histogramModel, "ic_mass", weightColumn, "ic_acceptance");
  }
  if (result.labels.empty() || result.labels.front() != "Nominal")
    throw std::logic_error("Expected a Core nominal histogram slot");
  result.labels.front() = "nominal";
  std::vector<std::string> order{"nominal"};
  for (const auto &variation : settings.active) order.push_back(variation.label);
  std::vector<Histogram> orderedHistograms;
  for (const auto &label : order) {
    const auto position = std::find(result.labels.begin(), result.labels.end(), label);
    if (position == result.labels.end())
      throw std::logic_error("Core histogram is missing official variation " + label);
    orderedHistograms.push_back(result.histograms.at(std::distance(result.labels.begin(), position)));
  }
  result.labels = std::move(order);
  result.histograms = std::move(orderedHistograms);
  if (settings.auditEvents) {
    for (const auto &label : result.labels) {
      if (!settings.audits(label)) continue;
      const auto resolve = [&](const std::string &name) {
        return label == "nominal" ? name : systematics.getVariationColumnName(name, label);
      };
      auto auditNode = analyzer.getDataFrameProvider().getDataFrame()
          .Filter([](bool pass) { return pass; }, {resolve("ic_acceptance")});
      auto factors = weightInputs;
      for (auto &factor : factors) factor = resolve(factor);
      result.auditLabels.push_back(label);
      result.audits.push_back(bookAudit(
          auditNode, label, resolve("ic_jets"), resolve("ic_jet_pt"), resolve("ic_mass"),
          resolve(weightColumn), factors, bool(calibrations)));
    }
  }
  result.columns = analyzer.getDataFrameProvider().getDataFrame().GetDefinedColumnNames().size();
  return result;
}

} // namespace ic
