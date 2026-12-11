"""Pin completed cross-model caches and prepare welfare living-population input."""

from calendar import isleap
from contextlib import closing
import json
from pathlib import Path
import uuid


SHARED = {'population_risk': 'shared_population', 'settlement': 'shared_settlement'}
KEYS = ['X', 'Y', 'ADMI_CD']
MEASURES = ['SUM_TOTAL', 'SUM_65', 'N_REC']


class WaitingForSharedCache(Exception):
    pass


def shared_inputs(cfg, state, expected):
    from module import elderly_welfare as welfare, hub_sources as hub, pipeline

    result = {}
    for producer, key in SHARED.items():
        marker = state / 'shared' / (producer + '.json')
        selection = expected.get(producer)
        if marker.is_file():
            cache = json.loads(marker.read_text('utf-8'))
            if selection is not None and cache.get('selection') != selection:
                raise WaitingForSharedCache(producer)
        elif selection is not None:
            raise WaitingForSharedCache(producer)
        else:
            try:
                path = welfare.shared_file(cfg['inputs'][key], pipeline.WELFARE_SHARED[producer][1])
            except (ValueError, OSError):
                raise WaitingForSharedCache(producer) from None
            cache = {'path': str(path), 'sha256': hub.digest(path)}
        path = Path(cache['path'])
        if not path.is_file() or hub.digest(path) != cache['sha256']:
            raise ValueError('공유 캐시의 파일 또는 해시가 일치하지 않습니다: ' + producer)
        cfg['inputs'][key] = str(path)
        result[key] = cache['sha256']
    return result


def completed_years(receipts, years):
    from module import api_bulk_inputs as bulk

    months = {}
    for item in receipts:
        scope = item['scope']
        if item['dataset'] == '42' and bulk.full_scope('42', scope, item['rows']):
            months.setdefault(scope[:6], []).append(item)
    result = {}
    for year in years:
        year_months = [f'{year}{i:02d}' for i in range(1, 13)]
        if all(bulk.complete_living_month(m, [r['scope'] for r in months.get(m, ())]) for m in year_months):
            result[year] = {m: sorted(months[m], key=lambda r: r['scope']) for m in year_months}
    return result


def reduce_parts(parts):
    import pandas as pd

    return pd.concat(parts, ignore_index=True).groupby(KEYS, as_index=False, sort=False)[MEASURES].sum()


def month_rows(api_root, receipts, chunk_size):
    import math
    import pandas as pd
    from module import api_analysis_inputs as bridge, api_collection as api

    values, parts = [], []

    def flush():
        frame = pd.DataFrame(values, columns=[*KEYS, 'SUM_TOTAL', 'SUM_65'])
        values.clear()
        frame['N_REC'] = 1
        parts.append(frame.groupby(KEYS, as_index=False, sort=False)[MEASURES].sum())
        if len(parts) >= 8:
            parts[:] = [reduce_parts(parts)]

    for item in receipts:
        day = item['scope']
        path = api_root / '42' / day / 'versions' / item['version'] / 'records.sqlite3'
        count = 0
        with closing(bridge._entities('42', path, max_rows=item['rows'])) as entities:
            for entity in entities:
                get = lambda name: api.value(entity, name)
                if str(get('stdr_ymd')) != day:
                    raise ValueError('고령 생활인구 수집본에 다른 날짜가 포함됐습니다.')
                x, y = (float(get(name)) for name in ('utm_k_x', 'utm_k_y'))
                code = str(get('adstr_dong_cd'))
                total = float(get('tot_popltn_cnt'))
                elderly = [float(get(name + '_popltn_cnt')) for name in ('m65', 'm70', 'f65', 'f70')]
                if (not all(math.isfinite(n) and n >= 0 for n in (x, y, total, *elderly))
                        or sum(elderly) > total + 1e-6 or len(code) not in (8, 10) or not code.isdigit()):
                    raise ValueError('고령 생활인구 격자 또는 인구수가 올바르지 않습니다.')
                values.append((x, y, code, total, sum(elderly)))
                count += 1
                if len(values) >= chunk_size:
                    flush()
        if count != item['rows']:
            raise ValueError('고령 생활인구 수집 완료 행 수가 일치하지 않습니다.')
    if values:
        flush()
    return reduce_parts(parts)


