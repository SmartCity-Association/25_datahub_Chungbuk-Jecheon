"""Explicit source SQL and file contracts for commercial, settlement and POI runs."""
from contextlib import contextmanager
import hashlib
import json
from pathlib import Path
import re

import pandas as pd
import sqlalchemy as sa

from . import living_population_io as living, runtime, hub_sources

PUBLIC = Path(__file__).resolve().parents[1]
MODELS = {'commercial', 'settlement', 'jecheon_poi'}


def load_settings(file, *, bind_inputs=True):
    file = Path(file).expanduser().resolve()
    config = json.loads(file.read_text(encoding='utf-8-sig'))
    required = {'model', 'paths', 'period', 'processing', 'database', 'sources',
                'mart_schema', 'living_population_settings', 'load'}
    if not isinstance(config, dict) or not required <= config.keys():
        raise ValueError('모델별 전용 JSON을 사용해 주세요: commercial.json / settlement.json / jecheon_poi.json')
    if config['model'] not in MODELS:
        raise ValueError('지원하지 않는 분석 설정입니다.')
    path_keys = {'work_root','cache_directory','mart_directory','standardized_directory',
                 'living_directory','log_directory','tscore_base'}
    if not path_keys <= config['paths'].keys():
        raise ValueError('필수 paths 설정이 누락되었습니다.')
    for key, value in config['paths'].items():
        if not isinstance(value, str) or not value.strip():
            raise ValueError('비어 있는 경로 설정: ' + key)
        path = Path(value).expanduser()
        config['paths'][key] = str((file.parent / path if not path.is_absolute() else path).resolve())
    for key in ('sources', 'mart_schema', 'living_population_settings'):
        config[key] = str((file.parent / config[key]).resolve())
    if config.get('delivery_rules'):
        config['delivery_rules'] = str((file.parent / config['delivery_rules']).resolve())
    period = config['period']
    living.month_range(period['start'], period['end'])
    if period['end'] != period['target_year_month']:
        raise ValueError('종료월과 분석 기준월을 동일하게 설정해 주세요.')
    living.month_range(period['creation_year_month'], period['creation_year_month'])
    if 'living_start' in period:
        living.month_range(period['living_start'], period['end'])
        if period['living_start'] < period['start']:
            raise ValueError('living_start가 전체 입력 시작월보다 빠릅니다.')
    if config['model'] == 'settlement' and (type(period.get('housing_reference_year')) is not int or period['housing_reference_year'] < 1):
        raise ValueError('정주환경 housing_reference_year를 지정해 주세요.')
    pd.to_datetime(period['facility_reference_date'], format='%Y-%m-%d', errors='raise')
    for key in ('chunk_size', 'flush_every'):
        if type(config['processing'].get(key)) is not int or config['processing'][key] <= 0:
            raise ValueError('processing.' + key + '는 양의 정수여야 합니다.')
    for stage, rules in config['processing'].get('parquet_columns', {}).items():
        if not isinstance(stage, str) or not isinstance(rules, dict):
            raise ValueError('Parquet 컬럼 조회 규칙은 단계별 파일 패턴과 컬럼 목록으로 작성해 주세요.')
        for pattern, columns in rules.items():
            if Path(pattern).name != pattern or not isinstance(columns, list) or not columns or any(
                    not isinstance(column, str) or not re.fullmatch('[A-Za-z_][A-Za-z_0-9]*', column) for column in columns):
                raise ValueError('Parquet 파일 패턴 또는 컬럼 목록 오류: ' + pattern)
    for key in ('source_url_env','result_url_env'):
        if not isinstance(config['database'].get(key), str) or not config['database'][key].strip():
            raise ValueError('DB 환경변수 이름 누락: ' + key)
    if config['load']['mode'] not in ('replace_snapshot', 'append'):
        raise ValueError('load.mode는 replace_snapshot 또는 append여야 합니다.')
    if type(config['load']['batch_size']) is not int or config['load']['batch_size'] <= 0:
        raise ValueError('batch_size는 양의 정수여야 합니다.')
    config['_settings_file'] = str(file)
    config['_sources'] = json.loads(Path(config['sources']).read_text(encoding='utf-8'))
    for name, spec in config['_sources'].items():
        spec['file'] = str((Path(config['sources']).parent / spec['file']).resolve())
        checked_sql(Path(spec['file']).read_text(encoding='utf-8-sig'))
    return hub_sources.bind_paths(config) if bind_inputs else config


