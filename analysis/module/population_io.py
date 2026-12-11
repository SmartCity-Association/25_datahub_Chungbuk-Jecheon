"""Population-risk DB inputs and shared Parquet intermediate storage."""
from datetime import datetime
import hashlib
import json
import os
from pathlib import Path
import re
import uuid

import pandas as pd
import sqlalchemy as sa

from . import runtime, hub_sources

PUBLIC = Path(__file__).resolve().parents[1]
DATASETS = (
    'kr_pdi_weight_dataset', 'cb_year_emd_pdi_data_nafill', 'cb_year_sg_pdi_data_nafill',
    'cb_year_emd_extinction_risk_key_drivers_data_nafill',
    'cb_year_sg_extinction_risk_key_drivers_data_nafill',
    'cb_year_total_extinction_risk_key_drivers_data_nafill',
)
ANALYSIS_DATASETS = DATASETS[:5]


def load_settings(path, *, bind_inputs=True):
    path = Path(path).expanduser().resolve()
    config = json.loads(path.read_text(encoding='utf-8-sig'))
    for key in ('paths', 'period', 'database', 'source_specs', 'mart_schema', 'load'):
        if key not in config:
            raise ValueError('인구소멸위험 설정 누락: ' + key)
    for key in ('work_root', 'intermediate_directory', 'mart_directory', 'standardized_directory', 'log_directory', 'grid_cache'):
        value = config['paths'].get(key)
        if not isinstance(value, str) or not value.strip():
            raise ValueError('경로 설정 누락: paths.' + key)
        value = Path(value).expanduser()
        config['paths'][key] = str((path.parent / value if not value.is_absolute() else value).resolve())
    for key in ('source_specs', 'mart_schema'):
        config[key] = str((path.parent / config[key]).resolve())
        if not Path(config[key]).is_file():
            raise FileNotFoundError(config[key])
    period = config['period']
    for key in ('source_start_year', 'analysis_start_year', 'analysis_end_year', 'infrastructure_start_year', 'infrastructure_end_year'):
        if type(period.get(key)) is not int or not 1 <= period[key] <= 9999:
            raise ValueError('연도 설정 오류: period.' + key)
    if not period['source_start_year'] <= period['analysis_start_year'] <= period['analysis_end_year']:
        raise ValueError('원천 조회 및 분석 시작·종료 연도를 확인해 주세요.')
    if period['source_start_year'] > period['analysis_start_year'] - 4:
        raise ValueError('인구 증감률 계산을 위해 분석 시작보다 최소 4년 전 원천이 필요합니다.')
    if period['infrastructure_start_year'] > period['infrastructure_end_year']:
        raise ValueError('시설 집계 시작·종료 연도를 확인해 주세요.')
    if not re.fullmatch(r'[0-9]{4}(0[1-9]|1[0-2])', str(period.get('creation_year_month', ''))) or str(period['creation_year_month']).startswith('0000'):
        raise ValueError('creation_year_month는 YYYYMM이어야 합니다.')
    for key in ('source_url_env', 'result_url_env'):
        if not re.fullmatch(r'[A-Za-z_][A-Za-z0-9_]*', config['database'].get(key, '')):
            raise ValueError('DB 환경변수 이름 오류: ' + key)
    if config['database']['source_url_env'] == config['database']['result_url_env']:
        raise ValueError('조회용 DB와 결과 적재 DB 환경변수는 구분해야 합니다.')
    if config['load'].get('mode') not in ('replace_period', 'append'):
        raise ValueError('load.mode는 replace_period 또는 append여야 합니다.')
    if type(config['load'].get('batch_size')) is not int or config['load']['batch_size'] <= 0:
        raise ValueError('load.batch_size는 양의 정수여야 합니다.')
    specs = json.loads(Path(config['source_specs']).read_text(encoding='utf-8'))
    for spec in specs.values():
        spec['sql_file'] = str((Path(config['source_specs']).parent / spec['sql_file']).resolve())
        if not Path(spec['sql_file']).is_file():
            raise FileNotFoundError(spec['sql_file'])
    config['_sources'] = specs
    config['_settings_file'] = str(path)
    config['model'] = 'population_risk'
    return hub_sources.bind_paths(config) if bind_inputs else config


def profile():
    return runtime.state()['settings']['population_risk']


