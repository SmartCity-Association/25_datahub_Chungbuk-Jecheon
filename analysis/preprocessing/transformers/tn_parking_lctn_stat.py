from __future__ import annotations
import argparse
import csv
import os
import re
import sys
from dataclasses import dataclass
from datetime import date, time
from decimal import Decimal, InvalidOperation
from pathlib import Path
PROJECT_ROOT = Path(__file__).resolve().parents[1]
SRC_DIR = PROJECT_ROOT / 'src'
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))
from cb.admin_dong_mapping import AdminDongMapper
from cb.current_db_admin_mapping import ApprovedAdminMapping, load_approved_mappings, source_key
from cb.customLogger import get_logger
from cb.juso_address import build_juso_query_address, build_optional_juso_converter, choose_with_juso_fallback
DEFAULT_INPUT_CSV = Path('output/전국 주차장 위치/전국 주차장 위치 정보_lnmadr_after_좌표보강.csv')
DEFAULT_MAPPING_CSV = Path('행정동코드_법정동코드 매핑(말소코드포함).csv')
DEFAULT_TABLE_NAME = 'public.tn_parking_lctn_stat'
DEFAULT_BATCH_SIZE = 5000
LOGGER = get_logger(Path(__file__).stem, use_file=False)
INSERT_COLUMNS = ['prkplce_no', 'adstr_dong_cd', 'ctpv_nm', 'sgg_nm', 'emd_nm', 'stdg_dong_cd', 'prkplce_nm', 'prkplce_se_nm', 'prkplce_type_nm', 'road_nm_addr', 'lotno_addr', 'prkcmprt_cnt', 'feeding_se_cd', 'enforce_se_nm', 'oper_day_nm', 'weekday_oper_open_hhmm_raw', 'weekday_oper_open_tm', 'weekday_oper_close_hhmm_raw', 'weekday_oper_close_tm', 'sat_oper_open_hhmm_raw', 'sat_oper_open_tm', 'sat_oper_close_hhmm_raw', 'sat_oper_close_tm', 'holiday_oper_open_hhmm_raw', 'holiday_oper_open_tm', 'holiday_oper_close_hhmm_raw', 'holiday_oper_close_tm', 'parking_chrge_info_nm', 'basic_time_mn', 'basic_charge_amt', 'add_unit_time_mn', 'add_unit_charge_amt', 'day_cmmtkt_adj_time_raw', 'day_cmmtkt_adj_time_val', 'day_cmmtkt_amt', 'month_cmmtkt_amt', 'metpay_mthd_cn', 'spcmnt_cn', 'mng_inst_nm', 'telno', 'lat', 'lon', 'pwdbs_ppk_zone_yn', 'ref_date_raw', 'ref_ymd', 'ref_dt', 'instt_cd', 'instt_nm']

@dataclass
class LoadStats:
    source_rows: int = 0
    target_rows: int = 0
    duplicate_prkplce_no_rows: int = 0
    skipped_rows: int = 0
    missing_mapping_rows: int = 0
    invalid_date_values: int = 0
    invalid_time_values: int = 0
    invalid_numeric_values: int = 0
    insert_rows: int = 0
FAILED_MAPPING_EXPORT_COLUMNS = ['prkplceNo', 'prkplceNm', 'prkplceSe', 'prkplceType', 'lnmadr', 'lnmadr_after', 'rdnmadr', 'latitude', 'longitude', 'latitude_after', 'longitude_after', 'coord_refined_addr', 'coord_query_addr', 'coord_query_type', 'coord_status', 'coord_error', 'juso_query_addr', 'juso_road_addr', 'juso_parcel_addr', 'institutionNm', 'phoneNumber', 'referenceDate']

def blank_to_none(value: str | None) -> str | None:
    normalized = str(value or '').strip()
    if not normalized or normalized.lower() in {'null', 'none', 'nan'}:
        return None
    return normalized

def first_nonblank(*values: str | None) -> str | None:
    for value in values:
        normalized = blank_to_none(value)
        if normalized is not None:
            return normalized
    return None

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

def parse_time_hhmm(value: str | None) -> tuple[str | None, time | None, bool]:
    normalized = blank_to_none(value)
    if normalized is None:
        return (None, None, False)
    if not re.fullmatch('\\d{2}:\\d{2}', normalized):
        return (normalized, None, True)
    hour = int(normalized[:2])
    minute = int(normalized[3:5])
    if hour > 23 or minute > 59:
        return (normalized, None, True)
    return (normalized, time(hour, minute), False)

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

