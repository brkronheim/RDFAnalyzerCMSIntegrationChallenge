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

## Check a range with packed Coffea

Choose a dataset key and source file from the saved manifest. Set
`IC_SAMPLE` to the key, `IC_LFN` to the logical file name,
and `IC_SAMPLE_ENTRIES` to the complete sample's catalog entry count.
Use the same source range and normalization in all workers.

```bash
python=.cache/coffea-2026.11/bin/python
"$python" scripts/coffea_reference.py --pin chep-era --source .cache/published/cms \
  --sample "$IC_SAMPLE" --lfn "$IC_LFN" --start 0 --stop 20000 \
  --normalization-events "$IC_SAMPLE_ENTRIES" --normalization-scope 'complete pinned sample' \
  --workload configured-systematics --derivative packed --mass-contract binary64 \
  --output runs/packed-checkpoint
```

## Grouped production and input-format controls

Seal the committed analysis against the installed Core SDK. The worker runtime contains the exact analysis, SDK-linked executables, dependency libraries and checksum manifest. The pinned upstream analysis, private proxy, and source catalog are referenced separately. Build and seal in a fresh directory with a compatible ROOT and compiler environment. Run
`python3 scripts/seal_runtime.py build-stage2 "$IC_STAGE3_RUNTIME"` and pass
`--library PATH` for each shared library that must travel with the worker.
See the [grouped production report](third-stage.md) for the tested revisions and resource limits.

Set `IC_STAGE3_RUNTIME` to the sealed runtime directory, `IC_STAGE3_ROOT` to the pinned ROOT install, and `IC_STAGE3_EXTRA_LIBRARIES` to the compatible library search path used at link time. Export `IC_STAGE3_SCHEDD` when the schedd differs from the UMD Rubin default. Set `IC_STAGE3_EXCLUDE_MACHINE` to an execute-node name when a known site bottleneck requires a narrower placement, including recovery jobs. Set `IC_STAGE3_MEMORY_MIB` for a qualified worker memory footprint. The initial submission and controller retries inherit it. Condor delegates an existing CMS proxy in the usual site environment. Start from a small selection using `--select` with a prior sealed manifest plan when qualifying a new runtime.

```bash
python=.cache/coffea-2026.11/bin/python
manifest=runs/chep-source-contract/manifest.json
catalog=.cache/das-inventory/dbs-inventory.json
endpoint=root://cmsxrootd.fnal.gov

mkdir -p "$(dirname "$catalog")"
"$python" scripts/das_inventory.py "$manifest" .cache/published/cms "$(dirname "$catalog")"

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

Use `scripts/compare_packed_formats.py` to compare the TTree and RNTuple
packed Coffea plans and their verified run directories.

For a comparison that should outlive the interactive shell, use `batch/compare_stage3.sub` with the absolute reference and candidate `jobs-run` directories and an existing comparison run directory. It verifies both finalization checksums before comparing weighted outputs.

The verified reduction contains the labeled weighted moments, per-era source axis order, source bookkeeping, process and attempt receipts, scheduler interval integration and summary checksums. Rule out differences in byte-counter boundaries before comparing measured I/O between input products.
