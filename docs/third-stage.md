# Full production and RNTuple validation

The native RDFAnalyzerCore worker and packed Coffea worker implement the CMS
Integration Challenge single-muon analysis with 54 jet-energy and 24 weight
variation directions per MC era. Both used the complete sample denominators
and the same binary64 mass calculation. The campaigns ran with one requested
CPU per job on AlmaLinux 9 and streamed the public NanoAOD files over XRootD.

## Full TTree comparison

Grouped Core used development commit `08117ac48ab63f5b2ae21485c8a06dc1f330a3f1`,
which was qualified for Core 1.2. Packed Coffea used the pinned
Coffea 2026.11 environment.

Both lanes accepted 13,521 files with 6,830,355,418 events. They agreed on
per-source selections, signed generator sums, and all 1,252 weighted
histogram slices, including flow bins and squared weights.

| Full original NanoAOD TTree, shared binary64 contract | Grouped Core | Packed Coffea |
|---|---:|---:|
| Submission through verified merge | 2 h 04 m 00 s | 3 h 19 m 05 s |
| Active source allocation union | 6,981 s | 11,744 s |
| Accepted executable or source CPU | 11.24 h | 36.07 h |
| Complete accepted packed Python process CPU | — | 41.91 h |
| Condor source CPU including failed attempts | 11.68 h | 42.87 h |
| Failed attempt CPU | 1,466 s | 2,389 s |
| Allocated CPU-slot hours | 46.37 h | 129.39 h |
| Events per actual Condor CPU-second | 162,457 | 44,254 |
| Events per allocated CPU-slot second | 40,921 | 14,663 |
| Effective allocated CPU utilization | 25.2% | 33.1% |
| Peak worker RSS | 820,576 KiB | 1,844,684 KiB |
| Peak retained packed worker RSS | — | 1,315,712 KiB |
| Accepted ROOT logical bytes or Uproot requested bytes | 656.00 GB | 597.03 GB |
| Reduction CPU | 129.15 s | 43.96 s |
| Failed source attempts | 67 | 31 |
| Peak simultaneous source workers | 40 | 84 |

The campaigns used heterogeneous execute hosts and different allocations.
Scheduler CPU includes failed attempts. The byte counters measure ROOT
logical reads and Uproot requests, respectively.
[Runtime and input qualification](../evidence/stage3-qualification.json) ·
[Core receipt](../evidence/stage3-full-core.json) ·
[Coffea receipt](../evidence/stage3-full-coffea.json) ·
[Same-input CPU comparison](second-stage.md)

## RNTuple comparison

Both native and packed Coffea workers ran on a verified 1,297-file cohort
with 638.8 million events. Matched TTree and RNTuple outputs agreed on the
weighted histograms. The converted-file ledger ties each RNTuple to its
original logical file and preserves the complete sample normalization.
[Format comparison receipt](../evidence/stage3-expanded-format.json)

[Reproduction and finalization commands](reproduce.md#grouped-production-and-input-format-controls)
