"""Append verified new-period apartment transactions, without replacing history."""

from collections import Counter
from decimal import Decimal
from pathlib import Path
import re

from . import api_collection as api


TABLE = 'tn_apt_actl_deal_stat'
REFERENCE = Path(__file__).resolve().parents[1] / 'preprocessing' / 'reference'
TRADE = ('stdg_dong_cd', 'cntrt_ymd', 'apt_danji_seq_no', 'flr_no', 'exclu_use_ar', 'deal_amt')
MAX_HISTORY = 2_000_000


def merge(baseline, entities, work):
    import pyarrow as pa
    import pyarrow.parquet as pq
    from preprocessing.transformers import tn_apt_actl_deal_stat as apartment

    if not baseline or not 0 < sum(pq.read_metadata(path).num_rows for path in baseline) <= MAX_HISTORY:
        raise ValueError('11 기존 실거래 이력이 없거나 분석 병합 상한을 초과했습니다.')
    schema = pq.read_schema(baseline[0])
    if set(schema.names) != {*apartment.INSERT_COLUMNS, 'reg_dt'}:
        raise ValueError('11 기존 실거래 입력의 컬럼이 병합 계약과 다릅니다.')
    mapper = apartment.AdminDongMapper.from_csv(REFERENCE / '행정동코드_법정동코드 매핑.csv', sido_name='충청북도')
    incoming = []
    for entity in entities:
        raw = {key: api.value(entity, key) for key in entity}
        sigungu = str(raw.get('sggCd') or '')
        if not re.fullmatch(r'[0-9]{5}', sigungu):
            raise ValueError('11 아파트 실거래 응답의 시군구코드가 올바르지 않습니다.')
        if not sigungu.startswith('43'):
            continue
        row, _ = apartment.transform_row(raw, Path('.'), mapper, ambiguous_policy='first')
        if row is None or not row['apt_danji_seq_no']:
            raise ValueError('11 아파트 실거래 행정동 또는 거래 식별 항목을 확인할 수 없습니다.')
        row['exclu_use_ar'] = Decimal(row['exclu_use_ar'])
        if not row['exclu_use_ar'].is_finite() or row['exclu_use_ar'] <= 0 or row['deal_amt'] <= 0:
            raise ValueError('11 아파트 실거래 면적 또는 거래금액이 올바르지 않습니다.')
        incoming.append({**row, 'reg_dt': None})
    if not incoming:
        raise ValueError('11 충북 아파트 실거래 응답에 분석 대상 행이 없습니다.')

    def identity(row):
        return tuple(row[k] for k in TRADE)

    incoming_counts = Counter(map(identity, incoming))
    latest = ''
    for path in baseline:
        for batch in pq.ParquetFile(path).iter_batches(columns=list(TRADE), batch_size=16_384):
            for row in batch.to_pylist():
                ym = (row['cntrt_ymd'] or '')[:6]
                if not re.fullmatch(r'[0-9]{4}(?:0[1-9]|1[0-2])', ym):
                    raise ValueError('11 기존 실거래 이력에서 계약연월을 확인할 수 없습니다.')
                latest = max(latest, ym)
                key = identity(row)
                if incoming_counts.get(key, 0):
                    incoming_counts[key] -= 1

    # Without a persistent transaction key in the historical table, unmatched
    # old records cannot be distinguished from corrections or duplicate trades.
    additions = [row for row in incoming if row['cntrt_ymd'][:6] > latest]
    changes = {'new': len(additions), 'corrected': 0,
               'unmatched_history': sum(n for k, n in incoming_counts.items() if k[1][:6] <= latest)}
    if not additions:
        return None, changes
    path = work / (TABLE + '.parquet')
    with pq.ParquetWriter(path, schema, compression='zstd') as writer:
        for source in baseline:
            for batch in pq.ParquetFile(source).iter_batches(batch_size=16_384):
                writer.write_table(pa.Table.from_batches([batch]).cast(schema))
        writer.write_table(pa.Table.from_pylist(additions, schema=schema))
    return path, changes
