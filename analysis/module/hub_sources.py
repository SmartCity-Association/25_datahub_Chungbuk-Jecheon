"""Versioned datahub snapshots and local SELECTs over normalized inputs."""
from contextlib import contextmanager
import hashlib
import csv
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import uuid
import zipfile


def enabled(cfg):
    return cfg.get('input', {}).get('mode', 'database') == 'datahub'


def digest(path):
    result = hashlib.sha256()
    with Path(path).open('rb', buffering=0) as stream:
        # Bound memory while avoiding thousands of small reads on large snapshots.
        buffer = bytearray(min(8 * 1024 ** 2, max(1, os.fstat(stream.fileno()).st_size)))
        view = memoryview(buffer)
        while count := stream.readinto(buffer):
            result.update(view[:count])
    return result.hexdigest()


def signature(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, ensure_ascii=False).encode()).hexdigest()


def atomic_json(path, value):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name('.' + path.name + '.' + uuid.uuid4().hex)
    try:
        temporary.write_text(json.dumps(value, ensure_ascii=False, indent=2), encoding='utf-8')
        temporary.replace(path)
    finally:
        temporary.unlink(missing_ok=True)


def settings(cfg):
    spec = cfg['input']
    base = Path(cfg['_settings_file']).parent
    def absolute(value):
        path = Path(value).expanduser()
        return (base / path if not path.is_absolute() else path).resolve()
    return absolute(spec['catalog']), absolute(spec['cache_directory'])


def _read_manifest(file, root):
    value = json.loads(file.read_text(encoding='utf-8'))
    if value.get('files_relative_to') == 'prepared':
        for item in value['datasets'].values():
            for record in item['files']:
                path = (root / record['path']).resolve()
                if not path.is_relative_to(root.resolve()):
                    raise ValueError('분석 입력 목록이 저장 폴더 밖을 참조합니다.')
                record['path'] = str(path)
    return value


def _portable_manifest(value, root):
    portable = json.loads(json.dumps(value))
    portable['files_relative_to'] = 'prepared'
    for item in portable['datasets'].values():
        for record in item['files']:
            record['path'] = Path(record['path']).relative_to(root).as_posix()
    return portable


def manifest(cfg):
    _, root = settings(cfg)
    path = root / (cfg['model'] + '_inputs.json')
    if cfg.get('_input_version'):
        pinned = root / 'versions' / cfg['model'] / (cfg['_input_version'] + '.json')
        if pinned.is_file():
            path = pinned
    if not path.is_file():
        raise FileNotFoundError('먼저 데이터허브 수신 단계를 실행해 주세요: ' + str(path))
    value = _read_manifest(path, root)
    for item in value['datasets'].values():
        for file in item['files']:
            if not Path(file['path']).is_file():
                raise FileNotFoundError(file['path'])
    return value


def input_fingerprint(cfg):
    if not enabled(cfg):
        return None
    value = manifest(cfg)
    result = signature({key: item['version'] for key, item in value['datasets'].items()})
    if cfg.get('_input_version') and cfg['_input_version'] != result:
        raise RuntimeError('실행 중 수신 스냅샷이 변경되었습니다. 혼합 입력을 사용하지 않고 중단합니다.')
    return result


def bind_paths(cfg, version=None):
    if not enabled(cfg):
        return cfg
    _, root = settings(cfg)
    if not version and not (root / (cfg['model'] + '_inputs.json')).is_file():
        return cfg
    cfg.pop('_input_version', None)
    if version:
        if not re.fullmatch('[a-f0-9]{64}', version):
            raise ValueError('분석 입력 버전 형식이 올바르지 않습니다.')
        cfg['_input_version'] = version
        pinned = root / 'versions' / cfg['model'] / (version + '.json')
        if not pinned.is_file():
            raise FileNotFoundError('준비 완료된 분석 입력 버전이 없습니다: ' + version)
    version = input_fingerprint(cfg)
    cfg['_input_version'] = version
    cfg.setdefault('_hub_base_paths', cfg['paths'].copy())
    # A different source snapshot never reuses stale spatial/analysis caches.
    for key in ('cache_directory', 'intermediate_directory', 'living_directory'):
        if key in cfg['paths']:
            cfg['paths'][key] = str(Path(cfg['_hub_base_paths'][key]) / 'snapshots' / version)
    if 'grid_cache' in cfg['paths']:
        p = Path(cfg['_hub_base_paths']['grid_cache'])
        cfg['paths']['grid_cache'] = str(p.parent / 'snapshots' / version / p.name)
    return cfg


def _resolve(base, name):
    path = Path(name).expanduser()
    return (base / path if not path.is_absolute() else path).resolve()


def preprocessor_root(cfg):
    public = Path(__file__).resolve().parents[1]
    configured = cfg.get('input', {}).get('preprocessor_root')
    root = _resolve(Path(cfg['_settings_file']).parent, configured) if configured else public / 'preprocessing'
    if not root.is_relative_to(public):
        raise ValueError('전처리 코드는 분석 패키지 내부 preprocessing 경로를 사용해야 합니다.')
    for name in ('preprocess.py', 'config/settings.json', 'config/output_schemas.json', 'etl/runner.py'):
        if not (root / name).is_file():
            raise FileNotFoundError('내장 전처리 구성 누락: ' + str(root / name))
    if not (root / 'reference').is_dir():
        raise FileNotFoundError('내장 전처리 참조자료 누락: ' + str(root / 'reference'))
    return root


