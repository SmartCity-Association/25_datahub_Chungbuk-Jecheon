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
from cb.juso_address import JusoRoadAddressConverter
DEFAULT_INPUT_CSV = Path('output/어린이집 기본정보 조회/충청북도 어린이집 기본정보.csv')
DEFAULT_MAPPING_CSV = Path('행정동코드_법정동코드 매핑.csv')
DEFAULT_TABLE_NAME = 'public.tn_childcare_bsc_info_stat'
DEFAULT_BATCH_SIZE = 2000
LOGGER = get_logger(Path(__file__).stem, use_file=False)
COUNT_INTEGER_SOURCE_COLUMNS = ['CLASS_CNT_00', 'CLASS_CNT_01', 'CLASS_CNT_02', 'CLASS_CNT_03', 'CLASS_CNT_04', 'CLASS_CNT_05', 'CLASS_CNT_M2', 'CLASS_CNT_M3', 'CLASS_CNT_M5', 'CLASS_CNT_SP', 'CLASS_CNT_TOT', 'CHILD_CNT_00', 'CHILD_CNT_01', 'CHILD_CNT_02', 'CHILD_CNT_03', 'CHILD_CNT_04', 'CHILD_CNT_05', 'CHILD_CNT_M2', 'CHILD_CNT_M3', 'CHILD_CNT_M5', 'CHILD_CNT_SP', 'CHILD_CNT_TOT', 'EW_CNT_00', 'EW_CNT_01', 'EW_CNT_02', 'EW_CNT_03', 'EW_CNT_04', 'EW_CNT_05', 'EW_CNT_M6', 'EW_CNT_TOT']
EMP_DECIMAL_SOURCE_COLUMNS = ['EM_CNT_0Y', 'EM_CNT_1Y', 'EM_CNT_2Y', 'EM_CNT_4Y', 'EM_CNT_6Y', 'EM_CNT_A1', 'EM_CNT_A2', 'EM_CNT_A3', 'EM_CNT_A4', 'EM_CNT_A5', 'EM_CNT_A6', 'EM_CNT_A10', 'EM_CNT_A7', 'EM_CNT_A8', 'EM_CNT_TOT']
INSERT_COLUMNS = ['cr_stcode', 'adstr_dong_cd', 'ctpv_nm', 'sg_nm', 'sgg_nm', 'emd_nm', 'stdg_dong_cd', 'src_ctpv_nm', 'src_sgg_nm', 'arcode', 'cr_nm', 'cr_type_nm', 'cr_stts_nm', 'zip_cd', 'cr_addr', 'cr_telno', 'cr_fxno', 'cr_home_url', 'nrtr_room_cnt', 'nrtr_room_ar', 'plgrd_cnt', 'cctv_instl_cnt', 'chcrtes_cnt', 'cr_capa_cnt', 'cr_child_cnt', 'lat', 'lon', 'cr_oper_se_nm', 'cr_cnfm_date_raw', 'cr_cnfm_ymd', 'cr_cnfm_dt', 'cr_pause_begin_date_raw', 'cr_pause_begin_ymd', 'cr_pause_begin_dt', 'cr_pause_end_date_raw', 'cr_pause_end_ymd', 'cr_pause_end_dt', 'cr_abol_date_raw', 'cr_abol_ymd', 'cr_abol_dt', 'data_stdr_date_raw', 'data_stdr_ymd', 'data_stdr_dt', 'cr_spec_nm', 'class_cnt_00', 'class_cnt_01', 'class_cnt_02', 'class_cnt_03', 'class_cnt_04', 'class_cnt_05', 'class_cnt_m2', 'class_cnt_m3', 'class_cnt_m5', 'class_cnt_sp', 'class_cnt_tot', 'child_cnt_00', 'child_cnt_01', 'child_cnt_02', 'child_cnt_03', 'child_cnt_04', 'child_cnt_05', 'child_cnt_m2', 'child_cnt_m3', 'child_cnt_m5', 'child_cnt_sp', 'child_cnt_tot', 'em_cnt_0y', 'em_cnt_1y', 'em_cnt_2y', 'em_cnt_4y', 'em_cnt_6y', 'em_cnt_a1', 'em_cnt_a2', 'em_cnt_a3', 'em_cnt_a4', 'em_cnt_a5', 'em_cnt_a6', 'em_cnt_a10', 'em_cnt_a7', 'em_cnt_a8', 'em_cnt_tot', 'cr_rep_nm', 'ew_cnt_00', 'ew_cnt_01', 'ew_cnt_02', 'ew_cnt_03', 'ew_cnt_04', 'ew_cnt_05', 'ew_cnt_m6', 'ew_cnt_tot']

