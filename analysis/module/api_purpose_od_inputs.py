"""Merge File ETL purpose OD without losing normalized region codes."""

from collections import defaultdict
from decimal import Decimal, InvalidOperation
import re

from . import api_collection as api


TABLES = {'04': 'tn_prps_od_sgg_stat', '05': 'tn_prps_od_cb_dtl_stat'}


def record_key(row, *, local=False):
    def region(prefix):
        name = row.get(f'{prefix}_sgg_nm') or row.get(f'{prefix}_sg_nm') or ''
        name = ''.join(name.split())
        result = (row[f'{prefix}_ctpv_nm'], re.sub(r'^.+시(?=.+구$)', '', name))
        if local:
            result += (''.join((row.get(f'{prefix}_adstr_dong_nm') or '').split()),)
        return result

    coverage = (row['rgn_nm'], row['cb_od_se_nm']) if local else (row['rgn_nm'],)
    return (*coverage, region('dptr'), region('arvl'), row['prps_nm'])


def merge(dataset, baseline, entities, work):
    import pyarrow as pa
    import pyarrow.parquet as pq

    local = dataset == '05'
    incoming = defaultdict(dict)
    required = ('rgn_nm', 'dptr_ctpv_nm', 'arvl_ctpv_nm', 'prps_nm')
    fields = ('stdr_yr', *required, 'dptr_sg_nm', 'dptr_sgg_nm', 'arvl_sg_nm', 'arvl_sgg_nm', 'trvl_qty')
    if local:
        fields += ('cb_od_se_nm', 'dptr_adstr_dong_nm', 'arvl_adstr_dong_nm')
        required += ('cb_od_se_nm',)

    def key_for(row):
        return record_key(row, local=local)

    for entity in entities:
        row = {field: api.value(entity, field) for field in fields}
        year = str(row['stdr_yr'])
        if not re.fullmatch(r'[0-9]{4}', year) or not all(
                isinstance(row[field], str) and row[field].strip()
                for field in required):
            raise ValueError(f'{dataset} 목적별 OD의 기준연도, 지역 또는 목적이 올바르지 않습니다.')
        try:
            qty = None if local and row['trvl_qty'] is None else Decimal(str(row['trvl_qty']))
            if qty is not None and (not qty.is_finite() or qty < 0 or qty >= 10**14
                                    or qty.quantize(Decimal('0.000001')) != qty):
                raise InvalidOperation
        except InvalidOperation:
            raise ValueError(f'{dataset} 목적별 OD의 통행량이 올바르지 않습니다.') from None
        key = key_for(row)
        if key in incoming[year]:
            raise ValueError(f'{dataset} 목적별 OD의 기준연도·지역·목적 키가 중복됩니다.')
        incoming[year][key] = qty
    if not incoming:
        raise ValueError(f'{dataset} 목적별 OD 수집본이 비어 있습니다.')
    if not baseline or not 0 < sum(pq.read_metadata(p).num_rows for p in baseline) <= 3_000_000:
        raise ValueError(f'{dataset} 목적별 OD 기존 이력이 없거나 병합 상한을 초과했습니다.')
    schema = pq.read_schema(baseline[0])

    years = set()
    for source in baseline:
        for batch in pq.ParquetFile(source).iter_batches(columns=['stdr_yr'], batch_size=16_384):
            years.update(batch.column(0).to_pylist())
    if not years or any(not re.fullmatch(r'[0-9]{4}', str(year)) for year in years):
        raise ValueError(f'{dataset} 목적별 OD 기존 기준연도를 확인할 수 없습니다.')
    latest = max(years)
    templates = {}
    corrections = {}
    for year in sorted((years & incoming.keys()) | {latest}):
        known = set()
        for source in baseline:
            partition = pq.read_table(source, filters=[('stdr_yr', '=', year)])
            for row in partition.to_pylist():
                key = key_for(row)
                if key in known:
                    raise ValueError(f'{dataset} 목적별 OD 기존 자료의 분석 키가 중복됩니다.')
                known.add(key)
                if year == latest:
                    templates[key] = row
                latest_value = incoming.get(year, {}).get(key)
                if latest_value is not None and latest_value != row['trvl_qty']:
                    corrections[(year, key)] = latest_value

    additions = []
    for year, records in sorted(incoming.items()):
        if year > latest and records.keys() == templates.keys():
            additions.extend({**templates[key], 'stdr_yr': year, 'trvl_qty': qty, 'reg_dt': None}
                             for key, qty in records.items())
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
                        update = corrections.get((row['stdr_yr'], key_for(row)))
                        if update is not None:
                            row['trvl_qty'] = update
                    writer.write_table(pa.Table.from_pylist(rows, schema=schema))
                else:
                    writer.write_table(pa.Table.from_batches([batch]).cast(schema))
        if additions:
            writer.write_table(pa.Table.from_pylist(additions, schema=schema))
    return path, changes