def normalize_yn(value: str | None) -> tuple[str | None, bool]:
    normalized = blank_to_none(value)
    if normalized is None:
        return (None, False)
    normalized = normalized.upper()
    if normalized in {'Y', 'N'}:
        return (normalized, False)
    return (None, True)

def transform_row(row: dict[str, str], mapper: AdminDongMapper, address_converter, approved_mappings: dict[str, ApprovedAdminMapping] | None=None) -> tuple[dict[str, object] | None, bool, int, int, int]:
    prkplce_no = blank_to_none(row.get('prkplceNo'))
    if not prkplce_no:
        return (None, False, 0, 0, 0)
    ref_ymd, ref_dt, invalid_ref_date = parse_yyyymmdd(row.get('referenceDate'))
    lotno_addr = first_nonblank(row.get('lnmadr_after'), row.get('lnmadr'))
    approved = (approved_mappings or {}).get(source_key('tn_parking_lctn_stat', row))
    if approved is not None:
        mapping = approved
    else:
        mapping_row = dict(row)
        if lotno_addr is not None:
            mapping_row['lnmadr_for_mapping'] = lotno_addr
        inferred_address = infer_parking_address(row, mapper)
        if inferred_address:
            if blank_to_none(mapping_row.get('lnmadr_for_mapping')):
                mapping_row['lnmadr_for_mapping'] = inferred_address
            elif blank_to_none(row.get('lnmadr_after')):
                mapping_row['lnmadr_after'] = inferred_address
            elif blank_to_none(row.get('lnmadr')):
                mapping_row['lnmadr'] = inferred_address
            elif blank_to_none(row.get('rdnmadr')):
                mapping_row['rdnmadr'] = inferred_address
        mapping = choose_with_juso_fallback(mapper=mapper, row=mapping_row, address_columns=('lnmadr_for_mapping', 'lnmadr_after', 'lnmadr', 'rdnmadr'), juso_converter=address_converter, juso_source_columns=('rdnmadr', 'lnmadr_for_mapping', 'lnmadr_after', 'lnmadr'), reference_ymd=ref_ymd)
    missing_mapping = mapping is None or mapping.admin_dong_code is None
    weekday_open_raw, weekday_open_tm, invalid_weekday_open = parse_time_hhmm(row.get('weekdayOperOpenHhmm'))
    weekday_close_raw, weekday_close_tm, invalid_weekday_close = parse_time_hhmm(row.get('weekdayOperColseHhmm'))
    sat_open_raw, sat_open_tm, invalid_sat_open = parse_time_hhmm(row.get('satOperOperOpenHhmm'))
    sat_close_raw, sat_close_tm, invalid_sat_close = parse_time_hhmm(row.get('satOperCloseHhmm'))
    holiday_open_raw, holiday_open_tm, invalid_holiday_open = parse_time_hhmm(row.get('holidayOperOpenHhmm'))
    holiday_close_raw, holiday_close_tm, invalid_holiday_close = parse_time_hhmm(row.get('holidayCloseOpenHhmm'))
    prkcmprt_cnt, invalid_prkcmprt = parse_int(row.get('prkcmprt'))
    basic_time_mn, invalid_basic_time = parse_int(row.get('basicTime'))
    basic_charge_amt, invalid_basic_charge = parse_int(row.get('basicCharge'))
    add_unit_time_mn, invalid_add_unit_time = parse_int(row.get('addUnitTime'))
    add_unit_charge_amt, invalid_add_unit_charge = parse_int(row.get('addUnitCharge'))
    day_cmmtkt_adj_time_val, invalid_day_adj_time = parse_decimal(row.get('dayCmmtktAdjTime'))
    day_cmmtkt_amt, invalid_day_cmmtkt = parse_int(row.get('dayCmmtkt'))
    month_cmmtkt_amt, invalid_month_cmmtkt = parse_int(row.get('monthCmmtkt'))
    lat, invalid_lat = parse_lat(first_nonblank(row.get('latitude_after'), row.get('latitude')))
    lon, invalid_lon = parse_lon(first_nonblank(row.get('longitude_after'), row.get('longitude')))
    pwdbs_ppk_zone_yn, invalid_pwdbs = normalize_yn(row.get('pwdbsPpkZoneYn'))
    transformed: dict[str, object] = {'prkplce_no': prkplce_no, 'adstr_dong_cd': None if mapping is None else mapping.admin_dong_code, 'ctpv_nm': None if mapping is None else mapping.sido_name, 'sgg_nm': None if mapping is None else mapping.sigungu_name, 'emd_nm': None if mapping is None else mapping.eup_myeon_dong_name, 'stdg_dong_cd': None if mapping is None else mapping.legal_dong_code, 'prkplce_nm': blank_to_none(row.get('prkplceNm')), 'prkplce_se_nm': blank_to_none(row.get('prkplceSe')), 'prkplce_type_nm': blank_to_none(row.get('prkplceType')), 'road_nm_addr': blank_to_none(row.get('rdnmadr')), 'lotno_addr': lotno_addr, 'prkcmprt_cnt': prkcmprt_cnt, 'feeding_se_cd': blank_to_none(row.get('feedingSe')), 'enforce_se_nm': blank_to_none(row.get('enforceSe')), 'oper_day_nm': blank_to_none(row.get('operDay')), 'weekday_oper_open_hhmm_raw': weekday_open_raw, 'weekday_oper_open_tm': weekday_open_tm, 'weekday_oper_close_hhmm_raw': weekday_close_raw, 'weekday_oper_close_tm': weekday_close_tm, 'sat_oper_open_hhmm_raw': sat_open_raw, 'sat_oper_open_tm': sat_open_tm, 'sat_oper_close_hhmm_raw': sat_close_raw, 'sat_oper_close_tm': sat_close_tm, 'holiday_oper_open_hhmm_raw': holiday_open_raw, 'holiday_oper_open_tm': holiday_open_tm, 'holiday_oper_close_hhmm_raw': holiday_close_raw, 'holiday_oper_close_tm': holiday_close_tm, 'parking_chrge_info_nm': blank_to_none(row.get('parkingchrgeInfo')), 'basic_time_mn': basic_time_mn, 'basic_charge_amt': basic_charge_amt, 'add_unit_time_mn': add_unit_time_mn, 'add_unit_charge_amt': add_unit_charge_amt, 'day_cmmtkt_adj_time_raw': blank_to_none(row.get('dayCmmtktAdjTime')), 'day_cmmtkt_adj_time_val': day_cmmtkt_adj_time_val, 'day_cmmtkt_amt': day_cmmtkt_amt, 'month_cmmtkt_amt': month_cmmtkt_amt, 'metpay_mthd_cn': blank_to_none(row.get('metpay')), 'spcmnt_cn': blank_to_none(row.get('spcmnt')), 'mng_inst_nm': blank_to_none(row.get('institutionNm')), 'telno': blank_to_none(row.get('phoneNumber')), 'lat': lat, 'lon': lon, 'pwdbs_ppk_zone_yn': pwdbs_ppk_zone_yn, 'ref_date_raw': blank_to_none(row.get('referenceDate')), 'ref_ymd': ref_ymd, 'ref_dt': ref_dt, 'instt_cd': blank_to_none(row.get('insttCode')), 'instt_nm': blank_to_none(row.get('insttNm'))}
    invalid_date_count = int(invalid_ref_date)
    invalid_time_count = int(invalid_weekday_open) + int(invalid_weekday_close) + int(invalid_sat_open) + int(invalid_sat_close) + int(invalid_holiday_open) + int(invalid_holiday_close)
    invalid_numeric_count = int(invalid_prkcmprt) + int(invalid_basic_time) + int(invalid_basic_charge) + int(invalid_add_unit_time) + int(invalid_add_unit_charge) + int(invalid_day_adj_time) + int(invalid_day_cmmtkt) + int(invalid_month_cmmtkt) + int(invalid_lat) + int(invalid_lon) + int(invalid_pwdbs)
    return (transformed, missing_mapping, invalid_date_count, invalid_time_count, invalid_numeric_count)

