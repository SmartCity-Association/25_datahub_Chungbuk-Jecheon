from __future__ import annotations
import argparse
import csv
import os
from decimal import Decimal, InvalidOperation
from pathlib import Path
DEFAULT_INPUT_CSV = Path('output/postprocessed/조출생률/전국 조출생률.csv')
DEFAULT_TABLE_NAME = 'public.tn_brth_rt_stat'
DEFAULT_BATCH_SIZE = 5000
INSERT_COLUMNS = ['sgg_cd', 'ctpv_nm', 'sgg_nm', 'stdr_yr', 'grp_nm', 'crd_brth_rt']
KEY_COLUMNS = ('sgg_cd', 'stdr_yr', 'grp_nm')
EXCLUDED_RAW_CODES = {'33040'}
RAW_CODE_TO_SGG_CD = {'33041': '43111', '33042': '43112', '33043': '43113', '33044': '43114'}

def blank_to_none(value: str | None) -> str | None:
    value = str(value or '').strip()
    return value or None

def parse_decimal(value: str | None) -> Decimal | None:
    normalized = str(value or '').replace(',', '').strip()
    if not normalized or normalized in {'-', '.'}:
        return None
    try:
        return Decimal(normalized)
    except InvalidOperation:
        return None

def transform_row(row: dict[str, str]) -> dict[str, object] | None:
    raw_code = str(row.get('C1', '')).strip()
    if raw_code in EXCLUDED_RAW_CODES:
        return None
    sgg_cd = RAW_CODE_TO_SGG_CD.get(raw_code, raw_code.zfill(5))
    ctpv_nm = blank_to_none(row.get('시도'))
    sgg_nm = blank_to_none(row.get('시군구'))
    stdr_yr = str(row.get('PRD_DE', '')).strip()
    grp_nm = blank_to_none(row.get('ITM_NM'))
    crd_brth_rt = parse_decimal(row.get('DT'))
    if len(sgg_cd) != 5 or len(stdr_yr) != 4 or (not grp_nm) or (crd_brth_rt is None):
        return None
    return {'sgg_cd': sgg_cd, 'ctpv_nm': ctpv_nm, 'sgg_nm': sgg_nm, 'stdr_yr': stdr_yr, 'grp_nm': grp_nm, 'crd_brth_rt': crd_brth_rt}

def dedupe_batch(batch: list[dict[str, object]]) -> list[dict[str, object]]:
    deduped: dict[tuple[object, ...], dict[str, object]] = {}
    for row in batch:
        key = tuple((row[column] for column in KEY_COLUMNS))
        previous = deduped.get(key)
        if previous is None:
            deduped[key] = row
            continue
        if previous['crd_brth_rt'] is None or row['crd_brth_rt'] is not None:
            deduped[key] = row
    return list(deduped.values())

def flush_batch(channel, table_name: str, batch: list[dict[str, object]]) -> int:
    count = channel.write_rows(table_name, INSERT_COLUMNS, batch, source_srid=None)
    return count

def process_data(input_csv_path: Path, table_name: str, output, batch_size: int, dry_run: bool, truncate: bool) -> tuple[int, int, int]:
    total_rows = loaded_rows = skipped_rows = 0
    batch: list[dict[str, object]] = []
    channel = None if output is None else output.channel()
    try:
        if truncate and channel is not None:
            pass
        with input_csv_path.open('r', encoding='utf-8-sig', newline='') as source:
            for row in csv.DictReader(source):
                total_rows += 1
                transformed = transform_row(row)
                if transformed is None:
                    skipped_rows += 1
                    continue
                batch.append(transformed)
                if len(batch) >= batch_size:
                    if dry_run:
                        loaded_rows += len(dedupe_batch(batch))
                    else:
                        loaded_rows += flush_batch(channel, table_name, batch)
                    batch.clear()
        if batch:
            if dry_run:
                loaded_rows += len(dedupe_batch(batch))
            else:
                loaded_rows += flush_batch(channel, table_name, batch)
    except Exception:
        if output is not None:
            pass
        raise
    finally:
        if channel is not None:
            channel.close()
    return (total_rows, loaded_rows, skipped_rows)
