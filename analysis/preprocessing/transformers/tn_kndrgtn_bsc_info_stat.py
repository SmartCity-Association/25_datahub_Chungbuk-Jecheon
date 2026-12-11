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
DEFAULT_INPUT_CSV = Path('output/유치원 일반현황 조회/충청북도 유치원 일반현황_좌표보강.csv')
DEFAULT_MAPPING_CSV = Path('행정동코드_법정동코드 매핑.csv')
DEFAULT_TABLE_NAME = 'public.tn_kndrgtn_bsc_info_stat'
DEFAULT_BATCH_SIZE = 2000
INTEGER_COLUMNS = [('clcnt3', 'class_cnt_3'), ('clcnt4', 'class_cnt_4'), ('clcnt5', 'class_cnt_5'), ('mixclcnt', 'mix_class_cnt'), ('shclcnt', 'spcl_class_cnt'), ('prmstfcnt', 'auth_tot_cnt'), ('ag3fpcnt', 'capa_3_cnt'), ('ag4fpcnt', 'capa_4_cnt'), ('ag5fpcnt', 'capa_5_cnt'), ('mixfpcnt', 'mix_capa_cnt'), ('spcnfpcnt', 'spcl_class_capa_cnt'), ('ppcnt3', 'child_cnt_3'), ('ppcnt4', 'child_cnt_4'), ('ppcnt5', 'child_cnt_5'), ('mixppcnt', 'mix_child_cnt'), ('shppcnt', 'spcl_child_cnt')]
INSERT_COLUMNS = ['adstr_dong_cd', 'ctpv_nm', 'sg_nm', 'sgg_nm', 'emd_nm', 'stdg_dong_cd', 'office_edu_nm', 'suboffice_edu_nm', 'kndrgtn_nm', 'estab_type_nm', 'rprs_nm', 'head_nm', 'estab_date_raw', 'estab_ymd', 'estab_dt', 'open_date_raw', 'open_ymd', 'open_dt', 'addr', 'telno', 'faxno', 'homepage_url', 'oper_time_cn', 'class_cnt_3', 'class_cnt_4', 'class_cnt_5', 'mix_class_cnt', 'spcl_class_cnt', 'auth_tot_cnt', 'capa_3_cnt', 'capa_4_cnt', 'capa_5_cnt', 'mix_capa_cnt', 'spcl_class_capa_cnt', 'child_cnt_3', 'child_cnt_4', 'child_cnt_5', 'mix_child_cnt', 'spcl_child_cnt', 'pbnttmng', 'rpst_yn', 'lat', 'lon']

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
    kndrgtn_cd = blank_to_none(row.get('kindercode'))
    if not kndrgtn_cd:
        return (None, False, 0, 0)
    mapping = choose_with_juso_fallback(mapper=mapper, row=row, address_columns=('addr',), juso_converter=address_converter, juso_source_columns=('addr',), default_sido_name='충청북도')
    missing_mapping = mapping is None
    ctpv_nm = None if mapping is None else mapping.sido_name
    sg_nm, sgg_nm = split_sg_sgg_name(ctpv_nm, None if mapping is None else mapping.sigungu_name)
    estab_ymd, estab_dt, invalid_estab = parse_yyyymmdd(row.get('edate'))
    open_ymd, open_dt, invalid_open = parse_yyyymmdd(row.get('odate'))
    lat, invalid_lat = parse_lat(row.get('lttdcdnt'))
    lon, invalid_lon = parse_lon(row.get('lngtcdnt'))
    integer_values: dict[str, int | None] = {}
    invalid_integer_count = 0
    for source_col, target_col in INTEGER_COLUMNS:
        parsed, invalid = parse_integer(row.get(source_col))
        integer_values[target_col] = parsed
        invalid_integer_count += int(invalid)
    rpst_yn = blank_to_none(row.get('rpstYn'))
    if rpst_yn:
        rpst_yn = rpst_yn.upper()
        if rpst_yn not in {'Y', 'N'}:
            rpst_yn = None
    transformed: dict[str, object] = {'adstr_dong_cd': None if mapping is None else mapping.admin_dong_code, 'ctpv_nm': ctpv_nm, 'sg_nm': sg_nm, 'sgg_nm': sgg_nm, 'emd_nm': None if mapping is None else mapping.eup_myeon_dong_name, 'stdg_dong_cd': None if mapping is None else mapping.legal_dong_code, 'office_edu_nm': blank_to_none(row.get('officeedu')), 'suboffice_edu_nm': blank_to_none(row.get('subofficeedu')), 'kndrgtn_nm': blank_to_none(row.get('kindername')), 'estab_type_nm': blank_to_none(row.get('establish')), 'rprs_nm': blank_to_none(row.get('rppnname')), 'head_nm': blank_to_none(row.get('ldgrname')), 'estab_date_raw': blank_to_none(row.get('edate')), 'estab_ymd': estab_ymd, 'estab_dt': estab_dt, 'open_date_raw': blank_to_none(row.get('odate')), 'open_ymd': open_ymd, 'open_dt': open_dt, 'addr': blank_to_none(row.get('addr')), 'telno': blank_to_none(row.get('telno')), 'faxno': blank_to_none(row.get('faxno')), 'homepage_url': blank_to_none(row.get('hpaddr')), 'oper_time_cn': blank_to_none(row.get('opertime')), 'class_cnt_3': integer_values['class_cnt_3'], 'class_cnt_4': integer_values['class_cnt_4'], 'class_cnt_5': integer_values['class_cnt_5'], 'mix_class_cnt': integer_values['mix_class_cnt'], 'spcl_class_cnt': integer_values['spcl_class_cnt'], 'auth_tot_cnt': integer_values['auth_tot_cnt'], 'capa_3_cnt': integer_values['capa_3_cnt'], 'capa_4_cnt': integer_values['capa_4_cnt'], 'capa_5_cnt': integer_values['capa_5_cnt'], 'mix_capa_cnt': integer_values['mix_capa_cnt'], 'spcl_class_capa_cnt': integer_values['spcl_class_capa_cnt'], 'child_cnt_3': integer_values['child_cnt_3'], 'child_cnt_4': integer_values['child_cnt_4'], 'child_cnt_5': integer_values['child_cnt_5'], 'mix_child_cnt': integer_values['mix_child_cnt'], 'spcl_child_cnt': integer_values['spcl_child_cnt'], 'pbnttmng': blank_to_none(row.get('pbnttmng')), 'rpst_yn': rpst_yn, 'lat': lat, 'lon': lon}
    invalid_date_count = int(invalid_estab) + int(invalid_open)
    invalid_numeric_count = int(invalid_lat) + int(invalid_lon) + invalid_integer_count
    return (transformed, missing_mapping, invalid_date_count, invalid_numeric_count)

def flush_batch(channel, table_name: str, batch: list[dict[str, object]]) -> int:
    count = channel.write_rows(table_name, INSERT_COLUMNS, batch, source_srid=None)
    return count

def process_data(*, input_csv_path: Path, mapping_csv_path: Path, table_name: str, output, batch_size: int, dry_run: bool) -> LoadStats:
    mapper = AdminDongMapper.from_csv(mapping_csv_path, sido_name='충청북도')
    stats = LoadStats()
    batch: list[dict[str, object]] = []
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
