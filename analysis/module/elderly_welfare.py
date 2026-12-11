"""Welfare adapters: shared Parquet inputs, preserved analysis, four base marts."""
import csv
import json
import os
from pathlib import Path
import re
import shutil
import tempfile
import uuid

import pandas as pd

from . import hub_sources, mart_load

PUBLIC = Path(__file__).resolve().parents[1]
CODE_MAP = {'4377034000': '4377025600', '4375025400': '4375025300', '4377033500': '4377033000'}
CACHE_FILES = ('dong_base.parquet', 'pop_year.parquet', 'gdf_dong.parquet', 'gdf_sgg.parquet', 'meta.json')


def file_key(path):
    path = Path(path).resolve()
    return 'package/' + path.relative_to(PUBLIC).as_posix() if path.is_relative_to(PUBLIC) else str(path)


def file_path(key):
    return PUBLIC / key[8:] if key.startswith('package/') else Path(key)


def input_signature(cfg):
    inputs = {k: file_key(v) if isinstance(v, str) else v for k, v in cfg['inputs'].items()}
    return hub_sources.signature({'inputs': inputs, 'period': cfg['period'], 'processing': cfg['processing'],
                                 'preprocessor': hub_sources.digest(__file__)})


def publish(source, destination):
    # Windows 3.13 private temp directories retain restrictive ACLs on rename.
    # Copy bytes into the destination directory before atomic publication.
    destination = Path(destination)
    temporary = destination.with_name('.' + destination.name + '.' + uuid.uuid4().hex)
    try:
        shutil.copyfile(source, temporary)
        temporary.replace(destination)
    finally:
        temporary.unlink(missing_ok=True)


def load_settings(file, *, bind_inputs=True):
    file = Path(file).resolve()
    cfg = json.loads(file.read_text(encoding='utf-8-sig'))
    if cfg.get('model') != 'elderly_welfare':
        raise ValueError('복지 취약 분석 설정 파일이 아닙니다.')
    for group in ('paths', 'inputs'):
        for key, value in cfg[group].items():
            if isinstance(value, str):
                cfg[group][key] = str((file.parent / value).resolve())
    cfg['mart_schema'] = str((file.parent / cfg['mart_schema']).resolve())
    cfg['_settings_file'], cfg['_sources'] = str(file), {}
    if cfg['period'] != {'start': '202401', 'end': '202512', 'target_year_month': '202512'}:
        raise ValueError('현재 전달된 복지 분석의 확정 기준은 2024~2025년, 기준연월 202512입니다.')
    if cfg.get('output', {}).get('llm_enabled'):
        raise ValueError('복지 취약 분석은 기본 DM 4종만 정의되어 있습니다.')
    if cfg.get('input', {}).get('mode') != 'local':
        raise ValueError('복지 분석 API 수신 명세는 아직 연결되지 않았습니다. 수신 완료 파일을 inputs에 지정하세요.')
    if type(cfg['processing']['chunk_rows']) is not int or cfg['processing']['chunk_rows'] < 1:
        raise ValueError('processing.chunk_rows는 양의 정수여야 합니다.')
    variable = cfg['database']['result_url_env']
    if not re.fullmatch('[A-Za-z_][A-Za-z0-9_]*', variable):
        raise ValueError('결과 DB 환경변수 이름이 잘못되었습니다.')
    return cfg


def codes(series):
    s = series.astype(str).str.replace(r'\.0$', '', regex=True).str.strip()
    return s.where(s.str.len() != 8, s + '00').replace(CODE_MAP)


def shared_file(directory, name):
    """Accept one completed supplied snapshot; never guess among versions."""
    root = Path(directory)
    if root.is_file():
        return root
    if (root / name).is_file():
        return root / name
    matches = list((root / 'snapshots').glob('*/' + name))
    if len(matches) != 1:
        raise ValueError(f'공유 캐시 버전을 명시해 주세요: {root} / {name} ({len(matches)}개)')
    return matches[0]