def _json_path(value, path):
    for part in path.split('.') if path else ():
        value = value[int(part)] if isinstance(value, list) else value[part]
    return value


def _receive_http(spec, directory, previous):
    import requests
    url = spec.get('url', '')
    if not url.startswith(('https://', 'http://')):
        raise ValueError('수신 API의 실제 URL을 설정해 주세요.')
    headers = {}
    for header, variable in spec.get('headers_env', {}).items():
        if not os.environ.get(variable):
            raise ValueError('API 인증 환경변수 누락: ' + variable)
        headers[header] = os.environ[variable]
    pagination = spec.get('pagination')
    if spec.get('conditional', False) and not pagination and previous.get('etag'):
        headers['If-None-Match'] = previous['etag']
    params = dict(spec.get('params', {}))
    page = int(pagination.get('start', 1)) if pagination else None
    maximum = int(pagination.get('max_pages', 10000)) if pagination else 1
    if maximum <= 0:
        raise ValueError('pagination.max_pages는 양수여야 합니다.')
    filename = spec.get('filename', 'response.jsonl')
    if Path(filename).name != filename or filename in ('.', '..'):
        raise ValueError('API 저장 파일명에는 경로를 사용할 수 없습니다.')
    target = directory / filename
    etag = None
    rows = 0
    seen = set()
    expected_total = None
    with requests.Session() as session, target.open('wb') as output:
        for index in range(maximum):
            if pagination:
                params[pagination['page_param']] = page
                params[pagination['size_param']] = pagination['size']
            with session.get(url, params=params, headers=headers, timeout=spec.get('timeout', 120),
                             stream=True, allow_redirects=False) as response:
                if response.status_code == 304:
                    if index or not previous.get('files'):
                        raise ValueError('재사용 가능한 스냅샷 없이 304 응답을 받았습니다.')
                    return None, {'etag': previous.get('etag')}
                response.raise_for_status()
                if 300 <= response.status_code < 400:
                    raise ValueError('API 리다이렉트는 실제 URL로 설정해 주세요.')
                etag = response.headers.get('ETag', etag)
                if spec.get('format') == 'json_records':
                    data = response.json(parse_float=str)
                    records = _json_path(data, spec.get('records_path', ''))
                    if not isinstance(records, list) or any(not isinstance(row, dict) for row in records):
                        raise ValueError('API records_path 결과는 객체 배열이어야 합니다.')
                    page_hash = signature(records)
                    if pagination and records and page_hash in seen:
                        raise ValueError('API 페이지가 반복됩니다. 페이지 매개변수를 확인해 주세요.')
                    seen.add(page_hash)
                    for row in records:
                        output.write((json.dumps(row, ensure_ascii=False) + '\n').encode('utf-8'))
                    rows += len(records)
                    if pagination and pagination.get('total_path'):
                        total = int(_json_path(data, pagination['total_path']))
                        if total < 0 or (expected_total is not None and total != expected_total):
                            raise ValueError('수신 중 API 총 행 수가 변경되었습니다.')
                        expected_total = total
                        if not records and rows != total:
                            raise ValueError('API 전체 행을 받기 전에 빈 페이지가 반환되었습니다.')
                    if not pagination or not records:
                        break
                    if pagination.get('total_path'):
                        total = int(_json_path(data, pagination['total_path']))
                        if rows >= total:
                            if rows != total:
                                raise ValueError('API 총 행 수와 수신 행 수가 다릅니다.')
                            break
                    elif len(records) < int(pagination['size']):
                        break
                    page += 1
                else:
                    if pagination:
                        raise ValueError('파일 응답에는 페이지 설정을 사용할 수 없습니다.')
                    for chunk in response.iter_content(chunk_size=1024 * 1024):
                        output.write(chunk)
                    break
        else:
            raise ValueError('API 최대 페이지에 도달했습니다. 불완전한 수신 결과를 사용하지 않습니다.')
    return [target], {'etag': etag}


def _types(table):
    path = Path(__file__).resolve().parents[1] / 'config/hub_table_schemas.json'
    return json.loads(path.read_text(encoding='utf-8')).get(table, {}).get('columns', {})


