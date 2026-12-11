"""Overlay File ETL land characteristics by parcel without replacing the census."""

from contextlib import closing
from datetime import datetime, timedelta, timezone
from decimal import Decimal, InvalidOperation
import json
import re
import sqlite3

from . import api_collection as api


TABLE = 'tn_lnd_chrctr_stat'
DATASETS = ('31', '31_yeongdong', '31_eumseong', '31_jecheon', '31_goesan', '31_okcheon',
            '31_jincheon', '31_boeun', '31_danyang', '31_sangdang', '31_cheongwon',
            '31_heungdeok', '31_seowon', '31_jeungpyeong')
CORE = ('lnd_area', 'use_rgn_nm_1', 'lnd_use_stts_nm')
REFERENCE = ('stdr_yr', 'stdr_mm', 'data_stdr_dt')
ALIASES = dict(pnu='parcel_id', stdg_dong_cd='legal_code', stdg_dong_nm='legal_name', fig_id='shape_id',
               lnd_area='land_area_sqm', use_rgn_nm_1='zoning_name_1', lnd_use_stts_nm='land_use_name',
               stdr_yr='reference_year', stdr_mm='reference_month', data_stdr_dt='reference_date')
BASE = ('pnu', 'sgg_cd', 'stdg_dong_cd', *CORE, *REFERENCE)
KST = timezone(timedelta(hours=9))
BATCH = 16384


def normalize(entity):
    def value(name):
        return api.value(entity, name if name in entity else ALIASES.get(name, name))

    pnu, legal = str(value('pnu')), str(value('stdg_dong_cd'))
    if not re.fullmatch(r'43[0-9]{17}', pnu) or pnu[:10] != legal or value('sgg_cd') not in (None, pnu[:5]):
        raise ValueError('31 토지특성의 PNU와 지역코드가 올바르지 않습니다.')
    row = {name: str(v).strip() for name in (*CORE[1:], *REFERENCE, 'fig_id', 'sgg_nm', 'stdg_dong_nm')
           if (v := value(name)) is not None and str(v).strip()}
    if (amount := value('lnd_area')) is not None:
        try:
            area = Decimal(str(amount))
            if not area.is_finite() or area < 0 or area >= 10**15 or area != area.quantize(Decimal('0.001')):
                raise InvalidOperation
        except InvalidOperation:
            raise ValueError('31 토지특성의 필지 면적을 기존 정밀도로 저장할 수 없습니다.') from None
        row['lnd_area'] = str(area.quantize(Decimal('0.001')))
    year, month = row.get('stdr_yr'), row.get('stdr_mm')
    if not (year and month and re.fullmatch(r'[0-9]{4}', year) and re.fullmatch(r'0?[1-9]|1[0-2]', month)):
        row.pop('stdr_yr', None)
        row.pop('stdr_mm', None)
    else:
        row['stdr_mm'] = month.zfill(2)
    if 'data_stdr_dt' in row:
        t = datetime.fromisoformat(row['data_stdr_dt'])
        if t.tzinfo is not None:
            t = t.astimezone(KST).replace(tzinfo=None)
        row['data_stdr_dt'] = t.isoformat()
    return {**row, 'pnu': pnu, 'sgg_cd': pnu[:5], 'stdg_dong_cd': legal}


def typed(body):
    row = json.loads(body)
    if 'lnd_area' in row:
        row['lnd_area'] = Decimal(row['lnd_area'])
    if 'data_stdr_dt' in row:
        row['data_stdr_dt'] = datetime.fromisoformat(row['data_stdr_dt'])
    return row


def older(candidate, old):
    def period(row):
        return row['stdr_yr'] + row['stdr_mm'] if row.get('stdr_yr') and row.get('stdr_mm') else ''

    left, right = period(candidate), period(old)
    if left and right and left != right:
        return left < right
    incoming, existing = candidate.get('data_stdr_dt'), old.get('data_stdr_dt')
    return bool(incoming and existing and incoming < existing)


def lookup(db, ids, *, edits=False):
    table = 'edits' if edits else 'incoming'
    result = {}
    for start in range(0, len(ids), 800):
        chunk = ids[start:start + 800]
        marks = ','.join('?' for _ in chunk)
        blocked = '' if edits else 'AND conflict=0'
        result.update(db.execute(f'SELECT pnu, body FROM {table} WHERE pnu IN ({marks}) {blocked}', chunk))
    return result


