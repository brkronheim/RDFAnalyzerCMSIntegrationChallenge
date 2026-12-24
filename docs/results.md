# Validation and performance evidence

## Completed full public inventory

The stage-two Core SDK at `2b07b1e942dead256ab1f746b3f4e66ab203cee1` processed the complete public NanoAOD TTree inventory from UMD. The deployed analysis revision was `6c3285156e563977bd391815f7bc5a45bd99d3a4`. The accepted ledger contains 13,521 whole-file ranges and 6,830,355,418 entries across 125 sample keys. The analysis retained 297,702,672 entries after the initial skim and selected 1,036,369 for its nominal channel. The reduction verified 1,252 weighted histogram slices across ten processes, with 20 physical bins, underflow, overflow and sumw2. [Full campaign receipt and resource summary](../evidence/full-public-campaign-summary.json) · [Allocated-worker timeline](../evidence/full-campaign-timeline.png)

| Boundary | Measured resource use |
|---|---:|
| First submission to checksum-verified merged result | 2 h 20 m 45 s |
| Source submissions through all terminal recovery jobs | 2 h 9 m 36 s |
| Union of source worker allocation intervals | 2 h 8 m 13 s |
| Source CPU-slot hours integrated from actual allocations | 50.96 h |
| Accepted native executable CPU | 20.86 h |
| Condor source CPU including startup and failed attempts | 22.54 h |
| Separate staged reduction | 8 m 50 s elapsed, 0.54 worker CPU-hours |

The source campaign reached 32 simultaneously allocated one-core workers. Nine worker attempts ended unsuccessfully. A first targeted retry recovered one file while the primary allocation was still active, and the final two-slot retry recovered the remaining eight files through the CMS global redirector. The accepted ledger contains each source once. Condor charged 998 rounded CPU-seconds to unsuccessful attempts, including useful work in shards that also returned accepted files. The 34 execute-node reducer jobs completed at a peak of eight workers and their staged outputs passed checksum checks. The earlier verified serial-versus-staged test measured maximum differences of 3.55 × 10⁻¹⁵ in sumw and 2.22 × 10⁻¹⁶ in sumw2. [Reduction parity](../evidence/staged-reduction-parity.json) · [Coverage and checksum rejection controls](../evidence/merge-rejection-witness.json)

The full Core run delivered 887,866 input events per active source second, 90,973 per accepted executable CPU-second, 84,194 per accumulated Condor source CPU-second including failed attempts, and 37,233 per allocated logical CPU-slot second. Accepted executable CPU cost was 0.00305 hours per million entries. ROOT counted 656.54 GB read from accepted inputs, about 96.1 bytes per entry and 85.3 MB per active second. Worker histogram artifacts occupied 958.1 MB before batch reduction, and the merged histogram JSON occupied 2.24 MB. Peak native process RSS was 714,040 KiB. The scheduler's concurrent RSS samples peaked near 8.1 GiB across active jobs. Source startup and output accounting include 103 and 283 CPU-slot seconds for the recorded input delivery and output delivery intervals. The executable's summed booking, loop, and histogram-write wall times are recorded in the raw resource summary. Failed-attempt WAN bytes and physical-core occupancy were unavailable. [Recorded resource boundaries](../evidence/full-public-campaign-summary.json)