def path(key):
    return Path(profile()['paths'][key])


def database_url(kind='source'):
    key = profile()['database'][kind + '_url_env']
    value = os.environ.get(key)
    if not value:
        raise RuntimeError('DB 접속 환경변수를 설정해 주세요: ' + key)
    return value


def source_engine():
    if hub_sources.enabled(profile()):
        return hub_sources.SourceEngine(profile())
    return sa.create_engine(database_url('source'))


def db_setting(key):
    if hub_sources.enabled(profile()):
        return dict(host='datahub', port=0, user='', password='', database='snapshot')[key]
    url = sa.engine.make_url(database_url('source'))
    return dict(host=url.host, port=url.port, user=url.username, password=url.password, database=url.database)[key]


def source_sql(name):
    sql = Path(profile()['_sources'][name]['sql_file']).read_text(encoding='utf-8-sig')
    executable = re.sub(r'--[^\n]*', '', sql).strip().rstrip(';').strip()
    if not re.match(r'^(SELECT|WITH)\b', executable, re.I) or ';' in executable:
        raise ValueError('원천 조회문은 단일 SELECT여야 합니다: ' + name)
    return executable


def read_source(name, engine):
    from .memory_frames import compact_strings
    from .resources import settings as resource_settings
    spec = profile()['_sources'][name]
    chunk_rows = resource_settings()['code_chunk_rows']
    query = source_sql(name)
    columns = spec.get('read_columns')
    if columns is not None:
        if (not isinstance(columns, list) or not columns
                or any(not isinstance(c, str) or not re.fullmatch('[A-Za-z_][A-Za-z_0-9]*', c) for c in columns)
                or len(set(columns)) != len(columns)
                or not set(columns) <= set(spec.get('required_columns', []))):
            raise ValueError(name + ': invalid read_columns')
        query = 'SELECT ' + ', '.join(columns) + ' FROM (' + query + ') AS _source_columns'
    parts = []
    with engine.connect() as connection:
        batches = (connection.read(query, params=profile()['period'], chunksize=chunk_rows)
                 if hub_sources.enabled(profile()) else
                 pd.read_sql_query(sa.text(query), connection.execution_options(stream_results=True),
                                   params=profile()['period'], chunksize=chunk_rows))
        for frame in batches:
            for col in spec.get('numeric_columns', []):
                if col in frame:
                    frame[col] = pd.to_numeric(frame[col], errors='raise')
            for col in spec.get('code_columns', []):
                if col in frame:
                    # Preserve the original nullable-code comparison semantics.
                    frame[col] = frame[col].astype('string[python]').str.strip().str.replace(r'\.0$', '', regex=True)
            parts.append(compact_strings(frame))
        if not parts and hub_sources.enabled(profile()):
            parts.append(connection.read(query, params=profile()['period'], validate_only=True))
    frame = pd.concat(parts, ignore_index=True) if parts else pd.DataFrame(columns=spec.get('required_columns', []))
    missing = set(columns if columns is not None else spec.get('required_columns', [])) - set(frame.columns)
    if missing:
        raise ValueError(name + ' 조회 결과 컬럼 누락: ' + ', '.join(sorted(missing)))
    print(json.dumps({'source': name, 'rows': len(frame)}, ensure_ascii=False), flush=True)
    return frame


def read_grid(engine):
    import geopandas as gpd
    with engine.connect() as connection:
        if hub_sources.enabled(profile()):
            return connection.read(source_sql('grid_geometry'), geo=True, geom_col='geom', crs='EPSG:5179')
        return gpd.read_postgis(sa.text(source_sql('grid_geometry')), connection, geom_col='geom', crs='EPSG:5179')


def dataset_path(name):
    if name not in DATASETS:
        raise ValueError('등록되지 않은 중간 데이터셋: ' + name)
    return path('intermediate_directory') / (name + '.parquet')


def write_dataset(frame, name):
    frame = frame.copy()
    if 'crtr_yr' in frame:
        years = pd.to_numeric(frame['crtr_yr'], errors='raise')
        keep = years.between(profile()['period']['analysis_start_year'], profile()['period']['analysis_end_year'])
        if not keep.all():
            frame = frame.loc[keep].reset_index(drop=True)
    if frame.empty:
        raise ValueError('중간 데이터셋이 비어 있습니다: ' + name)
    destination = dataset_path(name)
    destination.parent.mkdir(parents=True, exist_ok=True)
    temporary = destination.with_name('.' + destination.stem + '.' + uuid.uuid4().hex + '.parquet')
    try:
        frame.to_parquet(temporary, engine='pyarrow', index=None)
        temporary.replace(destination)
    finally:
        temporary.unlink(missing_ok=True)


