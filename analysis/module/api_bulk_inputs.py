"""Write complete bulk periods while retaining unaffected history."""

from calendar import monthrange
from collections import Counter
from contextlib import nullcontext
from datetime import date
from decimal import Decimal, InvalidOperation
import re

from . import api_collection as api


TABLES = {'42': 'living_population_{month}', '43': 'tn_living_mvmn_od_stat', '44': 'tn_card_cnsm_grid_stat'}
PERIOD_FIELDS = {'42': 'stdr_ymd', '43': 'stdr_ym', '44': 'stdr_ymd'}
AGES = ('00', '10', '15', '20', '25', '30', '35', '40', '45', '50', '55', '60', '65', '70')
LIVING_MAP = {'etl_ymd': 'stdr_ymd', 'grid_id': 'grid_id', 'admi_cd': 'adstr_dong_cd',
              'time': 'tmzon_cd', 'x': 'utm_k_x', 'y': 'utm_k_y',
              **{sex + age: sex + age + '_popltn_cnt' for sex in ('m', 'f') for age in AGES}}


def full_scope(dataset, scope, rows):
    digits = 6 if dataset == '43' else 8
    return type(rows) is int and rows > 10_000 and bool(re.fullmatch(rf'[0-9]{{{digits}}}', scope))


def complete_living_month(month, scopes):
    days = monthrange(int(month[:4]), int(month[4:]))[1]
    return {month + f'{day:02d}' for day in range(1, days + 1)} == set(scopes)


def period_counts(path, field, periods):
    import pyarrow.compute as pc
    import pyarrow.parquet as pq

    counts = Counter()
    file = pq.ParquetFile(path)
    index = file.schema.names.index(field)
    for i in range(file.num_row_groups):
        column = file.metadata.row_group(i).column(index)
        stats = column.statistics
        if stats and stats.has_min_max:
            candidates = {p for p in periods if stats.min <= p <= stats.max}
            if not candidates:
                continue
            if stats.min == stats.max and stats.null_count is not None:
                counts[stats.min] += column.num_values - stats.null_count
                continue
        else:
            candidates = periods
        for batch in file.iter_batches(row_groups=[i], columns=[field], batch_size=65536):
            counts.update({row['values']: row['counts'] for row in pc.value_counts(batch.column(0)).to_pylist()
                           if row['values'] in candidates})
    return counts


def retain_other_periods(path, field, periods, target):
    import pyarrow as pa
    import pyarrow.compute as pc
    import pyarrow.parquet as pq

    file = pq.ParquetFile(path)
    index = file.schema_arrow.get_field_index(field)
    selected = pa.array(sorted(periods), type=file.schema_arrow.field(index).type)
    kept = 0
    with pq.ParquetWriter(target, file.schema_arrow, compression='zstd') as writer:
        for batch in file.iter_batches(batch_size=65536):
            rows = batch.filter(pc.invert(pc.is_in(batch.column(index), value_set=selected)))
            if len(rows):
                writer.write_batch(rows)
                kept += len(rows)
    return kept


def schema_for(dataset, baseline):
    import pyarrow as pa
    import pyarrow.parquet as pq

    if dataset == '42':
        return pa.schema([(name, pa.string()) for name in LIVING_MAP])
    schema = pq.read_schema(baseline[0])
    if PERIOD_FIELDS[dataset] not in schema.names:
        raise ValueError(f'{dataset} 기존 대용량 입력의 기간 컬럼이 없습니다.')
    return schema


def write_period(dataset, scope, schema, expected, entities, target, *, monthly_writer=None):
    import pyarrow as pa
    import pyarrow.parquet as pq

    def number(value):
        n = Decimal(str(value))
        if not n.is_finite():
            raise InvalidOperation
        return n

    date_field = PERIOD_FIELDS[dataset]
    rows = []
    living_keys = set()
    count = 0
    output = (nullcontext(monthly_writer) if monthly_writer is not None else
              pq.ParquetWriter(target, schema, compression='zstd'))
    with output as writer:
        for entity in entities:
            if str(api.value(entity, date_field)) != scope:
                raise ValueError(f'{dataset} 수집본에서 범위와 다른 데이터가 확인됐습니다.')
            try:
                if dataset == '42':
                    row = {name: api.value(entity, source) for name, source in LIVING_MAP.items()}
                    if (not row['grid_id'] or not re.fullmatch(r'[0-9]{8}|[0-9]{10}', str(row['admi_cd']))
                            or not re.fullmatch(r'0?[0-9]|1[0-9]|2[0-3]', str(row['time']))
                            or any(number(row[sex + age]) < 0 for sex in ('m', 'f') for age in AGES)):
                        raise ValueError
                    key = str(row['grid_id']), int(row['time'])
                    if key in living_keys:
                        raise ValueError
                    living_keys.add(key)
                    row = {k: str(v) if v is not None else None for k, v in row.items()}
                else:
                    row = {}
                    for field in schema:
                        value = api.value(entity, field.name) if field.name != 'reg_dt' else None
                        if field.name == 'stdr_dt' and value is None:
                            value = scope
                        if value is not None:
                            if pa.types.is_decimal(field.type):
                                value = number(value)
                            elif pa.types.is_date(field.type):
                                value = date.fromisoformat(str(value).split('T', 1)[0])
                                if field.name == 'stdr_dt' and value.strftime('%Y%m%d') != scope:
                                    raise ValueError
                            elif pa.types.is_string(field.type):
                                value = str(value)
                        elif not field.nullable:
                            raise ValueError
                        row[field.name] = value
            except (InvalidOperation, TypeError, ValueError):
                raise ValueError(f'{dataset} 수집본이 기존 분석 입력 스키마와 맞지 않습니다.') from None
            rows.append(row)
            count += 1
            if len(rows) == 16384:
                writer.write_table(pa.Table.from_pylist(rows, schema=schema))
                rows.clear()
        if rows:
            writer.write_table(pa.Table.from_pylist(rows, schema=schema))
    if not count or count != expected:
        raise ValueError(f'{dataset} 완료 수집본과 Parquet 생성 건수가 다릅니다.')
    return count
