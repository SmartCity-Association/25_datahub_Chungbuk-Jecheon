"""Derive monthly model inputs from cached grid-level population Parquet."""
from pathlib import Path
import json
import os
import shutil
import uuid

from . import hub_sources as hub, living_population_io as living


def grid_files(cfg):
    records = hub.manifest(cfg)['datasets']
    result = []
    for month in living.month_range(cfg['period'].get('living_start', cfg['period']['start']), cfg['period']['end']):
        name = 'living_population_' + month
        item = records.get(name)
        if not item:
            raise ValueError('생활인구 수신 파티션 누락: ' + month)
        representation = item.get('representation', 'grid_wide')
        if cfg['model'] == 'jecheon_poi':
            if representation == 'poi_aggregate':
                _regional_seed(cfg, month, item)
                continue
            if representation == 'adm_aggregate':
                raise ValueError('행정동 집계 생활인구를 제천 POI 집계로 변환할 수 없습니다. 격자 원본 또는 POI 집계 Parquet를 지정해 주세요.')
        result.append(living.InputFile(month, Path(item['files'][0]['path'])))
    return result


def _regional_seed(cfg, month, item):
    import pandas as pd
    frame = pd.read_parquet(item['files'][0]['path'])
    columns = {'stdr_ym':'crtr_ym','wkday_nm':'dow_nm','adstr_dong_cd':'mois_dong_cd','popltn_cnt':'ppltn_cnt'}
    frame = frame.rename(columns={new:old for old,new in columns.items() if new in frame and old not in frame})
    required = {'area_name', 'stdr_ym', 'wkday_nm', 'adstr_dong_cd', 'tmzon_cd', 'gndr', 'age_group', 'popltn_cnt'}
    if not required <= set(frame.columns) or not frame['stdr_ym'].astype(str).eq(month).all():
        raise ValueError('제천 POI 생활인구 seed의 컬럼/연월이 맞지 않습니다.')
    _validate_seed(frame, sorted(required - {'popltn_cnt'}), month)
    frame['area_name'] = frame['area_name'].replace({'베론성지':'배론성지','장락동 상권':'장락동상권','청전동 상권':'청전동상권','하소동 상권':'하소동상권'})
    _validate_seed(frame, sorted(required - {'popltn_cnt'}), month)
    frame = frame.rename(columns=columns)
    target = Path(cfg['paths']['cache_directory']) / ('native_pop_regional_' + month + '.parquet')
    target.parent.mkdir(parents=True, exist_ok=True)
    temporary = target.with_name('.' + target.stem + '.' + uuid.uuid4().hex + '.parquet')
    try:
        frame.to_parquet(temporary, index=False, compression='zstd')
        temporary.replace(target)
    finally:
        temporary.unlink(missing_ok=True)


def _validate_seed(frame, keys, month):
    import numpy as np
    import pandas as pd
    frame['popltn_cnt'] = pd.to_numeric(frame['popltn_cnt'], errors='raise')
    if frame.empty or not np.isfinite(frame['popltn_cnt']).all() or (frame['popltn_cnt'] < 0).any():
        raise ValueError('생활인구 seed의 인구값이 비어 있거나 유효하지 않습니다.')
    if frame[keys].isna().any().any() or frame.duplicated(keys).any():
        raise ValueError('생활인구 seed의 식별값 누락 또는 중복')
    if not frame['stdr_ym'].astype(str).eq(month).all():
        raise ValueError('생활인구 seed의 연월이 맞지 않습니다.')
    hours = pd.to_numeric(frame['tmzon_cd'], errors='raise')
    if not (hours.between(0, 23) & hours.eq(hours.round())).all():
        raise ValueError('생활인구 seed의 시간대가 유효하지 않습니다.')


def _publish_alias(source, target):
    if target.is_file() and hub.digest(source) == hub.digest(target):
        return
    target.parent.mkdir(parents=True, exist_ok=True)
    temporary = target.with_name('.' + target.stem + '.' + uuid.uuid4().hex + '.parquet')
    try:
        try:
            os.link(source, temporary)
        except OSError:
            shutil.copyfile(source, temporary)
        temporary.replace(target)
    finally:
        temporary.unlink(missing_ok=True)


def chunks(file, chunk_size):
    import pyarrow.parquet as pq
    for batch in pq.ParquetFile(file.path).iter_batches(batch_size=chunk_size):
        yield batch.to_pandas()


def aggregate(cfg, development_source=False):
    import pandas as pd
    source = hub.manifest(cfg)['datasets']
    root = Path(cfg['paths']['living_directory'])
    root.mkdir(parents=True, exist_ok=True)
    core = living.load_core(development_source)
    reports = []
    for item in grid_files(cfg):
        alias = root / ('native_pop_' + item.month + '.parquet')
        version = hub.signature({'input': source['living_population_' + item.month]['version'],
                                 'core': hub.digest(core.__file__), 'adapter': hub.digest(__file__)})
        objects = Path(cfg.get('_hub_base_paths', cfg['paths'])['living_directory']) / 'objects' / version
        objects.mkdir(parents=True, exist_ok=True)
        target = objects / ('native_pop_' + item.month + '.parquet')
        metadata = target.with_suffix('.manifest.json')
        if target.is_file() and metadata.is_file():
            old = json.loads(metadata.read_text(encoding='utf-8'))
            if old.get('version') == version and old.get('sha256') == hub.digest(target):
                _publish_alias(target, alias)
                reports.append({'month': item.month, 'status': 'unchanged'})
                continue
        record = source['living_population_' + item.month]
        if record.get('representation') == 'adm_aggregate':
            result = pd.read_parquet(item.path)
            if not set(core.GROUP_KEYS + [core.VALUE_COLUMN]) <= set(result.columns):
                raise ValueError('행정동 생활인구 seed의 컬럼이 맞지 않습니다.')
            if not result['stdr_ym'].astype(str).eq(item.month).all():
                raise ValueError('행정동 생활인구 seed의 연월이 맞지 않습니다.')
            _validate_seed(result, core.GROUP_KEYS, item.month)
        else:
            result = None
        frames = []
        if result is None:
            for i, frame in enumerate(chunks(item, cfg['processing']['chunk_size'])):
                if 'grid_id' not in frame or 'admi_cd' not in frame:
                    raise ValueError('격자 ID가 보존된 생활인구 1차 Parquet가 필요합니다. 행정동 집계 파일을 대신 사용할 수 없습니다.')
                frames.append(core.transform_chunk(frame, item.month))
                if (i + 1) % cfg['processing']['flush_every'] == 0:
                    frames = [core.collapse(frames)]
            result = core.collapse(frames)
        if result.empty:
            raise ValueError('생활인구 월별 집계 결과가 비어 있습니다: ' + item.month)
        temporary = target.with_name('.' + target.stem + '.' + uuid.uuid4().hex + '.parquet')
        try:
            result.to_parquet(temporary, index=False, compression='zstd')
            temporary.replace(target)
        finally:
            temporary.unlink(missing_ok=True)
        hub.atomic_json(metadata, {'version': version, 'sha256': hub.digest(target), 'rows': len(result)})
        _publish_alias(target, alias)
        reports.append({'month': item.month, 'status': 'updated', 'rows': len(result)})
    return reports
