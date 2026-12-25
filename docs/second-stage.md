# Matched CPU comparison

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