The external Coffea-Casa narrow-branch campaign reports 12,600 events per actual CPU-second and 9,500 per allocated CPU-second with its historical 66-state selection. Its nominal row reports 85,800 and 28,900. The UMD figures describe the public 78-direction-per-era workload over remote XRootD, with at most 32 one-core batch workers, while the published facility used 800 single-core workers and co-located XCache. The matched UMD controls below establish the framework comparison under shared source ranges. [Published benchmark definitions](https://arxiv.org/html/2609.34698v1#S3)

## Source agreement

The May and September public pins resolve to exactly the same sample keys and file identities. A throttled CMS DAS query over 159 underlying DBS datasets found all 13,521 LFNs, all marked valid. The exact public-source totals are 6,830,355,418 events and 10,721,822,913,805 bytes. The 11-file execute-node pilot verified actual ROOT access across data and signal plus the major background groups.

The published, historical setting used 800 single-core Dask workers co-located with XCache in Kubernetes at Coffea-Casa. The paper defines CPU event rate as events per accumulated CPU-second and total event rate per core as events divided by elapsed time and the fixed allocation. It reports 85,800 and 28,900 respectively without systematics, and 12,600 and 9,500 with its 66 variations. The latter row's nominal wall time is approximate. The paper's 9,500 rate with 800 cores and 6.83 billion events implies about 15 minutes, while Table 1 prints about 20 minutes. Retain the published metrics as separate reported values. The external comparison also includes differing worker hardware, compressed input traffic, calibration provenance, task sizes, worker persistence and full-axis workload. [Proceedings Tables 1–2](https://arxiv.org/html/2609.34698v1#S3) · [Coffea-Casa facility presentation](https://indico.cern.ch/event/1471803/contributions/6968297/attachments/3281399/5864180/IC%20at%20cc%20-%20CHEP%202026-3.pdf)

## Physics parity

The first 40,000 entries of one official 2018 tt̄ semileptonic file gave 2,941 skimmed events, 26 nominal channel events, and 2,051 selected event–active-variation rows. Both native routes matched the Coffea keys, object indices, corrected selected jet pT, individual factors and final weights. Three JES directions each lose one event. The largest mass difference is 0.000510 GeV, consistent with float operations in the NanoAOD four-vector components. The event-level tolerance for mass was 2 × 10⁻⁶ relative plus 0.0001 GeV absolute. Both implementations matched all 139 histogram slices exactly in sumw and sumw2 including flows, without requiring the histogram tolerance.

On the first 1,000,000 entries of the same file, the nominal and complete configured workloads again match exactly for both native routes. The overflow content is nonzero and identical. Normalization in these source-range comparisons uses the whole source file's 1,294,000 entries under the explicitly labeled smoke denominator. The 28-file distributed cohort uses the exact full-sample catalog denominator.

The modern Coffea 2026.11 virtual-array and genuine Dask-Awkward outputs matched the historical-derived Coffea run for 40,000 entries. The one-partition Dask output was byte-identical. The two-partition reduction changed sumw by at most 7.11 × 10⁻¹⁵ and sumw2 by 5.68 × 10⁻¹⁴ from summation order, with the same category order and bin edges.

## One-million-entry UMD comparison

These figures come from one matched single-slot allocation on an Intel Xeon X5650. All paths stream the same NanoAOD TTree through the same CMS redirector. Parent-process wall seconds include each launched child's startup and output. Native CPU is measured inside the executable from main entry through ROOT output. Coffea CPU covers the upstream Runner and postprocessing, with source metadata open and Python startup outside that counter. This gives a conservative CPU comparison for the stock Coffea implementation.

| Workload | Route | CPU s | Full child wall s | Events per measured CPU-s |
|---|---|---:|---:|---:|
| Nominal | Direct RDF | 14.63 | 32.60 | 68,365 |
| Nominal | Core histogram bank | 13.77 | 30.00 | 72,624 |
| Nominal | Upstream Coffea 2026.4 | 27.32 | 71.77 | 36,607 |
| Public configured systematics | Direct RDF | 16.83 | 34.86 | 59,431 |
| Public configured systematics | Core histogram bank | 15.20 | 31.84 | 65,805 |
| Public configured systematics | Upstream Coffea 2026.4 | 165.30 | 214.37 | 6,050 |

The full workload on this file used 10.9× less measured CPU time with Core than with the stock upstream Coffea runner. The comparison includes Coffea's original ghost work, repeated foreign-year fills, and correction application. Native output copies the identical foreign nominal bins. Standard ROOT requested about 123 MB for Core and 125 MB for bare RDF. Uproot reported 123 MB for Coffea, so source format and analysis input scale are equivalent here. Coffea CPU grew by 6.05× from nominal to all states. Core CPU grew by 1.10× in the same allocation. More representative data, background and hardware strata are needed to interpret the per-file ratio as a production advantage.

Three interleaved full-workload native trials on one separate slot gave medians of 15.50 CPU s for the bank, 15.47 s for interleaved Core, and 16.88 s for direct RDF. The bank and interleaved booking differences were smaller than the spread of their worker runs. The workload contains one official observable. Nominal, weight-only, kinematic-only, and mixed 8/16/32 label runs remain in the raw records.

A linkage audit established that the early Core measurements used mimalloc and the early bare executable used the system allocator. On the corrected one-slot repeated comparison, both executables linked the exact same allocator object and matched Coffea in all 139 slices. The two Core bank trials took 10.89 and 13.32 executable CPU-seconds, and bare RDF took 10.64 and 11.36. The trial ranges overlap. The original native ratios retain their measured configurations and include the allocator difference. [Matched allocator trial receipts](../evidence/allocator-matched-native-range.json)

The 40,000-entry graph witness counted 527 RDF nodes with Core and 472 with direct RDF for all states. Each booked 82 actions including the three counters, had 57 filter nodes and traversed the input once. Both performed the same correction evaluations in every tested state subset. In the full graph, the counters recorded 554 nominal JEC evaluations, 14,958 shifted JEC evaluations, 7,588 b-tag, 234 muon and 78 pileup evaluations. The JES and weight-only graphs have 57 and 3 filter nodes respectively. The nominal channel audit selected exactly one muon and one AK8 jet per event, with three to eight selected AK4 jets on this range. [Graph and correction counts](../evidence/graph-and-correction-counts.json) · [Object multiplicities](../evidence/ttbar-40k-object-multiplicities.json)

The standalone I/O floor materialized all declared narrow MC branches on the same range. On the separate Rubin execute node, the ROOT exact basket-cache control reduced observed ROOT read calls from 26 to 19 and bytes from 123.45 MB to 122.52 MB. Uproot requested 122.51 MB. The ROOT read-floor route reads the declared branches for every input entry. The native analysis demand-loads branches through its selections, so its CPU can be lower than the separate read-floor route.

The public weight-only Coffea control used 31.10 Runner CPU-seconds for 24 active directions. The JES-only control used 132.97 seconds for 54 active directions. Both native routes matched all bins in each control exactly. The tests ran in separate single-slot jobs. The modern 2026.11 virtual-array Runner used 168.14 CPU-seconds for the same full systematic range in a separate job and wrote a byte-identical histogram to the 2026.4 Runner. [Coffea subset records](../evidence/coffea-systematic-subset-trials.json) · [Modern and derivative records](../evidence/coffea-derivative-and-modern-parity.json)

The frozen and stage-two SDKs both reproduced all 139 slices exactly. Two interleaved comparisons on an Intel Xeon Gold 5420+ with each SDK's interleaved booking gave median executable CPU of 12.01 seconds for the frozen Core SDK and 11.71 for the SDK with grouped histogram booking. The comparison qualifies the pinned SDKs and has two observations per configuration. [Pinned SDK trials](../evidence/frozen-stage2-sdk-trials.json)

The separately installed, qualified v1.2.0 candidate at `08117ac48ab63f5b2ae21485c8a06dc1f330a3f1` also matched Coffea exactly on all 139 slices. Two bank-booking trials with standard ROOT and the same allocator on one Xeon Gold 5420+ slot gave median CPU times of 12.09 seconds for the candidate and 12.27 for stage two. Both trials varied more than the difference in medians. The full production campaign uses the original stage-two pin. [Paired candidate trials](../evidence/core-v12-candidate-paired-trials.json)

The single-slot XrdAdaptor witness also matched every histogram. Standard ROOT analysis runs took 31.49–38.54 executable wall seconds and adaptor runs took 33.83–39.75 on the same slot. The adaptor's own transport counter reported 122.98 MB per trial, close to the 123.03 MB ROOT observed with its ordinary route. ROOT's TFile counter under the adaptor covered only 42.9 kB, so it cannot stand in for adaptor traffic. The separate 32 MiB analysis basket-cache points read 135.52 MB with either prefetch setting and took 25.77 and 31.18 wall seconds. In the two-file raw-read witness, the next remote file was already open when needed in both asynchronous trials. Both schemes read 125.04 MB, and median elapsed time was 56.61 seconds with asynchronous opening and 58.25 with synchronous opening. These tests qualify the one-thread transport and illustrate timing dispersion. [Native transport trials](../evidence/native-transport-trials.json) · [Two-file asynchronous opening](../evidence/multi-file-async-open-trials.json)

## UMD batch and accounting

| Verified Core cohort | Files | Entries | Successful worker CPU s | Allocated slot s | Submit to terminal s | Peak simultaneous workers |
|---|---:|---:|---:|---:|---:|---:|
| Site and merge pilot | 5 | 3,219,365 | 49.52 | 108 | 48 | 4 |
| Catalog-normalized cohort | 28 | 22,163,797 | 242.79 | 555 | 90 | 8 |

The catalog cohort accumulated 91,286 events per worker CPU-second and 39,935 per allocated slot-second, with a peak reported process RSS of 703,868 KiB. ROOT file counters reported 2.28 GB. Condor supplied the allocation timeline; task queueing contributes to submit-to-terminal elapsed time. Allocation seconds come from integrating actual execution intervals and their allocated CPUs. Failed deployment attempts are retained and excluded from accepted file counts.

The identical 28-file cohort reduced to identical bins at each concurrency tested. Execute hosts were scheduled by the pool, and the one-slot trial includes idle intervals between jobs. Active processing is the union of allocation intervals. [Scaling receipts](../evidence/catalog-cohort-scaling.json)

| Maximum workers | Submit to terminal s | Active s | Allocated slot s | Accepted executable CPU s | Active speedup |
|---:|---:|---:|---:|---:|---:|
| 1 | 592 | 519 | 519 | 251.83 | 1.00× |
| 4 | 185 | 179 | 563 | 251.68 | 2.90× |
| 8 | 90 | 88 | 555 | 242.79 | 5.90× |

Scaling these observed rates to the public catalog gives about 20.8 successful worker CPU-hours, 47.5 allocated slot-hours, and 0.70 TB of bytes requested through ROOT. The histogram size forecast from the 28-file sample is about 1.1 GB before reduction, excluding receipts and logs. These are sample-based forecasts. The published file-size mix includes many small W+jets files, so open times and batch tails can materially change the full campaign.

The exact historical 66-state run remains an external reference. Qualification measurements on UMD use the explicit public configuration and its 78 active directions per MC era.

## Additional matched controls

The complete 11-file Coffea cohort covered 5,297,638 events in all three years, with the catalog-normalized source denominators. Every materialized weighted bin and variance matched Core exactly. The DY, diboson and QCD representatives in this cohort had no channel fills, and their native slices were zero. On the 22,163,797-event cohort, the complete Core and bare RDF reductions agree exactly for all 1,252 slices across ten processes. Core used 242.79 worker CPU-seconds and direct RDF used 328.01. The cohorts occupied different slot counts and host mixes.

On the repeated comparison with matched mimalloc and a four-slot cap, Core used 251.68 accepted executable CPU-seconds and bare RDF used 245.68. Every reduced bin and variance across the 1,252 slices again matched exactly. Bare RDF's first WAN attempt on one signal file timed out on a UCSD replica. Only that source was retried successfully through the CMS global redirector. The integrated bare RDF allocation consumed 779 slot-seconds over 310 active seconds and 488 submit-to-terminal seconds, including both retry attempts. The Core four-slot run used 563 slot-seconds over 179 active seconds and had no recovery. The CPU results show similar computational cost for the two native graphs on this cohort, with execute-host and replica placement varying between campaigns. [Matched allocator cohort](../evidence/allocator-matched-native-cohort.json)

The official Coffea 2026.4 reference also completed all 28 files and 22,163,797 entries. Twenty-seven files matched Core exactly in every bin, including both flows and variances. The final file was a 2018 signal sample. The `jesRelativeBal_down` state moves exactly one weighted event across 2,580 GeV. The number is 2,579.9997043 GeV in Coffea and 2,580.0000346 GeV in both native lanes. The independently recomputed binary64 mass is 2,579.9999371 GeV. The observed move explains both bin differences in sumw and sumw2 with a maximum residual of 1.12 × 10⁻¹⁶. The event audit matched selections, indices, shifted jet pT and every weight across 40,417 nominal and shifted rows. Seven low-mass events in both audited states exceeded the original mass tolerance without crossing bins. Their squared-mass cancellation factors range from approximately 43 to 146. The underlying precision differences and original strict parity results are retained. [28-file comparison](../evidence/catalog-cohort-coffea-core-parity.json) · [Bin attribution](../evidence/signal-2018-float-bin-migration.json) · [Raw constituent witness](../evidence/signal-float-precision-witness.json)

The 28-file stock Coffea run used 2,619.25 Runner CPU-seconds and Uproot requested 2.26 GB. The comparable Core lane used 242.79 executable CPU-seconds and ROOT counted 2.28 GB. The ratio of measured analysis CPU is 10.8. The four-slot Coffea allocation took 1,102 seconds from submit to terminal, with 1,097 active seconds, 4,050 allocated slot-seconds and 3,225 rounded Condor CPU-seconds. The four-slot Core repeat took 185 seconds from submit to terminal and 563 allocated slot-seconds. Host placement and the CPU timing boundaries differ. [Core scaling receipts](../evidence/catalog-cohort-scaling.json) · [Coffea allocation and range receipts](../evidence/catalog-cohort-coffea-core-parity.json)

The no-ghost Coffea derivative preserved byte-identical histograms in the million-entry comparison. It used 152.67 Runner CPU-seconds versus 165.30 in the stock historical-derived route. The projected modern Dask-Awkward reference preserved the same shape across two 500,000-entry partitions. Its observed Runner CPU was 243.31 seconds in a separate one-slot run. The worker reused its calibration state across partitions.

A mutually authenticated Dask scheduler on one UMD batch slot and two persistent workers on distinct execute hosts completed separate nominal and full-systematic trials using four 250,000-entry tasks each. Its full result matched the stock Coffea shape within 4.55 × 10⁻¹³ in sumw and 3.64 × 10⁻¹² in sumw2. The full runner call took 185.40 wall seconds. Condor charged 384 rounded CPU-seconds to the two workers and 55 to the scheduler/driver slot across both trials, including environment startup. The scheduler's 3.04 CPU-seconds for the full Runner call excludes remote worker CPU. [Distributed Dask-Awkward receipts](../evidence/dask-condor-workload-witness.json)

The repeat recorded all four projected partitions running across two workers and took 191.67 Runner wall seconds with systematics. The virtual-array Coffea `DaskExecutor` on the same three-host allocation shape processed four 250,000-entry work items in 292.16 Runner wall seconds. Condor charged 382 rounded CPU-seconds to the two workers and 26 to the scheduler/driver on that full-only test. Its histogram contents matched the stock reference within 3.41 × 10⁻¹³ in sumw and 3.64 × 10⁻¹² in sumw2. WAN variability and startup influence these timings. [Distributed virtual-array receipts](../evidence/dask-condor-virtual-array.json)

The Numba lane authored the selection, luminosity mask and mass in Python and required the native Numba bridge. The fresh 80,000-entry SingleMuon run and two disjoint 40,000-entry persistent-session runs both matched the Coffea nominal histogram exactly. Seven signatures were compiled for the first persistent range. The second range reused all seven. This is a nominal data qualification, with MC correction and systematic authoring covered by the native C++ lanes.

One published RNTuple file matched its original NanoAOD file by basename and had the same 1,320,000 entries. The compared event identifiers and required physics columns were identical on the first 20,000 entries. The RNTuple object was accessible through the CMS redirector. The remote witness recorded about 4.11 MB of Uproot requests for the RNTuple and 4.97 MB for the TTree. File open and setup dominated the single trial. The independent benchmark uses the original TTree for its primary comparisons.

The paper's separate wide-branch plain-Uproot read-only measurement excludes 1,060 input files that failed to process. The historical narrow-branch physics numbers and that read-only row have different workloads and reported coverage. [Proceedings section 3.1](https://arxiv.org/html/2609.34698v1#S3.SS1)

See the [systematic-workload figure](../evidence/native-systematic-cost.png), [matched framework CPU figure](../evidence/matched-framework-cpu.png), and [batch scaling figure](../evidence/catalog-cohort-scaling.png). The [native trial records](../evidence/native-systematic-trials.json) and [matched trial records](../evidence/matched-million-event-trials.json) give the raw measurements and separate scopes.
