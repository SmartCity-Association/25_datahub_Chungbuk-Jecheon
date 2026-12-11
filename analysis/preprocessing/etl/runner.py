from __future__ import annotations

import argparse
from dataclasses import asdict, is_dataclass
from datetime import datetime
import hashlib
import importlib
import inspect
import itertools
import json
import logging
import os
from pathlib import Path
import shutil
import sys
import tempfile
import zipfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'src'))

from .enrichment import ApiContext, stage_csv
from .baseline import REFERENCE_NAME, RegionBaseline
from .sink import FileOutput, OutputLimitReached
from .sources import normalized_row, private_csv_members, resolve_inputs, stage_od_packages


def load_config(path: Path):
    path = path.resolve()
    data = json.loads(path.read_text(encoding='utf-8-sig'))
    base = path.parent.parent
    for key in ('input_root', 'output_root', 'work_root', 'reference_root'):
        data[key] = str((base / data[key]).resolve()) if not Path(data[key]).is_absolute() else data[key]
    for key in ('admin_boundary_shp', 'legal_boundary_dir'):
        value = data.get('spatial', {}).get(key)
        if value and not Path(value).is_absolute():
            data['spatial'][key] = str((base / value).resolve())
    ids = [p['id'] for p in data['datasets']]
    if len(ids) != len(set(ids)):
        raise ValueError('Duplicate dataset identifiers in settings')
    return data


def select_directory(paths, work):
    target = work / 'selected_inputs'
    target.mkdir(parents=True, exist_ok=True)
    seen = set()
    for path in paths:
        if path.name in seen:
            raise ValueError('Selected source basenames must be distinct; retain original year/region names')
        seen.add(path.name)
        dest = target / path.name
        try:
            os.link(path, dest)
        except OSError:
            shutil.copy2(path, dest)
    return target


def reference_for(config, name):
    path = Path(config['reference_root']) / name
    if not path.is_file():
        raise FileNotFoundError(f'Required reference file is missing: {name}')
    return path


def source_definition_file(profile, config):
    configured = profile.get('options', {}).get('spec_xlsx')
    if configured:
        path = Path(configured)
        return path if path.is_absolute() else ROOT / path
    paths = [Path(config['input_root']) / p for p in profile['files'] if p.lower().endswith('.xlsx')]
    if len(paths) != 1:
        raise ValueError('Set options.spec_xlsx to the provider codebook')
    return paths[0]


def process_private(profile, paths, config, sink, engine):
    number = profile['id']
    if number == '43':
        maps = engine.load_region_maps(reference_for(config, '행정동코드_법정동코드 매핑(말소코드포함).csv'))
    elif number == '44':
        maps = engine.load_code_maps(source_definition_file(profile, config))
    stats = {'source_files': 0, 'source_rows': 0, 'skipped_rows': 0, 'invalid_values': 0}
    batch = []
    for filename, rows in private_csv_members(paths):
        stats['source_files'] += 1
        first = next(rows, None)
        if first is None:
            raise ValueError(f'{filename}: source has no records')
        if number == '43':
            kind = engine.infer_file_kind(Path(filename))
            if kind is None:
                raise ValueError(f'{filename}: retain cb_od_adm_YYYYMM/cb_od_sgg_YYYYMM names')
            spatial_unit = kind[0]
            expected = engine.ADM_SOURCE_COLUMNS if spatial_unit == 'ADM' else engine.SGG_SOURCE_COLUMNS
        else:
            expected = engine.SOURCE_COLUMNS
        first = normalized_row(first, expected, {}, number)
        if number == '43':
            engine.validate_header(list(first), Path(filename), spatial_unit)
        else:
            engine.validate_header(list(first), Path(filename))
        for raw in itertools.chain([first], rows):
            row = normalized_row(raw, expected, {}, number)
            stats['source_rows'] += 1
            if number == '42':
                converted, invalid_code, invalid_number = engine.transform_row(row)
                stats['invalid_values'] += invalid_code + invalid_number
            else:
                converted, row_stats = engine.transform_row(row, spatial_unit, maps) if number == '43' else engine.transform_row(row, maps)
                stats['invalid_values'] += sum(value for key, value in vars(row_stats).items() if key.startswith('invalid_'))
            if converted is None:
                stats['skipped_rows'] += 1
                continue
            batch.append(converted)
            if len(batch) >= config['batch_size']:
                sink.write_rows(profile['table'], engine.INSERT_COLUMNS, batch)
                batch.clear()
        if batch:
            sink.write_rows(profile['table'], engine.INSERT_COLUMNS, batch)
            batch.clear()
    return stats


