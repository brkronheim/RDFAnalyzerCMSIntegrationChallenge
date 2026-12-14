# Grouped production and equivalent input formats

This study uses the public CMS single-muon workload, upstream `1c2ac57d5395034e1a708ad16ef19327c3750289`, with 54 JES and 24 weight directions per MC era. Both frameworks use the analysis's full-catalog entry denominators, the common binary64 mass calculation, and the same weighted mass output. The original full TTree run used a separate arithmetic mode and remains available in the [first-stage results](results.md#completed-full-public-inventory). The CHEP proceedings describe a historical 66-variation campaign. [Published proceedings](https://arxiv.org/html/2609.34698v1)

The worker analysis was sealed at `18f35c9`. The installed Core SDK was `08117ac48ab63f5b2ae21485c8a06dc1f330a3f1`, with ROOT 6.40.04, correctionlib 2.9 and a matched mimalloc object for the native control. The local v1.2.0 release qualification record at `1824a04c41` identifies this exact SDK. The SDK's binary artifact checksum list passed. The later commit is the qualification record. No newer independently qualified versioned runtime was available at submission. A native link preflight exposed an OpenBLAS dependency available on the build execute host. The sealed worker includes the resolved shared object and the existing oneTBB runtime dependencies.

The scheduler work uses one requested CPU, AlmaLinux 9, no implicit multithreading and a 3.5 GiB memory request. Trials use a delegated CMS proxy and stream files over XRootD. The ordinary ROOT primary lane and packed Coffea use the FNAL redirector. The original CERN redirector produced reproducible request timeouts on several large inputs, with the equivalent FNAL path subsequently completing some of those reads. The sites and replicas can differ across runs. [UMD submission guidance](https://sites.google.com/umd.edu/umdt3public/user-guide/submitting-analysis-jobs)

## Packed Coffea tuning

The production worker retains the PocketCoffea-informed optimizations described in the [second-stage report](second-stage.md). It reuses the packed processor and calibration state across compatible files, opens each source once, and creates virtual range views for individual work items. It records generator sums from Events/genWeight, selected counts for every state, per-work-item memory and weighted bins with flows and sumw2. It writes compact atomic results per source and accepts the job after every planned source completes.

The matched Xeon Gold 5420+ tuning cases included data from all three years, high-acceptance signal, large semileptonic tt̄, QCD, W+jets, Drell–Yan and diboson. Across 12 sources, every completed trial matched the full weighted inventory for its source. In the 2-million-entry job profiles, the maximum retained PSS was 1,037,213 KiB. The high-acceptance signal accumulated up to 164.9 MB of packed mass-input buffers over one work item, and the seventeen-file W+jets process peaked at 885,523 KiB retained PSS across its work items. Work items between 200 thousand and whole file were tested where useful. Whole 3.3–3.57 million-entry data files reached 2.06 GiB. Splitting those at 2 million limited peak RSS to about 1.68 GiB in the standalone driver. For the 2018 semileptonic tt̄ file, 200 thousand, 500 thousand, 1 million and whole-file trials used 66.76, 50.78, 33.22 and 28.32 Runner CPU seconds. Smaller chunks often repeat the fixed variation setup over very few selected rows.

| Persistent qualification, 23,862,275 entries | 1 million | 2 million |
|---|---:|---:|
| Source files | 28 | 28 |
| Workers | 12 | 12 |
| Work items | 45 | 33 |
| Accepted source CPU, s | 289.78 | 297.63 |
| Accepted packed process CPU, s | 484.64 | 509.06 |
| Condor total CPU, s | 493 | 517 |
| Allocated CPU slot time, s | 886 | 929 |
| Peak worker RSS, GiB | 1.47 | 1.47 |
| Maximum retained RSS, GiB | 1.11 | 1.13 |

The persistent matrix used heterogeneous hosts. On matching E5-2650 v2 workers, the two tested tt̄ files fell from 30.44 and 30.69 CPU seconds to 26.60 and 26.70 seconds. Data cases changed by 0.23–1.37 CPU seconds. The aggregate 2-million trial included older or slower hosts for several cases. Histograms and selection bookkeeping were identical for both chunk sizes. The 2-million packed result also matched grouped Core exactly in all 835 weighted slices and all compared counters. These findings support a 2-million global work-item bound with an 8-million-entry and 24-file persistent job target. On samples dominated by small files, worker initialization remains a substantial share of total CPU.

One same-cohort executor comparison used 7,960,821 entries from nine files. Persistent virtual-array and Dask-Awkward used the packed processor, one-million-entry partitions and three workers plus a scheduler. They produced byte-identical histogram JSON. Virtual-array used 297.59 worker CPU seconds and 500.86 elapsed seconds. Dask-Awkward used 230.19 worker CPU seconds and 320.51 elapsed seconds. Both times include observed work or waits from normal WAN access, and virtual-array retried timed-out tasks. Over both lanes, complete Condor accounting totals 591 CPU seconds and 3,433 CPU-slot seconds. Independent persistent workers used 324 Condor CPU seconds, including 20 failed-attempt CPU seconds, and 671 CPU-slot seconds to produce reduced and coverage-checked output. The Dask control used the CERN redirector, and the independent worker used FNAL with one CERN recovery. The independent runner was selected for full production because it independently verifies source coverage and bounds recovery while avoiding a separately allocated scheduler. The accepted independent output also matches the Dask weighted bins and ordered axes. Endpoint and retry differences limit transport and executor attribution.

## Native grouping and TTree transport

One single-slot RDF graph can read a compatible sample's chain through the installed Core SDK. It verifies the actual file transition identity, sequential chain entry ordinal, exact per-file entry count, skim counts and signed generator sums inside the analysis traversal. The graph books the configured histogram bank once. Its histogram is accepted atomically with the whole chain. The coordinator rejects missing acceptance markers, duplicate attempts, foreign descriptors and incorrect range endpoints. The grouped graph does one traversal and retains source-level counts without claiming independently materialized per-file histograms.

| W+jets chain size | First whole process CPU, s | Second whole process CPU, s |
|---|---:|---:|
| 1 file | 74.48 | 74.02 |
| 4 files | 28.33 | 29.17 |
| 8 files | 19.29 | 19.74 |
| 16 files | 13.76 | 16.71 |
| 32 files | 14.15 | 13.96 |

Each column covers the same 32 W+jets files and 4,359,056 entries. The two trials reverse the grouping order. All group sizes matched the weighted bins and selection counts. Summed booking wall time fell from 95.68–105.81 seconds with single-file graphs to 2.53–3.57 seconds with one 32-file graph. WAN wall time remained variable. On the separate 20,044,000-entry semileptonic tt̄ reverse sweep, the one-, four- and eight-file graphs matched all weighted bins and counters. Complete process CPU fell from 267.67 to 235.30 seconds between the one- and eight-file graph configurations, and summed booking wall time fell from 95.12 to 11.04 seconds. The 16-file graph hit a WAN read failure in that sequence. Because computation dominates for these larger MC files, CPU amortization is more modest than in the W+jets stream.

In the interleaved 16-file W+jets transport comparison, all five alternatives matched the ordinary ROOT weighted output. Plain ROOT, synchronous basket cache, asynchronous basket cache, asynchronous open and the adaptor variants used 7.71, 7.77, 7.69, 7.80, 8.70 and 10.72 executable CPU seconds. ROOT asynchronous open completed in 24.05 seconds and plain ROOT in 78.43 seconds in that sequence. Adaptor lookahead took 27.31 seconds and requested 244.89 MB, compared with 158.67 MB and 46.78 seconds without lookahead. The standard ROOT logical byte counter was 158.71 MB. Adaptor TFile counters saw only 43 kB, so the adaptor comparison uses its structured transport payload and handoff counters.

A 20,044,000-entry semileptonic tt̄ transport matrix exercised larger files on the same Franklin hardware. The two adaptor configurations and ROOT asynchronous open completed and matched all 139 slices. Plain ROOT and the two other basket-cache configurations failed on ordinary WAN reads through the CERN route. ROOT asynchronous open used 228.44 executable CPU seconds, 630.82 s wall, and a 2.442 GB TFile logical count. Adaptor lookahead used 221.83 executable CPU seconds, 447.65 seconds wall and 2.624 GB requested. The adaptor without lookahead used 297.03 executable CPU seconds, 871.57 seconds wall and 2.442 GB requested. The lookahead case handed off 348.61 MB and raised peak RSS to 1.03 million KiB. These are individual trials. Network placement and run order limit attribution of their wall and CPU differences.

The standard ROOT FNAL route processed the separate 130,455,016-entry stratified qualification over 268 files and all 125 sample keys. At an eight-worker cap, 125 graphs used 1,093.98 executable CPU seconds, with 442 seconds of active time and 3,267 allocated CPU-slot seconds. All graphs were accepted on first attempt. The matched packed Coffea run accepted all 268 sources under the same binary64 calculation after WAN recovery. All 125 sample keys and 1,252 weighted slices agree. The largest absolute residual is 2.49 × 10⁻¹⁴ in sumw and 1.34 × 10⁻¹⁵ in sumw2. Per-source generator sums and selection counts agree. Packed Coffea used 2,530.78 source CPU seconds, 4,548.78 complete packed-process CPU seconds and 4,712 Condor CPU seconds including 95 seconds in failed attempts. This qualification used a 1-million-entry Coffea work item, with a changing resource cap and redirector recovery. The separate 2-million-entry result above controls the chunk policy. The full native plan uses the same transport and one graph per job, with a target of 16 million entries and a ceiling of 32 files. On the full plan the median graph contains 13.20 million entries and 15 files. The transport experiment measured variable wall time and an adaptor traffic increase. The full plan keeps the ordinary ROOT route qualified on the broader cohort.

## RNTuple availability and equivalence

Both pinned public copies of `example_cms/rntuples.json` enumerate 13,067 matching sample-and-basename candidates with 6,140,570,359 expected original entries. The corresponding original TTree catalog has 454 additional files and 689,785,059 additional entries across 50 sample keys. A read-only listing of all 125 published sample directories at the serving Nebraska endpoint found 13,083 original basenames, 16 additional candidates representing 28,972,112 entries. The observed namespace still lacks mapped products for 438 original files representing 660,812,947 entries, and the additional files require content verification. Qualification compares ordered run, event and luminosity block values plus every required analysis branch, including jagged counts and exact primitive representations, over each whole file. Verification receipts also retain both file UUIDs, sizes and file compression metadata. A matched cohort uses complete TTree sample denominators. The 438 originals missing from the observed conversion namespace represent 1.132 TB of physical TTree input. Filling that gap would require at least one additional transfer of those raw files and separate storage for the converted products. Only about 41 GB was available in the shared project filesystem at inspection. No full-dataset conversion was launched. [Public CMS IC sources](https://github.com/iris-hep/integration-challenge)

The installed Core graph accepts a native ROOT `FromRNTuple` node through the public Analyzer constructor. The SDK's TTree configuration remains intact, and there is no framework fork. Grouped RNTuple output exercises the same strict propagation, source-coverage observer and histogram actions. On 37 whole files, all ten output processes and all 1,252 weighted slices matched across Core TTree, Core RNTuple, packed Coffea TTree and packed Coffea RNTuple. Source entries, genWeight sums, skim counts, selection counts, flows and sumw2 passed the common-contract comparison.

| Matched 27,750,449-entry format cohort | Core TTree | Core RNTuple | Packed Coffea TTree | Packed Coffea RNTuple |
|---|---:|---:|---:|---:|
| Accepted analysis CPU, s | 231.15 | 98.91 | 492.92 | 318.91 |
| Native event-loop CPU, s | 178.02 | 54.12 | — | — |
| Native booking CPU, s | 52.54 | 43.90 | — | — |
| Complete packed process CPU, s | — | — | 914.47 | 747.16 |
| Allocated CPU-slot seconds | 877 | 331 | 2,278 | 1,706 |
| Peak RSS, KiB | 729,640 | 483,040 | 1,535,680 | 1,578,664 |

This cohort holds native logical coverage and graph grouping fixed with 25 graphs per format. The native RNTuple route used about 2.34 times fewer analysis CPU seconds and 3.29 times fewer event-loop CPU seconds in this execution. All 37 observed originals report LZMA level 9 as the file compression setting, while the converted products report ZLIB level 1. Their listed physical sizes total 42.08 GB and 33.27 GB, respectively. Host allocation, storage endpoint, compression and physical layout can affect the comparison. The native RNTuple TFile counter covers only a small part of input traffic. ROOT 6.40.04 exposes page-source metrics through `RNTupleReader`, but the public `FromRNTuple` bridge does not expose the per-file reader. No complete transport total is inferred from those TFile counters. Uproot's requested bytes are a separate reader boundary. Branch-verification reads are billed separately from analysis.

On an interleaved local 748,000-entry 2018 semileptonic tt̄ file, Core complete process CPU was 10.15/10.17 seconds with TTree and 2.52/2.51 with RNTuple. Bare RDF measured 10.31/10.36 and 2.56/2.62 seconds. The packed Coffea Runner measured 20.93/20.92 and 15.18/15.09 seconds. Both source products were staged only for this scratch-control job, verified against Adler-32, and reused across the trials. The phase begins after staging. This file exercised 401 nominal selected events. Independently executed weighted outputs agreed within each backend, and native weighted outputs matched across both graph implementations. A separate 176,509-entry W+jets file exercised the read and fixed-work floor with zero nominal selected events. It showed a smaller native format effect and nearly identical packed Coffea whole-process CPU over both formats.

The larger directly verified format cohort has 307 files, 166,976,027 entries and 122 samples. Native RNTuple accepted all 123 graphs on first attempt and reduced 1,252 weighted slices in ten process groups. It used 496.72 executable CPU seconds, 509 Condor CPU seconds and 1,991 allocated CPU-slot seconds. Booking accounted for 230.05 executable CPU seconds, with 262.23 seconds in the event loop. Peak executable RSS was 504,892 KiB. The matched TTree control used the same disjoint logical ranges and matched every weighted bin exactly, including flows and sumw2. It used 1,295.35 executable CPU seconds, 1,307 Condor CPU seconds including one recovered WAN failure, and 4,265 allocated CPU-slot seconds. TTree booking and event-loop CPU were 276.80 and 1,015.34 seconds. The respective active campaign durations were 1,266 seconds for TTree and 773 seconds for RNTuple. This comparison measures the two qualified input products, with shared graph sizes and distinct storage routes. A post-hoc check joined the two accepted-job lists by the sealed graph index and retained nine graphs scheduled on the same execute host in both lanes. Those identical 9,277,810 entries used 70.03 executable CPU seconds for TTree and 34.86 for RNTuple. The approximately twofold reduction in this hardware-matched subset is a better control on the combined format and compression cost than the complete cohort's heterogeneous time ratio. Some conversions absent from the published list initially returned empty reads through the regional redirector, although direct XRootD checks could read their ROOT headers. Those files were eligible for production only after an ordinary remote retry and complete branch verification.

The largest matched native format campaign used 638,793,727 entries in 1,297 whole files and all 125 sample keys. Each format used the same 147 graph assignments, full physics and output contract. All 1,252 weighted slices matched exactly in sumw and sumw2, including flows. Accepted per-source generator sums, skim counts and systematic selection counts also agreed.

| Largest matched Core format cohort | TTree | RNTuple |
|---|---:|---:|
| Executable CPU, s | 4,791.92 | 1,999.24 |
| Event-loop CPU, s | 4,297.25 | 1,590.90 |
| Booking CPU, s | 488.89 | 400.16 |
| Condor CPU, s | 5,058 | 2,061 |
| Allocated CPU-slot seconds | 16,048 | 6,992 |
| Active source seconds | 2,766 | 959 |
| Peak executable RSS, KiB | 775,436 | 520,708 |
| Failed execution attempts | 4 | 0 |

The heterogeneous full-cohort executable CPU ratio was 2.40. Forty-five identical logical graphs on the same CPU model covered 154,073,312 entries and used 1,127.39 CPU seconds for TTree and 600.02 for RNTuple. The eight graphs running on the same host in both executions covered 16,668,071 entries and used 139.09 and 78.05 CPU seconds, respectively. These matched subsets also show lower RNTuple CPU. The tested products use different compression and layouts, and the remote routes differ.

The underlying physical files represented 994.09 GB of TTree and 789.21 GB of RNTuple input. The branch-equivalence reads alone requested 64.46 GB from TTree and 52.11 GB from RNTuple and consumed 5.65 CPU-hours in the accepted verification checks. Those measurements exclude production analysis and any dataset conversion. The expanded cohort covers about 9.35% of the original logical entries.

Packed Coffea also completed these same 638,793,727 RNTuple entries under its 2-million-entry work-item policy. Across all 125 samples and 1,252 slices it matched Core RNTuple, with maximum absolute weighted residuals of 1.99 × 10⁻¹³ in sumw and 1.42 × 10⁻¹⁴ in sumw2. Packed Coffea used 1,355 work items, 10,840.63 source CPU seconds, 13,730.68 complete packed-process CPU seconds and 13,916 Condor CPU seconds including one recovered attempt. It requested 46.98 GB through Uproot, used 36,271 allocated CPU-slot seconds and reached a peak RSS of 1,751,300 KiB. The Core and packed Coffea analysis CPU boundaries differ around source setup and output. The Condor total includes those execution costs in both frameworks.

The two packed Coffea production lanes also yielded a per-source format comparison. On exactly the 1,297 verified files, all weighted source histograms and selections agreed exactly. Both lanes used the same 2-million-entry chunk limit. Accepted source CPU was 12,061.19 seconds on TTree and 10,840.63 on RNTuple, a 10.1% reduction. Uproot requested 55.02 GB and 46.98 GB, respectively. The 174 files that ran on the exact same execute host in both lanes covered 89,482,353 entries. In that subset source CPU fell from 1,512.33 to 1,390.92 seconds, an 8.0% reduction. These measurements use the same-source execution boundary. They exclude whole-job initialization and retry costs, and the lanes used different job plans and remote endpoints.

## Full production

The two original NanoAOD lanes seal all 13,521 files and 6,830,355,418 entries. They use the common 78-direction workload, the same series of sample denominators, and independent atomic recovery and reductions. The Core and packed Coffea batches overlap after a staggered launch. The early overlap saturated one shared execute-host link. Both runs passed verified reduction with complete accepted source coverage and separate accounting of retries. The original unoptimized Coffea measurements remain an historical baseline, and the new work uses the packed processor throughout.

Full jobs started with a common 32 materialized one-core worker cap. At 11:39 EST on December 14, Franklin's `eno8403` averaged 123,329.90 KiB/s receive over three one-second measurements, with 101.03% utilization reported by sar. At 11:40, 18 packed Coffea source workers and 23 grouped Core source workers were on Franklin, along with other verification and profiling activity. Both full caps were lowered to 16, packed Coffea and continuing verification were moved off Franklin for future dispatches, and Core preferred other eligible hosts. Existing executions retained their assignments and receipts. A batch-side read of the NIC confirmed its 1,000 Mbit/s speed. After original assignments had partially drained, the six-second sample at 11:47 averaged 45,515.99 KiB/s and 37.29% utilization. These site observations include other traffic. At 11:58 both source caps returned to 32. Franklin's statically identified slots 1–8 remained eligible for RDF, and the disjoint slots 17–28 were opened to Coffea. The mature native RSS witness peaked at 804,748 KiB. The RDF memory request was set to 1,536 MiB, giving access to 98 eligible idle non-Franklin slots that could not satisfy the unchanged 3,584 MiB Coffea request at the time of inspection. The two format controls also used 1,536 MiB. Within about a minute, 17 native workers were running on Rubin and the r510 machines. After 1,446 complete packed source reports showed a maximum RSS of 1,544,140 KiB, the packed worker request was set to 3,072 MiB and its cap increased to 40. The Franklin slot limits were preserved. The additional eligible slots included the 10 Gb/s r540 nodes. As native resources became available, the Coffea cap rose to 56, 64 and then 72. Franklin's Coffea eligibility remained capped at twelve static slots. The Franklin link averaged 44.78% utilization in a six-second sample following the split. Passive ten-second samples on all eleven then-active execute hosts found headroom on every sampled link, with the highest average at about 37% and a one-second peak near 51% on a 1 Gb/s r510 host. The HN machine carried 140 MiB/s on one 10 Gb/s interface. Some normal XRootD request expirations continued on hosts whose measured local links had headroom. The workload uses the actual allocation timeline across all placement changes for its denominators. [HTCondor late materialization controls](https://htcondor.readthedocs.io/en/25.x/users-manual/submitting-a-job.html) The measured allocation timeline determines slot-seconds, utilization and active elapsed time. The cap defines a scheduling ceiling. Condor event log CPU has one-second precision. Per-process clocks provide a distinct accepted-calculation boundary. ROOT TTree file counters and Coffea Uproot requested bytes retain their distinct I/O meanings. A failed attempt's CPU and allocated time are counted. Input bytes measured for completed sources in failed packed jobs are a lower bound on failed traffic.

### Completed grouped Core TTree campaign

Core accepted exactly 13,521 original files, 6,830,355,418 entries, 125 sample keys and 1,252 weighted slices in ten processes. The first attempt used 721 grouped graphs. It accepted 720 of the planned groups after ordinary redirector recovery. The remaining 32-file W+jets group timed out on different source files through three redirectors. Its 32 files were recovered independently, preserving all unrelated accepted graphs. The final 752 accepted graphs were checked against the complete source set, and all failed attempt intervals remain in the resource accounting.

| Full native TTree result | Original Core | Grouped Core |
|---|---:|---:|
| Submission to verified merge | 2 h 20 m 45 s | 2 h 04 m 00 s |
| Union of source allocations | 7,693 s | 6,981 s |
| Accepted executable CPU | 20.86 h | 11.24 h |
| Condor source CPU including failures | 22.54 h | 11.68 h |
| Allocated source CPU-slot time | 50.96 h | 46.37 h |
| Reduction CPU | 0.54 h | 0.036 h |
| Events per actual Condor CPU-second | 84,194 | 162,457 |
| Events per allocated CPU-slot second | 37,233 | 40,921 |
| Effective allocated CPU utilization | 44.2% | 25.2% |
| Accepted ROOT logical input | 656.54 GB | 656.00 GB |
| Peak native process RSS | 714,040 KiB | 820,576 KiB |
| Peak simultaneous workers | 32 | 40 |

The grouped campaign used 46.1% less accepted executable CPU and 48.2% less Condor source CPU. It used 8.9% fewer allocated source slot-hours. Submission to verified merge fell 11.9%. Overlapping original and interim repair clusters account for the peak above the original 32-job factory cap. Network behavior, host placement and recovery limit the wall-time benefit from reduced CPU. The matched group-size trials provide the separate evidence for the reduction in booking overhead.

The legacy merge uses the arithmetic and runtime of the original campaign. The new merge uses common binary64 mass arithmetic. Their historical comparison flags 29 sumw bins and 22 sumw2 bins across 13 JES slices at the inherited bin tolerance. The largest absolute differences are 0.12330 for sumw and 0.01520 for sumw2. All affected slices conserve integrated sumw within 1.82 × 10⁻¹² and integrated sumw2 within 1.14 × 10⁻¹³. The source-level comparison localized all residuals to 16 adjacent-bin transfers in 15 source groups across five processes. The largest change comes from jesSinglePionECAL_up in a 2016 semileptonic tt̄ event. Replaying the same file with both arithmetic modes moved the mass from 1,180.0000493 GeV to 1,179.9999484 GeV across the 1,180 GeV edge. The selected object indices and the 0.123295558 event weight were unchanged. That weight and its square account for the largest sumw and sumw2 changes. This arithmetic comparison is separate from same-contract Coffea parity.

### Completed packed Coffea TTree campaign and full common-contract comparison

Packed Coffea accepted the same 13,521 original files and 6,830,355,418 entries in 1,242 persistent jobs. It performed 14,131 sealed work items using the qualified 2-million-entry policy and reduced all 1,252 weighted slices. The full comparison agrees on file-level entry counts, raw generator sums, initial skims, and process-level event counts for every published systematic label. Maximum absolute residuals are 9.09 × 10⁻¹³ for sumw and 2.27 × 10⁻¹³ for sumw2. Every bin passed the inherited tolerance, including both flows.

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

In this production comparison, the packed Coffea to grouped Core ratios were 3.21 for accepted analysis CPU, 3.67 for Condor source CPU, and 2.79 for allocated CPU-slot time. These are measured implementation and production results for the same original data and complete public workload. Whole-job CPU includes calibration and interpreter setup, audit receipts and output handling. ROOT and Uproot byte counters have different reader boundaries. Throughput and wall time reflect heterogeneous hosts, changing allocations, ordinary remote retries and some overlap between the two campaigns. The matched single-host trials and the same-input format studies cover narrower computational comparisons.

The earlier mixed optimized Coffea CPU extrapolation is superseded by the measured packed campaign. The historical stock measurements remain useful context for the savings from selective reconstruction and systematic reuse. The proceedings' 66-variation figures describe a separate facility and analysis configuration. [Published proceedings](https://arxiv.org/html/2609.34698v1)

[Reproduction and finalization commands](reproduce.md#grouped-production-and-input-format-controls).

## Framework findings from production qualification

- Core's graph and worker lifetimes can amortize the fixed booking cost across many compatible IC files. A generic receipt that exports the observed file identity, entry range, skim count and generator sum at graph completion would let installed SDK consumers use the same verification without duplicating analysis-specific code. An exact whole-chain commit works with the existing histogram graph.
- ROOT's public RNTuple data source supports the required observable and collection types through an externally provided RDF node. The installed TTree-oriented input configuration can be complemented by a format-aware input factory and by explicit per-source payload metrics from the RNTuple reader actually executing the graph. A minimal metrics witness compares `TFile::GetFileBytesRead()` around one `FromRNTuple` processing loop with page-source counters exposed by an independently opened `RNTupleReader`. The independent reader's counters describe that reader's activity. The analysis receipt therefore leaves the complete RNTuple transport total unknown.
- A seal-time dependency audit should resolve the entire library closure in the execute-node environment. In this deployment the login node lacked the OpenBLAS shared object linked by the qualified SDK's dependency chain. The preflight independently exercises driver loading, exact SDK checksums, and ordinary remote input. This avoids discovering the problem during production.
- Coffea analysis costs depend on both the virtual source read domain and the selected-row batch domain. The repeated same-host tt̄ results support larger physics work items within measured memory bounds. The sparse W+jets stream benefits chiefly from a reused interpreter, immutable correction state, and small compact per-source checkpoints. Sample profiling measured the materialized mass buffers separately from retained PSS so that restart and chunk choices can be based on memory actually attributable to the worker.
- Exact ordered row domains, early shift-invariant feasibility, reuse of unaffected factors and separate JES migration remain portable Coffea optimization strategies. Byte-identical independent and Dask-weighted outputs show that the packed processor does not depend on one executor. The comparison includes scheduler resources and preserves remote retries.
