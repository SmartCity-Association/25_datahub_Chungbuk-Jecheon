from __future__ import annotations
import argparse
import json
import os
import re
import sys
from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Iterator
from openpyxl import load_workbook
PROJECT_ROOT = Path(__file__).resolve().parents[1]
SRC_DIR = PROJECT_ROOT / 'src'
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))
from cb.admin_dong_mapping import AdminDongMapper
from cb.customLogger import get_logger
from cb.juso_address import build_optional_juso_converter, choose_with_juso_fallback
DEFAULT_INPUT_XLSX = Path('output/노인복지시설/노인복지시설 현황.xlsx')
DEFAULT_SHEET_NAME = '5.노인복지시설'
DEFAULT_MAPPING_CSV = Path('행정동코드_법정동코드 매핑(말소코드포함).csv')
DEFAULT_COORD_CACHE = Path('output/노인복지시설/vworld_senior_welfare_fclt_coord_cache.json')
DEFAULT_TABLE_NAME = 'public.tn_senior_welfare_fclt_stat'
DEFAULT_BATCH_SIZE = 2000
LOGGER = get_logger(Path(__file__).stem, use_file=False)
INSERT_COLUMNS = ['adstr_dong_cd', 'ctpv_cd', 'ctpv_nm', 'sg_cd', 'sg_nm', 'sgg_cd', 'sgg_nm', 'emd_nm', 'stdg_dong_cd', 'fclt_se_nm', 'fclt_nm', 'lctn_daddr', 'telno', 'instl_date_raw', 'instl_ymd', 'instl_dt', 'lat', 'lon']
SOURCE_HEADERS = ('구분', '시군', '시설명', '소재지', '전화번호', '설치일')

@dataclass
class LoadStats:
    source_rows: int = 0
    insert_rows: int = 0
    skipped_rows: int = 0
    duplicate_rows: int = 0
    missing_mapping_rows: int = 0
    coordinate_rows: int = 0
    invalid_date_values: int = 0

def blank_to_none(value: object) -> str | None:
    normalized = str(value or '').strip()
    if not normalized or normalized.lower() in {'null', 'none', 'nan'}:
        return None
    return re.sub('\\s+', ' ', normalized)

def normalize_address(value: object) -> str | None:
    address = blank_to_none(value)
    if address is None:
        return None
    address = re.sub('\\b진천근\\b', '진천군', address)
    if address.startswith('충청북도'):
        return address
    return f'충청북도 {address}'

def normalize_install_date(value: object) -> tuple[str | None, str | None, date | None, bool]:
    if value is None:
        return (None, None, None, False)
    if isinstance(value, datetime):
        raw_value = value.strftime('%Y-%m-%d')
    elif isinstance(value, date):
        raw_value = value.strftime('%Y-%m-%d')
    else:
        raw_value = blank_to_none(value)
    if raw_value is None:
        return (None, None, None, False)
    numeric = re.sub('\\D', '', raw_value)
    if len(numeric) != 8:
        return (raw_value, None, None, True)
    try:
        parsed = date(int(numeric[:4]), int(numeric[4:6]), int(numeric[6:8]))
    except ValueError:
        return (raw_value, None, None, True)
    return (raw_value, numeric, parsed, False)

def split_sg_sgg_name(ctpv_nm: str | None, raw_sgg_nm: str | None) -> tuple[str | None, str | None]:
    sgg_nm = blank_to_none(raw_sgg_nm)
    if sgg_nm is None or ctpv_nm == '세종특별자치시':
        return (None, None)
    if ctpv_nm == '서울특별시' or str(ctpv_nm or '').endswith('광역시'):
        return (sgg_nm, sgg_nm)
    match = re.fullmatch('(.+시)\\s+(.+구)', sgg_nm)
    if match:
        return (match.group(1), sgg_nm)
    match = re.fullmatch('(.+시)(.+구)', sgg_nm)
    if match:
        return (match.group(1), sgg_nm)
    return (sgg_nm, sgg_nm)