def normalize(files, spec, target):
    """Strictly cast normalized tables; preserve identifiers and decimal precision."""
    import duckdb
    import pandas as pd
    target = Path(target)
    connection = duckdb.connect(config={'threads': 2, 'memory_limit': '2GB',
                                        'temp_directory': str(target.parent / '.normalize_temp')})
    try:
        relations = []
        for i, file in enumerate(files):
            suffix = file.suffix.lower()
            if suffix in ('.parquet', '.pq'):
                import pyarrow.parquet as pq
                from pyproj import CRS
                metadata = pq.read_metadata(file).metadata or {}
                geo = json.loads(metadata.get(b'geo', b'{}'))
                expected_types = {**_types(spec['table']), **spec.get('types', {})}
                for name, geometry in geo.get('columns', {}).items():
                    expected = expected_types.get(spec.get('columns', {}).get(name, name), '')
                    srid = re.search(r'geometry\([^,]+,\s*(\d+)\)', expected, re.I)
                    if srid and geometry.get('crs') and CRS.from_user_input(geometry['crs']) != CRS.from_epsg(int(srid[1])):
                        raise ValueError('전처리 완료 공간 데이터의 CRS가 분석 입력 계약과 다릅니다: ' + name)
                relation = connection.read_parquet(str(file))
            elif suffix in ('.json', '.jsonl', '.ndjson'):
                relation = connection.read_json(str(file), format='auto', maximum_object_size=67108864)
            elif suffix in ('.csv', '.txt'):
                relation = connection.read_csv(str(file), all_varchar=True, header=True,
                    na_values=['\\N'], encoding=spec.get('encoding', 'utf-8').replace('utf-8-sig', 'utf-8'), sample_size=-1)
            elif suffix in ('.shp', '.geojson', '.gpkg'):
                import geopandas as gpd
                frame = gpd.read_file(file)
                if frame.crs is None:
                    if not spec.get('crs'):
                        raise ValueError('공간 원천의 CRS를 지정해 주세요.')
                    frame = frame.set_crs(spec['crs'])
                frame = frame.to_crs(spec.get('target_crs', spec.get('crs')))
                geometry = frame.geometry.name
                frame[geometry] = frame.geometry.to_wkt()
                frame = pd.DataFrame(frame).rename(columns={geometry: spec.get('geometry_column', 'geom')})
                relation = connection.from_df(frame)
            else:
                raise ValueError('전처리 완료 입력 형식 미지원: ' + file.name)
            relation.create_view('_part_' + str(i))
            relations.append('SELECT * FROM _part_' + str(i))
        connection.sql(' UNION ALL BY NAME '.join(relations)).create_view('_input')
        columns = connection.table('_input').columns
        input_types = dict(zip(columns, connection.table('_input').types, strict=True))
        mapping = spec.get('columns', {})
        if set(mapping) - set(columns):
            raise ValueError('수신 컬럼 매핑 원본이 없습니다: ' + ', '.join(set(mapping) - set(columns)))
        renamed = [mapping.get(name, name) for name in columns]
        if len(renamed) != len(set(renamed)):
            raise ValueError('수신 컬럼 매핑 결과가 중복됩니다.')
        required = set(spec.get('required_columns', []))
        if required - set(renamed):
            raise ValueError('입력 필수 컬럼 누락: ' + ', '.join(sorted(required - set(renamed))))
        types = {**_types(spec['table']), **spec.get('types', {})}
        expressions = []
        for old, new in zip(columns, renamed, strict=True):
            quote = lambda v: '"' + v.replace('"', '""') + '"'
            column = quote(old)
            type_ = types.get(new, 'VARCHAR')
            type_ = type_.lower().replace('timestamp without time zone', 'timestamp').replace('timestamp with time zone', 'timestamptz')
            type_ = type_.replace('time without time zone', 'time').replace('time with time zone', 'timetz')
            type_ = type_.replace('character varying', 'varchar').replace('character', 'char')
            if type_.lower().startswith('geometry'):
                if str(input_types[old]).startswith('GEOMETRY'):
                    column = 'CAST(' + column + ' AS VARCHAR)'
                srid = re.search(r'geometry\([^,]+,\s*(\d+)\)', type_, re.I)
                if srid and str(input_types[old]) == 'VARCHAR':
                    mismatch = connection.sql('SELECT COUNT(*) FROM _input WHERE ' + column + " LIKE 'SRID=%' AND split_part(" + column + ", ';', 1) <> 'SRID=" + srid[1] + "'").fetchall()[0][0]
                    if mismatch:
                        raise ValueError('공간 WKT의 SRID가 분석 입력 계약과 다릅니다: ' + new)
                type_ = 'BLOB' if str(input_types[old]) == 'BLOB' else 'VARCHAR'
            if not re.fullmatch(r'[A-Za-z]+(?:\s+precision)?(?:\(\s*\d+(?:\s*,\s*\d+)?\s*\))?', type_, re.I):
                raise ValueError('지원하지 않는 입력 타입: ' + type_)
            type_ = re.sub(r'^(?:character varying|varchar|char)\(.*\)$', 'VARCHAR', type_, flags=re.I)
            if not type_.lower().startswith(('varchar', 'char', 'text')) and str(input_types[old]) == 'VARCHAR':
                column = "NULLIF(" + column + ", '')"
            expressions.append('CAST(' + column + ' AS ' + type_ + ') AS ' + quote(new))
        if 'reg_dt' in types and 'reg_dt' not in renamed:
            expressions.append('CAST(NULL AS TIMESTAMP) AS reg_dt')
        for metadata in spec.get('null_metadata', []):
            if metadata not in renamed:
                if metadata not in types or not re.fullmatch(r'[A-Za-z_][A-Za-z_0-9]*', metadata):
                    raise ValueError('등록되지 않은 메타데이터 항목: ' + metadata)
                expressions.append('CAST(NULL AS ' + types[metadata] + ') AS "' + metadata + '"')
        relation = connection.sql('SELECT ' + ', '.join(expressions) + ' FROM _input')
        if not spec.get('allow_empty', False) and not relation.limit(1).fetchall():
            raise ValueError('수신 데이터가 비어 있습니다: ' + spec['table'])
        relation.write_parquet(str(target), compression='zstd')
    finally:
        connection.close()