def config():
    return runtime.state()['settings']['pipeline']


def check_tscore_base(cfg):
    if cfg['model'] != 'commercial' or cfg.get('tscore', {}).get('policy') != 'fixed':
        return None
    import math
    file = Path(cfg['paths']['tscore_base'])
    if not file.is_file():
        raise FileNotFoundError('승인된 T점수 기준파일을 연결해 주세요. 자동 생성하지 않습니다: ' + str(file))
    value = json.loads(file.read_text(encoding='utf-8-sig'))
    if not isinstance(value, dict) or not value:
        raise ValueError('T점수 기준파일에 기준 통계가 없습니다.')
    for key, row in value.items():
        if not isinstance(row, dict) or any(type(row.get(k)) not in (int, float) or not math.isfinite(row[k]) for k in ('mean','std')) or row['std'] <= 0:
            raise ValueError('T점수 기준 통계가 유효하지 않습니다: ' + key)
    return hub_sources.digest(file)


def checked_sql(sql):
    plain = re.sub(r'/\*.*?\*/|--[^\n]*', '', sql, flags=re.S).strip().rstrip(';').strip()
    if not re.match(r'^(SELECT|WITH)\b', plain, re.I) or ';' in plain:
        raise ValueError('원천 SQL은 단일 SELECT/CTE 조회문만 허용합니다.')
    if re.search(r'\b(INSERT|UPDATE|DELETE|DROP|ALTER|TRUNCATE|INTO|CALL|REPLACE)\b', plain, re.I):
        raise ValueError('원천 SQL에 조회 이외의 명령이 있습니다.')
    return sql.strip().rstrip(';')


def query(name):
    return checked_sql(Path(config()['_sources'][name]['file']).read_text(encoding='utf-8-sig'))


def params(**extra):
    p = config()['period']
    result = {'start_ymd': p['start'] + '01',
              'end_ymd': (pd.Timestamp(p['end'] + '01') + pd.offsets.MonthEnd()).strftime('%Y%m%d'),
              'start_ym': p['start'], 'end_ym': p['end'],
              'target_ym': int(p['target_year_month']), 'target_year': int(p['target_year_month'][:4])}
    result.update(extra)
    return result


def read(name, connection, **extra):
    if hub_sources.enabled(config()):
        return connection.read(query(name), params=params(**extra))
    return pd.read_sql_query(sa.text(query(name)), connection, params=params(**extra))


def read_geo(name, connection, **kwargs):
    if hub_sources.enabled(config()):
        return connection.read(query(name), params=params(), geo=True, **kwargs)
    import geopandas as gpd
    return gpd.read_postgis(sa.text(query(name)), connection, params=params(), **kwargs)


def source_partitions(kind):
    months = living.month_range(config()['period']['start'], config()['period']['end'])
    if kind == 'card_raw':
        return [Path('CB_SALE_DATA_' + year + '.txt') for year in sorted({m[:4] for m in months})]
    return [Path('cb_od_adm_' + month + '.csv') for month in months]


def raw_chunks(kind, year=None, month=None):
    cfg = config()
    chunk_size = cfg['processing']['chunk_size']
    from . import private_etl, private_partitions, disk_group
    if kind in private_partitions.TABLES and private_etl.enabled(cfg):
        months = living.month_range(cfg['period']['start'], cfg['period']['end'])
        months = [value for value in months if (year is None or value.startswith(year)) and (month is None or value == month)]
        for entry in private_partitions.source_months(cfg, kind, months):
            with disk_group.connection(private_etl.root(cfg) / 'work') as connection:
                yield from private_partitions.chunks(entry['file'], chunk_size, connection)
        return
    extra = {'partition_start': (year + '0101') if year else month,
             'partition_end': (year + '1231') if year else month}
    engine = runtime.create_engine()
    try:
        with engine.connect().execution_options(stream_results=True) as connection:
            reader = (connection.read(query(kind), params=params(**extra), chunksize=chunk_size)
                      if hub_sources.enabled(cfg) else
                      pd.read_sql_query(sa.text(query(kind)), connection, params=params(**extra),
                                        chunksize=chunk_size, coerce_float=True))
            rows = 0
            try:
                for frame in reader:
                    rows += len(frame)
                    yield frame
            finally:
                if hasattr(reader, 'close'):
                    reader.close()
            if not rows:
                raise ValueError(f'DB 원천 조회 결과가 없습니다: {kind}, {year or month}')
    finally:
        engine.dispose()


