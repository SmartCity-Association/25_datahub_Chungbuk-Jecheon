"""Merge the File ETL business registry into the existing commercial input."""

from collections import Counter
from datetime import date, datetime
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP

from . import api_collection as api


TABLE = 'tn_store_zone_stat'
KEY = ('opn_atmy_grp_cd', 'mng_no', 'ctgry_nm')
ANALYSIS_FIELDS = ('bplc_nm', 'induty_nm', 'sals_stts_nm', 'lcpmt_ymd', 'clsbiz_ymd',
                   'road_nm_addr', 'lotno_addr', 'src_crd_x', 'src_crd_y')
HOSPITAL_DETAILS = {'요양병원(일반요양병원)', '한방병원', '정신병원'}


def decode(value, field):
    import pyarrow as pa

    if value is None or value == '':
        return None
    try:
        if pa.types.is_date(field.type):
            return date.fromisoformat(str(value))
        if pa.types.is_timestamp(field.type):
            parsed = datetime.fromisoformat(str(value))
            if parsed.tzinfo is not None:
                raise ValueError
            return parsed
        if pa.types.is_decimal(field.type):
            number = Decimal(str(value))
            if not number.is_finite():
                raise InvalidOperation
            return number.quantize(Decimal(1).scaleb(-field.type.scale), rounding=ROUND_HALF_UP)
        if pa.types.is_string(field.type):
            return str(value)
    except (ValueError, InvalidOperation):
        raise ValueError(f'07 상권업소 값의 형식이 맞지 않습니다: {field.name}') from None
    raise ValueError(f'07 상권업소에 지원하지 않는 자료형입니다: {field.name}')


def merge(baseline, entities, work):
    import pyarrow as pa
    import pyarrow.parquet as pq

    if not baseline:
        raise ValueError('07 기존 상권업소 입력이 없습니다.')
    schema = pq.read_schema(baseline[0])
    if not {*KEY, *ANALYSIS_FIELDS, 'reg_dt'} <= set(schema.names):
        raise ValueError('07 기존 상권업소 입력 컬럼이 일치하지 않습니다.')
    fields = {field.name: field for field in schema if field.name != 'reg_dt'}
    files = [pq.ParquetFile(path) for path in baseline]

    def key_of(row):
        return tuple(row[k] for k in KEY)

    original = Counter(key_of(row) for file in files
                       for batch in file.iter_batches(columns=list(KEY))
                       for row in batch.to_pylist())
    original_pairs = {key[:2] for key in original}
    incoming, duplicates, conflicts = {}, set(), set()
    for entity in entities:
        key = tuple(api.value(entity, name) for name in KEY)
        if any(not isinstance(k, str) or not k.strip() for k in key):
            raise ValueError('07 상권업소 병합 키가 비어 있거나 형식이 다릅니다.')
        if key in duplicates:
            continue
        if key in incoming:
            duplicates.add(key)
            del incoming[key]
        elif key not in original and key[:2] in original_pairs:
            conflicts.add(key)
        else:
            columns = ANALYSIS_FIELDS if key in original else fields
            incoming[key] = {name: decode(api.value(entity, name), fields[name]) for name in columns}
    if not incoming and not duplicates and not conflicts:
        raise ValueError('07 상권업소 수집본이 비어 있습니다.')
    duplicates.update(key for key in incoming if original[key] > 1)

    new = [{**row, 'reg_dt': None} for key, row in incoming.items() if key not in original]
    updates = {}
    equivalent = 0
    for file in files:
        for batch in file.iter_batches(columns=[*KEY, *ANALYSIS_FIELDS]):
            for row in batch.to_pylist():
                key = key_of(row)
                if key not in incoming or key in duplicates:
                    continue
                changes = {name: value for name, value in incoming[key].items()
                           if value is not None and value != row[name]}
                # The two raw labels are equivalent for shop statistics, which exclude both.
                if row['induty_nm'] == '병원' and changes.get('induty_nm') in HOSPITAL_DETAILS:
                    equivalent += 1
                    del changes['induty_nm']
                if changes:
                    updates[key] = changes
    counts = {'new': len(new), 'corrected': len(updates), 'equivalent_medical': equivalent,
              'ambiguous_keys': len(duplicates | conflicts),
              'existing_keys_not_returned': sum(k not in incoming and k not in duplicates for k in original)}
    if not (new or updates):
        return None, counts
    target = work / (TABLE + '.parquet')
    with pq.ParquetWriter(target, schema, compression='zstd') as writer:
        for file in files:
            for batch in file.iter_batches(batch_size=65536):
                if updates:
                    rows = [row | updates.get(key_of(row), {}) for row in batch.to_pylist()]
                    writer.write_table(pa.Table.from_pylist(rows, schema=schema))
                else:
                    writer.write_batch(batch)
        for start in range(0, len(new), 65536):
            writer.write_table(pa.Table.from_pylist(new[start:start + 65536], schema=schema))
    return target, counts