def shapefile_paths(paths):
    found = []
    for path in paths:
        if path.suffix.lower() == '.zip':
            with zipfile.ZipFile(path) as archive:
                members = [n for n in archive.namelist() if n.lower().endswith('.shp')]
            for member in members:
                parts = member.replace('\\', '/').split('/')
                if member.startswith(('/', '\\')) or '..' in parts or ':' in member:
                    raise ValueError('Unsafe SHP archive member path')
                found.append(Path('/vsizip/' + path.resolve().as_posix() + '/' + member))
        elif path.suffix.lower() == '.shp':
            found.append(path)
    if not found:
        raise ValueError('No source SHP found')
    return found


def process_poi_geometry(profile, paths, config, sink):
    import geopandas
    from shapely import to_wkt
    counts = {}
    for path in shapefile_paths(paths):
        frame = geopandas.read_file(str(path))
        if frame.crs is None:
            source_srid = profile.get('options', {}).get('source_srid')
            if not source_srid:
                raise ValueError('POI shape CRS is missing; configure options.source_srid')
            frame = frame.set_crs(source_srid)
        frame = frame.to_crs(4326)
        fields = [c for c in frame.columns if c != frame.geometry.name]
        added = ('poi_nm', 'source_file', 'geom')
        if set(added) & set(fields):
            raise ValueError('POI source fields conflict with export metadata')
        if frame.geometry.isna().any() or frame.geometry.is_empty.any() or not frame.geometry.is_valid.all():
            raise ValueError(f'{path.name}: missing, empty or invalid source geometry')
        if not frame.geom_type.isin(['Polygon', 'MultiPolygon']).all():
            raise ValueError(f'{path.name}: expected polygon geometry')
        name = profile.get('options', {}).get('name_aliases', {}).get(path.stem, path.stem)
        counts[name] = counts.get(name, 0) + len(frame)
        records = []
        for _, row in frame.iterrows():
            record = {c: row[c] for c in fields}
            record['poi_nm'] = name
            record['source_file'] = path.name
            record['geom'] = 'SRID=4326;' + to_wkt(row.geometry, rounding_precision=-1)
            records.append(record)
            if len(records) >= config['batch_size']:
                sink.write_rows('poi_geometry', [*fields, *added], records)
                records.clear()
        if records:
            sink.write_rows('poi_geometry', [*fields, *added], records)
    expected = set(profile.get('options', {}).get('expected_names', []))
    if expected and set(counts) != expected:
        raise ValueError(f'POI target names differ: missing={sorted(expected-set(counts))}, extra={sorted(set(counts)-expected)}')
    return {'scope': 'source geometry attributes; no existing DB schema available', 'poi_counts': counts, 'buffer_applied': False}