def _raw_transform(cfg, spec, files, work, snapshot=None):
    converted = []
    for path in files:
        if path.suffix.lower() in ('.jsonl', '.ndjson'):
            target = work / (path.stem + '.csv')
            with path.open(encoding='utf-8') as stream, target.open('w', encoding='utf-8-sig', newline='') as out:
                writer = None
                for line in stream:
                    row = json.loads(line)
                    if any(isinstance(v, (dict, list)) for v in row.values()):
                        raise ValueError('원본 JSON의 중첩 객체는 API 어댑터에서 평탄화해야 합니다.')
                    if writer is None:
                        writer = csv.DictWriter(out, fieldnames=list(row))
                        writer.writeheader()
                    writer.writerow(row)
                if writer is None:
                    raise ValueError('수신 원본 JSON이 비어 있습니다.')
            converted.append(target)
        else:
            converted.append(path)
    files = converted
    transformer = spec.get('transform', {})
    if transformer.get('kind') == 'living_grid':
        return [_living_grid(files, spec, work)]
    if transformer.get('kind') != 'verified_etl':
        raise ValueError('원본 입력에는 검증된 전처리 어댑터를 지정해야 합니다: ' + spec['table'])
    root = preprocessor_root(cfg)
    source_config = root / 'config/settings.json'
    config = json.loads(source_config.read_text(encoding='utf-8-sig'))
    profile = next(p for p in config['datasets'] if p['id'] == transformer['dataset_id'])
    profile['options'].update(transformer.get('options', {}))
    for key in ('input_root', 'reference_root', 'work_root', 'output_root'):
        config[key] = str(_resolve(root, config[key]))
    for key, value in config.get('spatial', {}).items():
        if isinstance(value, str):
            config['spatial'][key] = str(_resolve(root, value))
    for key in ('reference_root', 'input_root'):
        if cfg['input'].get(key):
            config[key] = str(_resolve(Path(cfg['_settings_file']).parent, cfg['input'][key]))
    if profile['id'] == '44':
        configured = profile.get('options', {}).get('spec_xlsx')
        if configured:
            profile['options']['spec_xlsx'] = str(_resolve(root, configured))
        else:
            codebooks = [Path(config['input_root']) / name for name in profile['files'] if name.lower().endswith('.xlsx')]
            if len(codebooks) != 1:
                raise ValueError('카드소비 원본의 코드북 경로를 지정해 주세요.')
            profile['options']['spec_xlsx'] = str(codebooks[0])
        from preprocessing.etl.card_parquet import transform
        return [transform(files, root, Path(profile['options']['spec_xlsx']), work)]
    if profile['id'] == '43':
        from preprocessing.etl.movement_parquet import transform
        mapping = Path(config['reference_root']) / '행정동코드_법정동코드 매핑(말소코드포함).csv'
        return [transform(files, root, mapping, work,
                          spatial_units=profile['options'].get('spatial_units', ('ADM', 'SGG')))]
    # Keep potentially hundreds of received files in JSON, not the Windows command line.
    profile['files'] = [str(path.resolve()) for path in files]
    bindings = cfg['input'].get('reference_bindings', {})
    if bindings:
        reference = work / 'live_reference'
        shutil.copytree(config['reference_root'], reference)
        for filename, dataset in bindings.items():
            if Path(filename).name != filename:
                raise ValueError('참조 파일명에는 경로를 지정할 수 없습니다.')
            records = (snapshot or {}).get('datasets', {}).get(dataset, {}).get('files', [])
            if len(records) != 1:
                raise ValueError('참조 리소스는 단일 원본 파일이어야 합니다: ' + dataset)
            shutil.copyfile(records[0]['path'], reference / filename)
        config['reference_root'] = str(reference)
    for key, dataset in cfg['input'].get('spatial_bindings', {}).items():
        records = (snapshot or {}).get('datasets', {}).get(dataset, {}).get('files', [])
        if len(records) != 1:
            raise ValueError('공간 리소스는 단일 SHP 묶음 ZIP 등으로 지정해 주세요: ' + dataset)
        config.setdefault('spatial', {})[key] = records[0]['path']
    config['work_root'] = str(work / 'etl_work')
    config['output_root'] = str(work / 'etl_output')
    external = config.setdefault('external_api', {})
    external.update(enabled=bool(cfg['input'].get('allow_enrichment_api', False)), allow_stat_columns_web=False)
    if cfg['input'].get('enrichment_cache'):
        external['cache_path'] = cfg['input']['enrichment_cache']
    if cfg['input'].get('enrichment_timeout_seconds'):
        external['timeout_seconds'] = cfg['input']['enrichment_timeout_seconds']
    file = work / 'etl_settings.json'
    atomic_json(file, config)
    command = [sys.executable, '-B', '-X', 'utf8', str(root / 'preprocess.py'), '--config', str(file),
               '--dataset', transformer['dataset_id'], '--stage', 'raw', '--overwrite']
    if cfg['input'].get('allow_enrichment_api', False):
        command.append('--allow-api')
    with (work / 'preprocess.log').open('w', encoding='utf-8') as output:
        result = subprocess.run(command, cwd=root, stdout=output, stderr=subprocess.STDOUT,
                                timeout=cfg['input'].get('preprocess_timeout'))
    if result.returncode:
        raise RuntimeError('원본 전처리 실패: ' + spec['table'] + ' (로그: ' + str(work / 'preprocess.log') + ')')
    target = Path(config['output_root']) / (transformer.get('output_table', spec['table']) + '.csv')
    if not target.is_file():
        raise FileNotFoundError('전처리 산출 테이블 없음: ' + str(target))
    return [target]


