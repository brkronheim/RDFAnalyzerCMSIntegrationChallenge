# CMS Integration Challenge comparative qualification

The public analysis uses 54 JES and 24 independent weight directions in each MC era. It writes 60 foreign-era nominal replicas for the complete MC axis. This study retains the original NanoAOD files, catalog denominators, configured histogram axes, flows and variances. The stock reference still runs the unmodified upstream processor. Its CHEP-era source is `1c2ac57d5395034e1a708ad16ef19327c3750289`. The public-current source used for the instrumented ablation is `f6cd7e1cf6801cad1a743b332c9deed073b70a00`.

## Selective Coffea execution and PocketCoffea

The separate Coffea processor derivatives are named by their cumulative optimization stages. The implementation retains the upstream calibration payloads, JES dispatch, weight multiplication order and observable. It uses the public-selection definitions from the pinned workshop analysis. [Coffea stages](../scripts/coffea_selective.py)

| Stage | Change |
|---|---|
| Stock | Complete upstream execution |
| Ghosts | Omit computations with no consumer in the histogram workload |
| Copies | Write identical foreign-era slices from the nominal weighted histogram, preserving both moments and flows |
| Invariant | Require the unchanged muon, fat-jet and MET conditions before AK4 calibration |
| Reuse | Reuse nominal JEC across JES shifts and nominal coordinates and unaffected factors across weight directions |
| Selective | Discard AK4 candidates failing invariant ID and eta before JEC |
| Domain | Evaluate nominal pileup and muon factors on the ordered union of accepted rows, adding newly accepted rows on demand |
| Ordered | Evaluate unchanged channel predicates once, require shift-independent AK4 feasibility, then apply each state's own pT-dependent selection |
| Batched | Evaluate the original mass function on the accepted physical-state rows in one call per work item and fill in upstream order |
| Packed | Pack the narrow observable inputs before retaining them and release the work-item cache after filling |

PocketCoffea's source plan separated schema requirements, available fields and actual first reads. Its ordered consumers retained stable row domains through variations, and its histogram preparation reused nominal coordinate and weight inputs. This derivative applies those ideas at the source, correction and histogram boundaries. The IC work-item indices are positions after the invariant cut. The factor cache evaluates a JES-only entrant as soon as a state needs it. It preserves each state's row order and the same per-event factor multiplication. Jet pT, JES acceptance, varied mass and JES-linked b-tagging remain state specific. The local PocketCoffea source pins for these three changes are `ee7b94e5c7c50d0af4610bb7a507e422f1974a96`, `ab294a9053544a20c495ab6494633c7d6fcf8e21` and `84acfa49340d5ac0f1a97963b990f8fbbee2c70c`.

The first attempt reused mutable Awkward wrappers across JES directions and failed the strict stock comparison. The corrected implementation replaces a shifted field on a fresh wrapper. The first consolidated mass batch also retained large backing arrays. The packed route retains only the selected records and can split a source range into work items, following PocketCoffea's observation that a narrow view can still pin a large array. The unbounded batched route remains available for the ablation. [Ablation receipts](../evidence/stage2-coffea-work-profile.json)

## Why the systematic costs differ

The 100,000-entry 2018 semileptonic tt̄ range contains 7,441 events after the trigger and MET skim, 59 after the invariant channel conditions, and 52 with sufficient eligible AK4 jets and a possible tag. Stock Coffea prepares the initial 7,441-row population for each of the 55 physical JES states including nominal. All 139 histogram labels can invoke the observable and weights again, including nominal replicas. Core and bare RDF already share the shift-invariant selection, nominal correction, fixed weight nodes and nominal geometry. Their JES branches retain independent acceptance and b-tagging. Native histogram export copies the foreign labels, so the number of on-disk slices exceeds the number of event-loop actions. [Coffea instrumented work profile](../evidence/stage2-coffea-work-profile.json) [Native graph and correction counts](../evidence/graph-and-correction-counts.json)

The stock and batched instrumented runs below used the same one-core Intel Xeon E5-2650 v4 execute slot and requested 14,177,758 input bytes each. Counts distinguish vector calls from scalar evaluations or event–state rows.

