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
from cb.current_db_admin_mapping import ApprovedAdminMapping, load_approved_mappings, source_key
from cb.juso_address import build_optional_juso_converter, choose_with_juso_fallback
DEFAULT_INPUT_CSV = Path('output/전국 초중등학교 위치/전국_초중등학교_위치_정보.csv')
DEFAULT_MAPPING_CSV = Path('행정동코드_법정동코드 매핑(말소코드포함).csv')
DEFAULT_TABLE_NAME = 'public.tn_emhsch_lctn_stat'
DEFAULT_BATCH_SIZE = 5000
DATE_SOURCE_TO_COLUMNS = {'fondDate': ('fndn_date_raw', 'fndn_ymd', 'fndn_dt'), 'creatDate': ('crt_date_raw', 'crt_ymd', 'crt_dt'), 'changeDate': ('chg_date_raw', 'chg_ymd', 'chg_dt'), 'referenceDate': ('data_ref_date_raw', 'data_ref_ymd', 'data_ref_dt')}
INSERT_COLUMNS = ['schl_id', 'adstr_dong_cd', 'ctpv_nm', 'sg_nm', 'sgg_nm', 'emd_nm', 'stdg_dong_cd', 'schl_nm', 'schl_grd_se_nm', 'fndn_date_raw', 'fndn_ymd', 'fndn_dt', 'fndn_frm_nm', 'bnhh_se_nm', 'oper_stts_nm', 'lotno_addr', 'road_nm_addr', 'ctpv_ofed_cd', 'ctpv_ofed_nm', 'edu_sppt_ofed_cd', 'edu_sppt_ofed_nm', 'crt_date_raw', 'crt_ymd', 'crt_dt', 'chg_date_raw', 'chg_ymd', 'chg_dt', 'lat', 'lon', 'data_ref_date_raw', 'data_ref_ymd', 'data_ref_dt', 'instt_cd', 'instt_nm']

@dataclass
class LoadStats:
    total_rows: int = 0
    loaded_rows: int = 0
    skipped_rows: int = 0
    missing_mapping_rows: int = 0
    invalid_date_values: int = 0
    invalid_numeric_values: int = 0

def blank_to_none(value: str | None) -> str | None:
    value = str(value or '').strip()
    return value or None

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

def parse_yyyymmdd(value: str | None) -> tuple[str | None, date | None, bool]:
    normalized = str(value or '').strip()
    if not normalized:
        return (None, None, False)
    if re.fullmatch('\\d{4}-\\d{2}-\\d{2}', normalized):
        normalized = normalized.replace('-', '')
    if not re.fullmatch('\\d{8}', normalized):
        return (None, None, True)
    try:
        parsed_date = date(int(normalized[:4]), int(normalized[4:6]), int(normalized[6:8]))
    except ValueError:
        return (None, None, True)
    return (normalized, parsed_date, False)

def parse_decimal(value: str | None) -> tuple[Decimal | None, bool]:
    normalized = str(value or '').replace(',', '').strip()
    if not normalized:
        return (None, False)
    try:
        return (Decimal(normalized), False)
    except InvalidOperation:
        return (None, True)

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