def _living_grid(files, spec, work):
    import pandas as pd
    import pyarrow as pa
    import pyarrow.parquet as pq
    target = work / 'living_grid.parquet'
    writer = None
    rows = 0
    try:
        for file in files:
            archive = zipfile.ZipFile(file) if file.suffix.lower() == '.zip' else None
            try:
                members = [n for n in archive.namelist() if n.lower().endswith('.csv')] if archive else [None]
                if not members:
                    raise ValueError('생활인구 ZIP에 CSV가 없습니다.')
                for member in members:
                    with (archive.open(member) if archive else file.open('rb')) as stream:
                        with pd.read_csv(stream, dtype=str, chunksize=spec.get('chunk_size', 500000),
                                         encoding=spec.get('encoding', 'utf-8-sig')) as reader:
                            for frame in reader:
                                frame.columns = frame.columns.str.lower().str.strip()
                                frame = frame.rename(columns={'id': 'grid_id'})
                                required = {'etl_ymd', 'grid_id', 'admi_cd', 'time'}
                                if not required <= set(frame.columns):
                                    raise ValueError('생활인구 격자 원본 필수 항목 누락: ' + ', '.join(required - set(frame.columns)))
                                dates = pd.to_datetime(frame['etl_ymd'], format='%Y%m%d', errors='raise')
                                if not dates.dt.strftime('%Y%m').eq(spec['month']).all():
                                    raise ValueError('생활인구 원본의 연월이 요청 파티션과 다릅니다.')
                                if not frame['admi_cd'].str.fullmatch(r'[0-9]{8}|[0-9]{10}').fillna(False).all():
                                    raise ValueError('생활인구 원본 행정동코드 오류')
                                hours = pd.to_numeric(frame['time'], errors='raise')
                                if not (hours.between(0, 23) & hours.eq(hours.round())).all():
                                    raise ValueError('생활인구 시간대 오류')
                                values = [c for c in frame if re.fullmatch(r'[mf][0-9]{2}', c)]
                                if not values or frame['grid_id'].isna().any():
                                    raise ValueError('생활인구 격자 ID 또는 성·연령 인구 항목 오류')
                                for col in values:
                                    numbers = pd.to_numeric(frame[col], errors='raise')
                                    if numbers.isna().any() or not numbers.map(lambda n: abs(n) != float('inf')).all():
                                        raise ValueError('생활인구 인구값 누락 또는 무한대')
                                table = pa.Table.from_pandas(frame.astype('string'), preserve_index=False)
                                if writer is None:
                                    writer = pq.ParquetWriter(target, table.schema, compression='zstd')
                                writer.write_table(table)
                                rows += len(frame)
            finally:
                if archive:
                    archive.close()
        if not rows:
            raise ValueError('생활인구 원본이 비어 있습니다.')
    finally:
        if writer:
            writer.close()
    return target


def catalog_entries(cfg):
    from .living_population_io import month_range
    file, _ = settings(cfg)
    catalog = json.loads(file.read_text(encoding='utf-8-sig'))
    result = []
    resources = [{**item, 'stage': 'resource', 'representation': 'resource'} for item in catalog.get('resources', [])]
    for item in resources + catalog['datasets']:
        if cfg['model'] not in item['models']:
            continue
        if item.get('partition') == 'living_month':
            months = month_range(cfg['period'].get('living_start', cfg['period']['start']), cfg['period']['end'])
            for month in months:
                # Only the explicit month token is substituted; no URL or key is guessed.
                spec = json.loads(json.dumps(item).replace('{month}', month))
                for override in item.get('partition_overrides', []):
                    if override['start'] <= month <= override['end']:
                        spec.update(json.loads(json.dumps(override).replace('{month}', month)))
                spec['month'] = month
                if cfg['model'] == 'jecheon_poi' and spec.get('representation') == 'poi_aggregate':
                    spec['depends_on'] = sorted(set(spec.get('depends_on', [])) | {'tn_poi_area_info', 'tn_adstr_dong_grid_stat'})
                result.append(spec)
        else:
            result.append(item)
    return result


@contextmanager
def _lock(root):
    root.mkdir(parents=True, exist_ok=True)
    path = root / '.sync.lock'
    try:
        fd = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
    except FileExistsError as exc:
        raise RuntimeError('데이터 수신 작업이 이미 실행 중입니다: ' + str(path)) from exc
    try:
        with os.fdopen(fd, 'w') as stream:
            stream.write(str(os.getpid()))
        yield
    finally:
        path.unlink(missing_ok=True)