def derive_region_codes(admin_dong_code: str | None, sg_nm: str | None, sgg_nm: str | None) -> tuple[str | None, str | None, str | None]:
    if not admin_dong_code:
        return (None, None, None)
    ctpv_cd = admin_dong_code[:2]
    sgg_cd = admin_dong_code[:5]
    sg_cd = f'{admin_dong_code[:4]}0' if sg_nm and sgg_nm and (sg_nm != sgg_nm) else sgg_cd
    return (ctpv_cd, sg_cd, sgg_cd)

def parse_decimal(value: object) -> Decimal | None:
    normalized = blank_to_none(value)
    if normalized is None:
        return None
    try:
        return Decimal(normalized.replace(',', ''))
    except InvalidOperation:
        return None

def load_coordinate_cache(cache_path: Path | None) -> dict[str, tuple[Decimal, Decimal]]:
    if cache_path is None or not cache_path.exists():
        return {}
    payload = json.loads(cache_path.read_text(encoding='utf-8'))
    cache: dict[str, tuple[Decimal, Decimal]] = {}
    for key, result in payload.items():
        if str(result.get('status') or '').upper() != 'OK':
            continue
        lon = parse_decimal(result.get('lon'))
        lat = parse_decimal(result.get('lat'))
        if lon is None or lat is None:
            continue
        address = key.split('::', 1)[-1]
        cache[normalize_address(address) or address] = (lat, lon)
    return cache

def validate_headers(worksheet) -> None:
    actual = tuple((blank_to_none(worksheet.cell(5, column).value) for column in range(2, 8)))
    normalized = tuple(('' if value is None else value.replace('(내선전화)', '').strip() for value in actual))
    if normalized != SOURCE_HEADERS:
        raise ValueError(f'예상하지 못한 XLSX 헤더입니다: {actual}')

def parse_reference_ymd(worksheet) -> str | None:
    title = blank_to_none(worksheet['B2'].value)
    if title is None:
        return None
    match = re.search('(\\d{4})\\D+(\\d{1,2})월', title)
    if match is None:
        return None
    return f'{int(match.group(1)):04d}{int(match.group(2)):02d}01'

def iter_source_rows(worksheet) -> Iterator[dict[str, object]]:
    for row_no, values in enumerate(worksheet.iter_rows(min_row=7, min_col=2, max_col=7, values_only=True), start=7):
        if not any((value not in (None, '') for value in values)):
            continue
        fclt_se_nm, source_sg_nm, fclt_nm, address, telno, install_date = values
        yield {'row_no': row_no, 'fclt_se_nm': fclt_se_nm, 'source_sg_nm': source_sg_nm, 'fclt_nm': fclt_nm, 'address': address, 'telno': telno, 'install_date': install_date}

def transform_row(row: dict[str, object], mapper: AdminDongMapper, address_converter, coordinate_cache: dict[str, tuple[Decimal, Decimal]], reference_ymd: str | None) -> tuple[dict[str, object] | None, tuple[str, str, str, str] | None, bool, bool, bool]:
    fclt_se_nm = blank_to_none(row.get('fclt_se_nm'))
    fclt_nm = blank_to_none(row.get('fclt_nm'))
    address = normalize_address(row.get('address'))
    if not fclt_se_nm or not fclt_nm or (not address):
        return (None, None, False, False, False)
    telno = blank_to_none(row.get('telno'))
    instl_date_raw, instl_ymd, instl_dt, invalid_date = normalize_install_date(row.get('install_date'))
    if instl_date_raw is None:
        return (None, None, False, invalid_date, False)
    duplicate_key = (fclt_se_nm, fclt_nm, address, instl_date_raw)
    mapping = choose_with_juso_fallback(mapper=mapper, row={'lctn_daddr': address}, address_columns=('lctn_daddr',), juso_converter=address_converter, juso_source_columns=('lctn_daddr',), reference_ymd=reference_ymd, default_sido_name='충청북도')
    admin_dong_code = None if mapping is None else mapping.admin_dong_code
    ctpv_nm = None if mapping is None else mapping.sido_name
    sg_nm, sgg_nm = split_sg_sgg_name(ctpv_nm, None if mapping is None else mapping.sigungu_name)
    ctpv_cd, sg_cd, sgg_cd = derive_region_codes(admin_dong_code, sg_nm, sgg_nm)
    coordinates = coordinate_cache.get(address)
    lat, lon = (None, None) if coordinates is None else coordinates
    transformed = {'adstr_dong_cd': admin_dong_code, 'ctpv_cd': ctpv_cd, 'ctpv_nm': ctpv_nm, 'sg_cd': sg_cd, 'sg_nm': sg_nm, 'sgg_cd': sgg_cd, 'sgg_nm': sgg_nm, 'emd_nm': None if mapping is None else mapping.eup_myeon_dong_name, 'stdg_dong_cd': None if mapping is None else mapping.legal_dong_code, 'fclt_se_nm': fclt_se_nm, 'fclt_nm': fclt_nm, 'lctn_daddr': address, 'telno': telno, 'instl_date_raw': instl_date_raw, 'instl_ymd': instl_ymd, 'instl_dt': instl_dt, 'lat': lat, 'lon': lon}
    return (transformed, duplicate_key, mapping is None, invalid_date, coordinates is not None)