def invoke_engine(profile, paths, config, sink, api, work, *, max_output_rows=None):
    number = profile['id']
    if number == '46':
        return process_poi_geometry(profile, paths, config, sink)
    if profile.get('kosis_dataset'):
        from kosis_loading.pipeline import DATASETS, prepare_dataset
        name = profile['kosis_dataset']
        region_policy=profile.get('options',{}).get('region_policy','source' if name in ('fiscal','birth_rate','youth_move') else 'latest')
        records, stats = prepare_dataset(name, Path(config['input_root']) / 'KOSIS', paths,region_policy=region_policy)
        sink.write_rows(profile['table'], DATASETS[name].columns, records)
        return stats
    engine = importlib.import_module('transformers.' + profile['engine'])
    api.install(engine)
    if number in ('42', '43', '44'):
        return process_private(profile, paths, config, sink, engine)
    options = profile.get('options', {})
    input_dir = None
    if number in ('04', '05', '09'):
        input_dir = stage_od_packages(paths, work, sample_rows=max_output_rows, target_years=options.get('target_years'),
                                      source_years=options.get('source_years'))
    elif number not in ('31', '45'):
        input_dir = select_directory(paths, work)
    mapping = reference_for(config, '행정동코드_법정동코드 매핑(말소코드포함).csv')
    active_mapping = reference_for(config, '행정동코드_법정동코드 매핑.csv')
    default_mapping = getattr(engine, 'DEFAULT_MAPPING_CSV', None)
    if default_mapping is not None and '말소' not in str(default_mapping):
        mapping = active_mapping
    kwargs = dict(input_dir=input_dir, data_dir=input_dir, input_csv=paths[0], input_csv_path=paths[0], input_file=None, input_xlsx=paths[0], input_files=paths, mapping_csv=mapping, mapping_csv_path=mapping, retired_mapping_csv_path=reference_for(config, '행정동코드_법정동코드 매핑(말소코드포함).csv'), admin_mapping_csv=mapping, admin_code_path=reference_for(config, '행정동코드.xlsx'), table_name='public.' + profile['table'], output=sink, batch_size=config['batch_size'], copy_chunk_size=config['batch_size'], chunk_size=config['batch_size'], dry_run=False, truncate=False, progress_interval=0, resume_after_file=None, resume_after_file_name=None, lock_timeout='0', statement_timeout='0', synchronous_commit='off', checkpoint_file=work / 'unused_checkpoint.json', no_resume_checkpoint=True, reset_checkpoint=False, resume_from_db_count=False, max_rows=max_output_rows, max_source_rows=max_output_rows, target_years=set(options['target_years']) if options.get('target_years') else None, target_months=set(options.get('target_months', [])), exclude_months=set(options.get('exclude_months', [])), failed_mapping_output_csv=None, failed_mapping_output=None, sido_name='충청북도', ambiguous_policy=options.get('ambiguous_policy', 'first'), format_filter=options.get('format_filter', 'all'), use_juso=api.enabled, use_address_api=api.enabled, scope='chungbuk' if number == '35' else 'nation')
    if number in ('03', '14') and len(paths) == 1:
        kwargs['input_file'] = paths[0]
    if number == '13':
        kwargs['sheet_name'] = options.get('sheet_name', getattr(engine, 'DEFAULT_SHEET_NAME', '별첨2.한국표준산업분류(11차) 매핑표'))
    if number == '40':
        kwargs['sheet_name'] = options.get('sheet_name', getattr(engine, 'DEFAULT_SHEET_NAME', '5.노인복지시설'))
        cache = Path(config['reference_root']) / 'vworld_senior_welfare_fclt_coord_cache.json'
        kwargs['coordinate_cache_path'] = cache if cache.is_file() else None
        if api.enabled:
            kwargs['coordinate_cache_path'] = enrich_senior_cache(engine, paths[0], cache, api, work)
    if number == '39':
        kwargs['visit_xlsx'] = next((p for p in paths if '방문' in p.name), paths[0])
        configured = options.get('cctv_xlsx')
        if configured:
            lookup = Path(configured)
            kwargs['cctv_xlsx'] = lookup if lookup.is_absolute() else Path(config['input_root']) / lookup
        else:
            kwargs['cctv_xlsx'] = next(Path(config['input_root']) / p for p in profile['files'] if '목록' in Path(p).name)
    if number == '41':
        from cb.admin_dong_mapping import AdminDongMapper
        kwargs['mapper'] = AdminDongMapper.from_csv(mapping, include_retired=True)
    if number in ('04', '05'):
        kwargs['sgg_table_name'] = 'public.tn_prps_od_sgg_stat'
        kwargs['cb_detail_table_name'] = 'public.tn_prps_od_cb_dtl_stat'
        kwargs['region_baseline'] = sink.baseline
    if profile.get('local_gov_kind'):
        kwargs['spec'] = next(s for s in engine.SPECS if s.key == profile['local_gov_kind'])
        kwargs['encoding'] = 'utf-8-sig'
    if number == '31':
        kwargs['shp_files'] = shapefile_paths(paths)
    if number == '45':
        kwargs['input_shp'] = shapefile_paths(paths)[0]
        kwargs['source_srid'] = int(options.get('source_srid', getattr(engine, 'DEFAULT_SOURCE_SRID', 5179)))
    function = engine.process_data
    result = []
    if 'input_csv_path' in inspect.signature(function).parameters and len(paths) > 1:
        iterations = paths
    else:
        iterations = [None]
    for path in iterations:
        if path is not None:
            kwargs['input_csv_path'] = path
        arguments = {}
        for key, parameter in inspect.signature(function).parameters.items():
            if key in kwargs:
                arguments[key] = kwargs[key]
            elif parameter.default is inspect.Parameter.empty:
                raise ValueError(f'{number}: configure required adapter argument {key}')
        stats = function(**arguments)
        result.append(asdict(stats) if is_dataclass(stats) else stats)
    return result