def transform_row(row: dict[str, str], mapper: AdminDongMapper, address_converter, approved_mappings: dict[str, ApprovedAdminMapping] | None=None) -> tuple[dict[str, object] | None, bool, int, int]:
    schl_id = blank_to_none(row.get('schoolId'))
    if not schl_id:
        return (None, False, 0, 0)
    reference_ymd = parse_yyyymmdd(row.get('creatDate'))[0]
    approved = (approved_mappings or {}).get(source_key('tn_emhsch_lctn_stat', row))
    mapping = approved if approved is not None else choose_with_juso_fallback(mapper=mapper, row=row, address_columns=('lnmadr', 'rdnmadr'), juso_converter=address_converter, juso_source_columns=('rdnmadr',), reference_ymd=reference_ymd)
    ctpv_nm = None if mapping is None else mapping.sido_name
    sg_nm, sgg_nm = split_sg_sgg_name(ctpv_nm, None if mapping is None else mapping.sigungu_name)
    if approved is not None:
        sg_nm, sgg_nm = (approved.sigun_name, approved.sigungu_name)
    lat, invalid_lat = parse_lat(row.get('latitude'))
    lon, invalid_lon = parse_lon(row.get('longitude'))
    transformed: dict[str, object] = {'schl_id': schl_id, 'adstr_dong_cd': None if mapping is None else mapping.admin_dong_code, 'ctpv_nm': ctpv_nm, 'sg_nm': sg_nm, 'sgg_nm': sgg_nm, 'emd_nm': None if mapping is None else mapping.eup_myeon_dong_name, 'stdg_dong_cd': None if mapping is None else mapping.legal_dong_code, 'schl_nm': blank_to_none(row.get('schoolNm')), 'schl_grd_se_nm': blank_to_none(row.get('schoolSe')), 'fndn_frm_nm': blank_to_none(row.get('fondType')), 'bnhh_se_nm': blank_to_none(row.get('bnhhSe')), 'oper_stts_nm': blank_to_none(row.get('operSttus')), 'lotno_addr': blank_to_none(row.get('lnmadr')), 'road_nm_addr': blank_to_none(row.get('rdnmadr')), 'ctpv_ofed_cd': blank_to_none(row.get('cddcCode')), 'ctpv_ofed_nm': blank_to_none(row.get('cddcNm')), 'edu_sppt_ofed_cd': blank_to_none(row.get('edcSport')), 'edu_sppt_ofed_nm': blank_to_none(row.get('edcSportNm')), 'lat': lat, 'lon': lon, 'instt_cd': blank_to_none(row.get('insttCode')), 'instt_nm': blank_to_none(row.get('insttNm'))}
    invalid_date_count = 0
    for source_column, (raw_column, ymd_column, dt_column) in DATE_SOURCE_TO_COLUMNS.items():
        raw_value = blank_to_none(row.get(source_column))
        ymd, parsed_date, is_invalid = parse_yyyymmdd(raw_value)
        transformed[raw_column] = raw_value
        transformed[ymd_column] = ymd
        transformed[dt_column] = parsed_date
        invalid_date_count += int(is_invalid)
    invalid_numeric_count = int(invalid_lat) + int(invalid_lon)
    return (transformed, mapping is None or mapping.admin_dong_code is None, invalid_date_count, invalid_numeric_count)

def flush_batch(channel, table_name: str, batch: list[dict[str, object]]) -> int:
    count = channel.write_rows(table_name, INSERT_COLUMNS, batch, source_srid=None)
    return count

def process_data(*, input_csv_path: Path, mapping_csv_path: Path, table_name: str, output, batch_size: int, dry_run: bool) -> LoadStats:
    mapper = AdminDongMapper.from_csv(mapping_csv_path, include_retired=True)
    approved_mappings = load_approved_mappings('tn_emhsch_lctn_stat')
    stats = LoadStats()
    batch: list[dict[str, object]] = []
    channel = None if output is None else output.channel()
    address_converter = build_optional_juso_converter()
    try:
        with input_csv_path.open('r', encoding='utf-8-sig', newline='') as source:
            reader = csv.DictReader(source)
            for row in reader:
                stats.total_rows += 1
                transformed, missing_mapping, invalid_date_count, invalid_numeric_count = transform_row(row, mapper, address_converter, approved_mappings)
                stats.invalid_date_values += invalid_date_count
                stats.invalid_numeric_values += invalid_numeric_count
                if transformed is None:
                    stats.skipped_rows += 1
                    continue
                stats.missing_mapping_rows += int(missing_mapping)
                if dry_run:
                    stats.loaded_rows += 1
                    continue
                batch.append(transformed)
                if len(batch) >= batch_size:
                    stats.loaded_rows += flush_batch(channel, table_name, batch)
                    batch.clear()
        if not dry_run and batch:
            stats.loaded_rows += flush_batch(channel, table_name, batch)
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
