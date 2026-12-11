from __future__ import annotations
import argparse
import csv
import os
from pathlib import Path
DEFAULT_INPUT_CSV = Path('output/postprocessed/전입전출인구/충청북도 전입 전출 인구.csv')
DEFAULT_TABLE_NAME = 'public.tn_inout_popltn_stat'
DEFAULT_BATCH_SIZE = 5000
INSERT_COLUMNS = ['sgg_cd', 'ctpv_nm', 'sgg_nm', 'stdr_yr', 'gndr', 'inout_se_nm', 'inout_popltn_cnt']

def blank_to_none(value: str | None) -> str | None:
    normalized = str(value or '').strip()
    return normalized or None

def parse_gender(value: str | None) -> str | None:
    normalized = blank_to_none(value)
    if normalized == '남자':
        return 'M'
    if normalized == '여자':
        return 'F'
    if normalized == '계':
        return 'T'
    return None

def parse_bigint(value: str | None) -> int | None:
    normalized = str(value or '').replace(',', '').strip()
    if not normalized or normalized in {'-', '.'}:
        return None
    try:
        return int(normalized)
    except ValueError:
        return None

def transform_row(row: dict[str, str]) -> dict[str, object] | None:
    sgg_cd = str(row.get('C1', '')).strip().zfill(5)
    stdr_yr = str(row.get('PRD_DE', '')).strip()
    gndr = parse_gender(row.get('C2_NM'))
    inout_se_nm = blank_to_none(row.get('ITM_NM'))
    if len(sgg_cd) != 5 or len(stdr_yr) != 4 or gndr is None or (not inout_se_nm):
        return None
    return {'sgg_cd': sgg_cd, 'ctpv_nm': blank_to_none(row.get('시도')), 'sgg_nm': blank_to_none(row.get('시군구')), 'stdr_yr': stdr_yr, 'gndr': gndr, 'inout_se_nm': inout_se_nm, 'inout_popltn_cnt': parse_bigint(row.get('DT'))}

def flush_batch(channel, table_name: str, batch: list[dict[str, object]]) -> int:
    count = channel.write_rows(table_name, INSERT_COLUMNS, batch, source_srid=None)
    return count

def process_data(input_csv_path: Path, table_name: str, output, batch_size: int, dry_run: bool) -> tuple[int, int, int]:
    total_rows = 0
    loaded_rows = 0
    skipped_rows = 0
    batch: list[dict[str, object]] = []
    channel = None if output is None else output.channel()
    try:
        with input_csv_path.open('r', encoding='utf-8-sig', newline='') as source:
            reader = csv.DictReader(source)
            for row in reader:
                total_rows += 1
                transformed = transform_row(row)
                if transformed is None:
                    skipped_rows += 1
                    continue
                if dry_run:
                    loaded_rows += 1
                    continue
                batch.append(transformed)
                if len(batch) >= batch_size:
                    loaded_rows += flush_batch(channel, table_name, batch)
                    batch.clear()
        if not dry_run and batch:
            loaded_rows += flush_batch(channel, table_name, batch)
    except Exception:
        if output is not None:
            pass
        raise
    finally:
        if channel is not None:
            channel.close()
    return (total_rows, loaded_rows, skipped_rows)
