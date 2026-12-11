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
DEFAULT_INPUT_DIR = Path('data/생활인구 데이터')
DEFAULT_MAPPING_CSV = Path('행정동코드_법정동코드 매핑(말소코드포함).csv')
DEFAULT_TABLE_NAME = 'public.tn_living_mvmn_od_stat'
DEFAULT_COPY_CHUNK_SIZE = 100000
DEFAULT_PROGRESS_INTERVAL = 1000000
DEFAULT_LOCK_TIMEOUT = '30s'
DEFAULT_STATEMENT_TIMEOUT = '0'
DEFAULT_SYNCHRONOUS_COMMIT = 'off'
DEFAULT_KEEPALIVES_IDLE = 30
DEFAULT_KEEPALIVES_INTERVAL = 10
DEFAULT_KEEPALIVES_COUNT = 5
DEFAULT_CHECKPOINT_FILE = Path('.etl_checkpoints/tn_living_mvmn_od_stat_checkpoint.json')
FILE_PATTERN = re.compile('^cb_od_(adm|sgg)_(\\d{6})\\.csv$', re.IGNORECASE)
LOGGER = get_logger(Path(__file__).stem, use_file=False)
ADM_SOURCE_COLUMNS = ['ETL_YM', 'WEEKDAY', 'O_TIME_CD', 'O_ADMI_CD', 'D_TIME_CD', 'D_ADMI_CD', 'PURPOSE', 'TRANS', 'SEX_CD', 'AGE_CD', 'CNT']
SGG_SOURCE_COLUMNS = ['ETL_YM', 'WEEKDAY', 'O_TIME_CD', 'O_SGG_CD', 'D_TIME_CD', 'D_SGG_CD', 'PURPOSE', 'TRANS', 'SEX_CD', 'AGE_CD', 'CNT']
INSERT_COLUMNS = ['stdr_ym', 'wkday_cd', 'wkday_nm', 'spatial_unit_se_cd', 'spatial_unit_se_nm', 'o_tmzon_cd', 'd_tmzon_cd', 'o_src_rgn_cd', 'o_ctpv_cd', 'o_ctpv_nm', 'o_sg_cd', 'o_sg_nm', 'o_sgg_cd', 'o_sgg_nm', 'o_src_adstr_dong_cd', 'o_adstr_dong_cd', 'o_emd_nm', 'd_src_rgn_cd', 'd_ctpv_cd', 'd_ctpv_nm', 'd_sg_cd', 'd_sg_nm', 'd_sgg_cd', 'd_sgg_nm', 'd_src_adstr_dong_cd', 'd_adstr_dong_cd', 'd_emd_nm', 'mvmn_prps_cd', 'mvmn_prps_nm', 'trnsport_mns_cd', 'trnsport_mns_nm', 'gndr_cd', 'gndr_nm', 'age_cd', 'age_nm', 'mvmn_popltn_cnt']
WEEKDAY_NAMES = {'Mon': '월요일', 'Tue': '화요일', 'Wed': '수요일', 'Thu': '목요일', 'Fri': '금요일', 'Sat': '토요일', 'Sun': '일요일'}
PURPOSE_NAMES = {'0': '귀가', '1': '출근', '2': '등교', '3': '쇼핑', '4': '관광', '5': '병원', '6': '기타'}
TRANSPORT_NAMES = {'0': '차량', '1': '노선버스', '2': '지하철', '3': '도보', '4': '고속버스', '5': '기차', '6': '항공', '7': '기타'}
GENDER_NAMES = {'M': '남성', 'W': '여성'}
AGE_NAMES = {'00': '0~9세', '10': '10~14세', '15': '15~19세', '20': '20~24세', '25': '25~29세', '30': '30~34세', '35': '35~39세', '40': '40~44세', '45': '45~49세', '50': '50~54세', '55': '55~59세', '60': '60~64세', '65': '65~69세', '70': '70~74세', '75': '75~80세', '80': '80세 이상'}

@dataclass
class RegionInfo:
    ctpv_cd: str | None
    ctpv_nm: str | None
    sg_cd: str | None
    sg_nm: str | None
    sgg_cd: str | None
    sgg_nm: str | None
    adstr_dong_cd: str | None = None
    emd_nm: str | None = None

