from __future__ import annotations
import argparse
import csv
import io
import json
import os
import re
import sys
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from pathlib import Path
PROJECT_ROOT = Path(__file__).resolve().parents[1]
SRC_DIR = PROJECT_ROOT / 'src'
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))
from cb.customLogger import get_logger
DEFAULT_INPUT_DIR = Path('output/내국인 50미터 격자 생활인구')
DEFAULT_TABLE_NAME = 'public.tn_native_50m_popltn_stat'
DEFAULT_COPY_CHUNK_SIZE = 100000
DEFAULT_PROGRESS_INTERVAL = 1000000
DEFAULT_LOCK_TIMEOUT = '30s'
DEFAULT_STATEMENT_TIMEOUT = '0'
DEFAULT_SYNCHRONOUS_COMMIT = 'off'
DEFAULT_KEEPALIVES_IDLE = 30
DEFAULT_KEEPALIVES_INTERVAL = 10
DEFAULT_KEEPALIVES_COUNT = 5
DEFAULT_CHECKPOINT_FILE = Path('.etl_checkpoints/tn_native_50m_popltn_stat_checkpoint.json')
FILE_PATTERN = re.compile('^cb_native_50cel_(\\d{6})\\.csv$', re.IGNORECASE)
LOGGER = get_logger(Path(__file__).stem, use_file=False)
SOURCE_COLUMNS = ['ETL_YMD', 'ID', 'X', 'Y', 'ADMI_CD', 'TIME', 'M00', 'M10', 'M15', 'M20', 'M25', 'M30', 'M35', 'M40', 'M45', 'M50', 'M55', 'M60', 'M65', 'M70', 'F00', 'F10', 'F15', 'F20', 'F25', 'F30', 'F35', 'F40', 'F45', 'F50', 'F55', 'F60', 'F65', 'F70', 'TOTAL']
INSERT_COLUMNS = ['stdr_ymd', 'grid_id', 'utm_k_x', 'utm_k_y', 'adstr_dong_cd', 'tmzon_cd', 'm00_popltn_cnt', 'm10_popltn_cnt', 'm15_popltn_cnt', 'm20_popltn_cnt', 'm25_popltn_cnt', 'm30_popltn_cnt', 'm35_popltn_cnt', 'm40_popltn_cnt', 'm45_popltn_cnt', 'm50_popltn_cnt', 'm55_popltn_cnt', 'm60_popltn_cnt', 'm65_popltn_cnt', 'm70_popltn_cnt', 'f00_popltn_cnt', 'f10_popltn_cnt', 'f15_popltn_cnt', 'f20_popltn_cnt', 'f25_popltn_cnt', 'f30_popltn_cnt', 'f35_popltn_cnt', 'f40_popltn_cnt', 'f45_popltn_cnt', 'f50_popltn_cnt', 'f55_popltn_cnt', 'f60_popltn_cnt', 'f65_popltn_cnt', 'f70_popltn_cnt', 'tot_popltn_cnt']
COLUMN_MAPPING = {'ETL_YMD': 'stdr_ymd', 'ID': 'grid_id', 'X': 'utm_k_x', 'Y': 'utm_k_y', 'ADMI_CD': 'adstr_dong_cd', 'TIME': 'tmzon_cd', 'M00': 'm00_popltn_cnt', 'M10': 'm10_popltn_cnt', 'M15': 'm15_popltn_cnt', 'M20': 'm20_popltn_cnt', 'M25': 'm25_popltn_cnt', 'M30': 'm30_popltn_cnt', 'M35': 'm35_popltn_cnt', 'M40': 'm40_popltn_cnt', 'M45': 'm45_popltn_cnt', 'M50': 'm50_popltn_cnt', 'M55': 'm55_popltn_cnt', 'M60': 'm60_popltn_cnt', 'M65': 'm65_popltn_cnt', 'M70': 'm70_popltn_cnt', 'F00': 'f00_popltn_cnt', 'F10': 'f10_popltn_cnt', 'F15': 'f15_popltn_cnt', 'F20': 'f20_popltn_cnt', 'F25': 'f25_popltn_cnt', 'F30': 'f30_popltn_cnt', 'F35': 'f35_popltn_cnt', 'F40': 'f40_popltn_cnt', 'F45': 'f45_popltn_cnt', 'F50': 'f50_popltn_cnt', 'F55': 'f55_popltn_cnt', 'F60': 'f60_popltn_cnt', 'F65': 'f65_popltn_cnt', 'F70': 'f70_popltn_cnt', 'TOTAL': 'tot_popltn_cnt'}

