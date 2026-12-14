#!/usr/bin/env python3
"""Exercise a NanoAOD-shaped unsigned-byte column through the installed Numba bridge."""
import argparse
import json
from pathlib import Path
from time import perf_counter

import ROOT
from rdfanalysis import Analysis, AnalysisConfig


def byte_count(values):
    total = 0
    for value in values:
        total += value > 1
    return total


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('output', type=Path)
    parser.add_argument('mode', choices=('direct', 'int'))
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=False)
    original = args.output / 'fixture.root'
    ROOT.RDataFrame(8).Define('bytes', 'ROOT::RVec<unsigned char>{0, 1, 2, 255}').Snapshot('Events', str(original))
    config = AnalysisConfig(files=[str(original)], output=str(args.output / 'unused.root'),
                            skim=False, threads=1, options={'metaFile': str(args.output / 'metadata.root')})
    analysis = Analysis(config)
    fields = 'bytes'
    if args.mode == 'int':
        fields = 'widened'
        analysis.define_nominal(fields, 'ROOT::RVecI(bytes.begin(), bytes.end())', ['bytes'])
    result = {'mode': args.mode, 'source_column_type': analysis.native.column_type('bytes'),
              'bridge_input_type': analysis.native.column_type(fields)}
    try:
        start = perf_counter()
        analysis.define_numba('count', byte_count, [fields], return_type='int', nominal=True, require_native=True)
        ready = perf_counter()
        analysis.define_nominal('double_count', 'double(count)', ['count'])
        analysis.sum('sum', 'double_count')
        analysis.run()
        result.update(sum=analysis.sums['sum'], event_loops=analysis.native.event_loops,
                      compilation_wall_seconds=ready-start, execution_wall_seconds=perf_counter()-ready)
        if result['sum'] != 16 or result['event_loops'] != 1:
            raise ValueError('Unexpected unsigned-byte fixture result')
    except (RuntimeError, ValueError) as error:
        result['error'] = str(error)
        if error.__cause__ is not None:
            result['cause'] = str(error.__cause__)
    (args.output / 'result.json').write_text(json.dumps(result, indent=2) + '\n')


if __name__ == '__main__':
    main()