| Operation | Stock | Batched |
|---|---:|---:|
| Candidate event–state rows entering histogram selection | 800,334 | 4,108 |
| Nominal JEC scalar evaluations | 6,866,530 | 700 |
| Shifted JES scalar evaluations | 3,370,842 | 18,900 |
| B-tag scalar evaluations | 35,131 | 17,927 |
| Pileup scalar evaluations | 7,225 | 156 |
| Mass vector calls | 139 | 1 |
| Mass event–state rows | 7,225 | 2,857 |
| Runner CPU | 48.37 s | 13.77 s |
| Process peak RSS | 1,113,984 KiB | 1,737,364 KiB |

The mass call cost fell from 17.56 to 1.04 CPU seconds in the instrumented run. The corrected unbatched domain stage already removed the repeated corrections and evaluated the same 2,857 mass rows in 55 calls. Its mass CPU was 7.35 seconds. The remaining improvement came from consolidating many small Awkward/vector evaluations. Domain reuse alone reduced event-correction CPU from 2.71 to 1.73 seconds relative to the immediately preceding selective mode on the same slot. The work reductions explain much of the original comparison without relying on a generic event-at-a-time versus columnar argument. [Raw instrumented receipts](../evidence/stage2-coffea-work-profile.json)

The separate same-slot 1M-entry workload contrasts show where the stock full-systematic increment originates. All columns here are analysis CPU seconds. These are independent runs, with single-file normalization for this decomposition experiment.

| Active directions | Stock Coffea 2026.11 | Selective Coffea | Core 2b07b1e |
|---|---:|---:|---:|
| Nominal | 22.15 | 22.82 | 12.40 |
| Weight only, 24 | 21.97 | 16.52 | 12.12 |
| Mixed, 8 | 25.00 | 18.81 | 12.56 |
| Mixed, 16 | 32.84 | 19.49 | 11.72 |
| Mixed, 32 | 44.52 | 21.89 | 12.87 |
| JES only, 54 | 117.89 | 32.33 | 14.67 |

Variation booking counts are independent from scalar work. For example, the native readout reports 11,092 nominal JEC evaluations in every row above. The JES-only trial adds 299,484 shifted evaluations, with the expensive event selection already applied. The weight-only trial adds zero shifted JEC calls and still fills every requested weight slice. [Workload contrast receipts](../evidence/stage2-subset-workloads.json)

## Matched 1M-entry local control

The two trials used the same official tt̄ source range, catalog normalization, checksum-verified local copies, reversed execution order and one Intel Xeon E5-2650 v4 execute slot per trial. Both native workers use the same compiled physics and mimalloc. CPU inside the analysis covers Runner for Coffea and the booked native worker scope for RDF. Whole-process CPU additionally covers driver startup, imports and output. Local scratch staging is outside both columns. [CPU and I/O receipts](../evidence/stage2-paired-local-cpu.json) [Physics parity](../evidence/stage2-paired-local-parity.json)

| Full 78-direction analysis | Analysis CPU, trials in s | Whole-process CPU, trials in s |
|---|---:|---:|
| Stock Coffea 2026.4, CHEP-era source | 126.70, 119.66 | 145.14, 134.42 |
| Stock Coffea 2026.11, same source | 121.76, 128.42 | 136.15, 144.12 |
| Batched Coffea 2026.11 | 46.79, 44.55 | 61.54, 60.23 |
| Core 2b07b1e | 13.91, 12.96 | 14.33, 13.33 |
| Bare RDF | 13.54, 14.86 | 13.85, 15.18 |

The batched derivative closed much of the measured gap, from about 9.3× to about 3.4× in the median analysis CPU against Core for this TTbar range. Its 1M-entry peak was about 7.9 GiB because of retained backing buffers. The batched measurements report an algorithmic ablation with that resource cost. A separate packed, bounded-worker lane measures the feasible production choice. The same matrix measured 23.55 and 23.93 s stock nominal CPU, 20.93 and 23.29 s batched nominal CPU, and 11.47 and 13.05 s Core nominal CPU. The matched native pair differed by less than one second in median analysis CPU in this experiment.

