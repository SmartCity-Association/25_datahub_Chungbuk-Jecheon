from __future__ import annotations
import argparse
import csv
import io
import json
import os
import re
import sys
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal, InvalidOperation
from pathlib import Path
from openpyxl import load_workbook
PROJECT_ROOT = Path(__file__).resolve().parents[1]
SRC_DIR = PROJECT_ROOT / 'src'
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))
from cb.customLogger import get_logger
DEFAULT_INPUT_DIR = PROJECT_ROOT / 'input/민간데이터/카드소비 데이터'
DEFAULT_SPEC_XLSX = PROJECT_ROOT / 'reference/BC카드_충북도청 2026년 카드 소비 데이터 규격서_v1.2.xlsx'
DEFAULT_TABLE_NAME = 'public.tn_card_cnsm_grid_stat'
DEFAULT_COPY_CHUNK_SIZE = 100000
DEFAULT_PROGRESS_INTERVAL = 1000000
DEFAULT_LOCK_TIMEOUT = '30s'
DEFAULT_STATEMENT_TIMEOUT = '0'
DEFAULT_SYNCHRONOUS_COMMIT = 'off'
DEFAULT_KEEPALIVES_IDLE = 30
DEFAULT_KEEPALIVES_INTERVAL = 10
DEFAULT_KEEPALIVES_COUNT = 5
DEFAULT_CHECKPOINT_FILE = Path('.etl_checkpoints/tn_card_cnsm_grid_stat_checkpoint.json')
FILE_PATTERN = re.compile('^CB_SALE_DATA_(\\d{4})\\.txt$', re.IGNORECASE)
LOGGER = get_logger(Path(__file__).stem, use_file=False)
SOURCE_COLUMNS = ['STD_YMD', 'HCODE', 'ID', 'CLN_DV_CD', 'CLN_CTY_CD', 'CLN_SSG_CD', 'RY_L_CD', 'RY_M_CD', 'RY_S_CD', 'GENDER', 'AGES', 'NAT_CD', 'AMT', 'CNT']
INSERT_COLUMNS = ['stdr_ymd', 'stdr_dt', 'stdr_yr', 'stdr_mm', 'src_adstr_dong_cd', 'adstr_dong_cd', 'adstr_dong_nm', 'ctpv_cd', 'ctpv_nm', 'sgg_cd', 'sgg_nm', 'grid_id', 'cln_dv_cd', 'cln_dv_nm', 'cln_ctpv_cd', 'cln_ctpv_nm', 'cln_sgg_cd', 'cln_sgg_nm', 'induty_lclas_cd', 'induty_lclas_nm', 'induty_mlsfc_cd', 'induty_mlsfc_nm', 'induty_sclas_cd', 'induty_sclas_nm', 'gndr_cd', 'gndr_nm', 'age_cd', 'age_nm', 'nat_cd', 'nat_nm', 'use_amt', 'use_cnt']
CLIENT_TYPE_NAMES = {'1': '내국인', '2': '법인', '3': '외국인'}
GENDER_NAMES = {'1': '남성', '2': '여성', 'x': '법인/외국인'}
AGE_NAMES = {'01': '10대', '02': '20대', '03': '30대', '04': '40대', '05': '50대', '06': '60대', '07': '70대 이상', 'x': '법인/외국인'}

@dataclass
class CodeMaps:
    merchant_admin: dict[str, dict[str, str | None]]
    industry: dict[tuple[str, str, str], dict[str, str | None]]
    nation: dict[str, str]
    client_region: dict[tuple[str, str], dict[str, str | None]]
    client_ctpv: dict[str, str]

@dataclass
class LoadStats:
    source_files: int = 0
    source_rows: int = 0
    insert_rows: int = 0
    skipped_rows: int = 0
    checkpoint_skipped_rows: int = 0
    invalid_code_values: int = 0
    invalid_numeric_values: int = 0
    missing_merchant_mapping_rows: int = 0
    missing_industry_mapping_rows: int = 0
    missing_client_region_mapping_rows: int = 0
    missing_nation_mapping_rows: int = 0

def blank_to_none(value: object) -> str | None:
    normalized = str(value or '').strip()
    if not normalized or normalized.lower() in {'nan', 'none', 'null'}:
        return None
    return normalized

