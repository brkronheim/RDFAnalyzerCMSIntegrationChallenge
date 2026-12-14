#pragma once

#include "Graph.h"

class Analyzer;

namespace ic {
Results coreGraph(Analyzer &analyzer, const Settings &settings,
                  const std::shared_ptr<const Calibrations> &calibrations, bool bank);
} // namespace ic
