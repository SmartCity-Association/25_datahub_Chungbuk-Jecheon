from __future__ import annotations
import argparse
import csv
import os
import re
import sys
from dataclasses import dataclass
from datetime import date
from decimal import Decimal, InvalidOperation
from pathlib import Path
PROJECT_ROOT = Path(__file__).resolve().parents[1]
SRC_DIR = PROJECT_ROOT / 'src'
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))
from cb.admin_dong_mapping import AdminDongMapper
from cb.juso_address import build_optional_juso_converter, choose_with_juso_fallback
DEFAULT_INPUT_CSV = Path('output/전국 전통시장 목록/전국 전통시장 목록.csv')
DEFAULT_MAPPING_CSV = Path('행정동코드_법정동코드 매핑(말소코드포함).csv')
DEFAULT_TABLE_NAME = 'public.tn_trdit_market_stat'
DEFAULT_BATCH_SIZE = 5000
INSERT_COLUMNS = ['adstr_dong_cd', 'ctpv_nm', 'sgg_nm', 'emd_nm', 'stdg_dong_cd', 'mrkt_nm', 'mrkt_type_nm', 'road_nm_addr', 'lotno_addr', 'stor_cnt', 'prkplce_hold_yn', 'telno', 'ref_date_raw', 'ref_ymd', 'ref_dt', 'instt_cd', 'instt_nm', 'lat', 'lon', 'mrkt_estbl_cycle_cn', 'trtmnt_prdlst_cn', 'use_gcct_cn', 'homepage_url', 'pblic_toilet_hold_yn', 'estbl_yr']

@dataclass
class LoadStats:
    source_rows: int = 0
    insert_rows: int = 0
    skipped_rows: int = 0
    missing_mapping_rows: int = 0
    invalid_date_values: int = 0
    invalid_numeric_values: int = 0
    invalid_code_values: int = 0

def blank_to_none(value: str | None) -> str | None:
    normalized = str(value or '').strip()
    if not normalized or normalized.lower() in {'null', 'none', 'nan'}:
        return None
    return normalized

def parse_yyyymmdd(value: str | None) -> tuple[str | None, date | None, bool]:
    normalized = blank_to_none(value)
    if normalized is None:
        return (None, None, False)
    numeric = re.sub('\\D', '', normalized)
    if len(numeric) != 8:
        return (None, None, True)
    try:
        parsed = date(int(numeric[:4]), int(numeric[4:6]), int(numeric[6:8]))
    except ValueError:
        return (None, None, True)
    return (numeric, parsed, False)

def parse_decimal(value: str | None) -> tuple[Decimal | None, bool]:
    normalized = blank_to_none(value)
    if normalized is None:
        return (None, False)
    try:
        return (Decimal(normalized.replace(',', '')), False)
    except InvalidOperation:
        return (None, True)

def parse_int(value: str | None) -> tuple[int | None, bool]:
    parsed, invalid = parse_decimal(value)
    if parsed is None or invalid:
        return (None if parsed is None else int(parsed), invalid)
    return (int(parsed), False)

def parse_lat(value: str | None) -> tuple[Decimal | None, bool]:
    parsed, invalid = parse_decimal(value)
    if parsed is None or invalid:
        return (parsed, invalid)
    if not Decimal('-90') <= parsed <= Decimal('90'):
        return (None, True)
    return (parsed, False)

def parse_lon(value: str | None) -> tuple[Decimal | None, bool]:
    parsed, invalid = parse_decimal(value)
    if parsed is None or invalid:
        return (parsed, invalid)
    if not Decimal('-180') <= parsed <= Decimal('180'):
        return (None, True)
    return (parsed, False)

def parse_yn(value: str | None) -> tuple[str | None, bool]:
    normalized = blank_to_none(value)
    if normalized is None:
        return (None, False)
    normalized = normalized.upper()
    if normalized in {'Y', 'N'}:
        return (normalized, False)
    return (None, True)

def parse_year(value: str | None) -> tuple[str | None, bool]:
    normalized = blank_to_none(value)
    if normalized is None:
        return (None, False)
    numeric = re.sub('\\D', '', normalized)
    if len(numeric) == 4:
        return (numeric, False)
    return (None, True)