def annual_input(cfg, api_root, receipts, cache):
    import pandas as pd
    from module import hub_sources as hub

    inputs = cfg['inputs']
    years = range(int(cfg['period']['start'][:4]), int(cfg['period']['end'][:4]) + 1)
    available = completed_years(receipts, years)
    if not available or inputs.get('raw_living_directory'):
        return []
    seed = Path(inputs['annual_living'])
    seed_digest = hub.digest(seed)
    code = hub.digest(__file__)
    versions = [r['version'] for months in available.values() for rows in months.values() for r in rows]
    signature = hub.signature({'base': seed_digest, 'receipts': versions, 'adapter': code})
    destination = cache / (signature + '.parquet')

    def materialize(path, builder):
        sidecar = path.with_suffix('.json')
        if path.is_file() and sidecar.is_file() and json.loads(sidecar.read_text('utf-8'))['sha256'] == hub.digest(path):
            return path
        path.parent.mkdir(parents=True, exist_ok=True)
        temporary = path.with_name('.' + uuid.uuid4().hex + '.parquet')
        try:
            builder().to_parquet(temporary, index=False)
            temporary.replace(path)
            hub.atomic_json(sidecar, {'sha256': hub.digest(path)})
        finally:
            temporary.unlink(missing_ok=True)
        return path

    def rebuild():
        base = pd.read_parquet(seed)
        parts = [base[~base.YEAR.isin(available)]]
        for year, months in available.items():
            monthly = []
            for month, items in months.items():
                version = hub.signature({'receipts': [r['version'] for r in items], 'adapter': code})
                path = materialize(cache / 'months' / (month + '_' + version + '.parquet'),
                                   lambda: month_rows(api_root, items, cfg['processing']['chunk_rows']))
                monthly.append(pd.read_parquet(path))
            data = reduce_parts(monthly)
            data.insert(0, 'YEAR', year)
            data['HOURS'] = (366 if isleap(year) else 365) * 24
            data['AVG_TOTAL'] = (data['SUM_TOTAL'] / data['HOURS']).round(4)
            data['AVG_65'] = (data['SUM_65'] / data['HOURS']).round(4)
            data[['X', 'Y']] = data[['X', 'Y']].astype('int64')
            data[['SUM_TOTAL', 'SUM_65']] = data[['SUM_TOTAL', 'SUM_65']].round(4)
            parts.append(data)
        if hub.digest(seed) != seed_digest:
            raise ValueError('고령 생활인구 초기 파일이 변경됐습니다.')
        return pd.concat(parts, ignore_index=True)

    inputs['annual_living'] = str(materialize(destination, rebuild))
    return sorted(available)


def fingerprint(cfg, shared):
    from module import elderly_welfare as welfare, hub_sources as hub

    inputs = cfg['inputs']
    seed = Path(inputs['prepared_cache_directory'])
    files = {name: hub.digest(seed / name) for name in welfare.CACHE_FILES}
    raw = inputs.get('raw_living_directory')
    if raw:
        years = range(int(cfg['period']['start'][:4]), int(cfg['period']['end'][:4]) + 1)
        living = [hub.digest(Path(raw) / f'cb_native_50cell_{y}{m:02d}.csv') for y in years for m in range(1, 13)]
    else:
        living = hub.digest(inputs['annual_living'])
    spatial = {}
    if inputs.get('rebuild_spatial'):
        for key in ('land_aggregate', 'administrative_mapping'):
            spatial[key] = hub.digest(inputs[key])
        spatial['grid'] = hub.digest(welfare.shared_file(inputs['shared_grid'], 'gdf_grid.parquet'))
    return hub.signature({'period': cfg['period'], 'shared': shared, 'living': living, 'seed': files,
                          'spatial': spatial, 'schema': hub.digest(cfg['mart_schema']),
                          'preprocessor': hub.digest(welfare.__file__)})
