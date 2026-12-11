"""Immutable monthly source slices, independent of unrelated snapshot updates."""
from pathlib import Path
from functools import lru_cache
import json
import uuid

from . import hub_sources as hub, living_population_io as living, model_io, resources

TABLES = {'card_raw': ('tn_card_cnsm_grid_stat', 'stdr_ymd'),
          'movement_raw': ('tn_living_mvmn_od_stat', 'stdr_ym')}


def bounds(file, column):
    file = Path(file).resolve()
    stat = file.stat()
    return _bounds(str(file), column, stat.st_size, stat.st_mtime_ns)


@lru_cache(maxsize=4096)
def _bounds(file, column, size, modified):
    import pyarrow.parquet as pq
    parquet = pq.ParquetFile(file)
    index = parquet.schema.names.index(column)
    lower, upper = [], []
    for group in range(parquet.num_row_groups):
        stats = parquet.metadata.row_group(group).column(index).statistics
        if stats is None or not stats.has_min_max:
            return None
        for value, target in ((stats.min, lower), (stats.max, upper)):
            value = value.decode('utf-8') if isinstance(value, bytes) else str(value)
            month = value[:6]
            try:
                living.month_range(month, month)
            except (ValueError, TypeError):
                return None
            target.append(month)
    return (min(lower), max(upper)) if lower else None


def month_source(cfg, kind, month, engine):
    table, date_column = TABLES[kind]
    record = engine.tables[table]
    candidates = []
    files = []
    for file in record['files']:
        period = bounds(file['path'], date_column)
        if period is None or period[0] <= month <= period[1]:
            candidates.append(file['sha256'])
            files.append(file)
    if not candidates:
        raise ValueError('민간데이터 월 파티션 누락: ' + kind + '/' + month)
    params = model_io.params()
    import pandas as pd
    end = (pd.Timestamp(month + '01') + pd.offsets.MonthEnd()).strftime('%Y%m%d')
    if kind == 'card_raw':
        lower = max(params['start_ymd'], month[:4] + '0101', month + '00')
        upper = min(params['end_ymd'], month[:4] + '1231', month + '99')
        params.update(start_ymd=lower, end_ymd=upper, partition_start=lower, partition_end=upper,
                      start_ym=month, end_ym=month)
    else:
        params.update(start_ym=month, end_ym=month, start_ymd=month + '01', end_ymd=end,
                      partition_start=month, partition_end=month)
    query = model_io.query(kind)
    version = hub.signature({'sources': sorted(candidates), 'query': query, 'params': {
        key: value for key, value in params.items() if key in ('start_ymd', 'end_ymd', 'start_ym', 'end_ym', 'partition_start', 'partition_end')},
        'kind': kind, 'month': month, 'adapter': hub.digest(__file__)})
    root = Path(cfg['paths']['work_root']) / 'private_partitions' / kind
    metadata = root / 'source_versions' / (version + '.json')
    if metadata.is_file():
        old = json.loads(metadata.read_text(encoding='utf-8'))
        path = root / old['path']
        if not path.is_file() or hub.digest(path) != old['sha256']:
            raise ValueError('민간데이터 월별 캐시 누락·손상: ' + str(path))
        return {**old, 'file': str(path), 'source_status': 'unchanged'}
    root.mkdir(parents=True, exist_ok=True)
    temporary = root / ('.' + uuid.uuid4().hex + '.parquet')
    try:
        monthly_engine = hub.SourceEngine(cfg, snapshot={'datasets': {table: {**record, 'files': files}}},
                                         verified_files=engine.verified_files)
        try:
            monthly_engine.export_parquet(query, temporary, params=params)
        finally:
            monthly_engine.dispose()
        import pyarrow.parquet as pq
        rows = pq.ParquetFile(temporary).metadata.num_rows
        if rows == 0:
            raise ValueError('민간데이터 월별 조회 결과가 비었습니다: ' + kind + '/' + month)
        value = hub.digest(temporary)
        target = root / 'objects' / value / (month + '.parquet')
        target.parent.mkdir(parents=True, exist_ok=True)
        if target.exists():
            if hub.digest(target) != value:
                raise ValueError('기존 월별 캐시가 손상되었습니다: ' + str(target))
        else:
            temporary.replace(target)
        result = {'month': month, 'version': version, 'sha256': value, 'rows': rows,
                  'path': target.relative_to(root).as_posix()}
        hub.atomic_json(metadata, result)
        return {**result, 'file': str(target), 'source_status': 'scanned'}
    finally:
        temporary.unlink(missing_ok=True)


def source_months(cfg, kind, months=None):
    hub.input_fingerprint(cfg)
    table, date_column = TABLES[kind]
    record = hub.manifest(cfg)['datasets'][table]
    expected = living.month_range(cfg['period']['start'], cfg['period']['end'])
    months = expected if months is None else list(months)
    if not months or months != sorted(set(months)) or not set(months) <= set(expected):
        raise ValueError('분할 처리 기간이 분석 설정과 다릅니다.')
    files = []
    for file in record['files']:
        period = bounds(file['path'], date_column)
        if period is None or period[0] <= months[-1] and period[1] >= months[0]:
            files.append(file)
    engine = hub.SourceEngine(cfg, snapshot={'datasets': {table: {**record, 'files': files}}})
    try:
        rows = 0
        for month in months:
            entry = month_source(cfg, kind, month, engine)
            rows += entry['rows']
            yield entry
        params = model_io.params()
        if kind == 'card_raw':
            lower = max(params['start_ymd'], months[0][:4] + '0101', months[0] + '00')
            upper = min(params['end_ymd'], months[-1][:4] + '1231', months[-1] + '99')
        else:
            lower, upper = months[0], months[-1]
        params.update(partition_start=lower, partition_end=upper)
        total = engine.read('SELECT COUNT(*) AS total FROM (' + model_io.query(kind).rstrip(';') + ') AS _source', params=params).iloc[0, 0]
        if rows != int(total):
            raise ValueError('월별 분할 전후 원천 행 수 불일치: ' + kind)
    finally:
        engine.dispose()


def chunks(file, size, connection):
    import math
    cursor = connection.execute('SELECT * FROM read_parquet(?)', [str(file)])
    while True:
        frame = cursor.fetch_df_chunk(max(1, math.ceil(size / 2048)))
        if frame.empty:
            break
        yield frame