def aggregate_month(path, chunk_rows):
    """Original sums and missing-hour denominator; bounded chunk accumulation."""
    elder = ['M65', 'M70', 'F65', 'F70']
    keys = ['X', 'Y', 'ADMI_CD']
    dtype = {'ETL_YMD': 'int32', 'X': 'float64', 'Y': 'float64', 'ADMI_CD': str,
             'TOTAL': 'float64', **{c: 'float64' for c in elder}}
    parts, days, count = [], set(), 0
    for chunk in pd.read_csv(path, usecols=list(dtype), dtype=dtype, chunksize=chunk_rows,
                             encoding='utf-8-sig', encoding_errors='strict'):
        days.update(chunk['ETL_YMD'].unique().tolist())
        count += len(chunk)
        chunk['POP65'] = chunk[elder].sum(axis=1)
        parts.append(chunk.groupby(keys, sort=False).agg(
            SUM_TOTAL=('TOTAL', 'sum'), SUM_65=('POP65', 'sum'), N_REC=('TOTAL', 'size')))
        if len(parts) >= 10:
            parts = [pd.concat(parts).groupby(level=[0, 1, 2], sort=False).sum()]
    if not parts:
        raise ValueError('빈 생활인구 원본: ' + str(path))
    return pd.concat(parts).groupby(level=[0, 1, 2]).sum().reset_index(), sorted(days), count


def annual_living(cfg, target):
    inputs = cfg['inputs']
    if not inputs.get('raw_living_directory'):
        frame = pd.read_parquet(inputs['annual_living'])
        source = {str(Path(inputs['annual_living']).resolve()): hub_sources.digest(inputs['annual_living'])}
    else:
        root = Path(inputs['raw_living_directory'])
        monthly = Path(cfg['paths']['cache_directory']) / 'living_months'
        monthly.mkdir(parents=True, exist_ok=True)
        frames, source = [], {}
        for year in (2024, 2025):
            parts, year_days = [], []
            for month in range(1, 13):
                ym = f'{year}{month:02d}'
                file = root / f'cb_native_50cell_{ym}.csv'
                sha = hub_sources.digest(file)
                source[str(file.resolve())] = sha
                output = monthly / f'month_{ym}.parquet'
                meta = output.with_suffix('.json')
                previous = json.loads(meta.read_text('utf-8')) if meta.is_file() else {}
                if previous.get('sha256') != sha or not output.is_file() or previous.get('output_sha256') != hub_sources.digest(output):
                    data, days, count = aggregate_month(file, cfg['processing']['chunk_rows'])
                    if any(str(d)[:6] != ym for d in days):
                        raise ValueError('파일명과 관측월이 다릅니다: ' + str(file))
                    data.to_parquet(output, index=False)
                    previous = {'sha256': sha, 'days': days, 'rows': count, 'output_sha256': hub_sources.digest(output)}
                    hub_sources.atomic_json(meta, previous)
                parts.append(pd.read_parquet(output))
                year_days.extend(previous['days'])
            frame = pd.concat(parts).groupby(['X', 'Y', 'ADMI_CD'], as_index=False)[['SUM_TOTAL', 'SUM_65', 'N_REC']].sum()
            frame.insert(0, 'YEAR', year)
            frame['HOURS'] = len(set(year_days)) * 24
            frame['AVG_TOTAL'] = (frame['SUM_TOTAL'] / frame['HOURS']).round(4)
            frame['AVG_65'] = (frame['SUM_65'] / frame['HOURS']).round(4)
            frames.append(frame)
        frame = pd.concat(frames, ignore_index=True)
        frame[['X', 'Y']] = frame[['X', 'Y']].astype('int64')
        frame[['SUM_TOTAL', 'SUM_65']] = frame[['SUM_TOTAL', 'SUM_65']].round(4)
    required = ['YEAR', 'X', 'Y', 'ADMI_CD', 'SUM_TOTAL', 'SUM_65', 'HOURS', 'AVG_TOTAL', 'AVG_65']
    if not set(required) <= set(frame) or frame[required].isna().any().any():
        raise ValueError('65세 이상 격자 생활인구 필수 컬럼·결측 확인이 필요합니다.')
    if sorted(frame.YEAR.unique()) != [2024, 2025] or frame.duplicated(['YEAR', 'X', 'Y']).any():
        raise ValueError('생활인구 연도 또는 격자 중복 오류')
    if (frame[['SUM_TOTAL', 'SUM_65']] < 0).any().any() or (frame.SUM_65 > frame.SUM_TOTAL + 1e-6).any():
        raise ValueError('생활인구 음수·고령인구 범위 오류')
    import numpy as np
    # Delivered SUM fields were rounded after AVG; compare within half a 4dp unit.
    if not frame.HOURS.gt(0).all() or not np.allclose(frame.AVG_TOTAL, frame.SUM_TOTAL / frame.HOURS, atol=0.00005001, rtol=0) or not np.allclose(frame.AVG_65, frame.SUM_65 / frame.HOURS, atol=0.00005001, rtol=0):
        raise ValueError('생활인구 연평균과 원본 합계·시간 분모가 일치하지 않습니다.')
    frame.to_parquet(target, index=False)
    return source


