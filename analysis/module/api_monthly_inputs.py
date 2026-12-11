"""Overlay monthly File ETL counts while retaining the existing full history."""

from collections import defaultdict
import re

from . import api_collection as api


TABLES = {
    '08': 'tn_hh_mbr_cnt_hh_stat',
    '17': 'tn_adstr_dth_del_stat',
    '18': 'tn_adstr_brth_reg_stat',
}
KEY = ('stdr_yr', 'stdr_mm', 'adstr_dong_cd')


def merge(dataset, baseline, entities, work):
    import pyarrow as pa
    import pyarrow.parquet as pq

    if not baseline or not 0 < sum(pq.read_metadata(p).num_rows for p in baseline) <= 2_000_000:
        raise ValueError(f'{dataset} 기존 월별 이력이 없거나 병합 상한을 초과했습니다.')
    schema = pq.read_schema(baseline[0])
    metrics = {f.name for f in schema if pa.types.is_int64(f.type)}
    if not metrics or not {*KEY, 'ctpv_cd', 'reg_dt'} <= set(schema.names):
        raise ValueError(f'{dataset} 기존 월별 이력의 컬럼이 병합 계약과 다릅니다.')

    period_regions = defaultdict(set)
    incoming = {}
    for entity in entities:
        row = {name: api.value(entity, name) for name in schema.names if name != 'reg_dt'}
        for name, pattern in zip(KEY, (r'[0-9]{4}', r'0[1-9]|1[0-2]', r'[0-9]{10}'), strict=True):
            if not isinstance(row[name], str) or not re.fullmatch(pattern, row[name]):
                raise ValueError(f'{dataset} 월별 이력의 키가 올바르지 않습니다: {name}')
        for name in metrics:
            value = row[name]
            if value is None and schema.field(name).nullable:
                continue
            if type(value) not in (str, int) or not re.fullmatch(r'[0-9]{1,19}', str(value)) or int(value) > 2**63 - 1:
                raise ValueError(f'{dataset} 월별 이력의 집계값이 올바르지 않습니다: {name}')
            row[name] = int(value)
        key = tuple(row[name] for name in KEY)
        if key in incoming:
            raise ValueError(f'{dataset} 월별 이력의 행정동·연월 키가 중복됩니다.')
        incoming[key] = row
        period_regions[key[:2]].add(key[2])
    if not incoming:
        raise ValueError(f'{dataset} 월별 이력 수집본이 비어 있습니다.')

    regions = defaultdict(set)
    corrections = {}
    for path in baseline:
        for batch in pq.ParquetFile(path).iter_batches(columns=[*KEY, *sorted(metrics)], batch_size=16_384):
            for row in batch.to_pylist():
                key = tuple(row[name] for name in KEY)
                regions[key[:2]].add(key[2])
                candidate = incoming.pop(key, None)
                if candidate is not None:
                    values = {name: candidate[name] for name in metrics
                              if candidate[name] is not None and candidate[name] != row[name]}
                    if values:
                        corrections[key] = values

    additions = []
    latest = max(regions)
    for key, row in incoming.items():
        # A new month without the existing coverage must not become the latest national input.
        if key[:2] in regions or (key[:2] > latest and regions[latest] <= period_regions[key[:2]]):
            additions.append({**row, 'reg_dt': None})
    changes = {'new': len(additions), 'corrected': len(corrections)}
    if not (additions or corrections):
        return None, changes
    path = work / (TABLES[dataset] + '.parquet')
    with pq.ParquetWriter(path, schema, compression='zstd') as writer:
        for source in baseline:
            for batch in pq.ParquetFile(source).iter_batches(batch_size=16_384):
                if corrections:
                    rows = batch.to_pylist()
                    for row in rows:
                        row.update(corrections.get(tuple(row[k] for k in KEY), {}))
                    writer.write_table(pa.Table.from_pylist(rows, schema=schema))
                else:
                    writer.write_table(pa.Table.from_batches([batch]).cast(schema))
        if additions:
            writer.write_table(pa.Table.from_pylist(additions, schema=schema))
    return path, changes