def enrich_senior_cache(engine, path, cache, api, work):
    import openpyxl
    existing = json.loads(cache.read_text(encoding='utf-8')) if cache.is_file() else {}
    known = set(engine.load_coordinate_cache(cache))
    workbook = openpyxl.load_workbook(path, read_only=True, data_only=True)
    try:
        sheet = workbook[getattr(engine, 'DEFAULT_SHEET_NAME', '5.노인복지시설')]
        for row in engine.iter_source_rows(sheet):
            address = engine.normalize_address(row.get('address'))
            if not address or address in known:
                continue
            result = api.vworld(address, address_type='PARCEL')
            if result:
                existing['PARCEL::' + address] = {**result, 'status': 'OK'}
                known.add(address)
    finally:
        workbook.close()
    target = work / 'senior_coordinate_cache.json'
    target.write_text(json.dumps(existing, ensure_ascii=False, indent=2), encoding='utf-8')
    return target


def run_dataset(profile, config, *, explicit=None, max_files=None, max_output_rows=None, allow_api=False, overwrite=False, allowed_tables=None):
    paths = resolve_inputs(profile, config, explicit=explicit, max_files=max_files)
    work_root = Path(config['work_root'])
    work_root.mkdir(parents=True, exist_ok=True)
    snapshots_path = Path(config['reference_root']) / 'source_enrichment_snapshots.json'
    snapshots = json.loads(snapshots_path.read_text(encoding='utf-8')) if snapshots_path.is_file() else {}
    schema = json.loads((ROOT / 'config/output_schemas.json').read_text(encoding='utf-8'))
    report = {'dataset_id': profile['id'], 'dataset_name': profile['name'], 'scope': 'sample' if max_files or max_output_rows else 'configured_inputs', 'input_files': [str(p) for p in paths], 'source_stage': [], 'external_api_called': False, 'outputs': []}
    with tempfile.TemporaryDirectory(prefix=profile['id'] + '_', dir=work_root) as temporary:
        work = Path(temporary)
        api = ApiContext(config, work, allow_api=allow_api)
        medical = []
        if profile['id'] == '07':
            for number in ('22', '24'):
                spec = next(p for p in config['datasets'] if p['id'] == number)
                medical.extend(resolve_inputs(spec, config))
        source_geography = profile['id'] in ('04', '05') and profile.get('options', {}).get('geography_mode') == 'source'
        baseline=RegionBaseline(config['reference_root'],config.get('regional_baseline_reference',REFERENCE_NAME),label_overrides=config.get('od_area_label_overrides',[])) if profile['id'] in ('02','04','05','16','21') and not source_geography else None
        sink = FileOutput(work / 'outputs', schema, allowed_tables=allowed_tables, null_token=config.get('null_token', '\\N'), max_output_rows=max_output_rows, medical_files=medical,baseline=baseline)
        try:
            staged = []
            for path in paths:
                if path.suffix.lower() in ('.csv', '.json', '.xml') and profile['id'] not in ('42', '43', '44'):
                    prepared, stats = stage_csv(profile, path, config, work, api, snapshots)
                    staged.append(prepared)
                    report['source_stage'].append(stats)
                else:
                    staged.append(path)
            try:
                report['processing_stats'] = invoke_engine(profile, staged, config, sink, api, work, max_output_rows=max_output_rows)
                report['output_limit_reached'] = False
            except OutputLimitReached:
                report['output_limit_reached'] = True
            records = sink.finish()
            if not records or not any(r['rows'] for r in records):
                raise ValueError('No transformed rows; check source period, input format and target scope')
            output_root = Path(config['output_root'])
            output_root.mkdir(parents=True, exist_ok=True)
            suffix = '.sample.csv' if report['scope'] == 'sample' else '.csv'
            destinations = [output_root / (r['name'] + suffix) for r in records]
            original_paths = {p.resolve() for p in paths}
            if any(p.resolve() in original_paths for p in destinations):
                raise ValueError('An output path must never overwrite an original input file')
            if not (overwrite or config.get('overwrite')) and any(p.exists() for p in destinations):
                raise FileExistsError('Output exists; use --overwrite only for regenerated output files')
            for record, destination in zip(records, destinations, strict=True):
                source = Path(record['file'])
                with source.open('rb') as stream:
                    record['sha256'] = hashlib.file_digest(stream, 'sha256').hexdigest()
                # Publish on the destination volume, even when work is on another drive.
                with tempfile.NamedTemporaryFile(dir=output_root, prefix='.etl_', delete=False) as stream:
                    publish = Path(stream.name)
                try:
                    shutil.copyfile(source, publish)
                    publish.replace(destination)
                finally:
                    publish.unlink(missing_ok=True)
                record['file'] = str(destination)
                report['outputs'].append(record)
            report['api_calls'] = api.calls
            report['api_cache_hits'] = api.cache_hits
            report['api_unavailable'] = api.unavailable
            report['api_unresolved_lookups'] = api.unresolved
            report['api_retry_pending'] = bool(api.unavailable)
            if api.unavailable:
                logging.warning('Optional enrichment unavailable; missing values retained: %s', api.unavailable)
            if baseline:
                report['baseline_geography']={'counts':dict(baseline.counts),'unresolved':baseline.unresolved}
                if baseline.counts['od_area_unresolved']:
                    logging.warning('OD geographic reference unresolved for %s zones; inspect baseline_geography in the run report',baseline.counts['od_area_unresolved'])
            report['external_api_called'] = any(api.calls.values())
            report['status'] = 'sample_ok' if report['scope'] == 'sample' else 'ok'
        except BaseException:
            sink.abort()
            raise
        finally:
            api.close()
    return report


