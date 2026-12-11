from __future__ import annotations
import argparse
import csv
import io
import os
import re
import sys
from pathlib import Path
PROJECT_ROOT = Path(__file__).resolve().parents[1]
SRC_DIR = PROJECT_ROOT / 'src'
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))
from cb.customLogger import get_logger
DEFAULT_INPUT_DIR = Path('output/1세별 주민등록인구 데이터_월별')
DEFAULT_TABLE_NAME = 'public.tn_adstr_age_popltn_stat'
DEFAULT_COPY_CHUNK_SIZE = 100000
DEFAULT_PROGRESS_INTERVAL = 100000
DEFAULT_LOCK_TIMEOUT = '30s'
DEFAULT_STATEMENT_TIMEOUT = '0'
DEFAULT_SYNCHRONOUS_COMMIT = 'off'
DEFAULT_KEEPALIVES_IDLE = 30
DEFAULT_KEEPALIVES_INTERVAL = 10
DEFAULT_KEEPALIVES_COUNT = 5
LOGGER = get_logger(Path(__file__).stem, use_file=False)
CTPV_NAME_ALIASES = {'전라북도': '전북특별자치도', '강원도': '강원특별자치도'}
CODE_PREFIX_ALIASES = {'42': '51', '45': '52'}
INSERT_COLUMNS = ['sg_cd', 'sgg_cd', 'adstr_dong_cd', 'ctpv_nm', 'sg_nm', 'sgg_nm', 'emd_nm', 'stdr_yr', 'stdr_mm', 'gndr', 'age_no', 'popltn_cnt']

def open_csv(path: Path):
    try:
        return path.open('r', encoding='utf-8-sig', newline='')
    except UnicodeDecodeError:
        raise

def detect_encoding(path: Path) -> str:
    for encoding in ('utf-8-sig', 'cp949', 'euc-kr'):
        try:
            with path.open('r', encoding=encoding, newline='') as source:
                source.read(4096)
            return encoding
        except UnicodeDecodeError:
            continue
    return 'utf-8-sig'

def parse_address(address: str) -> tuple[str | None, str | None, str | None, str | None]:
    parts = address.split()
    if not parts:
        return (None, None, None, None)
    ctpv_nm = CTPV_NAME_ALIASES.get(parts[0], parts[0])
    if len(parts) >= 4 and parts[1].endswith('시') and parts[2].endswith(('구', '군')):
        return (ctpv_nm, parts[1], f'{parts[1]} {parts[2]}', ' '.join(parts[3:]))
    if len(parts) >= 3:
        if parts[1].endswith(('시', '군')):
            return (ctpv_nm, parts[1], parts[1], ' '.join(parts[2:]))
        return (ctpv_nm, None, parts[1], ' '.join(parts[2:]))
    if len(parts) == 2:
        return (ctpv_nm, None, parts[1], None)
    return (ctpv_nm, None, None, None)

def normalize_admin_code(adstr_dong_cd: str) -> str:
    prefix = adstr_dong_cd[:2]
    replacement = CODE_PREFIX_ALIASES.get(prefix)
    if replacement is None:
        return adstr_dong_cd
    return replacement + adstr_dong_cd[2:]

def derive_sg_code(adstr_dong_cd: str, sg_nm: str | None, sgg_nm: str | None) -> str | None:
    if not sgg_nm:
        return None
    if not sg_nm:
        return adstr_dong_cd[:5]
    if sg_nm == sgg_nm:
        return adstr_dong_cd[:5]
    return f'{adstr_dong_cd[:4]}0'

def parse_population(value: str | None) -> int:
    normalized = str(value or '').replace(',', '').strip()
    if not normalized or normalized == '-':
        return 0
    return int(float(normalized))

def parse_age_no(age_grp_nm: str) -> int | None:
    if age_grp_nm == '100세 이상':
        return 100
    match = re.fullmatch('(\\d{1,3})세', age_grp_nm)
    if not match:
        return None
    age_no = int(match.group(1))
    if age_no < 0 or age_no > 100:
        return None
    return age_no

def iter_transformed_rows(path: Path):
    period_match = re.search('(\\d{4})[_-]?(\\d{2})', path.name)
    if period_match:
        stdr_yr = period_match.group(1)
        stdr_mm = period_match.group(2)
        period_prefix = f'{stdr_yr}년{stdr_mm}월'
    else:
        year_match = re.search('(\\d{4})', path.name)
        if not year_match:
            return
        stdr_yr = year_match.group(1)
        stdr_mm = '12'
        period_prefix = f'{stdr_yr}년'
    if not re.fullmatch('(0[1-9]|1[0-2])', stdr_mm):
        return
    encoding = detect_encoding(path)
    with path.open('r', encoding=encoding, newline='') as source:
        reader = csv.DictReader(source)
        if not reader.fieldnames:
            return
        genders = [(gndr, tag) for gndr, tag in (('T', '계'), ('M', '남'), ('F', '여')) if any((column.startswith(f'{period_prefix}_{tag}_') for column in reader.fieldnames))]
        age_columns_by_gender = {}
        for gndr, tag in genders:
            prefix = f'{period_prefix}_{tag}_'
            age_columns_by_gender[gndr] = [column for column in reader.fieldnames if column.startswith(prefix) and '연령구간인구수' not in column and ('총인구수' not in column)]
        for row in reader:
            admin_match = re.search('\\((\\d{10})\\)', row.get('행정구역', ''))
            if not admin_match:
                continue
            adstr_dong_cd = normalize_admin_code(admin_match.group(1))
            if adstr_dong_cd.endswith('00000'):
                continue
            address = row.get('행정구역', '').split('(')[0].strip()
            ctpv_nm, sg_nm, sgg_nm, emd_nm = parse_address(address)
            sgg_cd = adstr_dong_cd[:5]
            sg_cd = derive_sg_code(adstr_dong_cd, sg_nm, sgg_nm)
            if sg_nm is None and sgg_nm is not None:
                sg_nm = sgg_nm
            for gndr, tag in genders:
                prefix = f'{period_prefix}_{tag}_'
                for column in age_columns_by_gender[gndr]:
                    age_grp_nm = column.replace(prefix, '')
                    age_no = parse_age_no(age_grp_nm)
                    if age_no is None:
                        continue
                    yield {'sg_cd': sg_cd, 'sgg_cd': sgg_cd, 'adstr_dong_cd': adstr_dong_cd, 'ctpv_nm': ctpv_nm, 'sg_nm': sg_nm, 'sgg_nm': sgg_nm, 'emd_nm': emd_nm, 'stdr_yr': stdr_yr, 'stdr_mm': stdr_mm, 'gndr': gndr, 'age_no': age_no, 'popltn_cnt': parse_population(row.get(column))}

