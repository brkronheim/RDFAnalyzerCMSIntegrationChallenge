#include "Graph.h"

#ifdef IC_CORE
#include "CoreGraph.h"
#include <GitVersion.h>
#include <analyzer.h>
#else
#include <ROOT/RNTupleDS.hxx>
#endif
#include <TFile.h>
#include <ROOT/RDFHelpers.hxx>
#include <boost/property_tree/json_parser.hpp>

#include <chrono>
#include <ctime>
#include <filesystem>
#include <fstream>
#include <iomanip>
#include <iostream>
#include <stdexcept>
#include <sys/resource.h>

namespace {
using Clock = std::chrono::steady_clock;

double elapsed(Clock::time_point start) {
  return std::chrono::duration<double>(Clock::now() - start).count();
}

// The SDK exposes an RNode. ROOT 6.40's typed RDataFrame overload draws the
// whole loop, while the RNode overload draws only its branch.
struct ProfileGraphHead : ic::Node {
  explicit ProfileGraphHead(const ic::Node &node) : ic::Node(node) {}
  auto loop() const { return GetLoopManager(); }
};

void save(ic::Results &results, const ic::Settings &settings, const std::string &path) {
  TFile output(path.c_str(), "CREATE");
  if (output.IsZombie()) throw std::runtime_error("Cannot create histogram ROOT output");
  for (std::size_t i = 0; i < results.labels.size(); ++i)
    if (results.histograms[i]->Write(results.labels[i].c_str()) <= 0)
      throw std::runtime_error("Failed writing " + results.labels[i]);
  for (const auto &label : settings.foreign)
    if (results.histograms.front()->Write(label.c_str()) <= 0)
      throw std::runtime_error("Failed writing foreign-year nominal " + label);
  output.Close();
}

} // namespace