@dataclass
class LoadStats:
    source_files: int = 0
    source_rows: int = 0
    insert_rows: int = 0
    skipped_rows: int = 0
    checkpoint_skipped_rows: int = 0
    invalid_code_values: int = 0
    invalid_numeric_values: int = 0

def blank_to_none(value: object) -> str | None:
    normalized = str(value or '').strip()
    if not normalized or normalized.lower() in {'nan', 'none', 'null'}:
        return None
    return normalized

def parse_yyyymmdd(value: object) -> str | None:
    normalized = re.sub('\\D', '', str(value or ''))
    return normalized if len(normalized) == 8 else None

def parse_admin_code(value: object) -> str | None:
    normalized = re.sub('\\D', '', str(value or ''))
    return normalized if len(normalized) == 8 else None

def parse_time_code(value: object) -> str | None:
    normalized = re.sub('\\D', '', str(value or ''))
    if not normalized:
        return None
    hour = int(normalized)
    if hour < 0 or hour > 23:
        return None
    return f'{hour:02d}'

def parse_decimal(value: object) -> Decimal | None:
    normalized = blank_to_none(value)
    if normalized is None or normalized in {'-', '.'}:
        return None
    try:
        return Decimal(normalized.replace(',', ''))
    except (InvalidOperation, AttributeError):
        return None

def detect_encoding(path: Path) -> str:
    for encoding in ('utf-8-sig', 'utf-8', 'cp949', 'euc-kr'):
        try:
            with path.open('r', encoding=encoding, newline='') as source:
                source.read(4096)
            return encoding
        except UnicodeDecodeError:
            continue
    return 'utf-8-sig'

def detect_delimiter(path: Path, encoding: str) -> str:
    with path.open('r', encoding=encoding, newline='') as source:
        header = source.readline()
    if '|' in header:
        return '|'
    if '\t' in header:
        return '\t'
    return ','

def list_input_files(input_dir: Path, input_csv: Path | None, resume_after_file: str | None) -> list[Path]:
    if input_csv is not None:
        files = [input_csv]
    else:
        files = sorted((path for path in input_dir.glob('cb_native_50cel_*.csv') if FILE_PATTERN.match(path.name)))
    if resume_after_file:
        files = [path for path in files if path.name > resume_after_file]
    return files

def validate_header(fieldnames: list[str] | None, path: Path) -> None:
    if not fieldnames:
        raise RuntimeError(f'CSV 헤더를 찾지 못했습니다: {path}')
    missing_columns = [column for column in SOURCE_COLUMNS if column not in fieldnames]
    if missing_columns:
        raise RuntimeError(f'필수 컬럼이 없습니다: {path}, {missing_columns}')

def checkpoint_key(path: Path, table_name: str) -> str:
    return f'{table_name}|{path.resolve()}'

def file_metadata(path: Path) -> dict[str, object]:
    stat = path.stat()
    return {'path': str(path.resolve()), 'size': stat.st_size, 'mtime_ns': stat.st_mtime_ns}

def load_checkpoint(path: Path) -> dict[str, object]:
    if not path.exists():
        return {'version': 1, 'files': {}}
    with path.open('r', encoding='utf-8') as source:
        data = json.load(source)
    if not isinstance(data, dict):
        return {'version': 1, 'files': {}}
    data.setdefault('version', 1)
    data.setdefault('files', {})
    return data