def transform_row(row: dict[str, str], mapper: AdminDongMapper, address_converter) -> tuple[dict[str, object] | None, bool, int, int, int]:
    mrkt_nm = blank_to_none(row.get('mrktNm'))
    if not mrkt_nm:
        return (None, False, 0, 0, 0)
    ref_ymd, ref_dt, invalid_ref_date = parse_yyyymmdd(row.get('referenceDate'))
    stor_cnt, invalid_stor_cnt = parse_int(row.get('storNumber'))
    lat, invalid_lat = parse_lat(row.get('latitude'))
    lon, invalid_lon = parse_lon(row.get('longitude'))
    prkplce_hold_yn, invalid_prkplce_yn = parse_yn(row.get('prkplceYn'))
    pblic_toilet_hold_yn, invalid_toilet_yn = parse_yn(row.get('pblicToiletYn'))
    estbl_yr, invalid_estbl_yr = parse_year(row.get('estblYear'))
    mapping = choose_with_juso_fallback(mapper=mapper, row=row, address_columns=('lnmadr', 'rdnmadr'), juso_converter=address_converter, juso_source_columns=('rdnmadr',), reference_ymd=ref_ymd)
    missing_mapping = mapping is None
    transformed = {'adstr_dong_cd': None if mapping is None else mapping.admin_dong_code, 'ctpv_nm': None if mapping is None else mapping.sido_name, 'sgg_nm': None if mapping is None else mapping.sigungu_name, 'emd_nm': None if mapping is None else mapping.eup_myeon_dong_name, 'stdg_dong_cd': None if mapping is None else mapping.legal_dong_code, 'mrkt_nm': mrkt_nm, 'mrkt_type_nm': blank_to_none(row.get('mrktType')), 'road_nm_addr': blank_to_none(row.get('rdnmadr')), 'lotno_addr': blank_to_none(row.get('lnmadr')), 'stor_cnt': stor_cnt, 'prkplce_hold_yn': prkplce_hold_yn, 'telno': blank_to_none(row.get('phoneNumber')), 'ref_date_raw': blank_to_none(row.get('referenceDate')), 'ref_ymd': ref_ymd, 'ref_dt': ref_dt, 'instt_cd': blank_to_none(row.get('insttCode')), 'instt_nm': blank_to_none(row.get('insttNm')), 'lat': lat, 'lon': lon, 'mrkt_estbl_cycle_cn': blank_to_none(row.get('mrktEstblCycle')), 'trtmnt_prdlst_cn': blank_to_none(row.get('trtmntPrdlst')), 'use_gcct_cn': blank_to_none(row.get('useGcct')), 'homepage_url': blank_to_none(row.get('homepageUrl')), 'pblic_toilet_hold_yn': pblic_toilet_hold_yn, 'estbl_yr': estbl_yr}
    invalid_date_count = int(invalid_ref_date)
    invalid_numeric_count = int(invalid_stor_cnt) + int(invalid_lat) + int(invalid_lon)
    invalid_code_count = int(invalid_prkplce_yn) + int(invalid_toilet_yn) + int(invalid_estbl_yr)
    return (transformed, missing_mapping, invalid_date_count, invalid_numeric_count, invalid_code_count)

def flush_batch(channel, table_name: str, batch: list[dict[str, object]]) -> int:
    count = channel.write_rows(table_name, INSERT_COLUMNS, batch, source_srid=None)
    return count

def process_data(input_csv_path: Path, mapping_csv_path: Path, table_name: str, output, batch_size: int, dry_run: bool) -> LoadStats:
    mapper = AdminDongMapper.from_csv(mapping_csv_path, include_retired=True)
    stats = LoadStats()
    batch: list[dict[str, object]] = []
    channel = None if output is None else output.channel()
    address_converter = build_optional_juso_converter()
    try:
        with input_csv_path.open('r', encoding='utf-8-sig', newline='') as source:
            reader = csv.DictReader(source)
            for row in reader:
                stats.source_rows += 1
                transformed, missing_mapping, invalid_date_count, invalid_numeric_count, invalid_code_count = transform_row(row, mapper, address_converter)
                stats.invalid_date_values += invalid_date_count
                stats.invalid_numeric_values += invalid_numeric_count
                stats.invalid_code_values += invalid_code_count
                if transformed is None:
                    stats.skipped_rows += 1
                    continue
                stats.missing_mapping_rows += int(missing_mapping)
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
        if output is not None:
            pass
        raise
    finally:
        if address_converter is not None:
            address_converter.close()
        if channel is not None:
            channel.close()
    return stats