def normalize_code(value: object) -> str | None:
    normalized = blank_to_none(value)
    if normalized is None:
        return None
    if re.fullmatch('[0-9]+\\.0+', normalized):
        normalized = normalized.split('.', 1)[0]
    return normalized

def normalize_digits(value: object) -> str:
    return re.sub('\\D', '', str(value or ''))

def parse_yyyymmdd(value: object) -> tuple[str | None, str | None]:
    normalized = normalize_digits(value)
    if len(normalized) != 8:
        return (None, None)
    try:
        dt = datetime.strptime(normalized, '%Y%m%d').date().isoformat()
    except ValueError:
        return (normalized, None)
    return (normalized, dt)

def parse_hcode(value: object) -> tuple[str | None, str | None]:
    normalized = normalize_digits(value)
    if len(normalized) == 8:
        return (normalized, f'{normalized}00')
    if len(normalized) == 10:
        return (normalized[:8], normalized)
    return (None, None)

def parse_decimal(value: object) -> Decimal | None:
    normalized = blank_to_none(value)
    if normalized is None or normalized in {'-', '.'}:
        return None
    try:
        return Decimal(normalized.replace(',', ''))
    except (InvalidOperation, AttributeError):
        return None

def cell_text(value: object) -> str | None:
    normalized = blank_to_none(value)
    if normalized is None:
        return None
    if re.fullmatch('[0-9]+\\.0+', normalized):
        return normalized.split('.', 1)[0]
    return normalized

def worksheet_rows_by_header(spec_xlsx: Path, sheet_name: str, required_headers: tuple[str, ...]) -> list[dict[str, object]]:
    wb = load_workbook(spec_xlsx, read_only=True, data_only=True)
    try:
        ws = wb[sheet_name]
        header: list[str] | None = None
        rows: list[dict[str, object]] = []
        for raw_row in ws.iter_rows(values_only=True):
            values = [cell_text(value) for value in raw_row]
            if header is None:
                if all((required_header in values for required_header in required_headers)):
                    header = [value or '' for value in values]
                continue
            row = {column: raw_row[idx] for idx, column in enumerate(header) if column and idx < len(raw_row)}
            if any((blank_to_none(value) is not None for value in row.values())):
                rows.append(row)
        if header is None:
            raise RuntimeError(f'헤더를 찾지 못했습니다: {sheet_name}, {required_headers}')
        return rows
    finally:
        wb.close()

def load_code_maps(spec_xlsx: Path) -> CodeMaps:
    merchant_admin: dict[str, dict[str, str | None]] = {}
    for row in worksheet_rows_by_header(spec_xlsx, "참조4.BC카드_가맹점행정동코드('25.12월)", ('HCODE', 'HCODE_NM')):
        hcode = normalize_digits(row.get('HCODE'))
        if len(hcode) != 8:
            continue
        merchant_admin[hcode] = {'adstr_dong_nm': blank_to_none(row.get('HCODE_NM')), 'ctpv_cd': normalize_digits(row.get('CTY_CD')) or None, 'ctpv_nm': blank_to_none(row.get('CTY_NM')), 'sgg_cd': normalize_digits(row.get('SSG_CD')) or None, 'sgg_nm': blank_to_none(row.get('SSG_NM'))}
    industry: dict[tuple[str, str, str], dict[str, str | None]] = {}
    for row in worksheet_rows_by_header(spec_xlsx, '별첨1.BC카드_업종코드', ('ry_l_cd', 'ry_m_cd', 'ry_s_cd')):
        l_cd = blank_to_none(row.get('ry_l_cd'))
        m_cd = blank_to_none(row.get('ry_m_cd'))
        s_cd = blank_to_none(row.get('ry_s_cd'))
        if not all([l_cd, m_cd, s_cd]):
            continue
        industry[l_cd, m_cd, s_cd] = {'induty_lclas_nm': blank_to_none(row.get('ry_l_nm')), 'induty_mlsfc_nm': blank_to_none(row.get('ry_m_nm')), 'induty_sclas_nm': blank_to_none(row.get('ry_s_nm'))}
    nation: dict[str, str] = {}
    for row in worksheet_rows_by_header(spec_xlsx, '참조3.국가코드', ('nat_cd', 'nat_nm')):
        nat_cd = blank_to_none(row.get('nat_cd'))
        nat_nm = blank_to_none(row.get('nat_nm'))
        if nat_cd and nat_nm:
            nation[nat_cd] = nat_nm
    client_region: dict[tuple[str, str], dict[str, str | None]] = {}
    client_ctpv: dict[str, str] = {}
    for row in worksheet_rows_by_header(spec_xlsx, "참조5.BC카드_고객시군구코드('25.12월)", ('cln_cty_cd', 'cln_ssg_cd')):
        ctpv_cd = normalize_digits(row.get('cln_cty_cd'))
        sgg_cd = normalize_digits(row.get('cln_ssg_cd'))
        ctpv_nm = blank_to_none(row.get('cln_cty_nm'))
        sgg_nm = blank_to_none(row.get('cln_ssg_nm'))
        if len(ctpv_cd) == 2 and ctpv_nm:
            client_ctpv.setdefault(ctpv_cd, ctpv_nm)
        if len(ctpv_cd) == 2 and len(sgg_cd) == 5:
            client_region[ctpv_cd, sgg_cd] = {'cln_ctpv_nm': ctpv_nm, 'cln_sgg_nm': sgg_nm}
    LOGGER.info(f'규격서 코드 매핑 로드 완료: 가맹점행정동 {len(merchant_admin):,}, 업종 {len(industry):,}, 국가 {len(nation):,}, 고객시군구 {len(client_region):,}')
    return CodeMaps(merchant_admin, industry, nation, client_region, client_ctpv)

