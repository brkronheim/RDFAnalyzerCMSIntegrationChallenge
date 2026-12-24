# RDFAnalyzerCMSIntegrationChallenge

This project implements the IRIS-HEP CMS Integration Challenge single-muon
search for a heavy resonance decaying to a top-quark pair. The native
RDFAnalyzerCore and packed Coffea workers run the same public NanoAOD task.
They apply 54 jet-energy and 24 weight variation directions per MC era and
fill weighted mass histograms. [Physics and inputs](docs/physics.md) ·
[Build and run](docs/reproduce.md)

## Full TTree comparison

The two campaigns each processed 6,830,355,418 events from 13,521 files.
They agreed on per-source selection counts, signed generator sums, and all
1,252 weighted histogram slices, including underflow, overflow, and sumw2.
Both used the same double-precision mass calculation.

| Metric | Grouped Core | Packed Coffea |
| --- | ---: | ---: |
| Condor source CPU, including failed attempts | 11.68 h | 42.87 h |
| Allocated source CPU time | 46.37 slot-hours | 129.39 slot-hours |
| Submission through verified merge | 2 h 04 m | 3 h 19 m |

Core used the development runtime that became 1.2. The two campaigns ran on
mixed hosts with different allocations, so their CPU and elapsed times
describe the deployed jobs. In a separate one-million-event test on the same
CPU model and input, Core used 12.96–13.91 analysis CPU seconds and packed
Coffea used 26.52–26.89 seconds. Packing reuses event selections and correction
results across compatible variation states.

A matched RNTuple comparison covered 638.8 million events and reproduced the
TTree histograms for that cohort. [Full results and conditions](docs/third-stage.md) ·
[Same-input CPU comparison](docs/second-stage.md) ·
[Packed Coffea worker](scripts/coffea_selective.py)
