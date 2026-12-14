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

Each column covers the same 32 W+jets files and 4,359,056 entries. The two trials reverse the grouping order. All group sizes matched the weighted bins and selection counts. Summed booking wall time fell from 95.68–105.81 seconds with single-file graphs to 2.53–3.57 seconds with one 32-file graph. WAN wall time remained variable.

In the interleaved 16-file W+jets transport comparison, all five alternatives matched the ordinary ROOT weighted output. Plain ROOT, synchronous basket cache, asynchronous basket cache, asynchronous open and the adaptor variants used 7.71, 7.77, 7.69, 7.80, 8.70 and 10.72 executable CPU seconds. ROOT asynchronous open completed in 24.05 seconds and plain ROOT in 78.43 seconds in that sequence. Adaptor lookahead took 27.31 seconds and requested 244.89 MB, compared with 158.67 MB and 46.78 seconds without lookahead. The standard ROOT logical byte counter was 158.71 MB. Adaptor TFile counters saw only 43 kB, so the adaptor comparison uses its structured transport payload and handoff counters.

The standard ROOT FNAL route processed the separate 130,455,016-entry stratified qualification over 268 files and all 125 sample keys. At an eight-worker cap, 125 graphs used 1,093.98 executable CPU seconds, with 442 seconds of active time and 3,267 allocated CPU-slot seconds. All graphs were accepted on first attempt. The full native plan uses the same transport and one graph per job, with a target of 16 million entries and a ceiling of 32 files. On the full plan the median graph contains 13.20 million entries and 15 files. The transport experiment measured variable wall time and an adaptor traffic increase. The full plan keeps the ordinary ROOT route qualified on the broader cohort.

## RNTuple availability and equivalence

Both pinned public copies of `example_cms/rntuples.json` enumerate 13,067 matching sample-and-basename candidates with 6,140,570,359 expected original entries. The corresponding original TTree catalog has 454 additional files and 689,785,059 additional entries across 50 sample keys. A read-only listing of all 125 published sample directories at the serving Nebraska endpoint found 13,083 original basenames, 16 additional candidates representing 28,972,112 entries. The observed namespace still lacks mapped products for 438 original files representing 660,812,947 entries, and the additional files require content verification. Qualification compares ordered run, event and luminosity block values plus every required analysis branch, including jagged counts and exact primitive representations, over each whole file. Verification receipts also retain both file UUIDs, sizes and file compression metadata. A matched cohort uses complete TTree sample denominators. No full-dataset conversion was launched. [Public CMS IC sources](https://github.com/iris-hep/integration-challenge)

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

The larger directly verified format cohort has 307 files and 166,976,027 entries. A separate, source-stratified verification pass includes up to 659.9 million proposed entries. Some conversions absent from the published list initially returned empty reads through the regional redirector, although direct XRootD checks could read their ROOT headers. These files require an ordinary remote retry and complete branch verification before acceptance.

## Full production

The two original NanoAOD lanes seal all 13,521 files and 6,830,355,418 entries. They use the common 78-direction workload, the same series of sample denominators, and independent atomic recovery and reductions. The Core and packed Coffea batches overlap after a staggered launch. The early overlap saturated one shared execute-host link. Their full measurements require verified reduction and complete accounting of retries. The original unoptimized Coffea measurements remain an historical baseline, and the new work uses the packed processor throughout.

Full jobs started with a common 32 materialized one-core worker cap. At 11:39 EST on December 14, Franklin's `eno8403` averaged 123,329.90 KiB/s receive over three one-second measurements, with 101.03% utilization reported by sar. At 11:40, 18 packed Coffea source workers and 23 grouped Core source workers were on Franklin, along with other verification and profiling activity. Both full caps were lowered to 16, packed Coffea and continuing verification were moved off Franklin for future dispatches, and Core preferred other eligible hosts. Existing executions retained their assignments and receipts. A batch-side read of the NIC confirmed its 1,000 Mbit/s speed. After original assignments had partially drained, the six-second sample at 11:47 averaged 45,515.99 KiB/s and 37.29% utilization. These site observations include other traffic. The post-edit workload uses the measured allocation timeline for its denominators. [HTCondor late materialization controls](https://htcondor.readthedocs.io/en/25.x/users-manual/submitting-a-job.html) The measured allocation timeline determines slot-seconds, utilization and active elapsed time. The cap defines a scheduling ceiling. Condor event log CPU has one-second precision. Per-process clocks provide a distinct accepted-calculation boundary. ROOT TTree file counters and Coffea Uproot requested bytes retain their distinct I/O meanings. A failed attempt's CPU and allocated time are counted. Input bytes measured for completed sources in failed packed jobs are a lower bound on failed traffic.

[Reproduction and finalization commands](reproduce.md#grouped-production-and-input-format-controls).