def prepare(cfg, received=None):
    catalog_file, root = settings(cfg)
    selected = (catalog_entries(cfg) if received is None else
                [item['contract'] for item in received['datasets'].values()])
    active = root / (cfg['model'] + '_inputs.json')
    result = {'model': cfg['model'], 'datasets': {}}
    with _lock(root):
        old = _read_manifest(active, root) if active.is_file() else {'datasets': {}}
        for spec in selected:
            key = spec['table']
            if not re.fullmatch(r'[A-Za-z_][A-Za-z_0-9]*', key):
                raise ValueError('수신 데이터 식별자가 올바르지 않습니다.')
            if spec.get('delivery', 'snapshot') != 'snapshot':
                raise ValueError('증분 행 병합은 API 키·삭제 규칙 확정 후 설정해야 합니다. 현재는 파티션별 완전 스냅샷만 지원합니다.')
            previous = old['datasets'].get(key, {})
            valid_previous = previous.get('files') and all(Path(f['path']).is_file() and digest(f['path']) == f['sha256']
                                               for f in previous.get('files', []))
            directory = root / key
            directory.mkdir(exist_ok=True)
            work = Path(tempfile.mkdtemp(prefix='.receive_', dir=directory))
            try:
                schema_file = Path(__file__).resolve().parents[1] / 'config/hub_table_schemas.json'
                spec_hash = signature({**spec, 'implementation': digest(__file__), 'adapter_settings': cfg['input'],
                                       'table_schemas': digest(schema_file)})
                dependencies = {}
                if spec['stage'] == 'raw' and spec.get('transform', {}).get('kind') == 'verified_etl':
                    etl_root = preprocessor_root(cfg)
                    dependencies['etl_code'] = signature({str(p.relative_to(etl_root)): digest(p)
                        for p in etl_root.rglob('*.py') if '__pycache__' not in p.parts})
                    dependencies['etl_configuration'] = signature({p.name: digest(p)
                        for p in (etl_root / 'config').glob('*.json')})
                    reference_root = _resolve(Path(cfg['_settings_file']).parent, cfg['input']['reference_root']) if cfg['input'].get('reference_root') else etl_root / 'reference'
                    dependencies['etl_reference'] = signature({str(p.relative_to(reference_root)): digest(p)
                        for p in reference_root.rglob('*') if p.is_file()})
                    for dataset in set(cfg['input'].get('reference_bindings', {}).values()) | set(cfg['input'].get('spatial_bindings', {}).values()):
                        if dataset not in result['datasets']:
                            raise ValueError('참조 리소스를 catalog.resources에 먼저 등록해 주세요: ' + dataset)
                        dependencies[dataset] = result['datasets'][dataset]['version']
                for dep in spec.get('depends_on', []):
                    if dep not in result['datasets']:
                        raise ValueError('수신 참조 데이터는 사용 데이터보다 앞에 등록해야 합니다: ' + dep)
                    dependencies[dep] = result['datasets'][dep]['version']
                for path in spec.get('reference_files', []):
                    reference = _resolve(catalog_file.parent, path)
                    dependencies[str(reference)] = digest(reference)
                remote = {}
                if received is not None:
                    files = [Path(item['path']) for item in received['datasets'][key]['files']]
                    remote = {'received_dataset_version': received['datasets'][key]['version']}
                elif spec.get('http'):
                    reusable = (valid_previous and not previous.get('api_retry_pending')
                                and previous.get('spec_hash') == spec_hash and previous.get('dependencies') == dependencies)
                    files, remote = _receive_http(spec['http'], work, previous if reusable else {})
                    if files is None:
                        result['datasets'][key] = {**previous, 'status': 'unchanged'}
                        continue
                else:
                    files = []
                    for pattern in spec.get('files', []):
                        import glob
                        files.extend(Path(p) for p in glob.glob(str(_resolve(catalog_file.parent, pattern))))
                    files = sorted(set(files))
                    if not files:
                        if spec.get('reuse_cached_when_source_absent', False) and valid_previous and previous.get('spec_hash') == spec_hash and previous.get('dependencies') == dependencies:
                            result['datasets'][key] = {**previous, 'status': 'cached_no_source'}
                            continue
                        raise FileNotFoundError('API 또는 수신 파일을 설정해 주세요: ' + key)
                file_hashes = {str(p): digest(p) for p in files}
                received_hash = signature(sorted((p.name, file_hashes[str(p)]) for p in files))
                def dependency_inputs(records):
                    return {name: records.get(name, {}).get('received_hash') or
                            signature([f['sha256'] for f in records.get(name, {}).get('files', [])])
                            for name in spec.get('depends_on', [])}
                dependency_content = dependency_inputs(result['datasets'])
                prior_dependency_inputs = dependency_inputs(old['datasets'])
                if (spec.get('representation') == 'poi_aggregate' and valid_previous
                        and previous.get('dependency_content') != dependency_content
                        and prior_dependency_inputs != dependency_content
                        and previous.get('received_hash') == received_hash
                        and previous.get('seed_revision') == spec.get('seed_revision')
                        and previous.get('etag') == remote.get('etag')):
                    raise ValueError('POI 공간 입력이 변경되었습니다. 갱신된 POI 집계 seed 또는 격자 입력이 필요합니다.')
                source_hash = signature({'content': sorted((p.name, file_hashes[str(p)]) for p in files),
                                         'config': spec_hash, 'dependencies': dependencies})
                if valid_previous and not previous.get('api_retry_pending') and previous.get('source_hash') == source_hash:
                    result['datasets'][key] = {**previous, **remote, 'status': 'unchanged'}
                    continue
                transformed = _raw_transform(cfg, spec, files, work, snapshot=result) if spec['stage'] == 'raw' else files
                if spec['stage'] not in ('raw', 'preprocessed', 'resource'):
                    raise ValueError('stage는 raw, preprocessed 또는 resource여야 합니다.')
                if spec['stage'] == 'resource':
                    if len({p.name for p in files}) != len(files) or any(p.stat().st_size == 0 for p in files):
                        raise ValueError('참조 리소스 파일명이 중복되거나 파일이 비어 있습니다.')
                    version = source_hash
                    destination = directory / version
                    destination.mkdir(exist_ok=True)
                    outputs = []
                    for source in files:
                        staged = work / ('publish_' + source.name)
                        shutil.copyfile(source, staged)
                        final = destination / source.name
                        staged.replace(final)
                        outputs.append({'path': str(final), 'sha256': digest(final)})
                    result['datasets'][key] = {'version': version, 'stage': 'resource', 'representation': 'resource',
                        'spec_hash': spec_hash, 'source_hash': source_hash, 'dependencies': dependencies,
                        'status': 'updated', 'files': outputs, **remote}
                    continue
                target = work / 'normalized.parquet'
                normalize(transformed, spec, target)
                version = signature({'data': digest(target), 'source': source_hash})
                final = directory / (version + '.parquet')
                target.replace(final)
                result['datasets'][key] = {'version': version, 'stage': spec['stage'], 'spec_hash': spec_hash,
                    'source_hash': source_hash, 'dependencies': dependencies, 'status': 'updated', **remote,
                    'representation': spec.get('representation', 'table'),
                    'received_hash': received_hash, 'dependency_content': dependency_content,
                    'seed_revision': spec.get('seed_revision'),
                    'files': [{'path': str(final), 'sha256': digest(final)}]}
                report_files = list((work / 'etl_output').glob('run_report_*.json'))
                if report_files:
                    reports = json.loads(report_files[0].read_text(encoding='utf-8'))
                    result['datasets'][key]['api_retry_pending'] = any(r.get('api_retry_pending') for r in reports)
                    result['datasets'][key]['api_enrichment'] = {field: reports[0].get(field, {}) for field in
                                                                  ('api_calls', 'api_unavailable', 'api_unresolved_lookups')}
                if (work / 'preprocess.log').is_file():
                    shutil.copyfile(work / 'preprocess.log', directory / (version + '.log'))
            except BaseException:
                if (work / 'preprocess.log').is_file():
                    shutil.copyfile(work / 'preprocess.log', directory / 'last_failed_preprocess.log')
                raise
            finally:
                shutil.rmtree(work)
        if not selected:
            raise ValueError('모델의 수신 데이터가 등록되어 있지 않습니다.')
        validate_contracts(cfg, result)
        if received is not None:
            result['received_version'] = received['version']
            result['version'] = signature({key: item['version'] for key, item in result['datasets'].items()})
            history = root / 'versions' / cfg['model'] / (result['version'] + '.json')
            if not history.is_file():
                atomic_json(history, _portable_manifest(result, root))
        atomic_json(active, _portable_manifest(result, root) if received is not None else result)
    return result


