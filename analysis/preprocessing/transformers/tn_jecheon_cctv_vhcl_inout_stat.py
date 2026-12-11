from __future__ import annotations
import argparse
import os
import re
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any
import pandas as pd
PROJECT_ROOT = Path(__file__).resolve().parents[1]
SRC_DIR = PROJECT_ROOT / 'src'
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))
from cb.customLogger import get_logger
DEFAULT_INPUT_DIR = Path('output/자동차 유출입 데이터_제천시')
DEFAULT_VISIT_XLSX = DEFAULT_INPUT_DIR / 'CCTV별 방문 차량_260323.xlsx'
DEFAULT_CCTV_XLSX = DEFAULT_INPUT_DIR / '제천시 CCTV 목록(최종).xlsx'
DEFAULT_TABLE_NAME = 'public.tn_jecheon_cctv_vhcl_inout_stat'
DEFAULT_BATCH_SIZE = 5000
VISIT_SHEET_NAME = 'CCTV별 방문 차량'
CCTV_SHEET_NAME = 'Sheet1'
LOGGER = get_logger(Path(__file__).stem, use_file=False)
INSERT_COLUMNS = ['stdr_ymd', 'cctv_nm', 'se_nm', 'vst_vhcl_cnt']

@dataclass
class LoadStats:
    source_rows: int = 0
    source_cctv_count: int = 0
    insert_rows: int = 0
    skipped_rows: int = 0
    missing_cctv_mapping_rows: int = 0
    invalid_date_values: int = 0
    invalid_numeric_values: int = 0

def blank_to_none(value: Any) -> str | None:
    if value is None or pd.isna(value):
        return None
    normalized = str(value).strip()
    if not normalized or normalized.lower() in {'nan', 'none', 'null', '<na>'}:
        return None
    return normalized

def normalize_cctv_nm(value: Any) -> str | None:
    normalized = blank_to_none(value)
    if normalized is None:
        return None
    return re.sub('\\s+', ' ', normalized)

def parse_yyyymmdd(value: Any) -> tuple[str | None, int]:
    normalized = blank_to_none(value)
    if normalized is None:
        return (None, 1)
    if re.fullmatch('[0-9]{8}', normalized):
        return (normalized, 0)
    parsed = pd.to_datetime(normalized, errors='coerce')
    if pd.isna(parsed):
        return (None, 1)
    return (parsed.strftime('%Y%m%d'), 0)

def parse_bigint(value: Any) -> tuple[int | None, int]:
    normalized = blank_to_none(value)
    if normalized is None:
        return (None, 0)
    normalized = normalized.replace(',', '')
    try:
        return (int(float(normalized)), 0)
    except ValueError:
        return (None, 1)

def read_cctv_mapping(cctv_xlsx: Path) -> dict[str, str | None]:
    if not cctv_xlsx.exists():
        raise FileNotFoundError(f'CCTV 목록 파일을 찾을 수 없습니다: {cctv_xlsx}')
    df = pd.read_excel(cctv_xlsx, sheet_name=CCTV_SHEET_NAME, dtype=object)
    if 'CCTV 명' not in df.columns or 'POI' not in df.columns:
        raise RuntimeError(f'CCTV 목록 파일에 필요한 컬럼이 없습니다: {cctv_xlsx}')
    mapping: dict[str, str | None] = {}
    for _, row in df.iterrows():
        cctv_nm = normalize_cctv_nm(row.get('CCTV 명'))
        if cctv_nm is None:
            continue
        mapping[cctv_nm] = blank_to_none(row.get('POI'))
    return mapping

def transform_visit_data(visit_xlsx: Path, cctv_mapping: dict[str, str | None]) -> tuple[list[dict[str, object]], LoadStats]:
    if not visit_xlsx.exists():
        raise FileNotFoundError(f'방문 차량 파일을 찾을 수 없습니다: {visit_xlsx}')
    df = pd.read_excel(visit_xlsx, sheet_name=VISIT_SHEET_NAME, header=2, dtype=object)
    if '날짜/시간' not in df.columns:
        raise RuntimeError(f'방문 차량 파일에 날짜/시간 컬럼이 없습니다: {visit_xlsx}')
    cctv_columns = [column for column in df.columns if normalize_cctv_nm(column) is not None and normalize_cctv_nm(column) != '날짜/시간']
    stats = LoadStats(source_rows=len(df), source_cctv_count=len(cctv_columns))
    records: list[dict[str, object]] = []
    for _, row in df.iterrows():
        stdr_ymd, invalid_date_count = parse_yyyymmdd(row.get('날짜/시간'))
        stats.invalid_date_values += invalid_date_count
        if stdr_ymd is None:
            stats.skipped_rows += len(cctv_columns)
            continue
        for column in cctv_columns:
            cctv_nm = normalize_cctv_nm(column)
            if cctv_nm is None:
                stats.skipped_rows += 1
                continue
            vst_vhcl_cnt, invalid_numeric_count = parse_bigint(row.get(column))
            stats.invalid_numeric_values += invalid_numeric_count
            if cctv_nm not in cctv_mapping:
                stats.missing_cctv_mapping_rows += 1
            records.append({'stdr_ymd': stdr_ymd, 'cctv_nm': cctv_nm, 'se_nm': cctv_mapping.get(cctv_nm), 'vst_vhcl_cnt': vst_vhcl_cnt})
    return (records, stats)

def flush_batch(channel, table_name: str, batch: list[dict[str, object]]) -> int:
    count = channel.write_rows(table_name, INSERT_COLUMNS, batch, source_srid=None)
    return count

def process_data(visit_xlsx: Path, cctv_xlsx: Path, table_name: str, output, batch_size: int, dry_run: bool, truncate: bool) -> LoadStats:
    LOGGER.info(f'CCTV 목록 파일 읽기: {cctv_xlsx}')
    cctv_mapping = read_cctv_mapping(cctv_xlsx)
    LOGGER.info(f'CCTV 목록 {len(cctv_mapping):,}건을 읽었습니다.')
    LOGGER.info(f'방문 차량 파일 읽기: {visit_xlsx}')
    records, stats = transform_visit_data(visit_xlsx, cctv_mapping)
    if dry_run:
        stats.insert_rows = len(records)
        return stats
    channel = output.channel()
    try:
        if truncate:
            LOGGER.info(f'테이블 비우기 시작: {table_name}')
            LOGGER.info(f'테이블 비우기 완료: {table_name}')
        for start_idx in range(0, len(records), batch_size):
            batch = records[start_idx:start_idx + batch_size]
            stats.insert_rows += flush_batch(channel, table_name, batch)
            LOGGER.info(f'배치 적재 완료: 누적 {stats.insert_rows:,}행')
    except Exception:
        if output is not None and (not output.closed):
            pass
        LOGGER.exception('적재 중 오류가 발생하여 트랜잭션을 롤백했습니다.')
        raise
    finally:
        channel.close()
    return stats