@dataclass
class RegionMaps:
    admin_by_code: dict[str, RegionInfo]
    sgg_by_code: dict[str, RegionInfo]

@dataclass
class LoadStats:
    source_files: int = 0
    source_rows: int = 0
    insert_rows: int = 0
    skipped_rows: int = 0
    checkpoint_skipped_rows: int = 0
    invalid_code_values: int = 0
    invalid_numeric_values: int = 0
    missing_admin_mapping_rows: int = 0
    missing_sgg_mapping_rows: int = 0

def blank_to_none(value: object) -> str | None:
    normalized = str(value or '').strip()
    if not normalized or normalized.lower() in {'nan', 'none', 'null'}:
        return None
    return normalized

def normalize_digits(value: object) -> str:
    return re.sub('\\D', '', str(value or ''))

def normalize_code(value: object) -> str | None:
    normalized = blank_to_none(value)
    if normalized is None:
        return None
    if re.fullmatch('[0-9]+\\.0+', normalized):
        normalized = normalized.split('.', 1)[0]
    return normalized

def parse_yyyymm(value: object) -> str | None:
    normalized = normalize_digits(value)
    if len(normalized) != 6:
        return None
    month = int(normalized[4:6])
    if month < 1 or month > 12:
        return None
    return normalized

def parse_time_code(value: object) -> str | None:
    normalized = normalize_digits(value)
    if not normalized:
        return None
    hour = int(normalized)
    if hour < 0 or hour > 23:
        return None
    return f'{hour:02d}'

def parse_admin_code(value: object) -> tuple[str | None, str | None]:
    normalized = normalize_digits(value)
    if len(normalized) == 8:
        return (normalized, f'{normalized}00')
    if len(normalized) == 10:
        return (normalized[:8], normalized)
    return (None, None)

def parse_sgg_code(value: object) -> str | None:
    normalized = normalize_digits(value)
    return normalized if len(normalized) == 5 else None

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

def split_sg_sgg_name(ctpv_nm: str | None, raw_sgg_nm: str | None) -> tuple[str | None, str | None]:
    sgg_nm = blank_to_none(raw_sgg_nm)
    if sgg_nm is None:
        return (None, None)
    if ctpv_nm and (ctpv_nm.endswith('광역시') or ctpv_nm == '서울특별시' or ctpv_nm == '세종특별자치시'):
        return (None, sgg_nm)
    match = re.match('^(.+시)\\s+(.+구)$', sgg_nm)
    if match:
        return (match.group(1), match.group(2))
    match = re.match('^(.+시)(.+구)$', sgg_nm)
    if match:
        return (match.group(1), match.group(2))
    return (sgg_nm, sgg_nm)

def derive_sg_sgg_codes(admin_code: str, sg_nm: str | None, sgg_nm: str | None) -> tuple[str | None, str | None]:
    base_sgg_cd = admin_code[:5]
    if sg_nm and sgg_nm and (sg_nm != sgg_nm):
        return (f'{admin_code[:4]}0', base_sgg_cd)
    if sg_nm and sgg_nm and (sg_nm == sgg_nm):
        return (base_sgg_cd, base_sgg_cd)
    if sg_nm and (not sgg_nm):
        return (base_sgg_cd, base_sgg_cd)
    if not sg_nm and sgg_nm:
        return (None, base_sgg_cd)
    return (None, base_sgg_cd)