def list_input_files(input_dir: Path, input_file: Path | None) -> list[Path]:
    if input_file is not None:
        return [input_file]
    return sorted((path for path in input_dir.glob('CB_SALE_DATA_*.txt') if FILE_PATTERN.match(path.name)))

def validate_header(fieldnames: list[str] | None, path: Path) -> None:
    if not fieldnames:
        raise RuntimeError(f'TXT 헤더를 찾지 못했습니다: {path}')
    missing_columns = [column for column in SOURCE_COLUMNS if column not in fieldnames]
    if missing_columns:
        raise RuntimeError(f'필수 컬럼이 없습니다: {path}, {missing_columns}')

def checkpoint_key(path: Path, table_name: str, month_scope_key: str) -> str:
    return f'{table_name}|{month_scope_key}|{path.resolve()}'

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

def get_checkpoint_entry(checkpoint: dict[str, object], path: Path, table_name: str, month_scope_key: str) -> dict[str, object] | None:
    files = checkpoint.get('files', {})
    if not isinstance(files, dict):
        return None
    entry = files.get(checkpoint_key(path, table_name, month_scope_key))
    if not isinstance(entry, dict):
        return None
    metadata = file_metadata(path)
    if entry.get('size') != metadata['size'] or entry.get('mtime_ns') != metadata['mtime_ns']:
        LOGGER.warning(f'체크포인트 파일 정보가 현재 파일과 달라 무시합니다: {path.name}')
        return None
    return entry

def update_checkpoint_entry(checkpoint: dict[str, object], checkpoint_path: Path, path: Path, table_name: str, month_scope_key: str, committed_source_rows: int, completed: bool) -> None:
    files = checkpoint.setdefault('files', {})
    if not isinstance(files, dict):
        checkpoint['files'] = {}
        files = checkpoint['files']
    metadata = file_metadata(path)
    files[checkpoint_key(path, table_name, month_scope_key)] = {**metadata, 'table_name': table_name, 'month_scope_key': month_scope_key, 'committed_source_rows': committed_source_rows, 'completed': completed}
    save_checkpoint(checkpoint_path, checkpoint)

def reset_checkpoint_entries(checkpoint: dict[str, object], checkpoint_path: Path, paths: list[Path], table_name: str, month_scope_key: str) -> None:
    files = checkpoint.get('files', {})
    if not isinstance(files, dict):
        return
    changed = False
    for path in paths:
        changed = files.pop(checkpoint_key(path, table_name, month_scope_key), None) is not None or changed
    if changed:
        save_checkpoint(checkpoint_path, checkpoint)

def extract_year_from_path(path: Path) -> str | None:
    match = FILE_PATTERN.match(path.name)
    return match.group(1) if match else None

def normalize_months(values: list[str] | None, option_name: str) -> set[str]:
    months: set[str] = set()
    for value in values or []:
        normalized = normalize_digits(value)
        if len(normalized) != 6:
            raise ValueError(f'{option_name} 값은 YYYYMM 형식이어야 합니다: {value}')
        month = int(normalized[4:6])
        if month < 1 or month > 12:
            raise ValueError(f'{option_name} 월 값이 올바르지 않습니다: {value}')
        months.add(normalized)
    return months