A subsequent reversed pair compared compact packing against 200k chunking on the same logical input. Packed whole-file execution took 26.52 and 26.89 analysis CPU seconds and peaked at about 1.44 GiB. It agrees exactly with stock across every histogram bin in these trials. The 200k profile used 64.35 and 61.45 analysis CPU seconds with comparable peak RSS. Stock at the same 200k chunk size used 292.09 and 273.76 seconds. The broad whole-file batched measurements remain in the ablation to show the memory failure mode. For this source, the fastest measured complete Coffea result is about 2.0× Core inside the analysis and about 3.0× for the complete process. The production cohort retained a conservative chunk cap during recovery across different processes and event populations. [Packed CPU and memory](../evidence/stage2-packed-paired-cpu.json) [Matched packed outputs](../evidence/stage2-packed-paired-parity.json)

The I/O floor requested the same 27 native physics branches over a checksum-verified local copy. Uproot materialization used 13.27–13.42 CPU seconds. Eager per-entry TTree branch reading used 35.35–35.83 seconds with the 32 MiB cache and 35.45–35.83 seconds with ordinary ROOT. The native end-to-end graph conditionally demands several columns, so the eager read floor and the native graph represent different materialization workloads. The upstream Coffea skim alone used 7.72 Runner CPU seconds and requested 5.82 MB. The projected virtual Coffea run observed the same 28 materialized buffers and the same requested bytes as the ordinary virtual run. The narrow form includes schema-mandatory muon charge. [Read, projection and skim controls](../evidence/stage2-delivery-and-skim.json)

![Paired analysis CPU and systematic work counts](../evidence/stage2-work-and-cpu.svg)

## Precision and Python authoring

The original arithmetic remains selectable on both sides. The shifted 2,580 GeV boundary event was 2,579.9997043 GeV in stock Coffea and 2,580.0000346 GeV in the original native run. The binary64 constituent replay gave 2,579.9999371 GeV. The encoded inputs stay fixed. Single-precision intermediate four-vectors followed by invariant-mass subtraction amplify cancellation, especially at low mass. The independent binary64 contract promotes all constituents before four-vector arithmetic and uses the same operation order. [Legacy event and arithmetic witness](../evidence/signal-float-precision-witness.json)

The 497,000-entry signal replay has 20,206 nominal selected entries and 40,417 selected nominal/JES-diagnostic rows. Five entries enter only under `jesRelativeBal_down`. The full stock, optimized and native binary64 histograms agree exactly for this source range. In the two audited states, object identities, jet momenta, correction factors, weights and masses also agree exactly. [Native event comparison](../evidence/stage2-signal-binary64-native-event.json) [Optimized Coffea event comparison](../evidence/stage2-signal-binary64-optimized-event.json)

The independent Python MC graph books selection and binary64 reconstruction as Numba kernels, calls the same compiled correctionlib bindings, and asks Core to book the full histogram inventory. It processed the same signal file as two disjoint 248,500-entry ranges in one persistent session. The reductions agree on 139 slices and selected counts, within 8.44 × 10⁻¹⁵ in sumw and 9.98 × 10⁻¹⁸ in sumw2. The second job compiled zero new Numba kernels and reported 169 compilation-cache hits. The fresh rerun of the first range returned identical histograms. This is a signal-file authoring qualification with compiled corrections. The UChar_t fixture shows direct byte-vector compilation failing on Core `08117ac48`, and replay through the widened contiguous vector returning the expected result. [Python qualification and bridge fixture](../evidence/stage2-python-mc.json)

## Remote input boundaries

The finalized 6.83B-entry production used the stage-two Core SDK and original ROOT transport. Summed accepted child wall time was 177,701 s out of 183,447 allocated slot seconds. Booking accounted for 43,696 s, the event loop 130,895 s, and histogram export 965 s. The file-size class below 50,000 entries contains 4,193 files. Its median child wall time is 4.21 s, with median booking 2.58 s. This helps explain why grouping and startup amortization matter. The event-loop phase includes both remote reads and analysis, while the wrapper residual also includes transfer, retries and failed attempts. [Finalized accounting decomposition](../evidence/stage2-production-decomposition.json)