def load_region_maps(mapping_csv: Path) -> RegionMaps:
    admin_by_code: dict[str, RegionInfo] = {}
    sgg_by_code: dict[str, RegionInfo] = {}
    with mapping_csv.open('r', encoding='utf-8-sig', newline='') as source:
        reader = csv.DictReader(source)
        for row in reader:
            admin_code = normalize_digits(row.get('행정동코드'))
            if len(admin_code) != 10:
                continue
            ctpv_cd = admin_code[:2]
            ctpv_nm = blank_to_none(row.get('시도명'))
            sg_nm, sgg_nm = split_sg_sgg_name(ctpv_nm, row.get('시군구명'))
            sg_cd, sgg_cd = derive_sg_sgg_codes(admin_code, sg_nm, sgg_nm)
            emd_nm = blank_to_none(row.get('읍면동명'))
            if sgg_cd is not None:
                sgg_by_code.setdefault(sgg_cd, RegionInfo(ctpv_cd=ctpv_cd, ctpv_nm=ctpv_nm, sg_cd=sg_cd, sg_nm=sg_nm, sgg_cd=sgg_cd, sgg_nm=sgg_nm))
            if admin_code.endswith('00000'):
                continue
            admin_by_code.setdefault(admin_code, RegionInfo(ctpv_cd=ctpv_cd, ctpv_nm=ctpv_nm, sg_cd=sg_cd, sg_nm=sg_nm, sgg_cd=sgg_cd, sgg_nm=sgg_nm, adstr_dong_cd=admin_code, emd_nm=emd_nm))
    LOGGER.info(f'지역 매핑 로드 완료: 행정동 {len(admin_by_code):,}, 시군구 {len(sgg_by_code):,}')
    return RegionMaps(admin_by_code=admin_by_code, sgg_by_code=sgg_by_code)

def infer_file_kind(path: Path) -> tuple[str, str] | None:
    match = FILE_PATTERN.match(path.name)
    if match is None:
        return None
    return (match.group(1).upper(), match.group(2))

def list_input_files(input_dir: Path, input_file: Path | None) -> list[Path]:
    if input_file is not None:
        return [input_file]
    return sorted((path for path in input_dir.glob('cb_od_*_*/cb_od_*_*.csv') if FILE_PATTERN.match(path.name)))

def validate_header(fieldnames: list[str] | None, path: Path, spatial_unit_se_cd: str) -> None:
    if not fieldnames:
        raise RuntimeError(f'CSV 헤더를 찾지 못했습니다: {path}')
    required_columns = ADM_SOURCE_COLUMNS if spatial_unit_se_cd == 'ADM' else SGG_SOURCE_COLUMNS
    missing_columns = [column for column in required_columns if column not in fieldnames]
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

def transform_region(source_code: object, spatial_unit_se_cd: str, maps: RegionMaps) -> tuple[dict[str, object] | None, LoadStats]:
    stats = LoadStats()
    if spatial_unit_se_cd == 'ADM':
        src_admin_code, admin_code = parse_admin_code(source_code)
        if src_admin_code is None or admin_code is None:
            stats.invalid_code_values = 1
            return (None, stats)
        info = maps.admin_by_code.get(admin_code)
        if info is None:
            stats.missing_admin_mapping_rows = 1
            info = RegionInfo(ctpv_cd=admin_code[:2], ctpv_nm=None, sg_cd=None, sg_nm=None, sgg_cd=admin_code[:5], sgg_nm=None, adstr_dong_cd=admin_code, emd_nm=None)
        return ({'src_rgn_cd': src_admin_code, 'ctpv_cd': info.ctpv_cd, 'ctpv_nm': info.ctpv_nm, 'sg_cd': info.sg_cd, 'sg_nm': info.sg_nm, 'sgg_cd': info.sgg_cd, 'sgg_nm': info.sgg_nm, 'src_adstr_dong_cd': src_admin_code, 'adstr_dong_cd': admin_code, 'emd_nm': info.emd_nm}, stats)
    sgg_code = parse_sgg_code(source_code)
    if sgg_code is None:
        stats.invalid_code_values = 1
        return (None, stats)
    info = maps.sgg_by_code.get(sgg_code)
    if info is None:
        stats.missing_sgg_mapping_rows = 1
        info = RegionInfo(ctpv_cd=sgg_code[:2], ctpv_nm=None, sg_cd=None, sg_nm=None, sgg_cd=sgg_code, sgg_nm=None)
    return ({'src_rgn_cd': sgg_code, 'ctpv_cd': info.ctpv_cd, 'ctpv_nm': info.ctpv_nm, 'sg_cd': info.sg_cd, 'sg_nm': info.sg_nm, 'sgg_cd': info.sgg_cd, 'sgg_nm': info.sgg_nm, 'src_adstr_dong_cd': None, 'adstr_dong_cd': None, 'emd_nm': None}, stats)