def build_month_scope_key(target_months: set[str], exclude_months: set[str]) -> str:
    if not target_months and (not exclude_months):
        return 'all'
    parts: list[str] = []
    if target_months:
        parts.append('target:' + ','.join(sorted(target_months)))
    if exclude_months:
        parts.append('exclude:' + ','.join(sorted(exclude_months)))
    return '|'.join(parts)

def get_row_month(row: dict[str, str]) -> str | None:
    stdr_ymd = normalize_digits(row.get('STD_YMD'))
    if len(stdr_ymd) < 6:
        return None
    return stdr_ymd[:6]

def is_target_row(row: dict[str, str], target_months: set[str], exclude_months: set[str]) -> bool:
    row_month = get_row_month(row)
    if row_month is None:
        return False
    if target_months and row_month not in target_months:
        return False
    if exclude_months and row_month in exclude_months:
        return False
    return True

def transform_row(row: dict[str, str], maps: CodeMaps) -> tuple[dict[str, object] | None, LoadStats]:
    stats = LoadStats(source_rows=1)
    stdr_ymd, stdr_dt = parse_yyyymmdd(row.get('STD_YMD'))
    src_adstr_dong_cd, adstr_dong_cd = parse_hcode(row.get('HCODE'))
    grid_id = blank_to_none(row.get('ID'))
    cln_dv_cd = normalize_code(row.get('CLN_DV_CD'))
    cln_ctpv_cd = normalize_code(row.get('CLN_CTY_CD'))
    cln_sgg_cd = normalize_code(row.get('CLN_SSG_CD'))
    induty_lclas_cd = blank_to_none(row.get('RY_L_CD'))
    induty_mlsfc_cd = blank_to_none(row.get('RY_M_CD'))
    induty_sclas_cd = blank_to_none(row.get('RY_S_CD'))
    gndr_cd = normalize_code(row.get('GENDER'))
    age_cd = normalize_code(row.get('AGES'))
    nat_cd = blank_to_none(row.get('NAT_CD'))
    use_amt = parse_decimal(row.get('AMT'))
    use_cnt = parse_decimal(row.get('CNT'))
    required_values = [stdr_ymd, stdr_dt, src_adstr_dong_cd, adstr_dong_cd, grid_id, cln_dv_cd, cln_ctpv_cd, cln_sgg_cd, induty_lclas_cd, induty_mlsfc_cd, induty_sclas_cd, gndr_cd, age_cd, use_amt, use_cnt]
    if any((value is None for value in required_values)):
        stats.skipped_rows = 1
        stats.invalid_code_values = sum((value is None for value in required_values[:-2]))
        stats.invalid_numeric_values = int(use_amt is None) + int(use_cnt is None)
        return (None, stats)
    merchant_info = maps.merchant_admin.get(src_adstr_dong_cd or '')
    if merchant_info is None:
        stats.missing_merchant_mapping_rows = 1
        merchant_info = {}
    industry_info = maps.industry.get((induty_lclas_cd or '', induty_mlsfc_cd or '', induty_sclas_cd or ''))
    if industry_info is None:
        stats.missing_industry_mapping_rows = 1
        industry_info = {}
    client_region_info: dict[str, str | None] = {}
    if cln_ctpv_cd == 'x' or cln_sgg_cd == 'x':
        cln_sgg_cd = None if cln_sgg_cd == 'x' else cln_sgg_cd
    else:
        client_region_info = maps.client_region.get((cln_ctpv_cd or '', cln_sgg_cd or ''), {})
        if not client_region_info:
            stats.missing_client_region_mapping_rows = 1
    cln_ctpv_nm = client_region_info.get('cln_ctpv_nm') or maps.client_ctpv.get(cln_ctpv_cd or '')
    cln_sgg_nm = client_region_info.get('cln_sgg_nm')
    nat_nm = maps.nation.get(nat_cd or '') if nat_cd else None
    if nat_cd and nat_nm is None:
        stats.missing_nation_mapping_rows = 1
    return ({'stdr_ymd': stdr_ymd, 'stdr_dt': stdr_dt, 'stdr_yr': stdr_ymd[:4], 'stdr_mm': stdr_ymd[4:6], 'src_adstr_dong_cd': src_adstr_dong_cd, 'adstr_dong_cd': adstr_dong_cd, 'adstr_dong_nm': merchant_info.get('adstr_dong_nm'), 'ctpv_cd': merchant_info.get('ctpv_cd'), 'ctpv_nm': merchant_info.get('ctpv_nm'), 'sgg_cd': merchant_info.get('sgg_cd'), 'sgg_nm': merchant_info.get('sgg_nm'), 'grid_id': grid_id, 'cln_dv_cd': cln_dv_cd, 'cln_dv_nm': CLIENT_TYPE_NAMES.get(cln_dv_cd or ''), 'cln_ctpv_cd': cln_ctpv_cd, 'cln_ctpv_nm': cln_ctpv_nm, 'cln_sgg_cd': cln_sgg_cd, 'cln_sgg_nm': cln_sgg_nm, 'induty_lclas_cd': induty_lclas_cd, 'induty_lclas_nm': industry_info.get('induty_lclas_nm'), 'induty_mlsfc_cd': induty_mlsfc_cd, 'induty_mlsfc_nm': industry_info.get('induty_mlsfc_nm'), 'induty_sclas_cd': induty_sclas_cd, 'induty_sclas_nm': industry_info.get('induty_sclas_nm'), 'gndr_cd': gndr_cd, 'gndr_nm': GENDER_NAMES.get(gndr_cd or ''), 'age_cd': age_cd, 'age_nm': AGE_NAMES.get(age_cd or ''), 'nat_cd': nat_cd, 'nat_nm': nat_nm, 'use_amt': use_amt, 'use_cnt': use_cnt}, stats)

