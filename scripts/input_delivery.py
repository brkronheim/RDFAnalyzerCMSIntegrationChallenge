"""Checksum-verified scratch copies for bounded local input comparisons."""
import json
import resource
import subprocess
from pathlib import Path
from time import perf_counter
import zlib


def identity(path):
    stat = path.stat()
    return {'size': stat.st_size, 'mtime_ns': stat.st_mtime_ns, 'inode': stat.st_ino}


def stage_local(record, directory, redirector, product=None):
    start = perf_counter()
    cpu = resource.getrusage(resource.RUSAGE_CHILDREN)
    source = redirector.rstrip('/') + '/' + record['lfn']
    stem = f'verified-{product}' if product else 'verified-input'
    path = (directory / f'{stem}.root').resolve()
    transfer = subprocess.run(['xrdcp', '--silent', source, str(path)], capture_output=True, text=True)
    if transfer.returncode:
        raise RuntimeError(f'xrdcp returned {transfer.returncode}: {transfer.stderr}')
    delivered = perf_counter()
    result = 1
    with path.open('rb') as handle:
        for block in iter(lambda: handle.read(8 * 1024 * 1024), b''):
            result = zlib.adler32(block, result)
    receipt = {'lfn': record['lfn'], 'path': str(path), 'adler32': f'{result:08x}',
               **identity(path), 'file_delivery_seconds': delivered - start,
               'verification_seconds': perf_counter() - delivered}
    used = resource.getrusage(resource.RUSAGE_CHILDREN)
    receipt['transfer_cpu_seconds'] = (used.ru_utime - cpu.ru_utime) + (used.ru_stime - cpu.ru_stime)
    if receipt['adler32'] != record['adler32'] or receipt['size'] != record['file_size_bytes']:
        raise ValueError('Staged input differs from the sealed DBS checksum or size')
    document = directory / (f'local-{product}.json' if product else 'local-input.json')
    document.write_text(json.dumps(receipt, indent=2, sort_keys=True) + '\n')
    return document


def local_path(document, lfn):
    record = json.loads(document.read_text())
    path = Path(record['path'])
    if record['lfn'] != lfn or any(record[k] != v for k, v in identity(path).items()):
        raise ValueError('The scratch file does not match the verified input receipt')
    return str(path)