def transform_row(row: dict[str, str], spatial_unit_se_cd: str, maps: RegionMaps) -> tuple[dict[str, object] | None, LoadStats]:
    stats = LoadStats(source_rows=1)
    stdr_ym = parse_yyyymm(row.get('ETL_YM'))
    wkday_cd = blank_to_none(row.get('WEEKDAY'))
    o_tmzon_cd = parse_time_code(row.get('O_TIME_CD'))
    d_tmzon_cd = parse_time_code(row.get('D_TIME_CD'))
    mvmn_prps_cd = normalize_code(row.get('PURPOSE'))
    trnsport_mns_cd = normalize_code(row.get('TRANS'))
    gndr_cd = blank_to_none(row.get('SEX_CD'))
    age_cd = normalize_code(row.get('AGE_CD'))
    mvmn_popltn_cnt = parse_decimal(row.get('CNT'))
    if age_cd is not None and age_cd.isdigit():
        age_cd = f'{int(age_cd):02d}'
    base_required = [stdr_ym, wkday_cd, o_tmzon_cd, d_tmzon_cd, mvmn_prps_cd, trnsport_mns_cd, gndr_cd, age_cd, mvmn_popltn_cnt]
    if any((value is None for value in base_required)):
        stats.skipped_rows = 1
        stats.invalid_code_values += sum((value is None for value in base_required[:-1]))
        stats.invalid_numeric_values += int(mvmn_popltn_cnt is None)
        return (None, stats)
    if wkday_cd not in WEEKDAY_NAMES or mvmn_prps_cd not in PURPOSE_NAMES or trnsport_mns_cd not in TRANSPORT_NAMES or (gndr_cd not in GENDER_NAMES) or (age_cd not in AGE_NAMES):
        stats.skipped_rows = 1
        stats.invalid_code_values += 1
        return (None, stats)
    origin_column = 'O_ADMI_CD' if spatial_unit_se_cd == 'ADM' else 'O_SGG_CD'
    destination_column = 'D_ADMI_CD' if spatial_unit_se_cd == 'ADM' else 'D_SGG_CD'
    origin, origin_stats = transform_region(row.get(origin_column), spatial_unit_se_cd, maps)
    destination, destination_stats = transform_region(row.get(destination_column), spatial_unit_se_cd, maps)
    add_stats(stats, origin_stats)
    add_stats(stats, destination_stats)
    if origin is None or destination is None:
        stats.skipped_rows = 1
        return (None, stats)
    return ({'stdr_ym': stdr_ym, 'wkday_cd': wkday_cd, 'wkday_nm': WEEKDAY_NAMES.get(wkday_cd), 'spatial_unit_se_cd': spatial_unit_se_cd, 'spatial_unit_se_nm': '행정동' if spatial_unit_se_cd == 'ADM' else '시군구', 'o_tmzon_cd': o_tmzon_cd, 'd_tmzon_cd': d_tmzon_cd, 'o_src_rgn_cd': origin['src_rgn_cd'], 'o_ctpv_cd': origin['ctpv_cd'], 'o_ctpv_nm': origin['ctpv_nm'], 'o_sg_cd': origin['sg_cd'], 'o_sg_nm': origin['sg_nm'], 'o_sgg_cd': origin['sgg_cd'], 'o_sgg_nm': origin['sgg_nm'], 'o_src_adstr_dong_cd': origin['src_adstr_dong_cd'], 'o_adstr_dong_cd': origin['adstr_dong_cd'], 'o_emd_nm': origin['emd_nm'], 'd_src_rgn_cd': destination['src_rgn_cd'], 'd_ctpv_cd': destination['ctpv_cd'], 'd_ctpv_nm': destination['ctpv_nm'], 'd_sg_cd': destination['sg_cd'], 'd_sg_nm': destination['sg_nm'], 'd_sgg_cd': destination['sgg_cd'], 'd_sgg_nm': destination['sgg_nm'], 'd_src_adstr_dong_cd': destination['src_adstr_dong_cd'], 'd_adstr_dong_cd': destination['adstr_dong_cd'], 'd_emd_nm': destination['emd_nm'], 'mvmn_prps_cd': mvmn_prps_cd, 'mvmn_prps_nm': PURPOSE_NAMES.get(mvmn_prps_cd), 'trnsport_mns_cd': trnsport_mns_cd, 'trnsport_mns_nm': TRANSPORT_NAMES.get(trnsport_mns_cd), 'gndr_cd': gndr_cd, 'gndr_nm': GENDER_NAMES.get(gndr_cd), 'age_cd': age_cd, 'age_nm': AGE_NAMES.get(age_cd), 'mvmn_popltn_cnt': mvmn_popltn_cnt}, stats)

