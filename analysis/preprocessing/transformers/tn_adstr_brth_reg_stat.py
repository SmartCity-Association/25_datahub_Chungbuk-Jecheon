from __future__ import annotations
import argparse
import csv
import os
import re
import sys
from collections import defaultdict
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from pathlib import Path
PROJECT_ROOT = Path(__file__).resolve().parents[1]
SRC_DIR = PROJECT_ROOT / 'src'
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))
from cb.customLogger import get_logger
DEFAULT_INPUT_DIR = Path('output/주민등록기준 출생등록')
DEFAULT_MAPPING_CSV = Path('행정동코드_법정동코드 매핑(말소코드포함).csv')
DEFAULT_TABLE_NAME = 'public.tn_adstr_brth_reg_stat'
DEFAULT_BATCH_SIZE = 5000
LOGGER = get_logger(Path(__file__).stem, use_file=False)
INSERT_COLUMNS = ['adstr_dong_cd', 'ctpv_cd', 'ctpv_nm', 'sg_cd', 'sg_nm', 'sgg_cd', 'sgg_nm', 'emd_nm', 'src_emd_nm', 'stdr_yr', 'stdr_mm', 'male_brth_reg_cnt', 'female_brth_reg_cnt', 'brth_reg_cnt']
REGION_PATTERN = re.compile('^(?P<name>.+?)\\s*\\((?P<code>[0-9]{10})\\)$')
MONTH_COLUMN_PATTERN = re.compile('^(?P<year>[0-9]{4})년(?P<month>[0-9]{2})월_(?P<item>.+)$')

@dataclass(frozen=True)
class LegalMapping:
    ctpv_cd: str | None
    ctpv_nm: str
    sg_cd: str | None
    sg_nm: str | None
    sgg_cd: str | None
    sgg_nm: str | None
    emd_nm: str | None
    ambiguous: bool

@dataclass
class LoadStats:
    file_count: int = 0
    source_rows: int = 0
    insert_rows: int = 0
    skipped_rows: int = 0
    missing_region_rows: int = 0
    missing_mapping_rows: int = 0
    ambiguous_legal_rows: int = 0
    invalid_numeric_values: int = 0

def blank_to_none(value: object) -> str | None:
    normalized = str(value or '').strip()
    return normalized or None

def normalize_ymd(value: object) -> str | None:
    digits = re.sub('\\D', '', str(value or ''))
    if len(digits) == 8:
        return digits
    return None

def is_effective(created_ymd: str | None, retired_ymd: str | None, reference_ymd: str) -> bool:
    created = created_ymd or '00000000'
    retired = retired_ymd or '99991231'
    return created <= reference_ymd < retired

def split_region_name(region_name: str) -> tuple[str | None, str | None, str | None]:
    normalized = re.sub('\\s+', ' ', region_name).strip()
    if normalized == '전국':
        return ('전국', None, None)
    parts = normalized.split(' ')
    if len(parts) == 1:
        return (parts[0], None, None)
    if len(parts) == 2:
        return (parts[0], parts[1], None)
    if len(parts) == 3 and parts[1].endswith('시') and parts[2].endswith('구'):
        return (parts[0], f'{parts[1]} {parts[2]}', None)
    if len(parts) >= 4 and parts[1].endswith('시') and parts[2].endswith('구'):
        return (parts[0], f'{parts[1]} {parts[2]}', parts[-1])
    return (parts[0], parts[1], parts[-1])

def split_sg_sgg_name(ctpv_nm: str | None, raw_sgg_nm: str | None) -> tuple[str | None, str | None]:
    sgg_nm = blank_to_none(raw_sgg_nm)
    if sgg_nm is None:
        return (None, None)
    if ctpv_nm == '세종특별자치시':
        return (None, None)
    if ctpv_nm and (ctpv_nm.endswith('광역시') or ctpv_nm == '서울특별시'):
        return (sgg_nm, sgg_nm)
    if ctpv_nm == '전국':
        return (None, sgg_nm)
    match = re.match('^(.+시)\\s+(.+구)$', sgg_nm)
    if match:
        return (match.group(1), sgg_nm)
    match = re.match('^(.+시)(.+구)$', sgg_nm)
    if match:
        return (match.group(1), sgg_nm)
    return (sgg_nm, sgg_nm)