int main(int argc, char **argv) try {
  if (argc != 3) throw std::invalid_argument("usage: ic-native CONFIG.json OUTPUT_DIRECTORY");
  const auto start = Clock::now();
  const auto cpuStart = std::clock();
  const auto bytesAtStart = TFile::GetFileBytesRead();
  const auto readsAtStart = TFile::GetFileReadCalls();
  ic::Tree tree;
  boost::property_tree::read_json(argv[1], tree);
  const ic::Settings settings(tree);
  const std::filesystem::path output(argv[2]);
  if (!std::filesystem::create_directory(output)) throw std::runtime_error("Fresh output directory required");
  TH1::SetDefaultSumw2();
  const auto slots = tree.get<unsigned>("threads", 1);
  if (!slots) throw std::invalid_argument("At least one CPU is required");
  if (slots > 1) ROOT::EnableImplicitMT(slots);
  std::shared_ptr<const ic::Calibrations> calibrations;
  if (!settings.data && settings.corrections)
    calibrations = std::make_shared<const ic::Calibrations>(settings);
  if (!calibrations && !settings.active.empty())
    throw std::invalid_argument("Requested varied MC without calibrations");

#ifdef IC_CORE
  const bool bankBooking = tree.get<bool>("histogram_bank", true);
  const std::string backend = bankBooking ? "core-histogram-bank" : "core-interleaved";
  Analyzer analyzer(tree.get<std::string>("core_config"));
  auto &provider = analyzer.getDataFrameProvider();
  ic::Node source = provider.getDataFrame();
  auto graph = ic::prepareInputs(source, settings);
  provider.setDataFrame(ic::nominalFactors(graph.fixed, calibrations));
  auto results = ic::coreGraph(analyzer, settings, calibrations, bankBooking);
  const char *revision = RDFANALYZER_GIT_HASH;
  if (tree.get<std::string>("expected_core_revision") != revision || RDFANALYZER_GIT_DIRTY)
    throw std::runtime_error("Core SDK revision mismatch");
#else
  const std::string backend = "direct-rdataframe";
  auto frame = tree.get<std::string>("input_product", "TTree") == "ROOT::RNTuple"
      ? ROOT::RDF::FromRNTuple("Events", settings.source)
      : ROOT::RDataFrame("Events", settings.source);
  ic::Node source = frame;
  auto graph = ic::prepareInputs(source, settings);
  auto results = ic::bareGraph(ic::nominalFactors(graph.fixed, calibrations), settings, calibrations);
  const char *revision = "";
#endif
  if (results.histograms.size() != settings.active.size() + 1)
    throw std::runtime_error("Wrong number of booked histogram slices");

  const auto actualSlots = ROOT::IsImplicitMTEnabled() ? ROOT::GetThreadPoolSize() : 1;
  if (slots != actualSlots || (slots == 1 && ROOT::IsImplicitMTEnabled()))
    throw std::runtime_error("Actual ROOT threading does not match the requested mode");
  if (settings.profileGraph)
    ROOT::RDF::SaveGraph(ProfileGraphHead(source).loop(), (output / "graph.dot").string());
  const auto ready = Clock::now();
  const auto processed = graph.entries.GetValue();
  const auto skimmed = graph.skimmed.GetValue();
  const auto signedSum = graph.generatorSum.GetValue();
  if (processed != settings.stop - settings.start || graph.range.GetNRuns() != 1)
    throw std::runtime_error("Source coverage mismatch or more than one event loop");
  const auto finished = Clock::now();
  const auto rootBytes = TFile::GetFileBytesRead() - bytesAtStart;
  const auto rootCalls = TFile::GetFileReadCalls() - readsAtStart;
  save(results, settings, (output / "histograms.root").string());
  if (settings.auditEvents) ic::saveAudits(results.auditLabels, results.audits, output / "events.jsonl");
  const auto exported = Clock::now();
  rusage usage{};
  getrusage(RUSAGE_SELF, &usage);
#ifdef IC_MIMALLOC
  const char *allocator = "sdk-mimalloc";
#else
  const char *allocator = "system";
#endif
  std::ofstream receipt(output / "metrics.json");
  receipt << std::setprecision(17)
      << "{\n  \"backend\": \"" << backend << "\",\n  \"core_revision\": \"" << revision
      << "\",\n  \"allocator\": \"" << allocator
      << "\",\n  \"processed_events\": " << processed
      << ",\n  \"skimmed_events\": " << skimmed
      << ",\n  \"raw_generator_sum\": " << signedSum
      << ",\n  \"requested_threads\": " << slots
      << ",\n  \"root_file_bytes_read\": " << rootBytes
      << ",\n  \"root_file_read_calls\": " << rootCalls
      << ",\n  \"event_loops\": " << graph.range.GetNRuns()
      << ",\n  \"histogram_actions\": " << results.histograms.size()
      << ",\n  \"foreign_nominal_copies\": " << settings.foreign.size()
      << ",\n  \"largest_node_defined_columns\": " << results.columns
      << ",\n  \"peak_rss_kib\": " << usage.ru_maxrss
      << ",\n  \"worker_cpu_seconds\": " << double(std::clock() - cpuStart) / CLOCKS_PER_SEC
      << ",\n  \"booking_wall_seconds\": " << std::chrono::duration<double>(ready - start).count()
      << ",\n  \"loop_wall_seconds\": " << std::chrono::duration<double>(finished - ready).count()
      << ",\n  \"histogram_output_wall_seconds\": " << std::chrono::duration<double>(exported - finished).count()
      << ",\n  \"elapsed_seconds\": " << elapsed(start) << ",\n  \"selected_by_variation\": {";
  for (std::size_t i = 0; i < results.labels.size(); ++i)
    receipt << (i ? ",\n" : "\n") << "    \"" << results.labels[i] << "\": "
            << results.histograms[i]->GetEntries();
  receipt << "\n  }";
  if (settings.profileGraph && calibrations) {
    receipt << ",\n  \"correction_evaluations\": {";
    bool first = true;
    for (const auto &[name, count] : calibrations->evaluationCounts()) {
      receipt << (first ? "\n" : ",\n") << "    \"" << name << "\": " << count;
      first = false;
    }
    receipt << "\n  }";
  }
  receipt << "\n}\n";
  if (!receipt) throw std::runtime_error("Failed writing native metrics");
  return 0;
} catch (const std::exception &error) {
  std::cerr << error.what() << '\n';
  return 1;
}