def copy_rows(channel, table_name: str, batch: list[dict[str, object]]) -> int:
    count = channel.write_rows(table_name, INSERT_COLUMNS, batch, source_srid=None)
    return count

def add_stats(target: LoadStats, source: LoadStats) -> None:
    target.source_rows += source.source_rows
    target.insert_rows += source.insert_rows
    target.skipped_rows += source.skipped_rows
    target.checkpoint_skipped_rows += source.checkpoint_skipped_rows
    target.invalid_code_values += source.invalid_code_values
    target.invalid_numeric_values += source.invalid_numeric_values
    target.missing_admin_mapping_rows += source.missing_admin_mapping_rows
    target.missing_sgg_mapping_rows += source.missing_sgg_mapping_rows

def process_data(input_dir: Path, input_file: Path | None, mapping_csv: Path, table_name: str, output, copy_chunk_size: int, dry_run: bool, progress_interval: int, truncate: bool, lock_timeout: str, statement_timeout: str, synchronous_commit: str, checkpoint_file: Path, no_resume_checkpoint: bool, reset_checkpoint: bool, max_rows: int | None) -> LoadStats:
    source_files = list_input_files(input_dir, input_file)
    stats = LoadStats(source_files=len(source_files))
    maps = load_region_maps(mapping_csv)
    batch: list[dict[str, object]] = []
    channel = None if output is None else output.channel()
    use_checkpoint = not dry_run and (not no_resume_checkpoint)
    checkpoint = load_checkpoint(checkpoint_file) if use_checkpoint else {'version': 1, 'files': {}}
    LOGGER.info(f'입력 파일 {len(source_files):,}개를 처리합니다.')
    LOGGER.info(f'체크포인트 파일: {checkpoint_file}' if use_checkpoint else '체크포인트를 사용하지 않습니다.')
    for file_index, path in enumerate(source_files, start=1):
        LOGGER.info(f'처리 대상 파일 {file_index:,}: {path}')
    try:
        if channel is not None:
            if truncate:
                LOGGER.info(f'테이블 비우기 시작: {table_name}')
                LOGGER.info(f'테이블 비우기 완료: {table_name}')
            if use_checkpoint and (truncate or reset_checkpoint):
                reset_checkpoint_entries(checkpoint, checkpoint_file, source_files, table_name)
                LOGGER.info('대상 파일의 체크포인트를 초기화했습니다.')
        for file_index, path in enumerate(source_files, start=1):
            inferred = infer_file_kind(path)
            if inferred is None:
                raise RuntimeError(f'파일명에서 공간단위와 기준년월을 찾지 못했습니다: {path}')
            spatial_unit_se_cd, file_stdr_ym = inferred
            file_rows = 0
            processed_rows = 0
            stopped_by_max_rows = False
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
            encoding = detect_encoding(path)
            LOGGER.info(f'[{file_index:,}/{len(source_files):,}] 파일 처리 시작: {path.name}, 공간단위={spatial_unit_se_cd}, 기준년월={file_stdr_ym}, 인코딩={encoding}')
            with path.open('r', encoding=encoding, newline='') as source:
                reader = csv.DictReader(source)
                validate_header(reader.fieldnames, path, spatial_unit_se_cd)
                for row in reader:
                    if resume_source_rows > 0 and file_rows < resume_source_rows:
                        file_rows += 1
                        stats.checkpoint_skipped_rows += 1
                        continue
                    if max_rows is not None and processed_rows >= max_rows:
                        stopped_by_max_rows = True
                        break
                    file_rows += 1
                    processed_rows += 1
                    transformed, row_stats = transform_row(row, spatial_unit_se_cd, maps)
                    add_stats(stats, row_stats)
                    if transformed is None:
                        continue
                    if transformed['stdr_ym'] != file_stdr_ym:
                        stats.skipped_rows += 1
                        stats.invalid_code_values += 1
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
                update_checkpoint_entry(checkpoint, checkpoint_file, path, table_name, file_rows, completed=not stopped_by_max_rows)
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
