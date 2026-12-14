#include <TFile.h>
#include <TTree.h>

#include <boost/property_tree/json_parser.hpp>
#include <chrono>
#include <ctime>
#include <iostream>
#include <memory>
#include <stdexcept>
#include <sys/resource.h>

int main(int argc, char **argv) try {
  if (argc != 2) throw std::invalid_argument("usage: ic-read IO_CONFIG.json");
  using Clock = std::chrono::steady_clock;
  using Tree = boost::property_tree::ptree;
  Tree config;
  boost::property_tree::read_json(argv[1], config);
  const auto start = Clock::now();
  const auto cpu = std::clock();
  const auto bytes = TFile::GetFileBytesRead();
  const auto calls = TFile::GetFileReadCalls();
  const auto source = config.get<std::string>("source");
  std::unique_ptr<TFile> file(TFile::Open(source.c_str(), "READ"));
  if (!file || file->IsZombie()) throw std::runtime_error("Failed read-only file open");
  auto *tree = file->Get<TTree>("Events");
  if (!tree) throw std::runtime_error("Missing input Events tree");
  const auto first = config.get<Long64_t>("entry_start");
  const auto stop = config.get<Long64_t>("entry_stop");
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
  rusage usage{};
  getrusage(RUSAGE_SELF, &usage);
  std::cout << "{\"processed_events\":" << stop - first
            << ",\"root_file_bytes_read\":" << TFile::GetFileBytesRead() - bytes
            << ",\"root_file_read_calls\":" << TFile::GetFileReadCalls() - calls
            << ",\"cpu_seconds\":" << double(std::clock() - cpu) / CLOCKS_PER_SEC
            << ",\"open_and_setup_wall_seconds\":" << std::chrono::duration<double>(ready - start).count()
            << ",\"loop_wall_seconds\":" << std::chrono::duration<double>(finish - ready).count()
            << ",\"peak_rss_kib\":" << usage.ru_maxrss << "}\n";
  return 0;
} catch (const std::exception &error) {
  std::cerr << error.what() << '\n';
  return 1;
}
