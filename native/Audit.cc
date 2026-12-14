#include "Graph.h"

#include <fstream>
#include <iomanip>
#include <stdexcept>

namespace ic {
namespace {

using Factors = std::array<double, 6>;

template <typename Collection>
void array(std::ostream &out, const Collection &values) {
  out << '[';
  bool first = true;
  for (const auto &value : values) {
    if (!first) out << ',';
    first = false;
    out << value;
  }
  out << ']';
}

} // namespace

AuditAction bookAudit(Node selected, const std::string &label, const std::string &jets,
                      const std::string &jetPt, const std::string &massColumn,
                      const std::string &weightColumn, const std::vector<std::string> &factors,
                      bool calibrated) {
  const auto factorColumn = "ic_audit_factors_" + label, rowColumn = "ic_audit_row_" + label;
  if (calibrated)
    selected = selected.Define(factorColumn,
        [](double gen, double pu, double id, double iso, double trigger, double btag) {
          return Factors{gen, pu, id, iso, trigger, btag};
        }, factors);
  else
    selected = selected.Define(factorColumn, [](double gen) {
      return Factors{gen, 1., 1., 1., 1., 1.};
    }, {"ic_gen_norm"});
  return selected.Define(rowColumn,
      [](unsigned run, unsigned lumi, ULong64_t event, ULong64_t entry, const IndexArray &muons,
         const IndexArray &selectedJets, const IndexArray &fatJets, const DoubleArray &pt,
         const Factors &weights, double value, double eventWeight) {
        AuditRow row{run, lumi, event, entry, muons, selectedJets, fatJets, {}, weights, value, eventWeight};
        row.selectedJetPt.reserve(selectedJets.size());
        for (unsigned jet : selectedJets) row.selectedJetPt.push_back(pt[jet]);
        return row;
      }, {"run", "luminosityBlock", "event", "rdfentry_", "ic_muons", jets, "ic_fatjets",
          jetPt, factorColumn, massColumn, weightColumn}).Take<AuditRow>(rowColumn);
}

void saveAudits(const std::vector<std::string> &labels, std::vector<AuditAction> &audits,
                const std::filesystem::path &path) {
  std::ofstream output(path);
  output << std::setprecision(17);
  for (std::size_t i = 0; i < labels.size(); ++i) {
    for (const auto &row : audits.at(i).GetValue()) {
      output << "{\"variation\":\"" << labels[i] << "\",\"run\":" << row.run
             << ",\"lumi\":" << row.lumi << ",\"event\":" << row.event << ",\"entry\":" << row.entry
             << ",\"muons\":";
      array(output, row.muons);
      output << ",\"jets\":";
      array(output, row.jets);
      output << ",\"fatjets\":";
      array(output, row.fatJets);
      output << ",\"jet_pt\":";
      array(output, row.selectedJetPt);
      output << ",\"weights\":";
      array(output, row.factors);
      output << ",\"mass\":" << row.mass << ",\"weight\":" << row.weight << "}\n";
    }
  }
  if (!output) throw std::runtime_error("Failed writing event audit rows");
}

} // namespace ic
