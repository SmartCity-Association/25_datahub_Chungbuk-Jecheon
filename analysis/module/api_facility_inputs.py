"""Use ministry ETL's prepared facility values with the existing analysis schema."""

from collections import defaultdict
from datetime import date
from decimal import Decimal
import math

from . import api_collection as api


TABLES = {
    '10': ('tn_bus_trmnl_info_stat', ('bus_trmnl_nm', 'bus_trmnl_addr')),
    '29': ('tn_rlroad_sttn_info_stat', ('rail_sttn_nm', 'stdg_dong_cd')),
    '40': ('tn_senior_welfare_fclt_stat', ('fclt_nm', 'fclt_se_nm', 'lctn_daddr')),
}


def merge(dataset, baseline, entities, work):
    import pyarrow as pa
    import pyarrow.parquet as pq

    table, keys = TABLES[dataset]
    if not baseline:
        raise ValueError(f'{dataset} 기존 시설 입력이 없습니다.')
    schema = pq.read_schema(baseline[0])
    fields = [f for f in schema if f.name != 'reg_dt']
    if not {*keys, 'lat', 'lon', 'reg_dt'} <= set(schema.names):
        raise ValueError(f'{dataset} 기존 시설 입력 컬럼이 일치하지 않습니다.')
    originals = defaultdict(list)
    incoming = defaultdict(list)
    for path in baseline:
        for row in pq.read_table(path).cast(schema).to_pylist():
            originals[tuple(row[k] for k in keys)].append(row)
    for entity in entities:
        row = {}
        for field in fields:
            value = api.value(entity, field.name)
            if value is not None:
                if pa.types.is_decimal(field.type):
                    value = Decimal(str(value))
                    if not value.is_finite():
                        raise ValueError(f'{dataset} 시설 수치가 올바르지 않습니다.')
                elif pa.types.is_date(field.type):
                    value = date.fromisoformat(value)
                elif pa.types.is_floating(field.type):
                    value = float(value)
                    if not math.isfinite(value):
                        raise ValueError(f'{dataset} 시설 수치가 올바르지 않습니다.')
                elif pa.types.is_integer(field.type):
                    number = Decimal(str(value))
                    if not number.is_finite() or number != number.to_integral_value():
                        raise ValueError(f'{dataset} 시설 정수 항목이 올바르지 않습니다.')
                    value = int(number)
            row[field.name] = value
        key = tuple(row[k] for k in keys)
        if not key[0]:
            raise ValueError(f'{dataset} 시설명이 없는 데이터는 병합할 수 없습니다.')
        for column, limit in (('lat', 90), ('lon', 180)):
            if row[column] is not None and abs(row[column]) > limit:
                raise ValueError(f'{dataset} 시설 위·경도 범위가 올바르지 않습니다.')
        incoming[key].append(row)
    if not incoming:
        raise ValueError(f'{dataset} 시설 수집본이 비어 있습니다.')
    new = corrected = ambiguous = 0
    for key, records in incoming.items():
        previous = originals.get(key, [])
        if not previous and len(records) == 1:
            originals[key] = [{**records[0], 'reg_dt': None}]
            new += 1
        elif len(previous) == len(records) == 1:
            old, = previous
            updated = old | {k: v for k, v in records[0].items() if v is not None}
            if updated != old:
                originals[key] = [updated]
                corrected += 1
        elif any(row not in [{k: old[k] for k in row} for old in previous] for row in records):
            ambiguous += 1
    changes = {'new': new, 'corrected': corrected, 'ambiguous_keys': ambiguous}
    if not (new or corrected):
        return None, changes
    target = work / (table + '.parquet')
    pq.write_table(pa.Table.from_pylist([r for rows in originals.values() for r in rows], schema=schema),
                   target, compression='zstd')
    return target, changes