def merge(baseline, sources, work):
    import pyarrow as pa
    import pyarrow.dataset as ds
    import pyarrow.parquet as pq

    if not baseline:
        raise ValueError('31 기존 토지특성 입력이 없습니다.')
    schema = pq.read_schema(baseline[0])
    if not set(BASE) <= set(schema.names):
        raise ValueError('31 기존 토지특성 분석 컬럼이 일치하지 않습니다.')
    stage = work / 'land_overlay.sqlite3'
    with closing(sqlite3.connect(stage)) as db, db:
        db.execute('CREATE TABLE incoming (pnu TEXT PRIMARY KEY, body TEXT, rank INTEGER, conflict INTEGER,'
                   ' hits INTEGER DEFAULT 0, usable INTEGER) WITHOUT ROWID')
        db.execute('CREATE TABLE edits (pnu TEXT PRIMARY KEY, body TEXT) WITHOUT ROWID')
        statement = '''
            INSERT INTO incoming(pnu,body,rank,conflict,usable) VALUES (?,?,?,0,?)
            ON CONFLICT(pnu) DO UPDATE SET
                conflict=CASE WHEN excluded.rank=incoming.rank THEN incoming.conflict OR excluded.body<>incoming.body ELSE 0 END,
                body=excluded.body, rank=excluded.rank, usable=excluded.usable
        '''
        regions = set()
        for rank, entities in enumerate(sources):
            def stage_rows():
                for entity in entities:
                    row = normalize(entity)
                    regions.add(row['sgg_cd'])
                    yield row['pnu'], api.json_line(row), rank, int('lnd_area' in row)
            db.executemany(statement, stage_rows())
        if not regions:
            raise ValueError('31 토지특성 수집본이 비어 있습니다.')
        source = ds.dataset([str(p) for p in baseline], format='parquet')
        stale = 0
        for batch in source.to_batches(columns=list(BASE), batch_size=BATCH):
            rows = batch.to_pylist()
            patches = lookup(db, [r['pnu'] for r in rows if r['pnu'] and r['pnu'][:5] in regions])
            seen, updates = [], []
            for old in rows:
                body = patches.get(old['pnu'])
                if body is None:
                    continue
                seen.append((old['pnu'],))
                candidate = typed(body)
                if older(candidate, old):
                    stale += 1
                    continue
                changed = {k: v for k, v in candidate.items() if k in CORE and v != old[k]}
                if changed:
                    values = json.loads(body)
                    patch = {k: values[k] for k in (*changed, *REFERENCE) if k in values}
                    updates.append((old['pnu'], api.json_line(patch)))
            db.executemany('UPDATE incoming SET hits=hits+1 WHERE pnu=?', seen)
            db.executemany('INSERT OR REPLACE INTO edits VALUES (?,?)', updates)
        db.execute('DELETE FROM edits WHERE pnu IN (SELECT pnu FROM incoming WHERE hits>1)')
        predicate = 'hits=0 AND conflict=0 AND usable=1'
        counts = {'new': db.execute(f'SELECT count(*) FROM incoming WHERE {predicate}').fetchone()[0],
                  'corrected': db.execute('SELECT count(*) FROM edits').fetchone()[0],
                  'ambiguous_keys': db.execute('SELECT count(*) FROM incoming WHERE conflict=1 OR hits>1').fetchone()[0],
                  'older': stale}
        if not (counts['new'] or counts['corrected']):
            return None, counts
        target = work / (TABLE + '.parquet')
        with pq.ParquetWriter(target, schema, compression='zstd') as writer:
            for path in baseline:
                for batch in pq.ParquetFile(path).iter_batches(batch_size=BATCH):
                    if not counts['corrected']:
                        writer.write_batch(batch)
                        continue
                    idx = batch.schema.get_field_index('pnu')
                    updates = lookup(db, batch.column(idx).to_pylist(), edits=True)
                    if not updates:
                        writer.write_batch(batch)
                        continue
                    records = [r | typed(updates[r['pnu']]) if r['pnu'] in updates else r for r in batch.to_pylist()]
                    writer.write_table(pa.Table.from_pylist(records, schema=schema))
            pending = db.execute(f'SELECT body FROM incoming WHERE {predicate} ORDER BY pnu')
            while rows := pending.fetchmany(BATCH):
                writer.write_table(pa.Table.from_pylist([typed(body) for body, in rows], schema=schema))
        return target, counts
