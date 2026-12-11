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
from cb.customLogger import get_logger
from cb.juso_address import build_juso_query_address, build_optional_juso_converter, choose_with_juso_fallback
DEFAULT_INPUT_CSV = Path('output/전국 도시공원 정보/전국 도시공원 정보.csv')
DEFAULT_MAPPING_CSV = Path('행정동코드_법정동코드 매핑(말소코드포함).csv')
DEFAULT_TABLE_NAME = 'public.tn_city_park_stat'
DEFAULT_BATCH_SIZE = 5000
LOGGER = get_logger(Path(__file__).stem, use_file=False)
INSERT_COLUMNS = ['mng_no', 'adstr_dong_cd', 'ctpv_nm', 'sg_cd', 'sg_nm', 'sgg_nm', 'emd_nm', 'stdg_dong_cd', 'park_nm', 'park_se_nm', 'road_nm_addr', 'lotno_addr', 'lat', 'lon', 'park_ar', 'mvm_fclty_nm', 'amsmt_fclty_nm', 'cnvnnc_fclty_nm', 'cltr_fclty_nm', 'etc_fclty_nm', 'appn_ntfc_date_raw', 'appn_ntfc_ymd', 'appn_ntfc_dt', 'mng_inst_nm', 'telno', 'ref_date_raw', 'ref_ymd', 'ref_dt', 'instt_cd', 'instt_nm']

@dataclass
class LoadStats:
    source_rows: int = 0
    target_rows: int = 0
    duplicate_mng_no_rows: int = 0
    skipped_rows: int = 0
    missing_mapping_rows: int = 0
    invalid_date_values: int = 0
    invalid_numeric_values: int = 0
    upserted_rows: int = 0
FAILED_MAPPING_EXPORT_COLUMNS = ['manageNo', 'parkNm', 'parkSe', 'lnmadr', 'rdnmadr', 'inferred_lnmadr', 'juso_query_addr', 'juso_road_addr', 'juso_parcel_addr', 'institutionNm', 'phoneNumber', 'referenceDate']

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

def derive_sg_cd(adstr_dong_cd: str | None, sg_nm: str | None, sgg_nm: str | None) -> str | None:
    if adstr_dong_cd is None or sg_nm is None:
        return None
    if sg_nm != sgg_nm:
        return f'{adstr_dong_cd[:4]}0'
    return adstr_dong_cd[:5]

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

def transform_row(row: dict[str, str], mapper: AdminDongMapper, address_converter) -> tuple[dict[str, object] | None, bool, int, int]:
    mng_no = blank_to_none(row.get('manageNo'))
    if not mng_no:
        return (None, False, 0, 0)
    mapping_row = row
    if not blank_to_none(row.get('lnmadr')) and (not blank_to_none(row.get('rdnmadr'))):
        mapping_row = row
    else:
        inferred_lotno = infer_city_park_lotno_address(row, mapper)
        if inferred_lotno:
            mapping_row = dict(row)
            mapping_row['lnmadr'] = inferred_lotno
    mapping = choose_with_juso_fallback(mapper=mapper, row=mapping_row, address_columns=('lnmadr', 'rdnmadr'), juso_converter=address_converter, juso_source_columns=('rdnmadr',))
    missing_mapping = mapping is None
    appn_ntfc_ymd, appn_ntfc_dt, invalid_appn_ntfc = parse_yyyymmdd(row.get('appnNtfcDate'))
    ref_ymd, ref_dt, invalid_ref = parse_yyyymmdd(row.get('referenceDate'))
    lat, invalid_lat = parse_lat(row.get('latitude'))
    lon, invalid_lon = parse_lon(row.get('longitude'))
    park_ar, invalid_park_ar = parse_decimal(row.get('parkAr'))
    adstr_dong_cd = None if mapping is None else mapping.admin_dong_code
    ctpv_nm = None if mapping is None else mapping.sido_name
    sg_nm, sgg_nm = split_sg_sgg_name(ctpv_nm, None if mapping is None else mapping.sigungu_name)
    transformed: dict[str, object] = {'mng_no': mng_no, 'adstr_dong_cd': adstr_dong_cd, 'ctpv_nm': ctpv_nm, 'sg_cd': derive_sg_cd(adstr_dong_cd, sg_nm, sgg_nm), 'sg_nm': sg_nm, 'sgg_nm': sgg_nm, 'emd_nm': None if mapping is None else mapping.eup_myeon_dong_name, 'stdg_dong_cd': None if mapping is None else mapping.legal_dong_code, 'park_nm': blank_to_none(row.get('parkNm')), 'park_se_nm': blank_to_none(row.get('parkSe')), 'road_nm_addr': blank_to_none(row.get('rdnmadr')), 'lotno_addr': blank_to_none(row.get('lnmadr')), 'lat': lat, 'lon': lon, 'park_ar': park_ar, 'mvm_fclty_nm': blank_to_none(row.get('mvmFclty')), 'amsmt_fclty_nm': blank_to_none(row.get('amsmtFclty')), 'cnvnnc_fclty_nm': blank_to_none(row.get('cnvnncFclty')), 'cltr_fclty_nm': blank_to_none(row.get('cltrFclty')), 'etc_fclty_nm': blank_to_none(row.get('etcFclty')), 'appn_ntfc_date_raw': blank_to_none(row.get('appnNtfcDate')), 'appn_ntfc_ymd': appn_ntfc_ymd, 'appn_ntfc_dt': appn_ntfc_dt, 'mng_inst_nm': blank_to_none(row.get('institutionNm')), 'telno': blank_to_none(row.get('phoneNumber')), 'ref_date_raw': blank_to_none(row.get('referenceDate')), 'ref_ymd': ref_ymd, 'ref_dt': ref_dt, 'instt_cd': blank_to_none(row.get('insttCode')), 'instt_nm': blank_to_none(row.get('insttNm'))}
    invalid_date_count = int(invalid_appn_ntfc) + int(invalid_ref)
    invalid_numeric_count = int(invalid_lat) + int(invalid_lon) + int(invalid_park_ar)
    return (transformed, missing_mapping, invalid_date_count, invalid_numeric_count)