def living_config(regional=False):
    cfg = config()
    value = living.load_settings(cfg['living_population_settings'])
    value['period'].update(start=cfg['period'].get('living_start', cfg['period']['start']),
                           end=cfg['period']['end'], allow_partial=False)
    value['months'] = living.month_range(value['period']['start'], value['period']['end'])
    value['processing'] = cfg['processing'].copy()
    value['output'].update(directory=cfg['paths']['living_directory'], existing='overwrite')
    return value


def build_living_population(development_source):
    if hub_sources.enabled(config()):
        from .hub_living import aggregate
        return aggregate(config(), development_source)
    value = living_config()
    living.process(value, living.load_core(development_source))


def raw_living_files():
    if hub_sources.enabled(config()):
        from .hub_living import grid_files
        return grid_files(config())
    files, missing = living.discover_inputs(living_config(regional=True))
    if missing:
        raise ValueError('제천시 생활인구 원본 누락: ' + ', '.join(missing))
    return files


def raw_living_chunks(item):
    if hub_sources.enabled(config()):
        from .hub_living import chunks
        yield from chunks(item, config()['processing']['chunk_size'])
        return
    value = living_config(regional=True)
    with living.open_input(item) as stream:
        with pd.read_csv(stream, chunksize=value['processing']['chunk_size'],
                         dtype=living.source_dtype(), engine='python', encoding=value['input']['encoding']) as reader:
            rows = 0
            for frame in reader:
                rows += len(frame)
                yield frame
            if not rows:
                raise ValueError('빈 생활인구 원본: ' + item.label)


LIVING_COLUMNS = {'stdr_ym': 'crtr_ym', 'wkday_nm': 'dow_nm',
                  'adstr_dong_cd': 'mois_dong_cd', 'popltn_cnt': 'ppltn_cnt'}


def living_frame(path, **kwargs):
    columns = LIVING_COLUMNS
    if kwargs.get('columns'):
        inverse = {v: k for k, v in columns.items()}
        kwargs['columns'] = [inverse.get(c, c) for c in kwargs['columns']]
    return pd.read_parquet(path, **kwargs).rename(columns=columns)


def filtered_files(files):
    p = config()['period']
    result = []
    for file in files:
        match = re.search(r'(20\d{2})(\d{2})?\.parquet$', str(file))
        if not match:
            result.append(file)
        elif match[2] and p.get('living_start', p['start']) <= match[1] + match[2] <= p['end']:
            result.append(file)
        elif not match[2] and p['start'][:4] <= match[1] <= p['end'][:4]:
            result.append(file)
    if not result:
        raise FileNotFoundError('설정한 기간의 Parquet 입력이 없습니다.')
    return result


def master_table(filename):
    engine = runtime.create_engine()
    try:
        frame = read('master_' + Path(filename).stem, engine)
        if frame.empty:
            raise ValueError('제천시 분석의 상권활력 참조 마트가 비어 있습니다: ' + filename)
        return frame
    finally:
        engine.dispose()


