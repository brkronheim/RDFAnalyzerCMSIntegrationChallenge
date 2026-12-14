# Validation and performance evidence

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

The standalone I/O floor materialized all declared narrow MC branches on the same range. On the separate Rubin execute node, the ROOT exact basket-cache control reduced observed ROOT read calls from 26 to 19 and bytes from 123.45 MB to 122.52 MB. Uproot requested 122.51 MB. The ROOT read-floor route reads the declared branches for every input entry. The native analysis demand-loads branches through its selections, so its CPU can be lower than the separate read-floor route.

## UMD batch and accounting

| Verified Core cohort | Files | Entries | Successful worker CPU s | Allocated slot s | Submit to terminal s | Peak simultaneous workers |
|---|---:|---:|---:|---:|---:|---:|
| Site and merge pilot | 5 | 3,219,365 | 49.52 | 108 | 48 | 4 |
| Catalog-normalized cohort | 28 | 22,163,797 | 242.79 | 555 | 90 | 8 |

The catalog cohort accumulated 91,286 events per worker CPU-second and 39,935 per allocated slot-second, with a peak reported process RSS of 703,868 KiB. ROOT file counters reported 2.28 GB. Condor supplied the allocation timeline; task queueing contributes to submit-to-terminal elapsed time. Allocation seconds come from integrating actual execution intervals and their allocated CPUs. Failed deployment attempts are retained and excluded from accepted file counts.

Scaling these observed rates to the public catalog gives about 20.8 successful worker CPU-hours, 47.5 allocated slot-hours, and 0.70 TB of bytes requested through ROOT. The histogram size forecast from the 28-file sample is about 1.1 GB before reduction, excluding receipts and logs. These are sample-based forecasts. The published file-size mix includes many small W+jets files, so open times and batch tails can materially change the full campaign.

The exact historical 66-state run remains an external reference. Qualification measurements on UMD use the explicit public configuration and its 78 active directions per MC era.