def _geometry(value):
    if value is None:
        return None
    import shapely
    if isinstance(value, (bytes, bytearray, memoryview)):
        return bytes(value)
    text = str(value)
    if text.startswith('SRID='):
        text = text.split(';', 1)[1]
    return shapely.to_wkb(shapely.from_wkt(text))


def validate_contracts(cfg, snapshot):
    if not cfg.get('_sources'):
        return
    period = cfg['period']
    values = dict(period)
    if 'start' in period:
        import pandas as pd
        values.update(start_ymd=period['start'] + '01',
            end_ymd=(pd.Timestamp(period['end'] + '01') + pd.offsets.MonthEnd()).strftime('%Y%m%d'),
            start_ym=period['start'], end_ym=period['end'], target_ym=int(period['target_year_month']),
            target_year=int(period['target_year_month'][:4]), partition_start=period['start'] + '01',
            partition_end=period['end'] + '31')
    engine = SourceEngine(cfg, snapshot=snapshot)
    try:
        for name, spec in cfg['_sources'].items():
            sql = Path(spec.get('file', spec.get('sql_file'))).read_text(encoding='utf-8-sig')
            try:
                engine.read(sql, params=values, validate_only=True)
            except Exception as exc:
                raise ValueError('수신 데이터가 분석 조회 계약과 맞지 않습니다: ' + name) from exc
            month_column = spec.get('required_month_column')
            if month_column:
                if not re.fullmatch('[A-Za-z_][A-Za-z_0-9]*', month_column):
                    raise ValueError('기간 검증 컬럼 형식 오류: ' + name)
                from .living_population_io import month_range
                full_period = dict(values, partition_start=values['start_ymd'] if month_column == 'std_ymd' else values['start_ym'],
                                   partition_end=values['end_ymd'] if month_column == 'std_ymd' else values['end_ym'])
                coverage = engine.read('SELECT DISTINCT LEFT(CAST(' + month_column +
                    ' AS CHAR),6) AS month FROM (' + sql.strip().rstrip(';') + ') AS _coverage', params=full_period)
                missing = set(month_range(period['start'], period['end'])) - set(coverage['month'])
                if missing:
                    raise ValueError('분석 입력 기간 누락: ' + name + ' / ' + ', '.join(sorted(missing)))
    finally:
        engine.dispose()