def rebuild_spatial(cfg, dong, output):
    """Original 50m coverage union and equal-split land mapping, without DB I/O."""
    import geopandas as gpd
    import numpy as np
    import shapely
    spec = cfg['inputs']
    if not spec.get('land_aggregate') or not spec.get('administrative_mapping'):
        raise ValueError('공간 캐시 재생성에는 land_aggregate와 administrative_mapping 파일이 필요합니다.')
    grid_file = shared_file(spec['shared_grid'], 'gdf_grid.parquet')
    g = pd.read_parquet(grid_file)
    g = g.rename(columns={'utmk_xcrd': 'utm_k_x', 'utmk_ycrd': 'utm_k_y'})
    g['cd'] = codes(g['ADMDONG_CD'])
    x, y = np.floor(g.utm_k_x / 50).astype('int64'), np.floor(g.utm_k_y / 50).astype('int64')
    boxes = shapely.box(x * 50, y * 50, (x + 1) * 50, (y + 1) * 50)
    union = getattr(shapely, 'coverage_union_all', shapely.union_all)
    geoms = {cd: union(boxes[idx]) for cd, idx in g.groupby('cd').indices.items()}
    boundary = gpd.GeoDataFrame({'adstr_dong_cd': list(geoms)}, geometry=list(geoms.values()), crs='EPSG:5179').merge(dong, on='adstr_dong_cd')
    if len(boundary) != 153:
        raise ValueError('격자 경계의 153개 읍면동 대응 실패')
    boundary.to_parquet(output / 'gdf_dong.parquet', index=False)
    boundary.dissolve('sgg_nm').reset_index()[['sgg_nm', 'geometry']].to_parquet(output / 'gdf_sgg.parquet', index=False)
    land = pd.read_parquet(spec['land_aggregate'])
    mapping = pd.read_parquet(spec['administrative_mapping'])
    adm = next(c for c in mapping if 'adstr' in c and c.endswith('cd'))
    stdg = next(c for c in mapping if any(k in c for k in ('stdg', 'bjd', 'lgl')) and c.endswith('cd'))
    m = mapping[[stdg, adm]].dropna().astype(str).apply(lambda s: s.str.strip().str.ljust(10, '0'))
    m.columns = ['stdg', 'adm']
    m = m[m.adm.str.startswith('43') | m.stdg.str.startswith('43')].drop_duplicates()
    exact = m.groupby('stdg').adm.apply(lambda v: sorted(set(v))).to_dict()
    by8 = m.assign(k=m.stdg.str[:8]).groupby('k').adm.apply(lambda v: sorted(set(v))).to_dict()
    land['stdg'] = land.stdg_dong_cd.astype(str).str.strip()
    land['adstr_dong_cd'] = land.stdg.map(lambda c: exact.get(c) or by8.get(c[:8]) or [c[:8] + '00'])
    land['_w'] = 1.0 / land.adstr_dong_cd.map(len)
    land = land.explode('adstr_dong_cd')
    land['adstr_dong_cd'] = codes(land.adstr_dong_cd)
    land['lnd_area'] = pd.to_numeric(land.lnd_area) * land._w
    land['lndcgr_cd'] = pd.to_numeric(land.lndcgr_cd)
    total = land.groupby('adstr_dong_cd').lnd_area.sum()
    excluded = land[land.lndcgr_cd.isin([5, 16, 17, 18, 19])].groupby('adstr_dong_cd').lnd_area.sum().reindex(total.index).fillna(0)
    excluded[total < 10000] = 0
    living = pd.DataFrame({'area_km2': g.groupby('cd').size() * 2500 / 1e6})
    living['excl_land_pct'] = (excluded / total * 100).reindex(living.index)
    living['land_cover_pct'] = (total / 1e6).reindex(living.index) / living.area_km2 * 100
    living['living_area_km2'] = living.area_km2 * (1 - living.excl_land_pct / 100)
    if living.isna().any().any() or not living.living_area_km2.gt(0).all():
        raise ValueError('토지 매핑·생활권 면적 오류')
    return living, [grid_file, Path(spec['land_aggregate']), Path(spec['administrative_mapping'])]


