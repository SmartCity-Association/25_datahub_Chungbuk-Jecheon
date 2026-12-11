"""Overlay the outbound Chungbuk series from a complete transport OD receipt."""

from collections import defaultdict
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
import re

from . import api_collection as api


TABLE = 'tn_trnsport_mns_od_stat'
MODES = {
    'walk_bicycle_trips': '도보/자전거', 'car_trips': '승용차', 'bus_trips': '버스',
    'rail_trips': '일반/고속철도', 'urban_rail_trips': '도시철도', 'taxi_trips': '택시',
    'other_trips': '기타', 'car_taxi_trips': '승용차/택시', 'other_total_trips': '기타합계',
}
BASE = ('stdr_yr', 'dptr_ctpv_nm', 'dptr_sgg_nm', 'dptr_adstr_dong_nm',
        'arvl_ctpv_nm', 'arvl_sgg_nm', 'arvl_adstr_dong_nm', 'trnsport_mns_nm', 'trvl_qty')


def scoped_entities(receipts):
    owners = {}
    for scope, entities in receipts:
        for row in entities:
            group = api.value(row, 'reference_year'), api.value(row, 'origin_zone_code')
            if group[1] is None or owners.setdefault(group, scope) == scope:
                yield row


def route(province, district, dong):
    name = ''.join(str(district or '').split())
    name = re.sub(r'^.+시(?=.+구$)', '', name)
    return str(province or ''), name, ''.join(str(dong or '').split())


def merge(baseline, entities, work):
    import pyarrow as pa
    import pyarrow.parquet as pq

    if not baseline:
        raise ValueError('09 기존 수단별 OD 이력이 없습니다.')
    source = defaultdict(dict)
    duplicates = set()
    for entity in entities:
        def get(field):
            return api.value(entity, field)
        if get('origin_province') != '충청북도':
            continue
        year = str(get('reference_year'))
        origin = route(*(get('origin_' + key) for key in ('province', 'district', 'neighborhood')))
        dest = route(*(get('destination_' + key) for key in ('province', 'district', 'neighborhood')))
        if not re.fullmatch(r'[0-9]{4}', year) or not origin[2] or not dest[0]:
            raise ValueError('09 수단별 OD의 연도 또는 출발·도착 지역이 올바르지 않습니다.')
        key = origin, dest
        if key in source[year]:
            duplicates.add((year, key))
            continue
        measures = {}
        for field, mode in MODES.items():
            value = get(field)
            if value is None:
                continue
            try:
                amount = Decimal(str(value))
                if not amount.is_finite() or not 0 <= amount < 10**14:
                    raise InvalidOperation
                measures[mode] = amount.quantize(Decimal('0.000001'), rounding=ROUND_HALF_UP)
            except InvalidOperation:
                raise ValueError('09 수단별 OD의 통행량이 올바르지 않습니다.') from None
        source[year][key] = measures
    for year, key in duplicates:
        source[year].pop(key)
    if not any(source.values()):
        return None, {'new': 0, 'corrected': 0, 'matched': 0}

    def identity(row):
        return (route(row['dptr_ctpv_nm'], row['dptr_sgg_nm'], row['dptr_adstr_dong_nm']),
                route(row['arvl_ctpv_nm'], row['arvl_sgg_nm'], row['arvl_adstr_dong_nm']))

    schema = pq.read_schema(baseline[0])
    years = set()
    for file in baseline:
        years.update(pq.read_table(file, columns=['stdr_yr']).column(0).unique().to_pylist())
    if not years:
        raise ValueError('09 기존 수단별 OD 기준연도를 확인할 수 없습니다.')
    latest = max(years)
    fixes = {}
    known = set()
    ambiguous = set()
    for year in years & source.keys():
        for file in baseline:
            for batch in pq.read_table(file, columns=list(BASE), filters=[('stdr_yr', '=', year)]).to_batches():
                for row in batch.to_pylist():
                    key = identity(row)
                    mode = row['trnsport_mns_nm']
                    value = source[year].get(key, {}).get(mode)
                    if value is None:
                        continue
                    match = year, key, mode
                    if match in known:
                        ambiguous.add(match)
                    else:
                        known.add(match)
                    before = row['trvl_qty']
                    if value != before and (before is not None or value):
                        fixes[match] = value
    for key in ambiguous:
        fixes.pop(key, None)
    future = {year for year in source if year > latest and source[year]}
    # The model relies on the prior outbound geography. A newer partial year is not published.
    eligible = set(future)
    if future:
        for file in baseline:
            for row in pq.read_table(file, columns=list(BASE), filters=[('stdr_yr', '=', latest)]).to_pylist():
                if row['dptr_ctpv_nm'] != '충청북도' or row['trnsport_mns_nm'] not in MODES.values():
                    continue
                eligible = {year for year in eligible if row['trnsport_mns_nm'] in source[year].get(identity(row), {})}
                if not eligible:
                    break
    changes = {'new': 0, 'corrected': len(fixes), 'matched': len(known) - len(ambiguous)}
    if not fixes and not eligible:
        return None, changes
    path = work / (TABLE + '.parquet')
    with pq.ParquetWriter(path, schema, compression='zstd') as writer:
        for file in baseline:
            for batch in pq.ParquetFile(file).iter_batches(batch_size=65536):
                rows = batch.to_pylist()
                additions = []
                for row in rows:
                    year = row['stdr_yr']
                    mode = row['trnsport_mns_nm']
                    key = identity(row)
                    if (value := fixes.get((year, key, mode))) is not None:
                        row['trvl_qty'] = value
                    if year == latest:
                        for next_year in sorted(eligible):
                            value = source[next_year].get(key, {}).get(mode)
                            if value is not None:
                                additions.append({**row, 'stdr_yr': next_year, 'trvl_qty': value, 'reg_dt': None})
                writer.write_table(pa.Table.from_pylist(rows, schema=schema))
                if additions:
                    writer.write_table(pa.Table.from_pylist(additions, schema=schema))
                    changes['new'] += len(additions)
    return path, changes
