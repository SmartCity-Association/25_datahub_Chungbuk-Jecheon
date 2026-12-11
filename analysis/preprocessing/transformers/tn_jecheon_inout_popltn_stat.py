from __future__ import annotations
import argparse
import os
import re
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any
try:
    from openpyxl import load_workbook
except ImportError as exc:
    raise RuntimeError('제천시 전출입인구현황 .xlsx 적재에는 openpyxl이 필요합니다.') from exc
PROJECT_ROOT = Path(__file__).resolve().parents[1]
SRC_DIR = PROJECT_ROOT / 'src'
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))
from cb.admin_dong_mapping import AdminDongMapper
from cb.customLogger import get_logger
DEFAULT_INPUT_DIR = PROJECT_ROOT / 'input/내부데이터/제천시 전출입인구현황'
DEFAULT_MAPPING_CSV = Path('행정동코드_법정동코드 매핑(말소코드포함).csv')
DEFAULT_TABLE_NAME = 'public.tn_jecheon_inout_popltn_stat'
DEFAULT_BATCH_SIZE = 5000
DEFAULT_CTPV_NM = '충청북도'
DEFAULT_SGG_CD = '43150'
DEFAULT_SGG_NM = '제천시'
SHEET_NAME = '전출입처리현황'
LOGGER = get_logger(Path(__file__).stem, use_file=False)
INSERT_COLUMNS = ['stdr_yr', 'ctpv_nm', 'sgg_cd', 'sgg_nm', 'adstr_dong_cd', 'emd_nm', 'mvin_popltn_cnt', 'mvin_hh_cnt', 'mvin_male_indv_cnt', 'mvin_female_indv_cnt', 'mvout_popltn_cnt', 'mvout_hh_cnt', 'mvout_male_indv_cnt', 'mvout_female_indv_cnt']

@dataclass
class LoadStats:
    source_files: int = 0
    source_rows: int = 0
    insert_rows: int = 0
    skipped_rows: int = 0
    period_total_rows: int = 0
    period_total_fallback_rows: int = 0
    invalid_period_rows: int = 0
    missing_mapping_rows: int = 0
    invalid_numeric_values: int = 0

def blank_to_none(value: Any) -> str | None:
    if value is None:
        return None
    normalized = str(value).strip()
    if not normalized or normalized.lower() in {'nan', 'none', 'null'}:
        return None
    return normalized

def clean_text(value: Any) -> str | None:
    normalized = blank_to_none(value)
    if normalized is None:
        return None
    if re.fullmatch('[0-9]+\\.0+', normalized):
        return normalized.split('.', 1)[0]
    return normalized

def parse_bigint(value: Any) -> tuple[int | None, int]:
    normalized = blank_to_none(value)
    if normalized is None:
        return (None, 0)
    normalized = normalized.replace(',', '')
    try:
        return (int(float(normalized)), 0)
    except ValueError:
        return (None, 1)

def extract_file_year(path: Path) -> str:
    match = re.search('([0-9]{4})년전출입처리현황', path.name)
    if not match:
        raise RuntimeError(f'파일명에서 기준연도를 확인할 수 없습니다: {path.name}')
    return match.group(1)

def discover_input_files(input_dir: Path) -> list[Path]:
    if not input_dir.exists():
        raise FileNotFoundError(f'입력 경로를 찾을 수 없습니다: {input_dir}')
    files = sorted(input_dir.glob('*년전출입처리현황.xlsx'))
    if not files:
        raise FileNotFoundError(f'전출입처리현황 엑셀 파일을 찾을 수 없습니다: {input_dir}')
    return files

def map_admin_dong_code(src_adm_cd: str | None, emd_nm: str, mapper: AdminDongMapper) -> tuple[str | None, bool]:
    if emd_nm == DEFAULT_SGG_NM:
        return (f'{DEFAULT_SGG_CD}00000', False)
    if src_adm_cd is None or not re.fullmatch('[0-9]{3}', src_adm_cd):
        return (None, True)
    adstr_dong_cd = f'{DEFAULT_SGG_CD}{src_adm_cd}00'
    if adstr_dong_cd not in mapper.mappings_by_admin_code:
        return (None, True)
    return (adstr_dong_cd, False)

