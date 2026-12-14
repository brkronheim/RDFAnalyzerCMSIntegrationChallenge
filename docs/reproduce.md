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