def main(argv=None, fixed_dataset=None):
    parser = argparse.ArgumentParser(description='원본 데이터를 기존 분석 입력 구조로 변환합니다. DB 연결·적재는 수행하지 않습니다.')
    parser.add_argument('--config', type=Path, default=ROOT / 'config/settings.json')
    group = parser.add_mutually_exclusive_group()
    group.add_argument('--dataset', action='append', help='원본 목록 번호. 여러 번 지정 가능')
    group.add_argument('--all', action='store_true')
    parser.add_argument('--list', action='store_true')
    parser.add_argument('--input', action='append', type=Path, help='한 종류 실행 시 원본 파일 직접 지정')
    parser.add_argument('--output-dir', type=Path)
    parser.add_argument('--max-source-files', type=int)
    parser.add_argument('--max-output-rows', type=int)
    parser.add_argument('--allow-api', action='store_true')
    parser.add_argument('--overwrite', action='store_true')
    parser.add_argument('--stage', choices=('auto', 'raw', 'ready'))
    args = parser.parse_args(argv)
    config = load_config(args.config)
    if args.output_dir:
        config['output_root'] = str(args.output_dir.resolve())
    if args.list:
        for p in config['datasets']:
            print(f"{p['id']}\t{p['name']}\t{'input_configured' if p['enabled'] else 'source_missing'}")
        return 0
    selected = [fixed_dataset] if fixed_dataset else args.dataset or ([p['id'] for p in config['datasets'] if p['enabled']] if args.all else [])
    selected = list(dict.fromkeys(str(n).zfill(2) for n in selected))
    if not selected:
        parser.error('Specify --dataset, --all or --list')
    known = {p['id'] for p in config['datasets']}
    if set(selected) - known:
        parser.error('Unknown dataset identifier')
    if args.input and len(selected) != 1:
        parser.error('--input requires exactly one dataset')
    if any(v is not None and v <= 0 for v in (args.max_source_files, args.max_output_rows)):
        parser.error('Sample limits must be positive')
    reports = []
    logging.basicConfig(level=logging.WARNING)
    for number in selected:
        if number == '05' and '04' in selected:
            continue
        profile = dict(next(p for p in config['datasets'] if p['id'] == number))
        if args.stage:
            profile['input_stage'] = args.stage
        allowed = None
        if number in ('04', '05'):
            allowed = {'tn_prps_od_sgg_stat'} if number == '04' else {'tn_prps_od_cb_dtl_stat'}
            if {'04', '05'}.issubset(selected):
                allowed = {'tn_prps_od_sgg_stat', 'tn_prps_od_cb_dtl_stat'}
        report = run_dataset(profile, config, explicit=args.input, max_files=args.max_source_files, max_output_rows=args.max_output_rows, allow_api=args.allow_api, overwrite=args.overwrite, allowed_tables=allowed)
        reports.append(report)
        if number == '04' and '05' in selected:
            reports.append({'dataset_id': '05', 'status': 'covered_by_04', 'outputs': [r for r in report['outputs'] if r['name'] == 'tn_prps_od_cb_dtl_stat']})
        print(json.dumps({'dataset': number, 'status': report['status'], 'outputs': [{k: r[k] for k in ('name', 'rows', 'file')} for r in report['outputs']]}, ensure_ascii=False))
    if args.all:
        for profile in config['datasets']:
            if not profile['enabled']:
                reports.append({'dataset_id': profile['id'], 'status': 'source_missing', 'name': profile['name']})
                print(f"{profile['id']}: skipped; original source is not available", file=sys.stderr)
    report_path = Path(config['output_root']) / ('run_report_' + datetime.now().strftime('%Y%m%d_%H%M%S_%f') + '.json')
    report_path.write_text(json.dumps(reports, ensure_ascii=False, indent=2, default=str), encoding='utf-8')
    return 0
