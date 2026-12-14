#include <cstdlib>
#include <memory>
#include <stdexcept>

#include "TFile.h"
#include "TTree.h"

void preflight() {
  auto file = std::unique_ptr<TFile>(TFile::Open(std::getenv("IC_PREFLIGHT_INPUT"), "READ"));
  if (!file || file->IsZombie()) throw std::runtime_error("Cannot open the official NanoAOD");
  auto *tree = file->Get<TTree>("Events");
  if (!tree) throw std::runtime_error("Missing Events tree");
  auto *branch = tree->GetBranch("genWeight");
  if (!branch || branch->GetEntry(0) <= 0)
    throw std::runtime_error("Failed to read the first generator weight");
  std::cout << "events " << tree->GetEntries() << "\n"
            << "root_bytes_read " << file->GetBytesRead() << "\n";
}