def read_dataset(name):
    frame = pd.read_parquet(dataset_path(name), engine='pyarrow')
    # Match the NumPy numeric/null representation expected by the original CSV/pickle analysis.
    for column in frame:
        dtype = frame[column].dtype
        if pd.api.types.is_extension_array_dtype(dtype) and pd.api.types.is_numeric_dtype(dtype):
            frame[column] = frame[column].astype('float64' if frame[column].isna().any() else dtype.numpy_dtype)
    return frame


def fingerprint():
    from .pipeline import core_path

    value = {'period': {k: v for k, v in profile()['period'].items() if k != 'creation_year_month'},
             'sources': {k: Path(s['sql_file']).read_text(encoding='utf-8-sig') for k, s in profile()['_sources'].items()}}
    value['read_columns'] = {name: spec.get('read_columns') for name, spec in profile()['_sources'].items()}
    code = [Path(__file__), PUBLIC / 'module/memory_frames.py', PUBLIC / 'module/stages/population_preprocessing.py',
            core_path('population_preprocessing')]
    value['code'] = {str(p.relative_to(PUBLIC)): hashlib.sha256(p.read_bytes()).hexdigest()
                     for p in code if p.is_file()}
    if hub_sources.enabled(profile()):
        value['input_version'] = hub_sources.input_fingerprint(profile())
    return hashlib.sha256(json.dumps(value, ensure_ascii=False, sort_keys=True).encode()).hexdigest()


def cache_status(status):
    directory = path('intermediate_directory')
    directory.mkdir(parents=True, exist_ok=True)
    value = {'status': status, 'settings_fingerprint': fingerprint(), 'recorded_at': datetime.now().astimezone().isoformat()}
    if status == 'ready':
        value['datasets'] = {name: hub_sources.digest(dataset_path(name)) for name in DATASETS}
    (directory / 'population_cache_manifest.json').write_text(json.dumps(value, ensure_ascii=False, indent=2), encoding='utf-8')


def check_cache():
    manifest = json.loads((path('intermediate_directory') / 'population_cache_manifest.json').read_text(encoding='utf-8'))
    if manifest.get('status') != 'ready' or manifest.get('settings_fingerprint') != fingerprint():
        raise ValueError('전처리가 미완료되었거나 설정이 변경되었습니다. 전처리를 다시 실행해 주세요.')
    for name in ANALYSIS_DATASETS:
        file = dataset_path(name)
        if not file.is_file() or hub_sources.digest(file) != manifest['datasets'].get(name):
            raise ValueError('중간 데이터셋이 없거나 변경되었습니다: ' + name)


def mart_status(status):
    from .population_mart_load import records, table_schema
    directory = path('standardized_directory')
    directory.mkdir(parents=True, exist_ok=True)
    value = {'status': status, 'creation_year_month': profile()['period']['creation_year_month'],
             'settings_fingerprint': fingerprint()}
    if status == 'ready':
        value['tables'] = {}
        for table in table_schema(profile()):
            rows = records(profile(), table)
            file = directory / (table['name'] + '.csv')
            value['tables'][table['name']] = {'rows': len(rows), 'sha256': hub_sources.digest(file)}
    (directory / 'population_mart_manifest.json').write_text(json.dumps(value, ensure_ascii=False, indent=2), encoding='utf-8')


def check_marts():
    from .population_mart_load import table_schema

    directory = path('standardized_directory')
    value = json.loads((directory / 'population_mart_manifest.json').read_text(encoding='utf-8'))
    if value.get('status') != 'ready' or value.get('settings_fingerprint') != fingerprint():
        raise ValueError('Population analysis is not complete for this input and configuration')
    for table in table_schema(profile()):
        name = table['name']
        if hub_sources.digest(directory / (name + '.csv')) != value['tables'][name]['sha256']:
            raise ValueError('Population mart changed after analysis: ' + name)