def copy_rows(channel, table_name: str, batch: list[dict[str, object]]) -> int:
    count = channel.write_rows(table_name, INSERT_COLUMNS, batch, source_srid=None)
    return count

def add_stats(target: LoadStats, source: LoadStats) -> None:
    target.source_rows += source.source_rows
    target.skipped_rows += source.skipped_rows
    target.invalid_code_values += source.invalid_code_values
    target.invalid_numeric_values += source.invalid_numeric_values
    target.missing_merchant_mapping_rows += source.missing_merchant_mapping_rows
    target.missing_industry_mapping_rows += source.missing_industry_mapping_rows
    target.missing_client_region_mapping_rows += source.missing_client_region_mapping_rows
    target.missing_nation_mapping_rows += source.missing_nation_mapping_rows

def process_data(input_dir: Path, input_file: Path | None, spec_xlsx: Path, table_name: str, output, copy_chunk_size: int, dry_run: bool, progress_interval: int, truncate: bool, lock_timeout: str, statement_timeout: str, synchronous_commit: str, checkpoint_file: Path, no_resume_checkpoint: bool, reset_checkpoint: bool, max_rows: int | None, resume_from_db_count: bool, target_months: set[str], exclude_months: set[str]) -> LoadStats:
    source_files = list_input_files(input_dir, input_file)
    stats = LoadStats(source_files=len(source_files))
    maps = load_code_maps(spec_xlsx)
    batch: list[dict[str, object]] = []
    channel = None if output is None else output.channel()
    use_checkpoint = not dry_run and (not no_resume_checkpoint)
    checkpoint = load_checkpoint(checkpoint_file) if use_checkpoint else {'version': 1, 'files': {}}
    month_scope_key = build_month_scope_key(target_months, exclude_months)
    LOGGER.info(f'입력 파일 {len(source_files):,}개를 처리합니다.')
    if target_months:
        LOGGER.info(f"적재 대상 월: {', '.join(sorted(target_months))}")
    if exclude_months:
        LOGGER.info(f"적재 제외 월: {', '.join(sorted(exclude_months))}")
    LOGGER.info(f'체크포인트 파일: {checkpoint_file}' if use_checkpoint else '체크포인트를 사용하지 않습니다.')
    if use_checkpoint:
        LOGGER.info(f'체크포인트 범위 키: {month_scope_key}')
    if resume_from_db_count and (target_months or exclude_months):
        LOGGER.warning('월 필터 사용 시 --resume-from-db-count는 원천 행 위치를 안전하게 계산할 수 없어 무시합니다.')
    for file_index, path in enumerate(source_files, start=1):
        LOGGER.info(f'처리 대상 파일 {file_index:,}: {path.name}')
    try:
        if channel is not None:
            if truncate:
                LOGGER.info(f'테이블 비우기 시작: {table_name}')
                LOGGER.info(f'테이블 비우기 완료: {table_name}')
            if use_checkpoint and (truncate or reset_checkpoint):
                reset_checkpoint_entries(checkpoint, checkpoint_file, source_files, table_name, month_scope_key)
                LOGGER.info('대상 파일의 체크포인트를 초기화했습니다.')
        for file_index, path in enumerate(source_files, start=1):
            file_rows = 0
            processed_rows = 0
            stopped_by_max_rows = False
            resume_source_rows = 0
            if use_checkpoint:
                entry = get_checkpoint_entry(checkpoint, path, table_name, month_scope_key)
                if entry is not None:
                    resume_source_rows = int(entry.get('committed_source_rows') or 0)
                    if entry.get('completed'):
                        LOGGER.info(f'[{file_index:,}/{len(source_files):,}] 이미 완료된 파일이라 건너뜁니다: {path.name}, 체크포인트 {resume_source_rows:,}행')
                        stats.checkpoint_skipped_rows += resume_source_rows
                        continue
                    if resume_source_rows > 0:
                        LOGGER.info(f'[{file_index:,}/{len(source_files):,}] 체크포인트 이후부터 재시작합니다: {path.name}, {resume_source_rows:,}행 건너뜀')
                elif channel is not None and resume_from_db_count and (not (target_months or exclude_months)):
                    stdr_yr = extract_year_from_path(path)
                    if stdr_yr is None:
                        LOGGER.warning(f'파일명에서 기준연도를 찾지 못해 DB row 수 기반 재시작을 건너뜁니다: {path.name}')
                    else:
                        resume_source_rows = count_loaded_rows_for_year(channel, table_name, stdr_yr)
                        if resume_source_rows > 0:
                            LOGGER.info(f'[{file_index:,}/{len(source_files):,}] DB 적재 행 수를 기준으로 재시작합니다: {path.name}, {stdr_yr}년 {resume_source_rows:,}행 건너뜀')
                            update_checkpoint_entry(checkpoint, checkpoint_file, path, table_name, month_scope_key, resume_source_rows, completed=False)
            LOGGER.info(f'[{file_index:,}/{len(source_files):,}] 파일 처리 시작: {path.name}')
            with path.open('r', encoding='utf-8-sig', newline='') as source:
                reader = csv.DictReader(source, delimiter='|')
                validate_header(reader.fieldnames, path)
                for row in reader:
                    if resume_source_rows > 0 and file_rows < resume_source_rows:
                        file_rows += 1
                        stats.checkpoint_skipped_rows += 1
                        continue
                    current_file_row = file_rows + 1
                    if not is_target_row(row, target_months, exclude_months):
                        file_rows = current_file_row
                        continue
                    if max_rows is not None and processed_rows >= max_rows:
                        stopped_by_max_rows = True
                        break
                    file_rows = current_file_row
                    processed_rows += 1
                    transformed, row_stats = transform_row(row, maps)
                    add_stats(stats, row_stats)
                    if transformed is None:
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
                            update_checkpoint_entry(checkpoint, checkpoint_file, path, table_name, month_scope_key, file_rows, completed=False)
                        LOGGER.info(f'COPY commit 완료: 누적 {stats.insert_rows:,}행')
                        batch.clear()
            if not dry_run and batch:
                stats.insert_rows += copy_rows(channel, table_name, batch)
                if use_checkpoint:
                    update_checkpoint_entry(checkpoint, checkpoint_file, path, table_name, month_scope_key, file_rows, completed=False)
                LOGGER.info(f'파일 마지막 COPY commit 완료: 누적 {stats.insert_rows:,}행')
                batch.clear()
            if use_checkpoint:
                update_checkpoint_entry(checkpoint, checkpoint_file, path, table_name, month_scope_key, file_rows, completed=not stopped_by_max_rows)
            LOGGER.info(f'[{file_index:,}/{len(source_files):,}] 파일 처리 완료: {path.name}, 원천 행 {file_rows:,}')
            if max_rows is not None and processed_rows >= max_rows:
                LOGGER.info(f'max-rows={max_rows:,} 기준으로 처리를 중단합니다.')
                break
    except Exception:
        if output is not None and (not output.closed):
            pass
        LOGGER.exception('적재 중 오류가 발생하여 트랜잭션을 롤백했습니다.')
        raise
    finally:
        if channel is not None:
            channel.close()
    return stats