def infer_parking_address(row: dict[str, str], mapper: AdminDongMapper) -> str | None:
    source_address = first_nonblank(row.get('lnmadr_after'), row.get('lnmadr'), row.get('rdnmadr'))
    if not source_address:
        return None
    normalized_address = source_address.strip().replace('?', ' ')
    normalized_address = re.sub('\\s+', ' ', normalized_address).strip()
    institution_name = blank_to_none(row.get('institutionNm')) or ''
    institution_normalized = institution_name.replace('?', ' ')
    institution_normalized = re.sub('\\s+', ' ', institution_normalized).strip()
    inferred_sido = None
    inferred_sigungu = None
    for mapping in mapper.mappings_by_admin_code.values():
        if mapping.sido_name and mapping.sido_name in institution_normalized:
            inferred_sido = mapping.sido_name
            break
    if inferred_sido:
        for mapping in mapper.mappings_by_admin_code.values():
            if mapping.sido_name == inferred_sido and mapping.sigungu_name and (mapping.sigungu_name in institution_normalized):
                inferred_sigungu = mapping.sigungu_name
                break
    if not inferred_sido and re.match('^[가-힣]+[동읍면리]\\b', normalized_address):
        return normalized_address
    if not inferred_sido:
        return normalized_address
    if normalized_address.startswith(f'{inferred_sido} '):
        if inferred_sigungu and inferred_sigungu not in normalized_address:
            remainder = normalized_address[len(inferred_sido):].strip()
            return f'{inferred_sido} {inferred_sigungu} {remainder}'.strip()
        return normalized_address
    if inferred_sigungu:
        return f'{inferred_sido} {inferred_sigungu} {normalized_address}'.strip()
    return f'{inferred_sido} {normalized_address}'.strip()

