from __future__ import annotations
import argparse
import csv
import os
import re
import sys
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Any
PROJECT_ROOT = Path(__file__).resolve().parents[1]
SRC_DIR = PROJECT_ROOT / 'src'
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))
from cb.customLogger import get_logger
DEFAULT_INPUT_CSV = Path('행정동코드_법정동코드 매핑(말소코드포함).csv')
DEFAULT_TABLE_NAME = 'public.tn_adstr_stdg_dong_map'
DEFAULT_BATCH_SIZE = 5000
LOGGER = get_logger(Path(__file__).stem, use_file=False)
INSERT_COLUMNS = ['adstr_dong_cd', 'ctpv_nm', 'sgg_nm', 'emd_nm', 'stdg_dong_cd', 'dong_ri_nm', 'crt_ymd', 'crt_dt', 'del_ymd', 'del_dt', 'use_yn']

@dataclass
class LoadStats:
    source_rows: int = 0
    insert_rows: int = 0
    skipped_rows: int = 0
    invalid_code_rows: int = 0
    invalid_date_values: int = 0

def blank_to_none(value: Any) -> str | None:
    normalized = str(value or '').strip()
    if not normalized or normalized.lower() in {'nan', 'none', 'null'}:
        return None
    return normalized

def normalize_code(value: Any, width: int) -> str | None:
    normalized = blank_to_none(value)
    if normalized is None:
        return None
    if re.fullmatch('[0-9]+\\.0+', normalized):
        normalized = normalized.split('.', 1)[0]
    normalized = normalized.replace(' ', '')
    if normalized.isdigit():
        normalized = normalized.zfill(width)
    return normalized

def parse_ymd(value: Any) -> tuple[str | None, date | None, int]:
    normalized = blank_to_none(value)
    if normalized is None:
        return (None, None, 0)
    normalized = re.sub('\\D', '', normalized)
    if not re.fullmatch('[0-9]{8}', normalized):
        return (normalized or None, None, 1)
    try:
        parsed = date(int(normalized[:4]), int(normalized[4:6]), int(normalized[6:8]))
    except ValueError:
        return (normalized, None, 1)
    return (normalized, parsed, 0)

def transform_row(row: dict[str, str]) -> tuple[dict[str, object] | None, LoadStats]:
    stats = LoadStats(source_rows=1)
    adstr_dong_cd = normalize_code(row.get('행정동코드'), 10)
    stdg_dong_cd = normalize_code(row.get('법정동코드'), 10)
    ctpv_nm = blank_to_none(row.get('시도명'))
    crt_ymd, crt_dt, invalid_crt_date = parse_ymd(row.get('생성일자'))
    del_ymd, del_dt, invalid_del_date = parse_ymd(row.get('말소일자'))
    stats.invalid_date_values += invalid_crt_date + invalid_del_date
    if adstr_dong_cd is None or stdg_dong_cd is None or ctpv_nm is None or (crt_ymd is None) or (crt_dt is None) or (not re.fullmatch('[0-9]{10}', adstr_dong_cd)) or (not re.fullmatch('[0-9]{10}', stdg_dong_cd)):
        stats.skipped_rows += 1
        stats.invalid_code_rows += 1
        return (None, stats)
    if del_ymd is not None and del_dt is None:
        stats.skipped_rows += 1
        return (None, stats)
    return ({'adstr_dong_cd': adstr_dong_cd, 'ctpv_nm': ctpv_nm, 'sgg_nm': blank_to_none(row.get('시군구명')), 'emd_nm': blank_to_none(row.get('읍면동명')), 'stdg_dong_cd': stdg_dong_cd, 'dong_ri_nm': blank_to_none(row.get('동리명')), 'crt_ymd': crt_ymd, 'crt_dt': crt_dt, 'del_ymd': del_ymd, 'del_dt': del_dt, 'use_yn': 'N' if del_ymd else 'Y'}, stats)

def add_stats(target: LoadStats, source: LoadStats) -> None:
    target.source_rows += source.source_rows
    target.skipped_rows += source.skipped_rows
    target.invalid_code_rows += source.invalid_code_rows
    target.invalid_date_values += source.invalid_date_values

def flush_batch(channel, table_name: str, batch: list[dict[str, object]]) -> int:
    count = channel.write_rows(table_name, INSERT_COLUMNS, batch, source_srid=None)
    return count

def process_data(input_csv: Path, table_name: str, output, batch_size: int, dry_run: bool, truncate: bool) -> LoadStats:
    if not input_csv.exists():
        raise FileNotFoundError(f'입력 CSV 파일을 찾을 수 없습니다: {input_csv}')
    stats = LoadStats()
    batch: list[dict[str, object]] = []
    channel = None if output is None else output.channel()
    try:
        if channel is not None and truncate:
            LOGGER.info(f'테이블 비우기 시작: {table_name}')
            LOGGER.info(f'테이블 비우기 완료: {table_name}')
        with input_csv.open('r', encoding='utf-8-sig', newline='') as source:
            reader = csv.DictReader(source)
            for row in reader:
                transformed, row_stats = transform_row(row)
                add_stats(stats, row_stats)
                if transformed is None:
                    continue
                if dry_run:
                    stats.insert_rows += 1
                    continue
                batch.append(transformed)
                if len(batch) >= batch_size:
                    stats.insert_rows += flush_batch(channel, table_name, batch)
                    LOGGER.info(f'배치 적재 완료: 누적 {stats.insert_rows:,}행')
                    batch.clear()
        if not dry_run and batch:
            stats.insert_rows += flush_batch(channel, table_name, batch)
            LOGGER.info(f'마지막 배치 적재 완료: 누적 {stats.insert_rows:,}행')
    except Exception:
        if output is not None and (not output.closed):
            pass
        LOGGER.exception('적재 중 오류가 발생하여 트랜잭션을 롤백했습니다.')
        raise
    finally:
        if channel is not None:
            channel.close()
    return stats
