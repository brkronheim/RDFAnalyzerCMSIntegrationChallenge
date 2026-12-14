"""Run an explicitly ordered matrix on one UMD worker."""
import argparse
import json
from pathlib import Path
import resource
import subprocess
import time

from coffea_reference import REDIRECTOR, digest, write_json
from input_delivery import stage_local

def run_matrix(project, case_path, output):
    case = json.loads(case_path.read_text())
    output.mkdir(parents=True, exist_ok=True)
    local = stage_local(case['local_copy'], output.parent, REDIRECTOR) if 'local_copy' in case else None
    if local:
        record = json.loads(local.read_text())
        del record['path']
        write_json(output / 'local-delivery.json', record)
    copies = {}
    for product, record in case.get('local_copies', {}).items():
        copies[product] = stage_local(record, output.parent, record['redirector'], product)
        delivery = json.loads(copies[product].read_text())
        del delivery['path']
        write_json(output / f'delivery-{product}.json', delivery)
    trials = []
    for trial in case['trials']:
        label = trial['label']
        destination = output / label
        version = trial.get('coffea_version', '2026.11')
        python = project / f'.cache/coffea-{version}/bin/python'
        backend = trial.get('backend', 'coffea')
        if backend == 'coffea':
            modern = version == '2026.11'
            defaults = {'pin': 'public-current' if modern else 'chep-era',
                        'source': project / ('.cache/upstream/cms' if modern else '.cache/published/cms')}
            script = 'coffea_reference.py'
        elif backend == 'read-only':
            defaults = {'root_binary': project / 'build-stage2/ic-read'}
            script = 'io_range.py'
        else:
            defaults = {'executable': project / f'build-stage2/{backend}',
                        'inventory': project / 'runs/chep-source-contract',
                        'source': project / '.cache/published/cms'}
            script = 'native_range.py'
        options = defaults | case.get(f'{backend}_options', {}) | trial.get('options', {})
        if 'local_product' in trial:
            options['local_input'] = copies[trial['local_product']]
        elif trial.get('local', bool(local)):
            if not local:
                raise ValueError('Local comparison requires a pinned DBS row')
            options['local_input'] = local
        cmd = [str(python), str(project / 'scripts' / script)]
        if backend == 'read-only':
            cmd += [str(options.pop('range_receipt')), str(destination)]
        else:
            cmd += ['--output', str(destination)]
        for key, value in options.items():
            opt = '--' + key.replace('_', '-')
            if isinstance(value, bool):
                if value:
                    cmd.append(opt)
            else:
                for item in (value if isinstance(value, list) else [value]):
                    cmd.extend([opt, str(item)])
        print(f"Starting trial {label}", flush=True)
        before = resource.getrusage(resource.RUSAGE_CHILDREN)
        started = time.perf_counter()
        with (output / f'{label}.log').open('w') as log:
            result = subprocess.run(cmd, stdout=log, stderr=subprocess.STDOUT)
        after = resource.getrusage(resource.RUSAGE_CHILDREN)
        trials.append({'label': label, 'backend': backend, 'returncode': result.returncode,
                       'driver_sha256': digest(project / 'scripts' / script),
                       'whole_process_cpu_seconds': (after.ru_utime - before.ru_utime)
                                                   + (after.ru_stime - before.ru_stime),
                       'whole_process_wall_seconds': time.perf_counter() - started})
        print(f'Finished trial {label} with status {result.returncode}', flush=True)
        write_json(output / 'matrix.json', {'case_sha256': digest(case_path), 'trials': trials})
    return any(trial['returncode'] for trial in trials)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('project', type=Path)
    parser.add_argument('case', type=Path)
    parser.add_argument('output', type=Path)
    args = parser.parse_args()
    raise SystemExit(run_matrix(args.project, args.case, args.output.resolve()))