def build_failed_mapping_debug_row(row: dict[str, str], address_converter) -> dict[str, str]:
    debug_row = dict(row)
    debug_row['juso_query_addr'] = ''
    debug_row['juso_road_addr'] = ''
    debug_row['juso_parcel_addr'] = ''
    road_addr = blank_to_none(row.get('rdnmadr'))
    if not road_addr or address_converter is None:
        return debug_row
    debug_row['juso_query_addr'] = build_juso_query_address(road_addr)
    converted = address_converter.convert_to_parcel_address(road_addr)
    if converted is None:
        return debug_row
    debug_row['juso_road_addr'] = converted.road_address or converted.road_address_part1 or ''
    debug_row['juso_parcel_addr'] = converted.parcel_address or ''
    return debug_row

def flush_batch(channel, table_name: str, batch: list[dict[str, object]]) -> int:
    count = channel.write_rows(table_name, INSERT_COLUMNS, batch, source_srid=None)
    return count

def export_failed_mapping_rows(output_csv_path: Path, rows: list[dict[str, str]]) -> None:
    output_csv_path.parent.mkdir(parents=True, exist_ok=True)
    with output_csv_path.open('w', encoding='utf-8-sig', newline='') as target:
        writer = csv.DictWriter(target, fieldnames=FAILED_MAPPING_EXPORT_COLUMNS)
        writer.writeheader()
        for row in rows:
            writer.writerow({column: str(row.get(column, '') or '').strip() for column in FAILED_MAPPING_EXPORT_COLUMNS})

def process_data(*, input_csv_path: Path, mapping_csv_path: Path, table_name: str, output, batch_size: int, dry_run: bool, failed_mapping_output_csv: Path | None=None) -> LoadStats:
    mapper = AdminDongMapper.from_csv(mapping_csv_path, include_retired=True)
    approved_mappings = load_approved_mappings('tn_parking_lctn_stat')
    stats = LoadStats()
    batch: list[dict[str, object]] = []
    failed_mapping_rows: list[dict[str, str]] = []
    seen_prkplce_no: set[str] = set()
    channel = None if output is None else output.channel()
    address_converter = build_optional_juso_converter()
    try:
        with input_csv_path.open('r', encoding='utf-8-sig', newline='') as source:
            reader = csv.DictReader(source)
            for row in reader:
                stats.source_rows += 1
                transformed, missing_mapping, invalid_date_count, invalid_time_count, invalid_numeric_count = transform_row(row, mapper, address_converter, approved_mappings)
                stats.invalid_date_values += invalid_date_count
                stats.invalid_time_values += invalid_time_count
                stats.invalid_numeric_values += invalid_numeric_count
                if transformed is None:
                    stats.skipped_rows += 1
                    continue
                prkplce_no = str(transformed['prkplce_no'])
                if prkplce_no in seen_prkplce_no:
                    stats.duplicate_prkplce_no_rows += 1
                seen_prkplce_no.add(prkplce_no)
                stats.target_rows += 1
                stats.missing_mapping_rows += int(missing_mapping)
                if missing_mapping and failed_mapping_output_csv is not None:
                    debug_converter = None if source_key('tn_parking_lctn_stat', row) in approved_mappings else address_converter
                    failed_mapping_rows.append(build_failed_mapping_debug_row(row, debug_converter))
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
    if failed_mapping_output_csv is not None:
        export_failed_mapping_rows(failed_mapping_output_csv, failed_mapping_rows)
    return stats