class SourceEngine:
    """Only local read-only projections; never connects to a source DB."""
    def __init__(self, cfg, snapshot=None, verified_files=None):
        self.cfg = cfg
        self.verified_files = set() if verified_files is None else verified_files
        self.connection = None
        if snapshot is None:
            input_fingerprint(cfg)
        self.tables = (snapshot or manifest(cfg))['datasets']
        self.registered = set()
        self._open()

    def _open(self):
        if self.connection is None:
            import duckdb
            from .resources import settings as resource_settings
            options = resource_settings()
            work = Path(self.cfg.get('paths', {}).get('work_root', Path(__file__).resolve().parents[1] / 'data/work'))
            temporary = work / 'query_spill' / uuid.uuid4().hex
            temporary.mkdir(parents=True, exist_ok=True)
            self.temporary_directory = temporary
            self.connection = duckdb.connect(config={'threads': options['thread_count'],
                'memory_limit': str(options['query_memory_mb']) + 'MB',
                'max_temp_directory_size': str(options['query_temp_limit_mb']) + 'MB',
                'temp_directory': str(temporary)})
            self.connection.create_function('ST_ASBINARY', _geometry, return_type='BLOB', null_handling='special')
            self.registered.clear()

    def connect(self):
        self._open()
        return self

    def execution_options(self, **kwargs):
        return self

    def __enter__(self):
        self._open()
        return self

    def __exit__(self, *args):
        pass

    def dispose(self):
        if self.connection is not None:
            self.connection.close()
            self.connection = None
            self.registered.clear()
            try:
                self.temporary_directory.rmdir()
            except OSError:
                pass

    def execute(self, sql, params=None):
        from types import SimpleNamespace
        frame = self.read(sql, params=params)
        rows = list(frame.itertuples(index=False, name=None))
        return SimpleNamespace(fetchone=lambda: rows[0] if rows else None, fetchall=lambda: rows)

    def _prepare_query(self, sql, params=None, validate_only=False):
        self._open()
        import sqlglot
        from sqlglot import exp
        tree = sqlglot.parse_one(str(sql), read='mysql')
        if not isinstance(tree, exp.Query):
            raise ValueError('원천 스냅샷은 SELECT만 허용합니다.')
        for equality in list(tree.find_all(exp.EQ)):
            left, right = equality.this, equality.expression
            if isinstance(left, exp.Tuple) and isinstance(right, exp.Subquery) and isinstance(right.this, exp.Select):
                projections = right.this.expressions
                if len(left.expressions) != len(projections):
                    raise ValueError('튜플 비교 조회문의 컬럼 수가 다릅니다.')
                parts = []
                for column, projection in zip(left.expressions, projections, strict=True):
                    query = right.this.copy()
                    query.set('expressions', [projection.copy()])
                    parts.append(exp.EQ(this=column.copy(), expression=exp.Subquery(this=query)))
                equality.replace(exp.and_(*parts))
        ctes = {cte.alias for cte in tree.find_all(exp.CTE)}
        for table in tree.find_all(exp.Table):
            name = table.name
            if name in ctes:
                continue
            if name not in self.tables:
                raise ValueError('데이터허브 수신 테이블 미등록: ' + name)
            if name not in self.registered:
                for file in self.tables[name]['files']:
                    stat = Path(file['path']).stat()
                    key = (file['path'], file.get('sha256'), stat.st_size, stat.st_mtime_ns)
                    if file.get('sha256') and key not in self.verified_files:
                        if digest(file['path']) != file['sha256']:
                            raise ValueError('수신 스냅샷이 변조되거나 손상되었습니다: ' + name)
                        self.verified_files.add(key)
                self.connection.read_parquet([f['path'] for f in self.tables[name]['files']]).create_view(name)
                self.registered.add(name)
            table.set('db', None)
            table.set('catalog', None)
        query = tree.sql(dialect='duckdb')
        used = {n.name for n in tree.find_all(exp.Placeholder)}
        values = {key: value for key, value in (params or {}).items() if key in used}
        if validate_only:
            query = 'SELECT * FROM (' + query + ') AS _validate_contract LIMIT 0'
        return query, values

    def export_parquet(self, sql, target, params=None, *, ordered=False):
        from .resources import settings as resource_settings
        query, values = self._prepare_query(sql, params)
        if ordered:
            query = 'SELECT * FROM (' + query + ') AS _export ORDER BY ALL'
        # Single-thread output keeps row order/partition hashes reproducible.
        self.connection.execute('SET threads=1')
        try:
            self.connection.sql(query, params=values).write_parquet(str(target), compression='zstd',
                row_group_size=resource_settings()['parquet_batch_rows'])
        finally:
            self.connection.execute('SET threads=' + str(resource_settings()['thread_count']))

    def read(self, sql, params=None, chunksize=None, geo=False, geom_col='geom', crs=None, validate_only=False, **kwargs):
        query, values = self._prepare_query(sql, params, validate_only)
        cursor = self.connection.execute(query, values)
        if chunksize:
            def batches():
                while True:
                    frame = cursor.fetch_df_chunk(max(1, (chunksize + 2047) // 2048))
                    if frame.empty:
                        break
                    yield frame
            return batches()
        frame = cursor.fetchdf()
        if geo:
            import geopandas as gpd
            frame[geom_col] = frame[geom_col].map(lambda value: None if value is None else bytes(value))
            frame[geom_col] = gpd.GeoSeries.from_wkb(frame[geom_col], crs=crs)
            frame = gpd.GeoDataFrame(frame, geometry=geom_col, crs=crs)
        return frame
