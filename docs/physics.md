# Physics and source contract

## Source identity and workload

| Configuration | Immutable pin | Role |
|---|---|---|
| CHEP-era public source | `1c2ac57d5395034e1a708ad16ef19327c3750289` | Last public CMS mainline revision before the May 27 talk |
| Current public source | `f6cd7e1cf6801cad1a743b332c9deed073b70a00` | Public mainline observed December 14, 2026 |
| Core stage two | `2b07b1e942dead256ab1f746b3f4e66ab203cee1` | Clean installed native SDK used for initial comparisons |
| Frozen Core development SDK | `423daba36b6ac02c39800c140e787e36ffc2845a` | Frozen SDK control pin |
| Parallel development head | `f130af6c3c1ae50f94429c01611d00222ab4a6c5` | Recorded separately from the worker pin |
| Qualified Core v1.2.0 candidate | `08117ac48ab63f5b2ae21485c8a06dc1f330a3f1` | Repeated native histogram-bank control against the independently installed SDK |

The May and September public pins carry identical CMS dataset listings, physics configuration, and core analysis processor. The later CMS work changes ServiceX preskimming, metrics, and histogram-service experiments. The proceedings identify Coffea 2026.4/5.0 and link the repository without a SHA or the full environment lock. The notebooks declare 2026.4.0 for the published-derived route. The modern route uses Coffea 2026.11.0. The files under `env/` pin the resolved comparison environments used here. [CHEP-era public CMS code](https://github.com/iris-hep/integration-challenge/tree/1c2ac57d5395034e1a708ad16ef19327c3750289/cms) · [September CMS code](https://github.com/iris-hep/integration-challenge/tree/f6cd7e1cf6801cad1a743b332c9deed073b70a00/cms) · [CHEP slides](https://indico.cern.ch/event/1471803/contributions/6968224/attachments/3282405/5866190/27052026_Aly_IntC_CHEP26.pdf)

The first public systematics commit in February already configured 27 JES sources per era. The May b-tag fix changed the evaluator strings used by linked JES states without changing the inventory. The public CMS repository and project listings provided no maintained native RDF port of this physics workload. [February systematics commit](https://github.com/iris-hep/integration-challenge/commit/50a9980) · [May b-tag fix](https://github.com/iris-hep/integration-challenge/commit/c7d31603561cd27d9fea151b43a9bb652c7618e0) · [IRIS-HEP Integration Challenge](https://iris-hep.org/projects/ic.html)

The primary input is the original `Events` TTree from 2016–2018 CMS Run 2 Ultra Legacy NanoAOD v9. The configurations cover SingleMuon data, three tt̄ decay categories, W+jets, DY+jets, single top, QCD, diboson and a 2 TeV signal with 200 GeV width. The consumed LFNs come from the upstream `FilesetBuilder`, including its year, HT-bin, and run-period grouping. Catalog identity and file size come from CMS DBS via DAS. The independent XRootD worker probes verify actual execute-node readability for sampled LFNs. [Upstream samples and file listings](https://github.com/iris-hep/integration-challenge/blob/1c2ac57d5395034e1a708ad16ef19327c3750289/cms/example_cms/configs/skim.py)

[Full inventory by process and era](../config/inventory-summary.json)

## Active physics

1. The processor skims raw input in memory with `HLT_Mu50` and `PuppiMET_pt > 50` GeV. The histogram-only benchmark keeps the skim in memory. For data the certified run/luminosity mask also applies.
2. Select exactly one tight muon with pT > 55 GeV, |η| < 2.4, and mini-isolation ID > 1. Select AK4 jets with jet ID ≥ 4, |η| < 2.5 and corrected pT > 30 GeV. The baseline requires at least two AK4 jets. The channel requires a selected jet with `btagDeepB > 0.5`, one AK8 jet with pT > 500 GeV and `particleNet_TvsQCD > 0.5`, and muon pT + PuppiMET > 150 GeV.
3. The reconstructed mass is the invariant mass of the selected muon, first passing AK4 jet in NanoAOD order, selected AK8 jet, and a massless MET four-vector with η = 0. The first AK4 jet can differ from the tagging jet. The active channel `CMS_WORKSHOP` fills `workshop_mtt` into 20 bins spanning 200–3000 GeV, with both flows and weighted variances. AK4/AK8 overlap removal, jet resorting, neutrino pz reconstruction, MET propagation, event-quality flags, JER smearing, and model evaluation are absent from this active route. [Configuration](https://github.com/iris-hep/integration-challenge/blob/1c2ac57d5395034e1a708ad16ef19327c3750289/cms/example_cms/configs/configuration.py) · [Mass implementation](https://github.com/iris-hep/integration-challenge/blob/1c2ac57d5395034e1a708ad16ef19327c3750289/cms/example_cms/configs/observables.py)
4. Data has unit weight. MC starts from the upstream float expression `genWeight * (xsec * 16400 / sample_entries) / abs(genWeight)` and multiplies pileup, muon identification, isolation, trigger and the product of per-jet b-tag weights. The normalization denominator belongs to the individual upstream fileset key, which can represent a year and an HT bin. The reference uses raw entry counts. Events generator-weight sums and signed event counts are independent accounting quantities. [Upstream physics processor](https://github.com/iris-hep/integration-challenge/blob/1c2ac57d5395034e1a708ad16ef19327c3750289/cms/src/intccms/analysis/cms.py)

The upstream ghost-observable functions run during object preparation. Their outputs are unused by the booked mass and channels. Both native lanes omit those unused calculations, apply selection-independent cuts early, evaluate weights and masses only for accepted variation branches, and share identical computations across the appropriate states. Stock Coffea performance includes its original ghost computations and its original repeated foreign-era fills.

## Corrections and correlations

The public source expects 12 files under its internal correction path. The CMS POG CVMFS snapshot provides their required evaluators. The staging tool records their exact SHA-256 hashes and the three committed golden-luminosity masks in `config/payloads-cvmfs.json`. The C++ executables call correctionlib directly. [CMS POG payload distribution](https://github.com/cms-cat/nanoAOD-tools-modules) · [Upstream correction configuration](https://github.com/iris-hep/integration-challenge/blob/1c2ac57d5395034e1a708ad16ef19327c3750289/cms/example_cms/configs/systematics.py)

- Nominal JEC multiplies the stored AK4 pT by the sequential L1FastJet and L2Relative factors. JES uncertainties apply a multiplicative delta to that corrected pT. They change the AK4 threshold, first surviving jet, acceptance, mass and b-tag weight. The analysis uses the configured 2016preVFP prescription for its 2016 input, matching the source.
- Each MC era has 27 JES sources, with 17 correlated and 10 year-decorrelated. The paired b-tag JES evaluators follow the same direction. They supply weight overrides within the JES states and add no independent slice.
- Each era has 12 independent weight sources. These are one era-specific pileup source, three common muon sources, four common b-tag components and four year-specific b-tag statistics components. The evaluator uses `deepJet_shape` on the upstream `btagDeepB` discriminant value. The configured flavor masks control which jet factors participate for individual b-tag states.
- Across eras there are 69 unique up/down pairs. Each MC era executes 54 JES and 24 weight directions, plus nominal. Sixty foreign-era labels receive the nominal contribution, giving up to 139 stored slices per MC process. Native workers copy those validated nominal slices on output. Data fills nominal alone. The Coffea categorical axes grow on fills, so a completely empty process can leave its category absent. Neither pinned configuration declares dataset-level alternatives.

The per-era source names, active and linked labels, evaluator strings, order and foreign fills are in `config/systematics.json`. The 66 states advertised at CHEP remain an unresolved comparison difference. Both public pins execute the inventory above.

## Statistical output and other input products

The upstream implementation has an optional cabinetry fit hook and a configuration path under its generated output tree. The two pinned source trees supply no fit YAML at that path. The benchmark notebooks disable statistics and the active MVA block is disabled. The independent analysis reproduces the histogram milestone. The proceedings discuss separate TTree-to-RNTuple conversion, on-the-fly skim output, and ServiceX preskimming. The primary comparison uses raw NanoAOD TTree on every backend. [CHEP workflow measurements](https://arxiv.org/html/2609.34698v1#S4)