@dataclass
class LoadStats:
    source_rows: int = 0
    target_rows: int = 0
    skipped_rows: int = 0
    missing_mapping_rows: int = 0
    invalid_date_values: int = 0
    invalid_numeric_values: int = 0
    inserted_rows: int = 0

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

def parse_integer(value: str | None) -> tuple[int | None, bool]:
    normalized = str(value or '').replace(',', '').strip()
    if not normalized:
        return (None, False)
    if re.fullmatch('[+-]?\\d+\\.0+', normalized):
        normalized = normalized.split('.', 1)[0]
    if not re.fullmatch('[+-]?\\d+', normalized):
        return (None, True)
    try:
        return (int(normalized), False)
    except ValueError:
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

def parse_code(value: str | None, length: int) -> tuple[str | None, bool]:
    normalized = str(value or '').strip()
    if not normalized:
        return (None, False)
    if not re.fullmatch(f'\\d{{{length}}}', normalized):
        return (None, True)
    return (normalized, False)

def choose_mapping(*, row: dict[str, str], mapper: AdminDongMapper, address: str | None, src_ctpv_nm: str | None) -> object | None:
    mapping_row = dict(row)
    mapping_row['craddr'] = address or ''
    return mapper.choose(mapping_row, address_columns=('craddr',), sido_columns=('sidoname',), sigungu_columns=('sigungu_name', 'sigunname'), default_sido_name=src_ctpv_nm)