def flush_batch(channel, table_name: str, batch: list[dict[str, object]]) -> int:
    count = channel.write_rows(table_name, INSERT_COLUMNS, batch, source_srid=None)
    return count

def process_data(*, input_xlsx: Path, sheet_name: str, mapping_csv: Path, coordinate_cache_path: Path | None, table_name: str, output, batch_size: int, dry_run: bool, truncate: bool, use_juso: bool) -> LoadStats:
    mapper = AdminDongMapper.from_csv(mapping_csv, include_retired=True)
    address_converter = build_optional_juso_converter() if use_juso else None
    coordinate_cache = load_coordinate_cache(coordinate_cache_path)
    stats = LoadStats()
    batch: list[dict[str, object]] = []
    seen_keys: set[tuple[str, str, str, str]] = set()
    channel = None if output is None else output.channel()
    workbook = load_workbook(input_xlsx, read_only=True, data_only=True)
    try:
        if sheet_name not in workbook.sheetnames:
            raise ValueError(f'XLSX 시트를 찾을 수 없습니다: {sheet_name}')
        worksheet = workbook[sheet_name]
        validate_headers(worksheet)
        reference_ymd = parse_reference_ymd(worksheet)
        LOGGER.info(f'입력 XLSX: {input_xlsx}')
        LOGGER.info(f'입력 시트: {sheet_name}')
        LOGGER.info(f"주소 매핑 기준일자: {reference_ymd or '미확인'}")
        LOGGER.info(f'좌표 캐시: {len(coordinate_cache):,}건')
        if channel is not None and truncate:
            LOGGER.info(f'테이블 비우기 시작: {table_name}')
            LOGGER.info(f'테이블 비우기 완료: {table_name}')
        for row in iter_source_rows(worksheet):
            stats.source_rows += 1
            transformed, duplicate_key, missing_mapping, invalid_date, has_coordinate = transform_row(row, mapper, address_converter, coordinate_cache, reference_ymd)
            stats.invalid_date_values += int(invalid_date)
            if transformed is None or duplicate_key is None:
                stats.skipped_rows += 1
                continue
            if duplicate_key in seen_keys:
                stats.duplicate_rows += 1
                continue
            seen_keys.add(duplicate_key)
            stats.missing_mapping_rows += int(missing_mapping)
            stats.coordinate_rows += int(has_coordinate)
            if dry_run:
                stats.insert_rows += 1
                continue
            batch.append(transformed)
            if len(batch) >= batch_size:
                stats.insert_rows += flush_batch(channel, table_name, batch)
                batch.clear()
        if not dry_run and batch:
            stats.insert_rows += flush_batch(channel, table_name, batch)
    except Exception:
        if output is not None and (not output.closed):
            pass
        LOGGER.exception('적재 중 오류가 발생하여 트랜잭션을 롤백했습니다.')
        raise
    finally:
        workbook.close()
        if address_converter is not None:
            address_converter.close()
        if channel is not None:
            channel.close()
    return stats