def preprocess(cfg):
    seed = Path(cfg['inputs']['prepared_cache_directory'])
    cache = Path(cfg['paths']['cache_directory'])
    cache.mkdir(parents=True, exist_ok=True)
    # A failed rebuild must never leave a previously completed input stamp usable.
    hub_sources.atomic_json(cache / 'complete.json', {'status': 'building'})
    with tempfile.TemporaryDirectory(prefix='.welfare-', dir=cache) as temp:
        out = Path(temp)
        sources = {}
        for name in CACHE_FILES:
            file = seed / name
            sources[str(file.resolve())] = hub_sources.digest(file)
            shutil.copyfile(file, out / name)
        base = pd.read_parquet(out / 'dong_base.parquet').set_index('adstr_dong_cd')
        history = pd.read_parquet(out / 'pop_year.parquet')
        meta = json.loads((out / 'meta.json').read_text('utf-8'))
        pop_file = shared_file(cfg['inputs']['shared_population'], 'cb_year_emd_extinction_risk_key_drivers_data_nafill.parquet')
        bus_file = shared_file(cfg['inputs']['shared_settlement'], 'df_krihs_input.parquet')
        sources[str(pop_file.resolve())] = hub_sources.digest(pop_file)
        sources[str(bus_file.resolve())] = hub_sources.digest(bus_file)
        pop = pd.read_parquet(pop_file).rename(columns={'sigun_nm': 'sg_nm', 'crtr_yr': 'stdr_yr', 'whol_hh_cnt': 'tot_hh_cnt'})
        pop['emd_nm'] = pop.emd_nm.replace({'대소면': '대소읍'})
        dong = base.reset_index()[['adstr_dong_cd', 'sgg_nm', 'emd_nm']]
        pop = pop.merge(dong, left_on=['sg_nm', 'emd_nm'], right_on=['sgg_nm', 'emd_nm'], how='left', validate='many_to_one')
        if pop.adstr_dong_cd.isna().any() or pop.duplicated(['stdr_yr', 'adstr_dong_cd']).any():
            raise ValueError('공유 인구 캐시의 행정동 대응·중복 오류')
        updates = pop[['adstr_dong_cd', 'stdr_yr', 'total_pop', 'elderly_pop']].rename(columns={'stdr_yr': 'yr', 'total_pop': 'pop_tot', 'elderly_pop': 'pop_65'})
        history = pd.concat([history, updates], ignore_index=True).drop_duplicates(['adstr_dong_cd', 'yr'], keep='last')
        history = history[history.yr.isin(meta['trend_years'])]
        for year in meta['trend_years']:
            h = history[history.yr == year]
            if set(h.adstr_dong_cd) != set(base.index) or len(h) != 153:
                raise ValueError(f'{year}년 인구 추이 자료 153개 읍면동 누락')
        for year, suffix in ((2025, ''), (2020, '_2020')):
            current = pop[pop.stdr_yr == year].set_index('adstr_dong_cd').reindex(base.index)
            for field, source in (('pop_tot', 'total_pop'), ('pop_65', 'elderly_pop')):
                base[field + suffix] = current[source]
            if not suffix:
                base['n_senior'], base['n_med'] = current.snr_wlfr_fclt_cnt, current.medical_facility_total_cnt
        bus = pd.read_parquet(bus_file).rename(columns={'mois_dong_cd': 'adstr_dong_cd'})
        bus['adstr_dong_cd'] = codes(bus.adstr_dong_cd)
        if bus.adstr_dong_cd.duplicated().any() or set(bus.adstr_dong_cd) != set(base.index):
            raise ValueError('공유 정주환경 캐시의 행정동 대응 오류')
        base['n_bus'] = bus.set_index('adstr_dong_cd').m_bus.reindex(base.index)
        if cfg['inputs'].get('rebuild_spatial'):
            living, files = rebuild_spatial(cfg, dong, out)
            base[living.columns] = living.reindex(base.index)
            sources.update({str(p.resolve()): hub_sources.digest(p) for p in files})
        if len(base) != 153 or base.isna().any().any() or not base[['pop_tot', 'pop_65', 'pop_65_2020', 'living_area_km2']].gt(0).all().all():
            raise ValueError('복지 분석 인구·시설·면적 캐시 검증 실패')
        history.to_parquet(out / 'pop_year.parquet', index=False)
        base.reset_index().to_parquet(out / 'dong_base.parquet', index=False)
        validation = pop.loc[pop.stdr_yr == 2025, ['stdr_yr', 'sg_nm', 'emd_nm', 'one_psn_hh_cnt', 'tot_hh_cnt']].copy()
        validation.to_parquet(out / 'population_validation.parquet', index=False)
        for key in ('pop_tot', 'pop_65', 'pop_tot_2020', 'pop_65_2020', 'n_senior', 'n_med', 'n_bus'):
            meta['counts'][key] = int(base[key].sum())
        (out / 'meta.json').write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding='utf-8')
        sources.update(annual_living(cfg, out / 'dm_grid_year.parquet'))
        if any(hub_sources.digest(p) != sha for p, sha in sources.items()):
            raise ValueError('전처리 중 입력 파일이 변경되었습니다.')
        outputs = {p.name: hub_sources.digest(p) for p in out.iterdir() if p.is_file()}
        for name in outputs:
            publish(out / name, cache / name)
        hub_sources.atomic_json(cache / 'complete.json', {'status': 'ready',
            'sources': {file_key(p): sha for p, sha in sources.items()}, 'outputs': outputs,
            'configuration': input_signature(cfg)})
    return {'cache': str(cache), 'shared_population_rows': len(pop), 'population_history_rows': len(history)}