def transform_row(row: dict[str, str], mapper: AdminDongMapper, address_converter: JusoRoadAddressConverter | None) -> tuple[dict[str, object] | None, bool, int, int]:
    cr_stcode = blank_to_none(row.get('stcode'))
    if not cr_stcode:
        return (None, False, 0, 0)
    src_ctpv_nm = blank_to_none(row.get('sidoname'))
    src_sgg_nm = blank_to_none(row.get('sigungu_name')) or blank_to_none(row.get('sigunname'))
    cr_addr = blank_to_none(row.get('craddr'))
    mapping = choose_mapping(row=row, mapper=mapper, address=cr_addr, src_ctpv_nm=src_ctpv_nm)
    if mapping is None and address_converter is not None and cr_addr:
        converted = address_converter.convert_to_parcel_address(cr_addr)
        if converted is not None and converted.parcel_address:
            mapping = choose_mapping(row=row, mapper=mapper, address=converted.parcel_address, src_ctpv_nm=src_ctpv_nm)
    missing_mapping = mapping is None
    ctpv_nm = None if mapping is None else mapping.sido_name
    sg_nm, sgg_nm = split_sg_sgg_name(ctpv_nm, None if mapping is None else mapping.sigungu_name)
    cr_cnfm_ymd, cr_cnfm_dt, invalid_cr_cnfm = parse_yyyymmdd(row.get('crcnfmdt'))
    cr_pause_begin_ymd, cr_pause_begin_dt, invalid_pause_begin = parse_yyyymmdd(row.get('crpausebegindt'))
    cr_pause_end_ymd, cr_pause_end_dt, invalid_pause_end = parse_yyyymmdd(row.get('crpauseenddt'))
    cr_abol_ymd, cr_abol_dt, invalid_cr_abol = parse_yyyymmdd(row.get('crabldt'))
    data_stdr_ymd, data_stdr_dt, invalid_data_stdr = parse_yyyymmdd(row.get('datastdrdt'))
    arcode, invalid_arcode = parse_code(row.get('arcode'), 5)
    nrtr_room_cnt, invalid_nrtr_room_cnt = parse_integer(row.get('nrtrroomcnt'))
    nrtr_room_ar, invalid_nrtr_room_ar = parse_decimal(row.get('nrtrroomsize'))
    plgrd_cnt, invalid_plgrd_cnt = parse_integer(row.get('plgrdco'))
    cctv_instl_cnt, invalid_cctv_instl_cnt = parse_integer(row.get('cctvinstlcnt'))
    chcrtes_cnt, invalid_chcrtes_cnt = parse_integer(row.get('chcrtescnt'))
    cr_capa_cnt, invalid_cr_capa_cnt = parse_integer(row.get('crcapat'))
    cr_child_cnt, invalid_cr_child_cnt = parse_integer(row.get('crchcnt'))
    lat, invalid_lat = parse_lat(row.get('la'))
    lon, invalid_lon = parse_lon(row.get('lo'))
    integer_values: dict[str, int | None] = {}
    invalid_integer_count = 0
    for column in COUNT_INTEGER_SOURCE_COLUMNS:
        parsed, invalid = parse_integer(row.get(column))
        integer_values[column] = parsed
        invalid_integer_count += int(invalid)
    decimal_values: dict[str, Decimal | None] = {}
    invalid_decimal_count = 0
    for column in EMP_DECIMAL_SOURCE_COLUMNS:
        parsed, invalid = parse_decimal(row.get(column))
        decimal_values[column] = parsed
        invalid_decimal_count += int(invalid)
    transformed: dict[str, object] = {'cr_stcode': cr_stcode, 'adstr_dong_cd': None if mapping is None else mapping.admin_dong_code, 'ctpv_nm': ctpv_nm, 'sg_nm': sg_nm, 'sgg_nm': sgg_nm, 'emd_nm': None if mapping is None else mapping.eup_myeon_dong_name, 'stdg_dong_cd': None if mapping is None else mapping.legal_dong_code, 'src_ctpv_nm': src_ctpv_nm, 'src_sgg_nm': src_sgg_nm, 'arcode': arcode, 'cr_nm': blank_to_none(row.get('crname')), 'cr_type_nm': blank_to_none(row.get('crtypename')), 'cr_stts_nm': blank_to_none(row.get('crstatusname')), 'zip_cd': blank_to_none(row.get('zipcode')), 'cr_addr': cr_addr, 'cr_telno': blank_to_none(row.get('crtelno')), 'cr_fxno': blank_to_none(row.get('crfaxno')), 'cr_home_url': blank_to_none(row.get('crhome')), 'nrtr_room_cnt': nrtr_room_cnt, 'nrtr_room_ar': nrtr_room_ar, 'plgrd_cnt': plgrd_cnt, 'cctv_instl_cnt': cctv_instl_cnt, 'chcrtes_cnt': chcrtes_cnt, 'cr_capa_cnt': cr_capa_cnt, 'cr_child_cnt': cr_child_cnt, 'lat': lat, 'lon': lon, 'cr_oper_se_nm': blank_to_none(row.get('crcargbname')), 'cr_cnfm_date_raw': blank_to_none(row.get('crcnfmdt')), 'cr_cnfm_ymd': cr_cnfm_ymd, 'cr_cnfm_dt': cr_cnfm_dt, 'cr_pause_begin_date_raw': blank_to_none(row.get('crpausebegindt')), 'cr_pause_begin_ymd': cr_pause_begin_ymd, 'cr_pause_begin_dt': cr_pause_begin_dt, 'cr_pause_end_date_raw': blank_to_none(row.get('crpauseenddt')), 'cr_pause_end_ymd': cr_pause_end_ymd, 'cr_pause_end_dt': cr_pause_end_dt, 'cr_abol_date_raw': blank_to_none(row.get('crabldt')), 'cr_abol_ymd': cr_abol_ymd, 'cr_abol_dt': cr_abol_dt, 'data_stdr_date_raw': blank_to_none(row.get('datastdrdt')), 'data_stdr_ymd': data_stdr_ymd, 'data_stdr_dt': data_stdr_dt, 'cr_spec_nm': blank_to_none(row.get('crspec')), 'class_cnt_00': integer_values['CLASS_CNT_00'], 'class_cnt_01': integer_values['CLASS_CNT_01'], 'class_cnt_02': integer_values['CLASS_CNT_02'], 'class_cnt_03': integer_values['CLASS_CNT_03'], 'class_cnt_04': integer_values['CLASS_CNT_04'], 'class_cnt_05': integer_values['CLASS_CNT_05'], 'class_cnt_m2': integer_values['CLASS_CNT_M2'], 'class_cnt_m3': integer_values['CLASS_CNT_M3'], 'class_cnt_m5': integer_values['CLASS_CNT_M5'], 'class_cnt_sp': integer_values['CLASS_CNT_SP'], 'class_cnt_tot': integer_values['CLASS_CNT_TOT'], 'child_cnt_00': integer_values['CHILD_CNT_00'], 'child_cnt_01': integer_values['CHILD_CNT_01'], 'child_cnt_02': integer_values['CHILD_CNT_02'], 'child_cnt_03': integer_values['CHILD_CNT_03'], 'child_cnt_04': integer_values['CHILD_CNT_04'], 'child_cnt_05': integer_values['CHILD_CNT_05'], 'child_cnt_m2': integer_values['CHILD_CNT_M2'], 'child_cnt_m3': integer_values['CHILD_CNT_M3'], 'child_cnt_m5': integer_values['CHILD_CNT_M5'], 'child_cnt_sp': integer_values['CHILD_CNT_SP'], 'child_cnt_tot': integer_values['CHILD_CNT_TOT'], 'em_cnt_0y': decimal_values['EM_CNT_0Y'], 'em_cnt_1y': decimal_values['EM_CNT_1Y'], 'em_cnt_2y': decimal_values['EM_CNT_2Y'], 'em_cnt_4y': decimal_values['EM_CNT_4Y'], 'em_cnt_6y': decimal_values['EM_CNT_6Y'], 'em_cnt_a1': decimal_values['EM_CNT_A1'], 'em_cnt_a2': decimal_values['EM_CNT_A2'], 'em_cnt_a3': decimal_values['EM_CNT_A3'], 'em_cnt_a4': decimal_values['EM_CNT_A4'], 'em_cnt_a5': decimal_values['EM_CNT_A5'], 'em_cnt_a6': decimal_values['EM_CNT_A6'], 'em_cnt_a10': decimal_values['EM_CNT_A10'], 'em_cnt_a7': decimal_values['EM_CNT_A7'], 'em_cnt_a8': decimal_values['EM_CNT_A8'], 'em_cnt_tot': decimal_values['EM_CNT_TOT'], 'cr_rep_nm': blank_to_none(row.get('CRREPNAME')), 'ew_cnt_00': integer_values['EW_CNT_00'], 'ew_cnt_01': integer_values['EW_CNT_01'], 'ew_cnt_02': integer_values['EW_CNT_02'], 'ew_cnt_03': integer_values['EW_CNT_03'], 'ew_cnt_04': integer_values['EW_CNT_04'], 'ew_cnt_05': integer_values['EW_CNT_05'], 'ew_cnt_m6': integer_values['EW_CNT_M6'], 'ew_cnt_tot': integer_values['EW_CNT_TOT']}
    invalid_date_count = int(invalid_cr_cnfm) + int(invalid_pause_begin) + int(invalid_pause_end) + int(invalid_cr_abol) + int(invalid_data_stdr)
    invalid_numeric_count = int(invalid_arcode) + int(invalid_nrtr_room_cnt) + int(invalid_nrtr_room_ar) + int(invalid_plgrd_cnt) + int(invalid_cctv_instl_cnt) + int(invalid_chcrtes_cnt) + int(invalid_cr_capa_cnt) + int(invalid_cr_child_cnt) + int(invalid_lat) + int(invalid_lon) + invalid_integer_count + invalid_decimal_count
    return (transformed, missing_mapping, invalid_date_count, invalid_numeric_count)

def flush_batch(channel, table_name: str, batch: list[dict[str, object]]) -> int:
    count = channel.write_rows(table_name, INSERT_COLUMNS, batch, source_srid=None)
    return count

def process_data(*, input_csv_path: Path, mapping_csv_path: Path, table_name: str, output, batch_size: int, dry_run: bool) -> LoadStats:
    mapper = AdminDongMapper.from_csv(mapping_csv_path, sido_name='충청북도')
    stats = LoadStats()
    batch: list[dict[str, object]] = []
    channel = None if output is None else output.channel()
    try:
        address_converter = JusoRoadAddressConverter.from_config()
    except (FileNotFoundError, RuntimeError):
        address_converter = None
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
                stats.target_rows += 1
                stats.missing_mapping_rows += int(missing_mapping)
                if dry_run:
                    stats.inserted_rows += 1
                    continue
                batch.append(transformed)
                if len(batch) >= batch_size:
                    stats.inserted_rows += flush_batch(channel, table_name, batch)
                    batch.clear()
        if batch:
            stats.inserted_rows += flush_batch(channel, table_name, batch)
            batch.clear()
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
