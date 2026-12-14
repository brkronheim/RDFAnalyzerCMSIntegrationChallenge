#!/usr/bin/env python3
"""Execute one sealed group and atomically publish only verified coverage."""
import argparse
import json
import os
from pathlib import Path
import subprocess
import sys
from time import monotonic
from uuid import uuid4

from coffea_reference import digest, write_json


def main():
    p = argparse.ArgumentParser(description=__doc__)
    for name in ('job', 'source', 'inventory', 'runtime', 'run'):
        p.add_argument(name, type=Path)
    p.add_argument('expected_digest')
    p.add_argument('attempt')
    p.add_argument('--converted', type=Path)
    p.add_argument('--redirector', help='Recorded, equivalent authorized endpoint for recovery')
    p.add_argument('--chunk-size', type=int, help='Recorded smaller work item for exceptional memory recovery')
    args = p.parse_args()
    if digest(args.job) != args.expected_digest:
        raise ValueError('Worker descriptor checksum differs')
    job = json.loads(args.job.read_text())
    if digest(args.inventory / 'manifest.json') != job['manifest_sha256']:
        raise ValueError('Worker manifest differs')
    policy = job['policy']
    if args.chunk_size is not None and not 0 < args.chunk_size <= policy['chunk_size']:
        raise ValueError('Recovery work item must be positive and within the original bound')
    output = args.run / 'attempts' / f"{job['index']:05}-{args.attempt}-{uuid4().hex[:8]}"
    output.mkdir(parents=True, exist_ok=False)
    source = args.source.resolve(strict=True)
    inventory = args.inventory.resolve(strict=True)
    runtime = args.runtime.resolve(strict=True)
    code = Path(__file__).resolve().parent
    redirector = args.redirector or policy['redirector']
    chunk = args.chunk_size or policy['chunk_size']
    elapsed = monotonic()
    write_json(output / 'attempt.json', dict(job_digest=args.expected_digest, attempt=args.attempt,
        actual_redirector=redirector, actual_chunk_size=chunk, plan_index=job['index'],
        input_bytes_boundary='successful logical reads are reported by the corresponding input reader'))
    if policy['backend'] == 'coffea':
        ranges = output / 'ranges.json'
        write_json(ranges, job['ranges'])
        command = [sys.executable, code / 'packed_production.py', source, inventory, ranges,
                   output / 'payload', '--chunk-size', str(chunk), '--redirector', redirector]
        if policy['profile']:
            command.append('--profile')
    else:
        paths = []
        for i, row in enumerate(job['ranges']):
            path = output / f'source-{i:03}.json'
            write_json(path, row)
            paths.append(path)
        binary = runtime / 'bin' / ('ic-core' if policy['backend'] == 'core' else 'ic-bare')
        command = [sys.executable, code / 'native_range.py',
                   '--executable', binary, '--inventory', inventory, '--source', source,
                   '--range-receipt', paths[0], '--output', output / 'payload',
                   '--mass-contract', policy['mass_contract'], '--core-pin', policy['core_pin'],
                   '--transport', policy['transport'], '--redirector', redirector, '--verify-chain']
        for path in paths[1:]:
            command += ['--additional-range-receipt', path]
        if args.converted:
            command += ['--converted-ledger', args.converted.resolve(strict=True)]
    with (output / 'worker.log').open('w') as log:
        status = subprocess.run(command, stdout=log, stderr=subprocess.STDOUT).returncode
    write_json(output / 'status.json', dict(status=status, wall_seconds=monotonic()-elapsed))
    if status:
        raise SystemExit(1)
    write_json(output / 'accepted.json', dict(job_digest=args.expected_digest, plan_index=job['index'],
        wall_seconds=monotonic()-elapsed, attempt=args.attempt,
        runtime_manifest_sha256=os.environ['IC_RUNTIME_MANIFEST_SHA256'],
        analysis_revision=os.environ['IC_ANALYSIS_REVISION'], redirector=redirector,
        chunk_size=chunk, worker=policy['backend']))


if __name__ == '__main__':
    main()