def registration_sgg_name(sg_nm: str | None, sgg_nm: str | None) -> str | None:
    if sg_nm and sgg_nm and sg_nm.endswith('시') and sgg_nm.startswith(sg_nm):
        district = sgg_nm[len(sg_nm):].strip()
        if district.endswith('구'):
            return district
    return sgg_nm

def derive_sg_sgg_codes(admin_code: str, sg_nm: str | None, sgg_nm: str | None) -> tuple[str | None, str | None]:
    base_sgg_cd = admin_code[:5]
    if admin_code[2:] == '00000000':
        return (None, None)
    if admin_code.startswith('36') and (not sg_nm) and (not sgg_nm):
        return (None, None)
    if sg_nm and sgg_nm and (sg_nm != sgg_nm):
        return (f'{admin_code[:4]}0', base_sgg_cd)
    if sg_nm:
        return (base_sgg_cd, base_sgg_cd)
    if sgg_nm:
        return (None, base_sgg_cd)
    return (None, base_sgg_cd)

def build_ctpv_cd(admin_code_or_ctpv_cd: str | None) -> str | None:
    if not admin_code_or_ctpv_cd:
        return None
    digits = re.sub('\\D', '', admin_code_or_ctpv_cd)
    if len(digits) >= 2:
        return f'{digits[:2]}000'
    return None

def normalize_emd_nm(admin_code: str, emd_nm: str | None) -> str | None:
    return None if admin_code.endswith('00000') else emd_nm

def parse_region(value: object) -> tuple[str | None, str | None, str | None, str | None]:
    normalized = blank_to_none(value)
    if normalized is None:
        return (None, None, None, None)
    match = REGION_PATTERN.match(normalized)
    if not match:
        return (None, None, None, None)
    region_name = re.sub('\\s+', ' ', match.group('name')).strip()
    code = match.group('code')
    ctpv_nm, sgg_nm, emd_nm = split_region_name(region_name)
    return (code, ctpv_nm, sgg_nm, emd_nm)

def parse_int(value: object) -> tuple[int | None, bool]:
    normalized = blank_to_none(value)
    if normalized is None or normalized in {'-', '.'}:
        return (None, False)
    try:
        return (int(Decimal(normalized.replace(',', ''))), False)
    except (InvalidOperation, ValueError):
        return (None, True)

def build_month_columns(header: list[str]) -> dict[tuple[str, str], dict[str, str]]:
    result: dict[tuple[str, str], dict[str, str]] = defaultdict(dict)
    for column in header[1:]:
        match = MONTH_COLUMN_PATTERN.match(column)
        if not match:
            continue
        key = (match.group('year'), match.group('month'))
        item = match.group('item')
        if item == '남자인구수':
            result[key]['male_brth_reg_cnt'] = column
        elif item == '여자인구수':
            result[key]['female_brth_reg_cnt'] = column
        elif item == '계':
            result[key]['brth_reg_cnt'] = column
    return dict(sorted(result.items()))