def copy_rows(channel, table_name: str, batch: list[dict[str, object]]) -> int:
    count = channel.write_rows(table_name, INSERT_COLUMNS, batch, source_srid=None)
    return count

def list_source_files(input_dir: Path, input_file: Path | None, resume_after_file: str | None) -> list[Path]:
    if input_file is not None:
        return [input_file]
    source_files = sorted(input_dir.rglob('population_data_*.csv'))
    if resume_after_file:
        source_files = [path for path in source_files if path.name > resume_after_file]
    return source_files

def process_data(input_dir: Path, input_file: Path | None, table_name: str, output, copy_chunk_size: int, dry_run: bool, progress_interval: int, truncate: bool, resume_after_file: str | None, lock_timeout: str, statement_timeout: str, synchronous_commit: str) -> tuple[int, int]:
    source_files = list_source_files(input_dir, input_file, resume_after_file)
    loaded_rows = 0
    channel = None if output is None else output.channel()
    LOGGER.info(f'입력 경로: {(input_file if input_file is not None else input_dir)}')
    LOGGER.info(f'원천 파일 {len(source_files):,}개를 처리합니다.')
    if input_file is not None and resume_after_file:
        LOGGER.info('--input-file이 지정되어 --resume-after-file 옵션은 적용하지 않습니다.')
    elif resume_after_file:
        LOGGER.info(f'재시작 기준 파일: {resume_after_file} 이후 파일부터 처리합니다.')
    try:
        if channel is not None:
            if truncate:
                LOGGER.info(f'테이블 비우기 시작: {table_name}')
                LOGGER.info(f'테이블 비우기 완료: {table_name}')
        for file_index, path in enumerate(source_files, start=1):
            file_rows = 0
            file_loaded_rows = 0
            batch: list[dict[str, object]] = []
            LOGGER.info(f'[{file_index:,}/{len(source_files):,}] 파일 처리 시작: {path.name}')
            try:
                for transformed in iter_transformed_rows(path):
                    file_rows += 1
                    if dry_run:
                        loaded_rows += 1
                        if progress_interval > 0 and loaded_rows % progress_interval == 0:
                            LOGGER.info(f'진행 중: 누적 {loaded_rows:,}행 변환 (현재 파일 {path.name}: {file_rows:,}행)')
                        continue
                    batch.append(transformed)
                    if len(batch) >= copy_chunk_size:
                        LOGGER.info(f'COPY 시작: {len(batch):,}행 (현재 파일 {path.name}: {file_rows:,}행)')
                        file_loaded_rows += copy_rows(channel, table_name, batch)
                        batch.clear()
                        LOGGER.info(f'COPY 완료: 파일 누적 {file_loaded_rows:,}행, 전체 확정 누적 {loaded_rows:,}행 (현재 파일 {path.name}: {file_rows:,}행)')
                if not dry_run and batch:
                    LOGGER.info(f'파일 마지막 COPY 시작: {len(batch):,}행 (현재 파일 {path.name}: {file_rows:,}행)')
                    file_loaded_rows += copy_rows(channel, table_name, batch)
                    batch.clear()
                if not dry_run:
                    LOGGER.info(f'파일 commit 시작: {path.name}, 파일 적재 행 {file_loaded_rows:,}')
                    loaded_rows += file_loaded_rows
                    LOGGER.info(f'파일 commit 완료: {path.name}, 전체 확정 누적 {loaded_rows:,}행')
                LOGGER.info(f'[{file_index:,}/{len(source_files):,}] 파일 처리 완료: {path.name}, 변환 행 {file_rows:,}')
            except Exception:
                if output is not None and (not output.closed):
                    try:
                        pass
                    except Exception:
                        LOGGER.exception('롤백 중 오류가 발생했습니다.')
                LOGGER.exception(f'파일 적재 중 오류가 발생하여 해당 파일 트랜잭션을 롤백했습니다: {path.name}')
                raise
    except Exception:
        LOGGER.exception('적재 중 오류가 발생했습니다.')
        raise
    finally:
        if channel is not None:
            channel.close()
    return (len(source_files), loaded_rows)