The later Core `08117ac48` transport witness processed 2,142,299 events across 16 same-sample W+jets files in two reversed-order trials. Every transport lane matched all 139 native slices, including both moments and flow bins. ROOT's ordinary, asynchronous-basket and asynchronous-open wall results varied with trial placement. XrdAdaptor lookahead returned 20.60 and 20.74 s versus 58.38 and 39.96 s without lookahead. Its full requested payload rose from 157.67 MB to 229.35 and 246.97 MB. ROOT's TFile counter reports 43 kB for the adaptor lanes, so the structured receipt uses the independent adaptor transport counters. The ordinary ROOT lane reached 20.66 s in the second trial. This is evidence of lookahead against the same adaptor baseline, with a transport byte cost and a wide range of ordinary ROOT wall times. [Transport receipts](../evidence/stage2-candidate-transport.json) [Transport parity](../evidence/stage2-candidate-transport-parity.json)

The candidate Core file-grouping experiment held 16 W+jets files, systematics and output coverage constant and varied one, four and 16 files per native graph. The one-file processes used 40.6 and 40.3 whole-process CPU seconds in total. Four files per graph used 14.0 and 15.0 seconds. One 16-file graph used 7.7 and 8.3 seconds. The respective serial wall sums were 69.9/74.7, 28.8/33.8 and 26.2/55.0 seconds. The group reductions match within their floating-point tolerance. The elapsed spread makes startup CPU amortization clearer than the WAN wall benefit for a larger chain. The grouped experiment keeps whole-chain receipts. The existing per-file coverage records remain the production acceptance basis. [Grouping and reduction receipts](../evidence/stage2-file-grouping.json)

A separate 250,000-entry Coffea pair used the corresponding original TTree and published RNTuple with the complete systematic workload. All output bins and both moments agreed exactly. Runner CPU was 12.58 and 11.50 s respectively and Uproot requests were 32.69 and 27.60 MB. The wall times of 39.07 and 21.72 s are single remote observations. [Matched product receipts](../evidence/stage2-rntuple-matched.json)

Direct RDF with the same compiled kernels also verified all 139 slices across both input products, including exact bookkeeping and histogram parity. Native analysis CPU was 4.84/4.79 seconds for TTree and 1.62/1.61 seconds for RNTuple in reversed trials. Event-loop wall time was 8.11/6.08 and 1.28/13.84 seconds respectively. ROOT's TFile byte counter on the RNTuple route observes only part of the transport, so those byte totals are unsuitable for a format bandwidth comparison. [Direct RDF format receipts](../evidence/stage2-rdf-rntuple.json) [Exact format parity](../evidence/stage2-rdf-rntuple-parity.json)

## Historical comparison boundary

