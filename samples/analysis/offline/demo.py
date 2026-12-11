"""Generate and run offline synthetic samples using the packaged analysis cores."""

import argparse
import csv
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys

from module import model_io, pipeline, population_io, runtime

import population
import settlement


APP = Path('/app')
MODELS = ('settlement', 'commercial', 'population_risk')


def verify_outputs(out, model):
    report = json.loads((out / 'logs/csv_export.json').read_text(encoding='utf-8'))
    if report['model'] != model or report['database_load'] is not False:
        raise ValueError('Expected a CSV-only export for the requested model.')
    for group, tables in (('base', report['base']), ('llm', report['llm']['tables'])):
        if not tables:
            raise ValueError(f'No {group} CSVs were exported.')
        for table in tables:
            path = out / group / table.get('file', table['table'] + '.csv')
            with path.open(encoding='utf-8-sig', newline='') as handle:
                reader = csv.reader(handle)
                if not next(reader, None):
                    raise ValueError(f'{path}: CSV header missing.')
                count = sum(1 for _ in reader)
            if count <= 0 or count != table['rows']:
                raise ValueError(f'{path}: expected {table["rows"]} rows, found {count}.')
            if 'sha256' in table:
                with path.open('rb') as handle:
                    if hashlib.file_digest(handle, 'sha256').hexdigest() != table['sha256']:
                        raise ValueError(f'{path}: SHA-256 mismatch.')
        print(f'{model}: verified {len(tables)} nonempty {group} CSVs; '
              f'{sum(table["rows"] for table in tables):,} data rows in total.', flush=True)


def regions(model):
    contract = json.loads((APP / 'config/elderly_welfare_contract.json').read_text(encoding='utf-8'))
    unique = {}
    for row in contract['regional_hierarchy']:
        unique.setdefault(row['sigun_cd'], (row['sgg_prefix'], row['sigun_nm']))
    for i, (city_code, (prefix, city)) in enumerate(unique.items()):
        count = (14 if i < 10 else 13) if model == 'commercial' else 4
        for n in range(count):
            yield dict(mois_dong_cd=f'{prefix}{900+n:03d}00', ctpv_nm=contract['ctpv']['rgn_nm'],
                       sgg_cd=city_code, sgg_nm=city, emd_nm=f'Demo-{i+1:02d}-{n+1}')


def prepare(model, destination):
    destination.mkdir(parents=True, exist_ok=False)
    area = list(regions(model))
    if model == 'settlement':
        settlement.generate(destination, area)
    elif model == 'population_risk':
        population.generate(destination, area)
    else:
        import commercial
        commercial.generate(destination, area)


def execute(model, src, out):
    if not src.is_dir():
        raise FileNotFoundError(f'Missing sample inputs: {src}')
    if any(out.iterdir()):
        raise ValueError('Use a new empty output directory.')
    cfg = json.loads((APP / 'config' / (model + '.json')).read_text(encoding='utf-8'))
    cfg['input'] = {'mode': 'local'}
    for group in ('sources', 'source_specs', 'mart_schema', 'living_population_settings', 'delivery_rules'):
        if group in cfg:
            cfg[group] = str(APP / 'config' / cfg[group])
    cfg['paths'].update(work_root=str(out / 'work'), mart_directory=str(out / 'mart'),
                        standardized_directory=str(out / 'base'), log_directory=str(out / 'logs'))
    cfg['output'].update(database_enabled=False, llm_directory=str(out / 'llm'))
    if model == 'population_risk':
        cfg['period'].update(analysis_start_year=2020)
        cfg['paths'].update(intermediate_directory=str(out / 'intermediate'),
                            grid_cache=str(out / 'grid' / 'grid.parquet'))
        shutil.copytree(src / 'intermediate', cfg['paths']['intermediate_directory'])
    else:
        cfg['period'].update(start='202512', end='202512', target_year_month='202512', creation_year_month='202512')
        if model == 'settlement':
            cfg['period']['living_start'] = '202512'
        else:
            cfg['period'].update(start='202410', facility_reference_date='2025-12-31')
            cfg['paths']['tscore_base'] = str(src / 'tscore_base.json')
        cfg['paths'].update(cache_directory=str(out / 'cache'), living_directory=str(out / 'living'))
        shutil.copytree(src / 'cache', cfg['paths']['cache_directory'])
        if (src / 'living').is_dir():
            shutil.copytree(src / 'living', cfg['paths']['living_directory'])

    settings = out / 'settings.json'
    settings.write_text(json.dumps(cfg, indent=2) + '\n', encoding='utf-8')
    resolved = pipeline.load_config(model, settings, bind_inputs=False)
    if model == 'population_risk':
        with runtime.execution(model, 'population_analysis', {'work_root': str(out / 'work'), model: resolved}):
            population_io.cache_status('ready')
    else:
        samples = sorted(path for path in (out / 'cache').rglob('*.parquet'))
        samples += sorted((out / 'living').glob('*.parquet'))
        model_io.mark(resolved, 'preprocess', 'ready', samples)

    subprocess.run([sys.executable, '-B', str(APP / 'run_analysis.py'), '--model', model,
                    '--settings', str(settings), '--mode', 'analysis', '--skip-load'], check=True)
    verify_outputs(out, model)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action', choices=('generate', 'run'))
    parser.add_argument('model', choices=MODELS)
    parser.add_argument('--inputs', type=Path, default=Path('/samples/inputs'))
    parser.add_argument('--output', type=Path, default=Path('/results'))
    args = parser.parse_args()
    data = args.inputs / args.model
    if args.action == 'generate':
        prepare(args.model, data)
    else:
        execute(args.model, data, args.output)


if __name__ == '__main__':
    main()