def fingerprint(cfg):
    digest = hashlib.sha256(json.dumps({k: v for k, v in cfg.items() if not k.startswith('_')},
                                       ensure_ascii=False, sort_keys=True).encode())
    for spec in cfg['_sources'].values():
        digest.update(Path(spec['file']).read_bytes())
    for file in sorted((PUBLIC / 'module/analysis').glob('*.py')):
        if file.stem.startswith(('commercial_', 'settlement_', 'living_population_')):
            digest.update(file.read_bytes())
    for directory in (PUBLIC / 'module', PUBLIC / 'module/stages', PUBLIC / 'module/cores'):
        for file in sorted(directory.iterdir()):
            if file.is_file():
                digest.update(file.read_bytes())
    digest.update(Path(cfg['living_population_settings']).read_bytes())
    digest.update((PUBLIC / 'run_analysis.py').read_bytes())
    if cfg.get('delivery_rules'):
        digest.update(Path(cfg['delivery_rules']).read_bytes())
    if hub_sources.enabled(cfg):
        digest.update(hub_sources.input_fingerprint(cfg).encode())
    return digest.hexdigest()


def manifest_path(cfg, kind):
    return Path(cfg['paths']['log_directory']) / (kind + '_manifest.json')


def mark(cfg, kind, status, files=()):
    file = manifest_path(cfg, kind)
    file.parent.mkdir(parents=True, exist_ok=True)
    payload = {'status': status, 'fingerprint': fingerprint(cfg),
               'files': {str(Path(p).resolve()): hub_sources.digest(p) for p in files}}
    temporary = file.with_suffix('.tmp')
    temporary.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding='utf-8')
    temporary.replace(file)


def check(cfg, kind):
    file = manifest_path(cfg, kind)
    value = json.loads(file.read_text(encoding='utf-8'))
    if value['status'] != 'ready' or value['fingerprint'] != fingerprint(cfg) or not value['files']:
        raise ValueError('전 단계가 미완료이거나 코드·설정이 변경되었습니다: ' + kind)
    for name, expected in value['files'].items():
        if hub_sources.digest(name) != expected:
            raise ValueError('전 단계 산출물이 변경되었습니다: ' + name)


@contextmanager
def execution(cfg, stage, development_source=False):
    cache, mart = cfg['paths']['cache_directory'], cfg['paths']['mart_directory']
    stages = {
        'commercial_card_etl': dict(OUTPUT_DIR=cache + '/card', DIR_CARD=cache, DIR_NATIVE_POP=cache, DIR_MVMN=cache),
        'settlement_card_etl': dict(OUTPUT_DIR=cache + '/card', DIR_CARD=cache, DIR_NATIVE_POP=cache, DIR_MVMN=cache),
        'commercial_public_data': dict(CACHE_DIR=cache, REF_DATE=pd.Timestamp(cfg['period']['target_year_month'] + '01') + pd.offsets.MonthEnd()),
        'commercial_analysis': dict(CACHE_DIR=cache, OUTPUT_DIR=mart, TARGET_YM=cfg['period']['target_year_month'],
             TSCORE_BASE_PATH=cfg['paths']['tscore_base']),
        'settlement_public_data': dict(CACHE_DIR=cache, PREPROC_DIR=cache, RESULT_DIR=mart, DASHBOARD_CODE_DIR=cache,
             CARD_DIR=cache + '/card', NATIVE_POP_DIR=cfg['paths']['living_directory'], GRID_CACHE_PATH=cache + '/gdf_grid.parquet',
             REF_DATE=pd.Timestamp(cfg['period']['facility_reference_date']), BASE_YEAR=int(cfg['period']['target_year_month'][:4])),
        'settlement_analysis': dict(CACHE_DIR=cache, PREPROC_DIR=cache, DASHBOARD_CODE_DIR=cache,
             DEV_MART_DIR=mart, STDR_YM=cfg['period']['creation_year_month']),
        'commercial_grid_mapping': dict(BASE=cache, OUTPUT_DIR=cache, DIR_CARD=cache, DIR_NATIVE_POP=cache, SHP_DIR=cache),
        'commercial_poi_analysis': dict(BASE=cache, CARD_DIR=cache, POP_DIR=cache, OUTPUT_DIR=mart, MASTER_DIR=cache,
             LOG_DIR=cfg['paths']['log_directory'], TARGET_YM=cfg['period']['target_year_month'])}
    settings = {'pipeline': cfg, 'work_root': cfg['paths']['work_root'], 'stage_settings': stages,
                'development_source': development_source}
    with runtime.execution(cfg['model'], stage, settings):
        yield