def build_failed_mapping_debug_row(row: dict[str, str], mapper: AdminDongMapper, address_converter) -> dict[str, str]:
    debug_row = dict(row)
    inferred_lotno = infer_city_park_lotno_address(row, mapper)
    debug_row['inferred_lnmadr'] = inferred_lotno or ''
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

def infer_city_park_lotno_address(row: dict[str, str], mapper: AdminDongMapper) -> str | None:
    lnmadr = blank_to_none(row.get('lnmadr'))
    if lnmadr:
        address = lnmadr
    else:
        address = blank_to_none(row.get('rdnmadr'))
    if not address:
        return None
    normalized = address.strip()
    if len(normalized) < 2:
        return None
    manage_no = blank_to_none(row.get('manageNo')) or ''
    sgg_code = manage_no.split('-', 1)[0]
    if not sgg_code.isdigit() or len(sgg_code) != 5:
        return None
    inferred_sido = None
    inferred_sigungu = None
    for mapping in mapper.mappings_by_admin_code.values():
        if mapping.admin_dong_code.startswith(sgg_code) or mapping.legal_dong_code.startswith(sgg_code):
            inferred_sido = mapping.sido_name
            inferred_sigungu = mapping.sigungu_name
            break
    if not inferred_sido or inferred_sigungu is None:
        return None
    if inferred_sigungu and inferred_sigungu in normalized:
        return None
    if normalized.startswith(f'{inferred_sido} '):
        remainder = normalized[len(inferred_sido):].strip()
        return f'{inferred_sido} {inferred_sigungu} {remainder}'.strip()
    return f'{inferred_sido} {inferred_sigungu} {normalized}'.strip()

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
    stats = LoadStats()
    batch: list[dict[str, object]] = []
    failed_mapping_rows: list[dict[str, str]] = []
    seen_mng_no: set[str] = set()
    channel = None if output is None else output.channel()
    address_converter = build_optional_juso_converter()
    try:
        with input_csv_path.open('r', encoding='utf-8-sig', newline='') as source:
            reader = csv.DictReader(source)
            for row in reader:
                stats.source_rows += 1
                transformed, missing_mapping, invalid_date_count, invalid_numeric_count = transform_row(row, mapper, address_converter)
                stats.invalid_date_values += invalid_date_count
                stats.invalid_numeric_values += invalid_numeric_count
                if transformed is None:
                    stats.skipped_rows += 1
                    continue
                mng_no = str(transformed['mng_no'])
                if mng_no in seen_mng_no:
                    stats.duplicate_mng_no_rows += 1
                seen_mng_no.add(mng_no)
                stats.target_rows += 1
                stats.missing_mapping_rows += int(missing_mapping)
                if missing_mapping and failed_mapping_output_csv is not None:
                    failed_mapping_rows.append(build_failed_mapping_debug_row(row, mapper, address_converter))
                if dry_run:
                    stats.upserted_rows += 1
                    continue
                batch.append(transformed)
                if len(batch) >= batch_size:
                    stats.upserted_rows += flush_batch(channel, table_name, batch)
                    batch.clear()
        if batch:
            stats.upserted_rows += flush_batch(channel, table_name, batch)
            batch.clear()
    except Exception:
        raise
    finally:
        if address_converter is not None:
            address_converter.close()
        if channel is not None:
            channel.close()
    if failed_mapping_output_csv is not None:
        export_failed_mapping_rows(failed_mapping_output_csv, failed_mapping_rows)
    return stats
