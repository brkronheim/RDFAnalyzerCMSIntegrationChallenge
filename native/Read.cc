#include <TFile.h>
#include <TTree.h>

#include <boost/property_tree/json_parser.hpp>
#include <chrono>
#include <ctime>
#include <iostream>
#include <memory>
#include <stdexcept>
#include <sys/resource.h>
#include <vector>

namespace {
using Clock = std::chrono::steady_clock;
using Tree = boost::property_tree::ptree;

Long64_t readRange(TFile &file, const Tree &range, const Tree &config, double &setup, double &loop) {
  const auto start = Clock::now();
  auto *tree = file.Get<TTree>("Events");
  if (!tree) throw std::runtime_error("Missing input Events tree");
  const auto first = range.get<Long64_t>("entry_start");
  const auto stop = range.get<Long64_t>("entry_stop");
  if (first < 0 || stop <= first || stop > tree->GetEntries())
    throw std::invalid_argument("Invalid input source range");

  tree->SetBranchStatus("*", false);
  const auto cacheMB = config.get<int>("basket_cache_mb");
  if (cacheMB >= 0 && tree->SetCacheSize(Long64_t(cacheMB) * 1024 * 1024) != 0)
    throw std::runtime_error("Failed to configure the ROOT basket cache");
  for (const auto &[unused, branch] : config.get_child("branches")) {
    const auto name = branch.get_value<std::string>();
    unsigned found = 0;
    tree->SetBranchStatus(name.c_str(), true, &found);
    if (!found) throw std::runtime_error("Missing configured branch " + name);
    if (cacheMB > 0 && tree->AddBranchToCache(name.c_str(), true) != 0)
      throw std::runtime_error("Failed to register cache branch " + name);
  }
  if (cacheMB > 0) {
    tree->SetCacheEntryRange(first, stop);
    tree->StopCacheLearningPhase();
  }
  const auto ready = Clock::now();
  for (Long64_t entry = first; entry < stop; ++entry)
    if (tree->GetEntry(entry) <= 0) throw std::runtime_error("ROOT branch read failed");
  const auto finish = Clock::now();
  setup += std::chrono::duration<double>(ready - start).count();
  loop += std::chrono::duration<double>(finish - ready).count();
  return stop - first;
}
}

int main(int argc, char **argv) try {
  if (argc != 2) throw std::invalid_argument("usage: ic-read IO_CONFIG.json");
  Tree config;
  boost::property_tree::read_json(argv[1], config);
  std::vector<const Tree *> ranges;
  if (const auto files = config.get_child_optional("ranges")) {
    for (const auto &[unused, range] : *files) ranges.push_back(&range);
  } else {
    ranges.push_back(&config);
  }
  if (ranges.empty()) throw std::invalid_argument("No input ranges configured");
  const auto asynchronous = config.get<bool>("async_open_next", false);
  const auto start = Clock::now();
  const auto cpu = std::clock();
  const auto bytes = TFile::GetFileBytesRead();
  const auto calls = TFile::GetFileReadCalls();
  Long64_t entries = 0;
  double opening = 0, setup = 0, loop = 0;
  unsigned asyncOpens = 0, asyncReady = 0;
  std::unique_ptr<TFileOpenHandle> pending;
  for (std::size_t index = 0; index < ranges.size(); ++index) {
    const auto openStart = Clock::now();
    if (pending && TFile::GetAsyncOpenStatus(pending.get()) == TFile::kAOSSuccess) ++asyncReady;
    std::unique_ptr<TFile> file(pending ? TFile::Open(pending.release())
        : TFile::Open(ranges[index]->get<std::string>("source").c_str(), "READ"));
    if (!file || file->IsZombie()) throw std::runtime_error("Failed read-only file open");
    if (asynchronous && index + 1 < ranges.size()) {
      pending.reset(TFile::AsyncOpen(ranges[index + 1]->get<std::string>("source").c_str(), "READ"));
      if (!pending) throw std::runtime_error("Unable to start ROOT asynchronous file open");
      ++asyncOpens;
    }
    opening += std::chrono::duration<double>(Clock::now() - openStart).count();
    entries += readRange(*file, *ranges[index], config, setup, loop);
  }
  rusage usage{};
  getrusage(RUSAGE_SELF, &usage);
  std::cout << "{\"processed_events\":" << entries
            << ",\"root_file_bytes_read\":" << TFile::GetFileBytesRead() - bytes
            << ",\"root_file_read_calls\":" << TFile::GetFileReadCalls() - calls
            << ",\"cpu_seconds\":" << double(std::clock() - cpu) / CLOCKS_PER_SEC
            << ",\"open_and_setup_wall_seconds\":" << opening + setup
            << ",\"loop_wall_seconds\":" << loop
            << ",\"elapsed_seconds\":" << std::chrono::duration<double>(Clock::now() - start).count()
            << ",\"async_open_submissions\":" << asyncOpens
            << ",\"async_open_ready_before_wait\":" << asyncReady
            << ",\"peak_rss_kib\":" << usage.ru_maxrss << "}\n";
  return 0;
} catch (const std::exception &error) {
  std::cerr << error.what() << '\n';
  return 1;
}
