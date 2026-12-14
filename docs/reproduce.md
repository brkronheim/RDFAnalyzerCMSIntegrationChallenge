# Reproducing the comparison

## Fetch and pin the public source

Run these commands from the independent project root. A shared location is useful for batch workers. The project cache and run directories are ignored by Git.

```bash
mkdir -p .cache/published
git clone https://github.com/iris-hep/integration-challenge.git .cache/upstream
git -C .cache/upstream checkout --detach f6cd7e1cf6801cad1a743b332c9deed073b70a00
git -C .cache/upstream archive 1c2ac57d5395034e1a708ad16ef19327c3750289 cms | tar -x -C .cache/published

python3.12 -m venv .cache/coffea-2026.4
.cache/coffea-2026.4/bin/python -m pip install -r env/coffea-2026.4.0.lock
python3.12 -m venv .cache/coffea-2026.11
.cache/coffea-2026.11/bin/python -m pip install -r env/coffea-2026.11.0.lock

python3 scripts/stage_payloads.py .cache/published/cms .cache/chep-payloads.json
python3 scripts/stage_payloads.py .cache/upstream/cms .cache/public-payloads.json
cmp config/payloads-cvmfs.json .cache/chep-payloads.json
cmp config/payloads-cvmfs.json .cache/public-payloads.json
```

The payload hashes pin the CVMFS snapshot. If CVMFS has advanced, stage the matching archived CMS POG files through `--pog-root`. The driver verifies digests, treats failed reads as errors, and preserves the original upstream processor and analysis functions. Git pins the source. The emitted fileset digest pins the file ordering and sample metadata.

```bash
.cache/coffea-2026.4/bin/python scripts/coffea_reference.py \
  --pin chep-era --source .cache/published/cms --output runs/chep-source-contract
.cache/coffea-2026.11/bin/python scripts/coffea_reference.py \
  --pin public-current --source .cache/upstream/cms --output runs/public-source-contract
cmp config/systematics.json runs/chep-source-contract/systematics.json
```

## Compile native controls

Use GNU 11.5.0, ROOT 6.40.04, Boost 1.88.0, correctionlib 2.9.0 and the installed SDK at the recorded Core commit. Supply the external ROOT runtime prerequisites required by the SDK, including TBB, xxHash and GSL. The Core executable checks the SDK revision and dirty flag when it starts.

```bash
cmake -S . -B build-stage2 -DCMAKE_BUILD_TYPE=Release \
  -DROOT_DIR="$ROOTSYS/cmake" -DBoost_DIR="$IC_BOOST_CMAKE" \
  -DRDFAnalyzerCore_DIR="$IC_SDK_CMAKE" \
  -Dcorrectionlib_DIR="$PWD/.cache/coffea-2026.4/lib/python3.12/site-packages/correctionlib/cmake"
cmake --build build-stage2 --parallel 1
```

The direct executable links ROOT and correctionlib and has no Core Analyzer dependency. When the configured SDK contains mimalloc's allocator object, both controls link that exact object. For a bare-only configuration, provide the allocator object with `-DIC_MIMALLOC_OBJECT=/path/to/static.c.o` to match the allocation configuration. Core uses strict systematic mappings and standard ROOT transport in the benchmark. Use `--booking interleaved` for an installed frozen SDK that provides only interleaved booking. Most worker submits choose one CPU and explicitly disable IMT.

## Qualify a file and a range on UMD

