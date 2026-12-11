"""Overlay complete age/sex cohorts without replacing historical population input."""

from itertools import chain
import re

from . import api_collection as api


TABLE = 'tn_adstr_age_popltn_stat'
KEYS = ('stdr_yr', 'stdr_mm', 'adstr_dong_cd', 'age_no', 'gndr')
FULL = {(age, gender) for age in range(101) for gender in ('T', 'M', 'F')}


def scoped_entities(receipts):
    owners = {}
    for scope, entities in receipts:
        for row in entities:
            group = scope[:6], api.value(row, 'adstr_dong_cd')
            if owners.setdefault(group, scope) == scope:
                yield row


def merge(baseline, entities, work):
    import pyarrow as pa
    import pyarrow.parquet as pq

    if not baseline:
        raise ValueError('14 기존 주민등록인구 이력이 없습니다.')
    schema = pq.read_schema(baseline[0])
    if not {*KEYS, 'popltn_cnt', 'reg_dt', 'ctpv_nm'} <= set(schema.names):
        raise ValueError('14 기존 주민등록인구 컬럼이 입력 계약과 다릅니다.')
    fields = [name for name in schema.names if name != 'reg_dt']
    cohorts, rejected = {}, 0
    for entity in entities:
        row = {name: api.value(entity, name) for name in fields}
        year, month, dong, age, gender = (str(row[k]) for k in KEYS)
        count = str(row['popltn_cnt'])
        if (not re.fullmatch(r'[0-9]{4}(?:0[1-9]|1[0-2])[0-9]{10}', year + month + dong)
                or not age.isascii() or not age.isdigit() or (int(age), gender) not in FULL
                or not re.fullmatch(r'[0-9]{1,19}', count) or int(count) > 2**63 - 1):
            raise ValueError('14 주민등록인구 행정동·연월·연령·성별 또는 인구수가 올바르지 않습니다.')
        numeric_age = int(age)
        row['age_no'] = numeric_age if pa.types.is_integer(schema.field('age_no').type) else str(numeric_age)
        row['popltn_cnt'] = int(count)
        group = cohorts.setdefault((year + month, dong), {})
        dim = numeric_age, gender
        if dim in group and group[dim] != row:
            raise ValueError('14 동일 행정동·연월·연령·성별에 다른 인구수가 반환됐습니다.')
        group[dim] = row
    incoming = {}
    for (month, dong), rows in cohorts.items():
        if rows.keys() == FULL:
            incoming[(month, dong)] = rows
        else:
            rejected += 1
    if not incoming:
        return None, {'new': 0, 'corrected': 0, 'incomplete_cohorts': rejected}

    def identity(row):
        return (row['stdr_yr'] + row['stdr_mm'], row['adstr_dong_cd']), (int(row['age_no']), row['gndr'])

    periods = set()
    corrections = {}
    for file in baseline:
        cols = ['stdr_yr', 'stdr_mm']
        periods.update(r['stdr_yr'] + r['stdr_mm']
                       for r in pq.read_table(file, columns=cols).group_by(cols).aggregate([]).to_pylist())
    if not periods:
        raise ValueError('14 기존 주민등록인구 이력이 비어 있습니다.')
    by_month = {}
    for month, dong in incoming:
        by_month.setdefault(month, set()).add(dong)

    def filters(month):
        return [('stdr_yr', '=', month[:4]), ('stdr_mm', '=', month[4:])]

    seen = set()
    for month in periods & by_month.keys():
        for file in baseline:
            subset = pq.read_table(file, columns=[*KEYS, 'popltn_cnt'],
                                   filters=[*filters(month), ('adstr_dong_cd', 'in', sorted(by_month[month]))])
            for row in subset.to_pylist():
                group, dim = identity(row)
                if dim not in incoming[group]:
                    continue
                key = group, dim
                if key in seen:
                    raise ValueError('14 기존 주민등록인구 이력에서 중복되는 키가 확인됐습니다.')
                seen.add(key)
                val = incoming[group][dim]['popltn_cnt']
                if val != row['popltn_cnt']:
                    corrections[key] = val
    latest = max(periods)
    latest_dongs = set()
    if any(month > latest for month in by_month):
        for file in baseline:
            table = pq.read_table(file, columns=['adstr_dong_cd'], filters=filters(latest))
            latest_dongs.update(table.column(0).unique().to_pylist())
    future = {month for month in by_month if month > latest and latest_dongs <= by_month[month]}
    # Do not publish a new national month from only a city or district subset.
    count_new = sum(len(rows) for (month, _), rows in incoming.items() if month in future)
    changes = {'new': count_new, 'corrected': len(corrections), 'incomplete_cohorts': rejected}
    if not (count_new or corrections):
        return None, changes
    target = work / (TABLE + '.parquet')
    with pq.ParquetWriter(target, schema, compression='zstd') as writer:
        for file in baseline:
            for batch in pq.ParquetFile(file).iter_batches(batch_size=65536):
                if not corrections:
                    writer.write_table(pa.Table.from_batches([batch]).cast(schema))
                    continue
                rows = batch.to_pylist()
                for row in rows:
                    if (fixed := corrections.get(identity(row))) is not None:
                        row['popltn_cnt'] = fixed
                writer.write_table(pa.Table.from_pylist(rows, schema=schema))
        groups = (rows.values() for (month, _), rows in incoming.items() if month in future)
        pending = []
        for row in chain.from_iterable(groups):
            pending.append({**row, 'reg_dt': None})
            if len(pending) == 65536:
                writer.write_table(pa.Table.from_pylist(pending, schema=schema))
                pending.clear()
        if pending:
            writer.write_table(pa.Table.from_pylist(pending, schema=schema))
    return target, changes
