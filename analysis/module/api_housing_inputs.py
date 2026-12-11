"""Merge ServiceBroker housing permits into the settlement model input."""

from decimal import Decimal, InvalidOperation
from pathlib import Path
import re

from . import api_collection as api


TABLE = 'tn_hs_prms_stat'
REFERENCE = Path(__file__).resolve().parents[1] / 'preprocessing' / 'reference'
UPDATE = ('use_inspt_day_raw', 'use_inspt_ymd', 'use_inspt_dt', 'tot_hhld_cnt')


def merge(baseline, entities, work, *, max_rows):
    import pyarrow as pa
    import pyarrow.parquet as pq
    from preprocessing.transformers import tn_hs_prms_stat as housing

    if not baseline or sum(pq.read_metadata(path).num_rows for path in baseline) > max_rows:
        raise ValueError('20 기존 주택 인허가 입력이 없거나 병합 상한을 초과했습니다.')
    schema = pq.read_schema(baseline[0])
    if set(schema.names) != {*housing.INSERT_COLUMNS, 'reg_dt'}:
        raise ValueError('20 기존 주택 인허가 입력의 컬럼이 병합 계약과 다릅니다.')
    rows = {}
    for path in baseline:
        for row in pq.read_table(path).cast(schema).to_pylist():
            key = row['hs_prms_pk']
            if not key or key in rows:
                raise ValueError('20 기존 주택 인허가 관리 키가 비어 있거나 중복됩니다.')
            rows[key] = row
    if not rows:
        raise ValueError('20 기존 주택 인허가 데이터가 비어 있습니다.')

    mapper = housing.AdminDongMapper.from_csv(
        REFERENCE / '행정동코드_법정동코드 매핑.csv', sido_name='충청북도')
    retired = housing.AdminDongMapper.from_csv(
        REFERENCE / '행정동코드_법정동코드 매핑(말소코드포함).csv', sido_name='충청북도', include_retired=True)
    seen = set()
    new = corrected = 0
    for entity in entities:
        if set(entity) <= {'id', 'type', 'datasetId', '@context'}:
            continue
        raw = {key: api.value(entity, key) for key in entity}
        sigungu = str(raw.get('sigunguCd') or '')
        if not re.fullmatch(r'[0-9]{5}', sigungu):
            raise ValueError('20 시군구코드가 비어 있거나 올바르지 않습니다.')
        if not sigungu.startswith('43'):
            continue
        key = str(raw.get('mgmHsrgstPk') or '').strip()
        if not key or len(key) > 30 or key in seen or not re.fullmatch(r'[0-9]{5}', str(raw.get('bjdongCd') or '')):
            raise ValueError('20 주택 인허가 관리 키 또는 법정동코드가 올바르지 않습니다.')
        seen.add(key)
        count = raw.get('totHhldCnt')
        if type(count) not in (str, int) or not re.fullmatch(r'[0-9]{1,10}', str(count)) or int(count) > 2**31 - 1:
            raise ValueError('20 주택 인허가 세대수가 비어 있거나 올바르지 않습니다.')
        row, _, invalid_dates = housing.transform_row(raw, mapper, retired, ambiguous_policy='first')
        if (invalid_dates or row is None or row['ctpv_nm'] != '충청북도'
                or not re.fullmatch(r'43[0-9]{8}', row['adstr_dong_cd'] or '')):
            raise ValueError('20 주택 인허가 행정동 또는 날짜를 변환할 수 없습니다.')
        previous = rows.get(key)
        if previous is None:
            try:
                area = raw.get('totArea')
                row['tot_ar'] = None if area in (None, '') else Decimal(str(area).replace(',', ''))
                if row['tot_ar'] is not None and not row['tot_ar'].is_finite():
                    raise InvalidOperation
            except InvalidOperation:
                raise ValueError('20 주택 인허가 연면적을 변환할 수 없습니다.') from None
            rows[key] = {**row, 'reg_dt': None}
            new += 1
        else:
            if previous['adstr_dong_cd'] and previous['adstr_dong_cd'] != row['adstr_dong_cd']:
                raise ValueError('20 기존 주택 인허가의 행정동이 달라 분석 반영 전 확인이 필요합니다.')
            # The settlement model reads inspection date and households by administrative dong.
            delta = {column: row[column] for column in UPDATE
                     if row[column] is not None and row[column] != previous[column]}
            if not previous['adstr_dong_cd']:
                delta.update({column: row[column] for column in ('adstr_dong_cd', 'ctpv_nm', 'sgg_nm', 'emd_nm')})
            if delta:
                corrected += 1
                rows[key] = {**previous, **delta}
    if not seen or len(rows) > max_rows:
        raise ValueError('20 충북 주택 인허가 응답이 비어 있거나 병합 상한을 초과했습니다.')
    changes = {'new': new, 'corrected': corrected}
    if not (new or corrected):
        return None, changes
    path = work / (TABLE + '.parquet')
    pq.write_table(pa.Table.from_pylist([rows[key] for key in sorted(rows)], schema=schema), path, compression='zstd')
    return path, changes