The public February and April history already contains per-era JES and weight source construction. The May b-tag fix changes a linked JES evaluator key and leaves its direction count unchanged. Public branches, the format and metrics notebooks, the workshop and the proceedings do not identify an exact 66-direction list and full production revision. The published rates of 85,800 and 12,600 events per actual CPU-second describe their nominal and systematic runs. The UMD comparison retains its explicit public 78-direction identity and separately reports CPU, allocated slot time and elapsed time. [May b-tag correction](https://github.com/iris-hep/integration-challenge/commit/c7d31603561cd27d9fea151b43a9bb652c7618e0) [CHEP proceedings](https://arxiv.org/html/2609.34698v1)

## HTCondor scaling

All four native allocations processed 48,595,105 entries in 113 official files across 61 sample keys. The named execute pool used Intel Xeon Gold 5420+ workers with one logical CPU per job. Every lane returned the same reduced histogram hash after three source-range retries across the one- and eight-worker runs. The logged CPU uses whole seconds per attempt. The receipt CPU measured inside the accepted executable is more precise and remains separately available. [Scaling summary](../evidence/stage2-native-scaling.json)

| Peak workers | Active union | Allocated slot seconds | Accepted executable CPU s | Active events/s | Events per allocated slot second |
|---:|---:|---:|---:|---:|---:|
| 1 | 1,324 s | 1,324 | 476.14 | 36,703 | 36,703 |
| 4 | 400 s | 1,284 | 456.11 | 121,488 | 37,847 |
| 8 | 229 s | 1,396 | 471.52 | 212,206 | 34,810 |
| 16 | 111 s | 1,238 | 481.19 | 437,794 | 39,253 |

The measured active speedups are 3.31×, 5.78× and 11.93× at peaks of four, eight and 16 workers. Per-slot throughput remains within about 7% of the one-worker lane. Submit-to-terminal time includes queueing, transfers and retry gaps, so it is 1,892, 414, 876 and 119 seconds respectively. The independently measured comparison reduction took about 52 CPU seconds per lane on the large-source verifier. Other campaigns shared the execute pool during the comparisons. [1-slot log accounting](../evidence/stage2-native-scaling-1-slots.json) [4-slot log accounting](../evidence/stage2-native-scaling-4-slots.json) [8-slot log accounting](../evidence/stage2-native-scaling-8-slots.json) [16-slot log accounting](../evidence/stage2-native-scaling-16-slots.json)

In the targeted event study, QCD, W+jets, diboson and Drell–Yan source ranges contributed 22, 1,153, 2 and 666 nominal channel entries respectively. The stock, packed and Core comparisons matched in all three years with the fixed binary64 contract. The audit verifies selected object indices and correction factors for nominal and the selected JES and muon-ID weight directions. [Targeted event audits](../evidence/stage2-stratified-event-audit.json)

## Stratified comparison

The sealed cohort covers 130,455,016 entries across 268 official whole files and every one of the 125 sample keys. The strata span all ten processes in all three years. The plan selects at least one hash-ranked file per key, then tops up year and process strata using catalog population. There are 139 source files with nonzero nominal channel entries. Stock and optimized Coffea match within the preset tolerance on all files, including category order, flows and sumw2. The legacy native comparison matches 266 files. The other two files each have a single affected JES slice spanning two adjacent bins. The previously identified signal event crossed 2,580 GeV. The new tt̄ event under `jesSinglePionHCAL_down` crossed 1,320 GeV, with masses of 1,320.0001847 GeV in stock Coffea and 1,319.9998599 GeV in native Core. Its weight of 0.0347939636 accounts for both shifted bin contents and its squared weight accounts for both shifted variances. The unexplained residual is below 3.34 × 10⁻¹⁶. The common binary64 replay matched all 139 slices for this 1,320,000-entry source, and the resolved signal and tt̄ event weights, objects and migrations remain documented alongside the original arithmetic. [All source-range comparisons](../evidence/stage2-stratified-file-parity.json) [tt̄ migration attribution](../evidence/stage2-ttbar-legacy-bin-migration.json) [tt̄ binary64 replay](../evidence/stage2-ttbar-binary64-histogram-parity.json)

Runner CPU was 11,706.8 seconds for stock Coffea 2026.11 and 5,742.6 seconds for the accepted optimized cohort. The latter combines 62 completed whole-file batched runs and 206 packed runs following the memory recovery. The corresponding successful and failed Condor attempt CPU totals were 15,939 and 9,611 seconds, respectively. The measured Uproot request totals were 12.33 GB and 11.71 GB. This comparison covers all sample keys, with deliberately elevated representation of small samples through the per-key floor. A year/process reweighting gives estimated full-catalog Runner CPU of 155–167 hours for stock and 82–86 hours for the mixed optimized configuration. The estimate depends on whether the strata are weighted by files or entries. Full-catalog external runs would also require batch startup, retries, staging and reduction. [Cohort strata and estimated resources](../evidence/stage2-stratified-coverage.json) [Stock accounting](../evidence/stage2-stratified-stock-accounting.json) [Optimized accounting](../evidence/stage2-stratified-optimized-accounting.json)

## Persistent Dask execution

The same nine-file, 7,960,821-entry cohort ran on three Dask workers across three execute hosts with a separate coordinator using mutual TLS. The upstream virtual-array Runner used 36 chunks of at most 250,000 entries and accumulated 1,222.69 worker CPU seconds. Genuine Dask-Awkward with the packed processor used 20 partitions of at most 500,000 entries and accumulated 280.94 worker CPU seconds. The measured lane walls were 573.59 and 289.31 seconds, including source graph creation. The native same-source control used 60.05 seconds of executable CPU in a single slot, with standard ROOT transport. These observed numbers include different chunking, transport and worker placement. The coordinator charges 10.51 and 19.90 Python CPU seconds inside the two lanes, with the scheduler and other worker time recorded in Condor. [Virtual and native comparison](../evidence/stage2-distributed-virtual-native.json) [Packed Dask parity and accounting](../evidence/stage2-distributed-persistent-awkward.json)

The packed and virtual histograms agree by explicit axis label within 8.89 × 10⁻¹⁶ in sumw and 4.17 × 10⁻¹⁷ in sumw2. The native comparison to virtual agrees to similar precision. Dask reduction order can change the raw growth-axis ordering. The canonical export writes sorted process labels, then nominal followed by sorted variations. Reordering both exports gives identical axes and leaves the measured moment residuals unchanged. The Dask-Awkward source lane has no equivalent transport-byte counter in these receipts. The virtual Runner requested 833.3 MB and the matched ROOT input counter recorded 806.3 MB. [Canonical axis evidence](../evidence/stage2-distributed-canonical-axes.json)

The first two broader Dask-Awkward launches encountered XRootD read timeouts. A subsequent explicit XRootD source lane completed stock Dask-Awkward before the coordinator expired in a later lane. Shared checkpoint paths now preserve completed lanes independently of the scheduler's final output transfer. The successful packed run used this checkpoint route and an ordinary alternate CMS redirector.

## Python orchestration of compiled physics

The separate compiled-kernel Python graph executes the same analysis using C++ selection, reconstructed mass and calibration functions through Python graph definitions. On the two matched signal ranges, its 139 slices were bit-for-bit identical to the Python/Numba authoring lane. On the same execute slot, analysis CPU for Python/Numba was 15.00 and 11.10 seconds, versus 11.68 and 9.76 seconds with the compiled physics calls. The first Numba graph compiled seven kernels; the second used the compilation cache. The compiled-physics lane still performs ROOT booking and C++ expression compilation. [Matched authoring modes](../evidence/stage2-python-authoring-modes.json)

The same 48,595,105 source entries also ran through independent packed Coffea workers on the Gold 5420+ nodes, with a one-million-entry maximum work item. Caps of four and eight reached 37,906 and 60,744 active events/s. They used 2,786 and 2,901 Condor CPU seconds including startup, and 4,528 and 5,394 allocated slot seconds. Runner CPU was 1,459.09 and 1,534.04 seconds. The stage-two Core worker CPU boundaries on this cohort were 456.11 and 471.52 seconds, before separate reduction. The throughput difference is larger at the batch boundary because the per-file Python startup costs recur within jobs. The eight-worker Core lane had a recovery gap and took 876 seconds submit-to-terminal, compared with 810 seconds for eight-worker Coffea. Its active union was 229 seconds, compared with 800 seconds for Coffea. [Four-worker Coffea accounting](../evidence/stage2-coffea-scaling-4-accounting.json) [Eight-worker Coffea accounting](../evidence/stage2-coffea-scaling-8-accounting.json)

![Native active throughput and allocated CPU-slot timeline](../evidence/stage2-native-scaling.svg)

The independent-process and persistent-interpreter Coffea witnesses used the same 16 W+jets files and exact catalog normalization. Worker CPU was 277 seconds with a fresh Python process per file and 133 seconds with one persistent interpreter. Active elapsed time was 424 and 306 seconds respectively. Every per-file histogram matched. Reported Python RSS rose from a peak of about 1.04 GiB across the fresh processes to 1.27 GiB for the persistent process. Mean per-file Runner CPU did not fall, which locates this gain at the interpreter and driver lifecycle boundary. [Fresh-process accounting](../evidence/stage2-coffea-independent-workers.json) [Persistent accounting](../evidence/stage2-coffea-persistent-workers.json) [Per-file parity](../evidence/stage2-coffea-persistence-parity.json)

The Numba and compiled-kernel Python graphs also matched in one session across a 2018 signal range and a separate 2017 Drell–Yan file. The independent normalization and calibration objects changed, and the second graph compiled zero new Numba signatures. [Two-file authoring witness](../evidence/stage2-python-multifile.json)