def build_legal_mapping(mapping_csv: Path, reference_ymd: str) -> dict[str, LegalMapping]:
    records_by_admin_code: dict[str, list[dict[str, str | None]]] = defaultdict(list)
    with mapping_csv.open('r', encoding='utf-8-sig', newline='') as source:
        for row in csv.DictReader(source):
            admin_code = str(row.get('행정동코드', '')).strip()
            legal_code = str(row.get('법정동코드', '')).strip()
            if len(admin_code) != 10 or len(legal_code) != 10:
                continue
            created_ymd = normalize_ymd(row.get('생성일자'))
            retired_ymd = normalize_ymd(row.get('말소일자'))
            if not is_effective(created_ymd, retired_ymd, reference_ymd):
                continue
            records_by_admin_code[admin_code].append({'admin_code': admin_code, 'ctpv_nm': blank_to_none(row.get('시도명')), 'sgg_nm': blank_to_none(row.get('시군구명')), 'emd_nm': blank_to_none(row.get('읍면동명')), 'legal_code': legal_code, 'legal_name': blank_to_none(row.get('동리명')) or blank_to_none(row.get('읍면동명'))})
    result: dict[str, LegalMapping] = {}
    for admin_code, records in records_by_admin_code.items():
        exact_records = [record for record in records if record['legal_code'] == admin_code]
        unique_legal = {(record['legal_code'], record['legal_name']) for record in records}
        chosen = exact_records[0] if exact_records else records[0]
        if exact_records or len(unique_legal) == 1:
            sg_nm, sgg_nm = split_sg_sgg_name(chosen['ctpv_nm'], chosen['sgg_nm'])
            sg_cd, sgg_cd = derive_sg_sgg_codes(admin_code, sg_nm, sgg_nm)
            result[admin_code] = LegalMapping(ctpv_cd=build_ctpv_cd(admin_code), ctpv_nm=str(chosen['ctpv_nm'] or ''), sg_cd=sg_cd, sg_nm=sg_nm, sgg_cd=sgg_cd, sgg_nm=sgg_nm, emd_nm=normalize_emd_nm(admin_code, chosen['emd_nm']), ambiguous=False)
        else:
            sg_nm, sgg_nm = split_sg_sgg_name(chosen['ctpv_nm'], chosen['sgg_nm'])
            sg_cd, sgg_cd = derive_sg_sgg_codes(admin_code, sg_nm, sgg_nm)
            result[admin_code] = LegalMapping(ctpv_cd=build_ctpv_cd(admin_code), ctpv_nm=str(chosen['ctpv_nm'] or ''), sg_cd=sg_cd, sg_nm=sg_nm, sgg_cd=sgg_cd, sgg_nm=sgg_nm, emd_nm=normalize_emd_nm(admin_code, chosen['emd_nm']), ambiguous=True)
    return result

def transform_file(path: Path, mapping_csv: Path) -> tuple[list[dict[str, object]], LoadStats]:
    stats = LoadStats(file_count=1)
    reference_ymd_match = re.search('([0-9]{4})', path.name)
    if not reference_ymd_match:
        raise ValueError(f'파일명에서 기준연도를 찾을 수 없습니다: {path}')
    reference_ymd = f'{reference_ymd_match.group(1)}1231'
    legal_mapping_by_admin_code = build_legal_mapping(mapping_csv, reference_ymd)
    rows: list[dict[str, object]] = []
    from etl.sources import text_stream
    with text_stream(path) as source:
        reader = csv.DictReader(source)
        if reader.fieldnames is None:
            return (rows, stats)
        month_columns = build_month_columns(reader.fieldnames)
        for source_row in reader:
            stats.source_rows += 1
            admin_code, sou_ctpv_nm, sou_sgg_nm, src_emd_nm = parse_region(source_row.get('행정구역'))
            if admin_code is None:
                stats.skipped_rows += 1
                stats.missing_region_rows += 1
                continue
            mapping = legal_mapping_by_admin_code.get(admin_code)
            if mapping is None:
                stats.missing_mapping_rows += 1
            elif mapping.ambiguous:
                stats.ambiguous_legal_rows += 1
            fallback_sg_nm, fallback_sgg_nm = split_sg_sgg_name(sou_ctpv_nm, sou_sgg_nm)
            fallback_sg_cd, fallback_sgg_cd = derive_sg_sgg_codes(admin_code, fallback_sg_nm, fallback_sgg_nm)
            ctpv_cd = mapping.ctpv_cd if mapping and mapping.ctpv_cd else build_ctpv_cd(admin_code)
            ctpv_nm = mapping.ctpv_nm if mapping and mapping.ctpv_nm else sou_ctpv_nm
            sg_cd = mapping.sg_cd if mapping and mapping.sg_cd else fallback_sg_cd
            sg_nm = mapping.sg_nm if mapping and mapping.sg_nm else fallback_sg_nm
            sgg_cd = mapping.sgg_cd if mapping and mapping.sgg_cd else fallback_sgg_cd
            sgg_nm = mapping.sgg_nm if mapping and mapping.sgg_nm else fallback_sgg_nm
            emd_nm = mapping.emd_nm if mapping and mapping.emd_nm else normalize_emd_nm(admin_code, src_emd_nm)
            for (stdr_yr, stdr_mm), columns in month_columns.items():
                ml_count, invalid_ml = parse_int(source_row.get(columns.get('male_brth_reg_cnt', '')))
                fml_count, invalid_fml = parse_int(source_row.get(columns.get('female_brth_reg_cnt', '')))
                total_count, invalid_total = parse_int(source_row.get(columns.get('brth_reg_cnt', '')))
                stats.invalid_numeric_values += int(invalid_ml) + int(invalid_fml) + int(invalid_total)
                rows.append({'ctpv_cd': ctpv_cd, 'sg_cd': sg_cd, 'sgg_cd': sgg_cd, 'adstr_dong_cd': admin_code, 'ctpv_nm': ctpv_nm, 'sg_nm': sg_nm, 'sgg_nm': registration_sgg_name(sg_nm, sgg_nm), 'emd_nm': emd_nm, 'src_emd_nm': src_emd_nm, 'stdr_yr': stdr_yr, 'stdr_mm': stdr_mm, 'male_brth_reg_cnt': ml_count, 'female_brth_reg_cnt': fml_count, 'brth_reg_cnt': total_count})
                stats.insert_rows += 1
    return (rows, stats)