def save_checkpoint(path: Path, checkpoint: dict[str, object]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temp_path = path.with_suffix(path.suffix + '.tmp')
    with temp_path.open('w', encoding='utf-8') as target:
        json.dump(checkpoint, target, ensure_ascii=False, indent=2, sort_keys=True)
    temp_path.replace(path)

def get_checkpoint_entry(checkpoint: dict[str, object], path: Path, table_name: str) -> dict[str, object] | None:
    files = checkpoint.get('files', {})
    if not isinstance(files, dict):
        return None
    entry = files.get(checkpoint_key(path, table_name))
    if not isinstance(entry, dict):
        return None
    metadata = file_metadata(path)
    if entry.get('size') != metadata['size'] or entry.get('mtime_ns') != metadata['mtime_ns']:
        LOGGER.warning(f'체크포인트 파일 정보가 현재 파일과 달라 무시합니다: {path.name}')
        return None
    return entry

def update_checkpoint_entry(checkpoint: dict[str, object], checkpoint_path: Path, path: Path, table_name: str, committed_source_rows: int, completed: bool) -> None:
    files = checkpoint.setdefault('files', {})
    if not isinstance(files, dict):
        checkpoint['files'] = {}
        files = checkpoint['files']
    metadata = file_metadata(path)
    files[checkpoint_key(path, table_name)] = {**metadata, 'table_name': table_name, 'committed_source_rows': committed_source_rows, 'completed': completed}
    save_checkpoint(checkpoint_path, checkpoint)

def reset_checkpoint_entries(checkpoint: dict[str, object], checkpoint_path: Path, paths: list[Path], table_name: str) -> None:
    files = checkpoint.get('files', {})
    if not isinstance(files, dict):
        return
    changed = False
    for path in paths:
        changed = files.pop(checkpoint_key(path, table_name), None) is not None or changed
    if changed:
        save_checkpoint(checkpoint_path, checkpoint)

def transform_row(row: dict[str, str]) -> tuple[dict[str, object] | None, int, int]:
    invalid_code_values = 0
    invalid_numeric_values = 0
    stdr_ymd = parse_yyyymmdd(row.get('ETL_YMD'))
    adstr_dong_cd = parse_admin_code(row.get('ADMI_CD'))
    tmzon_cd = parse_time_code(row.get('TIME'))
    grid_id = blank_to_none(row.get('ID'))
    if stdr_ymd is None or adstr_dong_cd is None or tmzon_cd is None or (grid_id is None):
        invalid_code_values += int(stdr_ymd is None) + int(adstr_dong_cd is None) + int(tmzon_cd is None) + int(grid_id is None)
        return (None, invalid_code_values, invalid_numeric_values)
    transformed: dict[str, object] = {'stdr_ymd': stdr_ymd, 'grid_id': grid_id, 'adstr_dong_cd': adstr_dong_cd, 'tmzon_cd': tmzon_cd}
    for source_column in ('X', 'Y'):
        target_column = COLUMN_MAPPING[source_column]
        parsed_value = parse_decimal(row.get(source_column))
        if parsed_value is None:
            invalid_numeric_values += 1
        transformed[target_column] = parsed_value
    for source_column in SOURCE_COLUMNS[6:]:
        target_column = COLUMN_MAPPING[source_column]
        parsed_value = parse_decimal(row.get(source_column))
        if parsed_value is None:
            invalid_numeric_values += 1
        transformed[target_column] = parsed_value
    return (transformed, invalid_code_values, invalid_numeric_values)

def copy_rows(channel, table_name: str, batch: list[dict[str, object]]) -> int:
    count = channel.write_rows(table_name, INSERT_COLUMNS, batch, source_srid=None)
    return count

def extract_yyyymm_from_path(path: Path) -> str | None:
    match = re.search('(\\d{6})', path.name)
    return match.group(1) if match else None

def process_data(input_dir: Path, input_csv: Path | None, table_name: str, output, copy_chunk_size: int, dry_run: bool, progress_interval: int, truncate: bool, resume_after_file: str | None, lock_timeout: str, statement_timeout: str, synchronous_commit: str, checkpoint_file: Path, no_resume_checkpoint: bool, reset_checkpoint: bool, resume_from_db_count: bool) -> LoadStats:
    source_files = list_input_files(input_dir, input_csv, resume_after_file)
    stats = LoadStats(source_files=len(source_files))
    batch: list[dict[str, object]] = []
    channel = None if output is None else output.channel()
    use_checkpoint = not dry_run and (not no_resume_checkpoint)
    checkpoint = load_checkpoint(checkpoint_file) if use_checkpoint else {'version': 1, 'files': {}}
    LOGGER.info(f'입력 파일 {len(source_files):,}개를 처리합니다.')
    if input_csv is None:
        LOGGER.info(f'입력 경로: {input_dir}')
    if resume_after_file:
        LOGGER.info(f'재시작 기준 파일: {resume_after_file} 이후 파일부터 처리합니다.')
    if dry_run:
        LOGGER.info('dry-run 모드에서는 체크포인트를 읽거나 갱신하지 않습니다.')
    elif no_resume_checkpoint:
        LOGGER.info('체크포인트 재시작을 사용하지 않습니다.')
    else:
        LOGGER.info(f'체크포인트 파일: {checkpoint_file}')
    for file_index, path in enumerate(source_files, start=1):
        LOGGER.info(f'처리 대상 파일 {file_index:,}: {path.name}')
    try:
        if channel is not None:
            if truncate:
                LOGGER.info(f'테이블 비우기 시작: {table_name}')
                LOGGER.info(f'테이블 비우기 완료: {table_name}')
            if use_checkpoint and (truncate or reset_checkpoint):
                reset_checkpoint_entries(checkpoint, checkpoint_file, source_files, table_name)
                if truncate:
                    LOGGER.info('TRUNCATE 대상 파일의 체크포인트를 초기화했습니다.')
                else:
                    LOGGER.info('지정된 입력 파일의 체크포인트를 초기화했습니다.')
        for file_index, path in enumerate(source_files, start=1):
            encoding = detect_encoding(path)
            delimiter = detect_delimiter(path, encoding)
            file_rows = 0
            resume_source_rows = 0
            if use_checkpoint:
                entry = get_checkpoint_entry(checkpoint, path, table_name)
                if entry is not None:
                    resume_source_rows = int(entry.get('committed_source_rows') or 0)
                    if entry.get('completed'):
                        LOGGER.info(f'[{file_index:,}/{len(source_files):,}] 이미 완료된 파일이라 건너뜁니다: {path.name}, 체크포인트 {resume_source_rows:,}행')
                        stats.checkpoint_skipped_rows += resume_source_rows
                        continue
                    if resume_source_rows > 0:
                        LOGGER.info(f'[{file_index:,}/{len(source_files):,}] 체크포인트 이후부터 재시작합니다: {path.name}, {resume_source_rows:,}행 건너뜀')
                elif channel is not None and resume_from_db_count:
                    yyyymm = extract_yyyymm_from_path(path)
                    if yyyymm is None:
                        LOGGER.warning(f'파일명에서 기준연월을 찾지 못해 DB row 수 기반 재시작을 건너뜁니다: {path.name}')
                    else:
                        resume_source_rows = count_loaded_rows_for_month(channel, table_name, yyyymm)
                        if resume_source_rows > 0:
                            LOGGER.info(f'[{file_index:,}/{len(source_files):,}] DB 적재 행 수를 기준으로 재시작합니다: {path.name}, {yyyymm} {resume_source_rows:,}행 건너뜀')
                            update_checkpoint_entry(checkpoint, checkpoint_file, path, table_name, resume_source_rows, completed=False)
            LOGGER.info(f'[{file_index:,}/{len(source_files):,}] 파일 처리 시작: {path.name}')
            with path.open('r', encoding=encoding, newline='') as source:
                reader = csv.DictReader(source, delimiter=delimiter)
                validate_header(reader.fieldnames, path)
                for row in reader:
                    stats.source_rows += 1
                    file_rows += 1
                    if resume_source_rows > 0 and file_rows <= resume_source_rows:
                        stats.checkpoint_skipped_rows += 1
                        continue
                    transformed, invalid_code_values, invalid_numeric_values = transform_row(row)
                    stats.invalid_code_values += invalid_code_values
                    stats.invalid_numeric_values += invalid_numeric_values
                    if transformed is None:
                        stats.skipped_rows += 1
                        continue
                    if dry_run:
                        stats.insert_rows += 1
                        if progress_interval > 0 and stats.insert_rows % progress_interval == 0:
                            LOGGER.info(f'진행 중: 누적 {stats.insert_rows:,}행 변환')
                        continue
                    batch.append(transformed)
                    if len(batch) >= copy_chunk_size:
                        stats.insert_rows += copy_rows(channel, table_name, batch)
                        if use_checkpoint:
                            update_checkpoint_entry(checkpoint, checkpoint_file, path, table_name, file_rows, completed=False)
                        LOGGER.info(f'COPY commit 완료: 누적 {stats.insert_rows:,}행')
                        batch.clear()
            if not dry_run and batch:
                stats.insert_rows += copy_rows(channel, table_name, batch)
                if use_checkpoint:
                    update_checkpoint_entry(checkpoint, checkpoint_file, path, table_name, file_rows, completed=False)
                LOGGER.info(f'파일 마지막 COPY commit 완료: 누적 {stats.insert_rows:,}행')
                batch.clear()
            if use_checkpoint:
                update_checkpoint_entry(checkpoint, checkpoint_file, path, table_name, file_rows, completed=True)
            LOGGER.info(f'[{file_index:,}/{len(source_files):,}] 파일 처리 완료: {path.name}, 원천 행 {file_rows:,}')
    except Exception:
        if output is not None and (not output.closed):
            pass
        LOGGER.exception('적재 중 오류가 발생하여 트랜잭션을 롤백했습니다.')
        raise
    finally:
        if channel is not None:
            channel.close()
    return stats
