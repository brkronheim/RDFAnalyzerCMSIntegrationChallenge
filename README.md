# CMS Integration Challenge on RDFAnalyzerCore

An independent implementation of the IRIS-HEP CMS single-muon Z′ → tt̄ analysis. The project uses the published-era NanoAOD workload and the current public analysis in separately pinned configurations. The upstream processor supplies the Coffea reference. Both native executables use the same compiled physics and correctionlib functions.

- [Physics and source contract](docs/physics.md)
- [UMD execution and reproduction](docs/reproduce.md)
- [Validation and performance evidence](docs/results.md)
- [Core workload findings](docs/core-findings.md)
- [Selective Coffea and second-stage benchmarks](docs/second-stage.md)
- [Grouped native and packed Coffea production](docs/third-stage.md)

The two public source pins enumerate 13,521 file identities and 125 sample keys. CMS DBS records 6,830,355,418 entries and 10,721,822,913,805 bytes for those identities. Both source pins dispatch 78 active variation directions per MC era and produce up to 139 slices per MC process for the pooled output. The proceedings report 13,520 files and 66 variations. The exact measurement revision, selected variation list, and production input ledger remain unidentified. This repository calls its workload **public configured systematics**. [CHEP proceedings](https://arxiv.org/html/2609.34698v1)

The C++ comparison builds an installed-SDK Core executable and a direct RDataFrame executable. The pinned snapshots, coefficient digests, Python locks, batch descriptions, comparisons, and reconciliation tools live in this repository. Reproduction uses the upstream public clone and authenticated CMS inputs.

The [completed UMD full campaign](docs/results.md#completed-full-public-inventory) verified all 13,521 files and 1,252 weighted histogram slices. The same 28-file cohort also ran through the upstream Coffea and allocator-matched native controls.