def transform_excel(path: Path, mapper: AdminDongMapper) -> tuple[list[dict[str, object]], LoadStats]:
    file_year = extract_file_year(path)
    wb = load_workbook(path, data_only=True, read_only=True)
    if SHEET_NAME not in wb.sheetnames:
        raise RuntimeError(f'시트를 찾을 수 없습니다: {path.name} / {SHEET_NAME}')
    ws = wb[SHEET_NAME]
    stats = LoadStats(source_files=1)
    rows: list[dict[str, object]] = []
    current_period_raw: str | None = None
    try:
        source_rows = list(ws.iter_rows(min_row=9, values_only=True))
        has_annual_period = any((clean_text(row[1] if len(row) > 1 else None) == file_year for row in source_rows))
        selected_period_raw = file_year if has_annual_period else '[기간합계]'
        for row in source_rows:
            period_raw = clean_text(row[1] if len(row) > 1 else None)
            emd_nm = clean_text(row[2] if len(row) > 2 else None)
            src_adm_cd = clean_text(row[3] if len(row) > 3 else None)
            if period_raw is not None:
                current_period_raw = period_raw
            if emd_nm is None:
                continue
            stats.source_rows += 1
            if current_period_raw != selected_period_raw:
                stats.skipped_rows += 1
                if current_period_raw == '[기간합계]':
                    stats.period_total_rows += 1
                else:
                    stats.invalid_period_rows += 1
                continue
            if not has_annual_period:
                stats.period_total_fallback_rows += 1
            adstr_dong_cd, missing_mapping = map_admin_dong_code(src_adm_cd, emd_nm, mapper)
            stats.missing_mapping_rows += int(missing_mapping)
            numeric_values = []
            invalid_numeric_count = 0
            for value in row[4:12]:
                parsed, invalid_count = parse_bigint(value)
                numeric_values.append(parsed)
                invalid_numeric_count += invalid_count
            stats.invalid_numeric_values += invalid_numeric_count
            rows.append({'stdr_yr': file_year, 'ctpv_nm': DEFAULT_CTPV_NM, 'sgg_cd': DEFAULT_SGG_CD, 'sgg_nm': DEFAULT_SGG_NM, 'adstr_dong_cd': adstr_dong_cd, 'emd_nm': emd_nm, 'mvin_popltn_cnt': numeric_values[0], 'mvin_hh_cnt': numeric_values[1], 'mvin_male_indv_cnt': numeric_values[2], 'mvin_female_indv_cnt': numeric_values[3], 'mvout_popltn_cnt': numeric_values[4], 'mvout_hh_cnt': numeric_values[5], 'mvout_male_indv_cnt': numeric_values[6], 'mvout_female_indv_cnt': numeric_values[7]})
    finally:
        wb.close()
    return (rows, stats)

def add_stats(target: LoadStats, source: LoadStats) -> None:
    target.source_files += source.source_files
    target.source_rows += source.source_rows
    target.skipped_rows += source.skipped_rows
    target.period_total_rows += source.period_total_rows
    target.period_total_fallback_rows += source.period_total_fallback_rows
    target.invalid_period_rows += source.invalid_period_rows
    target.missing_mapping_rows += source.missing_mapping_rows
    target.invalid_numeric_values += source.invalid_numeric_values

def flush_batch(channel, table_name: str, batch: list[dict[str, object]]) -> int:
    count = channel.write_rows(table_name, INSERT_COLUMNS, batch, source_srid=None)
    return count

def process_data(input_files: list[Path], table_name: str, output, batch_size: int, dry_run: bool, truncate: bool, mapper: AdminDongMapper) -> LoadStats:
    stats = LoadStats()
    batch: list[dict[str, object]] = []
    channel = None if output is None else output.channel()
    try:
        if channel is not None and truncate:
            LOGGER.info(f'테이블 비우기 시작: {table_name}')
            LOGGER.info(f'테이블 비우기 완료: {table_name}')
        for file_no, path in enumerate(input_files, start=1):
            LOGGER.info(f'파일 처리 시작 ({file_no}/{len(input_files)}): {path}')
            records, file_stats = transform_excel(path, mapper)
            add_stats(stats, file_stats)
            if dry_run:
                stats.insert_rows += len(records)
            else:
                batch.extend(records)
                if len(batch) >= batch_size:
                    stats.insert_rows += flush_batch(channel, table_name, batch)
                    LOGGER.info(f'배치 적재 완료: 누적 {stats.insert_rows:,}행')
                    batch.clear()
            LOGGER.info(f'파일 처리 완료: {path.name} / 변환 {len(records):,}행')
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