def merge_stats(target: LoadStats, source: LoadStats) -> None:
    target.file_count += source.file_count
    target.source_rows += source.source_rows
    target.insert_rows += source.insert_rows
    target.skipped_rows += source.skipped_rows
    target.missing_region_rows += source.missing_region_rows
    target.missing_mapping_rows += source.missing_mapping_rows
    target.ambiguous_legal_rows += source.ambiguous_legal_rows
    target.invalid_numeric_values += source.invalid_numeric_values

def flush_batch(channel, table_name: str, batch: list[dict[str, object]]) -> int:
    count = channel.write_rows(table_name, INSERT_COLUMNS, batch, source_srid=None)
    return count

def process_data(input_dir: Path, mapping_csv: Path, table_name: str, output, batch_size: int, dry_run: bool, truncate: bool) -> LoadStats:
    files = sorted(input_dir.glob('*.csv'))
    if not files:
        raise FileNotFoundError(f'적재할 CSV 파일이 없습니다: {input_dir}')
    total_stats = LoadStats()
    batch: list[dict[str, object]] = []
    channel = None if output is None else output.channel()
    try:
        if channel is not None and truncate:
            LOGGER.info(f'테이블 비우기 시작: {table_name}')
            LOGGER.info(f'테이블 비우기 완료: {table_name}')
        for index, path in enumerate(files, start=1):
            LOGGER.info(f'파일 처리 시작 {index}/{len(files)}: {path.name}')
            rows, stats = transform_file(path, mapping_csv)
            merge_stats(total_stats, stats)
            LOGGER.info(f'파일 변환 완료: {path.name} 원천 {stats.source_rows:,}행, 적재 대상 {len(rows):,}행')
            if dry_run:
                continue
            for row in rows:
                batch.append(row)
                if len(batch) >= batch_size:
                    flush_batch(channel, table_name, batch)
                    batch.clear()
        if not dry_run and batch:
            flush_batch(channel, table_name, batch)
    except Exception:
        if output is not None and (not output.closed):
            pass
        LOGGER.exception('적재 중 오류가 발생하여 트랜잭션을 롤백했습니다.')
        raise
    finally:
        if channel is not None:
            channel.close()
    return total_stats