def check_cache(cfg):
    cache = Path(cfg['paths']['cache_directory'])
    info = json.loads((cache / 'complete.json').read_text('utf-8'))
    if info['status'] != 'ready' or info.get('configuration') != input_signature(cfg) or any(hub_sources.digest(cache / p) != sha for p, sha in info['outputs'].items()):
        raise ValueError('완료된 복지 전처리 캐시가 없거나 변경되었습니다.')
    if any(hub_sources.digest(file_path(p)) != sha for p, sha in info['sources'].items()):
        raise ValueError('복지 분석 입력이 갱신되었습니다. 먼저 전처리를 실행하세요.')
    return info


def analyze(cfg, development_source=False):
    from .pipeline import core_path, load_core
    elderly_welfare_analysis = load_core('elderly_welfare_analysis', development_source)
    cache = check_cache(cfg)
    code_hash = hub_sources.digest(Path(elderly_welfare_analysis.__file__))
    status = Path(cfg['paths']['log_directory']) / 'analysis_complete.json'
    hub_sources.atomic_json(status, {'status': 'building'})
    elderly_welfare_analysis.run(cfg)
    from . import elderly_welfare_contract as contract
    output = Path(cfg['paths']['standardized_directory'])
    output.mkdir(parents=True, exist_ok=True)
    with contract.prepare(Path(cfg['paths']['mart_directory']), cfg['period']['target_year_month']) as (tables, hashes):
        with tempfile.TemporaryDirectory(prefix='.export-', dir=output) as d:
            for table in tables:
                path = Path(d) / (table.table.table_name + '.csv')
                with path.open('w', encoding='utf-8-sig', newline='') as dst, table.payload.open(encoding='utf-8') as src:
                    writer = csv.writer(dst, lineterminator='\n')
                    writer.writerow([c.target for c in table.table.columns])
                    shutil.copyfileobj(src, dst)
            for path in Path(d).iterdir():
                publish(path, output / path.name)
    check_cache(cfg)
    if hub_sources.digest(core_path('elderly_welfare_analysis', development_source)) != code_hash:
        raise ValueError('분석 실행 중 복지 분석 코드가 변경되었습니다.')
    hub_sources.atomic_json(status, {'status': 'ready', 'inputs': cache['outputs'],
        'files': {p.name: hub_sources.digest(p) for p in output.glob('*.csv')},
        'analysis_code': code_hash})


def completed_results(cfg):
    from .pipeline import core_path
    cache = check_cache(cfg)
    status = json.loads((Path(cfg['paths']['log_directory']) / 'analysis_complete.json').read_text('utf-8'))
    if status['status'] != 'ready' or status['inputs'] != cache['outputs'] or status['analysis_code'] != hub_sources.digest(core_path('elderly_welfare_analysis')):
        raise ValueError('현재 입력에 대한 복지 분석이 완료되지 않았습니다.')
    expected = {t['name'] + '.csv' for t in mart_load.tables(cfg)}
    if set(status['files']) != expected:
        raise ValueError('복지취약 기본 DM 4종의 완료 목록이 맞지 않습니다.')
    for name, sha in status['files'].items():
        if hub_sources.digest(Path(cfg['paths']['standardized_directory']) / name) != sha:
            raise ValueError('복지 분석 결과가 변경되었습니다: ' + name)
    return status


def export(cfg, engine=None):
    completed_results(cfg)
    snapshots = [(t, mart_load.records(cfg, t)) for t in mart_load.tables(cfg)]
    result = {'model': 'elderly_welfare', 'base': [{'table': t['name'], 'rows': len(rows)} for t, rows in snapshots]}
    if engine is not None:
        from .llm_mart_load import load_snapshots
        result['loaded'] = load_snapshots(cfg, engine, snapshots)
    return result