The UMD Tier 3 user guide limits interactive jobs to 15 minutes and directs CPU-intensive work to Condor or CRAB. Its Condor submission guide specifies one CPU per job and asks for jobs under 24 hours, especially beyond 50 jobs. The inspected pool used HTCondor 25.0.15 and contained x86-64 AlmaLinux 8 and 9 slots. The IC jobs requested AlmaLinux 9 and used the Rubin schedd and a shared project directory. The first verified execute node had an Intel Xeon X5650, CVMFS, shared home, Apptainer and writable XFS scratch. The successful preflight checked the delegated proxy, opened official NanoAOD over XRootD, read a physical branch, and transferred logs. Slot allocation represents the requested logical CPUs. The checked sites expose more CPUs in process affinity than the slot request. The application sets its thread count explicitly. [UMD Tier 3 user guide](https://sites.google.com/umd.edu/umdt3public/user-guide) · [UMD Condor submission](https://sites.google.com/umd.edu/umdt3public/user-guide/submitting-analysis-jobs)

Use a valid existing CMS VOMS proxy. The submit descriptions request Condor's built-in proxy delegation with `use_x509userproxy = true`. Runtime artifacts and transferred analysis products carry no proxy or keys. The active load and fair-share entitlement are site properties. The first cohort passed at four materialized slots, and the larger pilot was submitted with an eight-slot cap.

```bash
mkdir -p .cache/coffea-smoke
condor_submit batch/coffea_smoke.sub \
  "project=$PWD" "run_dir=$PWD/.cache/coffea-smoke" sample=ttbar_semilep_2__nominal \
  workload=configured-systematics first_entry=0 last_entry=40000 pin=chep-era version=2026.4 \
  "source=$PWD/.cache/published/cms" executor=iterative audit=yes chunksize=500000
```

With `executor=dask`, the reference uses the virtual-array Runner and DaskExecutor. With `executor=dask-awkward`, NanoEvents constructs a genuine Dask-Awkward collection over explicit source ranges and a projection from the upstream branch declaration. Eager code inside each materialized partition runs the original processor. The standalone driver supports an explicit Dask scheduler address. Use `batch/persistent_dask.sub` for a bounded scheduler and two persistent one-slot workers. Supply a host list with `scheduler` followed by two `worker` entries, each with an eligible execute-node name. Reserve a new private shared directory per attempt with mode `0700`. Supply the site's approved PEM TLS material as `ca.pem` and one certificate and private key for each of `scheduler`, `worker` and `client`. The wrapper uses the private network with mandatory mutual TLS, binds diagnostics to loopback, and obtains CMS XRootD authorization through the site's Condor proxy delegation. Keep the TLS material outside transferable outputs. [Dask TLS configuration](https://distributed.dask.org/en/stable/tls.html)

The native worker consumes the Coffea source receipt or a verified plan entry, ensuring the same LFN, entry span and normalization context. Run the native comparison through `batch/native_smoke.sub` with that receipt and the installed ROOT runtime settings. Then compare in the coordinator environment.

```bash
.cache/coffea-2026.4/bin/python scripts/compare_histograms.py "$IC_COFFEA_RESULT" "$IC_NATIVE_RESULT" parity.json
.cache/coffea-2026.4/bin/python scripts/compare_events.py "$IC_COFFEA_RESULT" "$IC_NATIVE_RESULT" events.json
```

## Plan and reduce batch work

`batch/das_inventory.sub` retrieves one metadata result per underlying dataset and validates all pinned LFNs. Its per-dataset JSON files retain completed queries across runs. `batch/inventory_smoke.sub` checks physical ROOT file access and counts using explicitly requested samples. `scripts/plan_campaign.py` accepts either the DBS ledger or a directory of independently probed files. Its normal production mode requires the exact full-sample event denominator. Explicit cohorts may be normalized to the full catalog, or labeled with their smaller denominator.

```bash
.cache/coffea-2026.4/bin/python scripts/plan_campaign.py \
  runs/chep-source-contract/manifest.json "$IC_DBS_LEDGER" "$IC_PLAN" --target-events 1700000 \
  --sample ttbar_semilep_2__nominal --files-per-sample 2
```

The plan packs sample-consistent whole files. Use its shard indices as the item-data file for `batch/native_campaign.sub`. Supply the plan hash, runtime path, shared output path, maximum materialized jobs, and a measured wall limit. Ship only the job wrapper and use the shared runtime. Attempts return separate output directories. Keep successful source receipts and schedule the missing or failed shards from the same plan. Failed attempts and evictions can be accounted for independently from accepted source coverage. For a resumed allocation, list exactly one accepted receipt path per expected source.

Set `IC_SDK_LIB` to the library directory of the exact installed Core SDK and `IC_TBB_LIBRARY` to its compatible TBB runtime. Provide `IC_ROOT_ENVIRONMENT` as the `thisroot.sh` path and `IC_EXTRA_LIBRARIES` as the additional verified platform library paths. The stage-two build used the ROOT 6.40.04 AlmaLinux 9 CVMFS release. The native runtime can be installed under a fresh directory in shared storage, with dependencies staged once for all workers.

```bash
.cache/coffea-2026.4/bin/python scripts/seal_runtime.py build-stage2 "$IC_RUNTIME" \
  --library "$PWD/.cache/coffea-2026.4/lib/python3.12/site-packages/correctionlib/lib/libcorrectionlib.so" \
  --library "$IC_TBB_LIBRARY" \
  --library "$IC_SDK_LIB/libonnxruntime.so.1" \
  --library "$IC_SDK_LIB/libRDFXrdAdaptor.so" \
  --library "$IC_SDK_LIB/libRDFXrdAdaptor.rootmap" \
  --library "$IC_SDK_LIB/libRDFXrdAdaptor_rdict.pcm"

mkdir -p "$IC_RUN"
python3 - "$IC_PLAN" > "$IC_RUN/queue.txt" <<'PY'
import json
import sys
with open(sys.argv[1]) as plan:
    for shard in json.load(plan)["shards"]:
        print(shard["index"])
PY
read -r IC_PLAN_HASH _ < <(sha256sum "$IC_PLAN")
condor_submit -terse batch/native_campaign.sub \
  "project=$PWD" "runtime=$IC_RUNTIME" "inventory=$PWD/runs/chep-source-contract" \
  "plan=$IC_PLAN" "plan_hash=$IC_PLAN_HASH" "queue_file=$IC_RUN/queue.txt" "run_dir=$IC_RUN" \
  "root_environment=$IC_ROOT_ENVIRONMENT" "extra_libraries=$IC_EXTRA_LIBRARIES" \
  backend=ic-core core_pin=stage-two max_workers=4 wall_limit=900 | tee "$IC_RUN/submit.txt"
```

Use an absolute shared path for `IC_RUNTIME`, `IC_PLAN` and `IC_RUN`. Qualify the wall limit and concurrency from representative workers. The example submits the supplied plan, so first point it to a small explicit cohort. The checksum manifest also seals the analysis scripts and configuration at the commit recorded in the runtime. The pinned upstream, catalog and calibration assets stay on shared storage, with payload hashes checked on the worker.

```bash
.cache/coffea-2026.4/bin/python scripts/merge_campaign.py \
  runs/chep-source-contract/manifest.json "$IC_PLAN" "$IC_ACCEPTED_LIST" "$IC_MERGED" \
  --generator-audit "$IC_GENERATOR_AUDIT"
.cache/coffea-2026.4/bin/python scripts/condor_accounting.py "$IC_CONDOR_LOG" accounting.json
```

The merge rejects missing, overlapping or duplicate planned whole-file coverage, mixed workload or runtime fingerprints, corrupted payloads and inconsistent axes. It keeps only aggregate histogram buffers in memory. `Runs/genEventSumw` and `Events/genWeight` can differ at float precision. When this occurs, use the independent `batch/generator_sum.sub` and retain both quantities. The documented normalization continues to use the sample entry total.

## Additional control commands

`batch/core_modes.sub` runs the exact frozen SDK comparison, the single-thread transport profiles, or the opt-in graph and correction-count witnesses. The frozen SDK is built from its detached commit by `batch/build_frozen_sdk.sub`. Its host must provide the ROOT-linked OpenBLAS runtime as well as the standard CVMFS prerequisites. The Python data control uses the installed `rdfanalyzer` binding and the pinned `env/numba-bridge.lock` layer. `batch/rntuple_witness.sub` reads a matched original and converted file through the same authorized CMS redirector.

Use `comparison=v1.2` with the same runner to compare the qualified `08117ac48ab63f5b2ae21485c8a06dc1f330a3f1` SDK against stage two. Configure and build a separate `build-v12-candidate` using that SDK's installed prefix. The runner uses histogram-bank booking and standard ROOT for both executables. It verifies each executable's reported Git pin before accepting the result.

Set `route=audit` in `batch/extra_validation.sub` and `probe_input` to a sealed source-range JSON with an `audit_variations` array to repeat the selected-event comparison. `scripts/explain_bin_migration.py` requires each reported crossing to be inside the event mass tolerance and reproduces the exact change in sumw and sumw2. Keep the initial strict comparison when using that diagnostic.

The optional `batch/finish_campaign.sub` local coordinator waits for positive terminal evidence, collects exact accepted range identities, and retries only unresolved source ranges through alternative CMS redirectors. For the complete merge it submits one-core reduction jobs, with at most four workers and a default of 400 verified source receipts per job. The reducers run on execute nodes and checkpoint their weighted histograms. The coordinator validates the disjoint reduction partitions, combines their bins in deterministic order using extended-precision accumulators, and records reduction accounting separately from the source-processing allocation. It writes a finalization receipt after the merge, Condor accounting and throughput report have all passed.

Use `scripts/report_campaign.py` on a completed native run directory after it contains `accepted.txt`, `merged.json` and `accounting.json`. The report ties throughput and CPU totals to those output digests. Use `batch/reference_cohort.sub` with a bounded factory to run the upstream Coffea reference on the same plan. `scripts/compare_cohort.py PLAN COFFEA_RUN NATIVE_RUN OUTPUT` requires one complete matching output per source range and compares axis labels, flow bins and variances.

## Selective Coffea and second-stage comparisons

Supply the CHEP-era checkout as `IC_SOURCE`, the pinned DBS inventory as `IC_DBS_LEDGER` and a fresh output directory for each driver call. For matched runs, use the same complete catalog denominator and exact source range. The recommended bounded cohort profile is `packed` with `--iterative-chunk-size 200000`. Run the stock reference with the same source, environment and chunk size to control for the chunk boundary. The earlier full-inventory native results and their sealed runtime stay on their original revisions.

```bash
IC_PY=.cache/coffea-2026.11/bin/python
"$IC_PY" scripts/stratified_cohort.py runs/chep-source-contract/manifest.json \
  "$IC_DBS_LEDGER" "$IC_PLAN" --target-events 105000000 --shard-events 1700000

"$IC_PY" scripts/coffea_reference.py --pin chep-era --source "$IC_SOURCE" \
  --sample "$IC_SAMPLE" --lfn "$IC_LFN" --start "$IC_FIRST" --stop "$IC_STOP" \
  --normalization-events "$IC_SAMPLE_ENTRIES" --normalization-scope 'complete pinned sample' \
  --workload configured-systematics --derivative packed --iterative-chunk-size 200000 \
  --output "$IC_OPTIMIZED_RESULT"
"$IC_PY" scripts/compare_coffea.py "$IC_STOCK_RESULT" "$IC_OPTIMIZED_RESULT" "$IC_PARITY"
```

Pass `--profile-execution` in a separate measurement to collect calls, scalar evaluations and exclusive instrumentation scopes. `--skim-only` runs the original trigger and MET input skim and counters. `scripts/io_range.py` uses a matched branch declaration for ROOT and Uproot read floors. `--project-branches` narrows the virtual NanoEvents form while retaining schema-only fields such as muon charge. Use `--mass-contract binary64` on both sides of the opt-in precision comparison and retain the original arithmetic for the upstream reference.

Submit a saved matrix with `batch/stage2_worker.sub` for reversed lane ordering on matched execute hosts. Its JSON maps each trial label to a backend and driver options. The `local_copy` field accepts the pinned DBS source row for the optional one-file scratch control. The worker checks the scratch file's Adler-32 and size before reuse. The ordinary remote route streams the original NanoAOD without copying. For a cohort use `batch/stage2_cohort.sub`, its plan SHA-256 and a file of shard indices. A recovery can pass the identities already accepted through `--skip-accepted` and a JSON list. Retain earlier results and provide each result directory to the validation tool.

```bash
"$IC_PY" scripts/validate_stratified.py "$IC_PLAN" "$IC_FINALIZED_NATIVE_RUN" "$IC_REPORT" \
  --stock "$IC_STOCK_RUN" --optimized "$IC_OPTIMIZED_RUN"
```

The UMD Dask witness uses the same mutual TLS deployment described above and supplies a sealed multi-file cohort to `batch/stage2_dask.sub`. Each job requests one CPU, including the coordinator. It exports total worker process CPU, coordinator Python CPU and scheduler accounting separately. `scripts/stage2_dask.py` records partition counts, output hashes and worker membership. The original virtual-array Runner and Dask-Awkward execute distinct source routes.

Build the optional `ic-python-calibrations` target against the qualified SDK to run the Python-authored MC graph. Configure a common-binary64 native witness first and reuse the sealed configuration with disjoint source bounds for the Python session. `batch/stage2_python.sub` expects the installed candidate SDK, the exact ROOT environment, authorized proxy delegation and the shared pinned correction payloads. `python/probe_uint8.py` independently exercises the direct and widened bridge types. `scripts/compare_python_mc.py` checks the fresh and persistent output against the verified native result.

The Python MC driver also accepts `--compiled-kernels` to keep graph authoring in Python while using the existing compiled reconstruction and selection. Use the identical source configurations for that comparison. The Condor Python submission parameter `route=compiled` runs both authoring lanes in the same execute allocation.

The Dask coordinator writes completed lanes to a per-job shared checkpoint as soon as their histograms have been serialized. It keeps raw growth-axis ordering and writes a second snapshot with canonical process and systematic ordering. The private mutual TLS directory is separate from these checkpoint directories. Hold the source ranges constant when comparing Dask and Runner. Record partition sizes and source handlers alongside the timings.

Set `--persistent-python` on the cohort worker to reuse interpreter initialization across a sample-consistent shard. Each range still gets a fresh analysis graph, an independent histogram payload, its own source receipt and the complete sample denominator. Keep the independent-process and persistent worker accounting in separate lanes.

## Grouped production and input-format controls

Use the sealed stage-three analysis and the independently qualified installed SDK. The worker runtime contains the exact analysis, SDK-linked executables, dependency libraries and checksum manifest. The pinned upstream analysis, private proxy, and source catalog are referenced separately. Build and seal in a fresh directory with a compatible ROOT and compiler environment. See the [grouped production report](third-stage.md) for the tested revisions and resource limits.

Set `IC_STAGE3_RUNTIME` to the sealed runtime directory, `IC_STAGE3_ROOT` to the pinned ROOT install, and `IC_STAGE3_EXTRA_LIBRARIES` to the compatible library search path used at link time. Export `IC_STAGE3_SCHEDD` when the schedd differs from the UMD Rubin default. Set `IC_STAGE3_EXCLUDE_MACHINE` to an execute-node name when a known site bottleneck requires a narrower placement, including recovery jobs. Set `IC_STAGE3_MEMORY_MIB` for a qualified worker memory footprint. The initial submission and controller retries inherit it. Condor delegates an existing CMS proxy in the usual site environment. Start from a small selection using `--select` with a prior sealed manifest plan when qualifying a new runtime.

```bash
python=.cache/coffea-2026.11/bin/python
manifest=runs/chep-source-contract/manifest.json
catalog=.cache/das-inventory/dbs-inventory.json
endpoint=root://cmsxrootd.fnal.gov

"$python" scripts/production_plan.py "$manifest" "$catalog" "$IC_COFFEA_PLAN" \
  --backend coffea --target-entries 8000000 --max-files 24 --chunk-size 2000000 \
  --redirector "$endpoint"
"$python" scripts/production_plan.py "$manifest" "$catalog" "$IC_CORE_PLAN" \
  --backend core --target-entries 16000000 --max-files 32 --transport root \
  --redirector "$endpoint"

IC_STAGE3_FINISH=1 batch/submit_stage3.sh "$IC_COFFEA_PLAN" 32
IC_STAGE3_FINISH=1 batch/submit_stage3.sh "$IC_CORE_PLAN" 32
```

The submissions record attempt IDs under each plan's `jobs-run` directory. The local coordinator waits for terminal scheduler evidence, retries only missing jobs on ordinary alternate CMS redirectors, and schedules one analysis reduction slot. Resuming from archived receipts retains previously accepted jobs. For an exceptional packed-memory recovery, generate an explicit missing-job queue and submit it with the same manifest and processor, specifying the smaller `--chunk-size` in the fourth argument to the submission wrapper. The smaller value may be used for unresolved jobs after the previous attempt is terminal. The acceptance and metrics record the actual chunk and endpoint.

```bash
"$python" scripts/production_progress.py "$IC_CORE_PLAN/plan.json" "$IC_CORE_PLAN/jobs-run"
"$python" scripts/compare_production.py \
  "$IC_CORE_PLAN/jobs-run/reduction/verified" "$IC_COFFEA_PLAN/jobs-run/reduction/verified" \
  "$IC_COMPARISON"
```

To inspect storage products, run `scripts/rntuple_inventory.py inventory` on the exact DAS catalog and the pinned upstream `example_cms/rntuples.json`. To qualify a representative candidate, write its `pairs` record into a JSON file and run `scripts/rntuple_inventory.py verify`, or submit it through `batch/rntuple_verify.sub` with one candidate path per queue row. Use `scripts/rntuple_inventory.py seal` with the candidate registries and verification receipt directories to retain the successful whole-file checks in a JSON object keyed as `{"pairs": {"<original LFN>": <verification record>}}`. An RNTuple plan uses `--converted "$IC_CONVERTED_LEDGER"` and `--transport root`. Native submissions pass the ledger as `--converted "$IC_CONVERTED_LEDGER"` in the wrapper's fourth argument and export `IC_STAGE3_CONVERTED_LEDGER` for automatic recovery. Select the RNTuple plan when preparing the equivalent TTree control. This preserves the original logical coverage and full-sample denominators.

For a comparison that should outlive the interactive shell, use `batch/compare_stage3.sub` with the absolute reference and candidate `jobs-run` directories and an existing comparison run directory. It verifies both finalization checksums before comparing weighted outputs. Supply `legacy` with the original full native merge to write a separately labeled historical arithmetic contrast.

The verified reduction contains the labeled weighted moments, per-era source axis order, source bookkeeping, process and attempt receipts, scheduler interval integration and summary checksums. Rule out differences in byte-counter boundaries before comparing measured I/O between input products.
