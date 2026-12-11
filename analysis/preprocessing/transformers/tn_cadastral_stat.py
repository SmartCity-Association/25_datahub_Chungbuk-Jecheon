from __future__ import annotations
import argparse
import csv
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
from cb.admin_dong_mapping import SIDO_ALIASES
DEFAULT_INPUT_CSV = Path('output/지적통계/지적통계.csv')
DEFAULT_MAPPING_CSV = Path('행정동코드_법정동코드 매핑.csv')
DEFAULT_TABLE_NAME = 'public.tn_cadastral_stat'
DEFAULT_BATCH_SIZE = 5000
LAND_CATEGORY_COLUMNS = [('00', '계', '계_면적', '계_지번수'), ('01', '전', '전_면적', '전_지번수'), ('02', '답', '답_면적', '답_지번수'), ('03', '과수원', '과수원_면적', '과수원_지번수'), ('04', '목장용지', '목장용지_면적', '목장용지_지번수'), ('05', '임야', '임야_면적', '임야_지번수'), ('06', '광천지', '광천지_면적', '광천지_지번수'), ('07', '염전', '염전_면적', '염전_지번수'), ('08', '대', '대_면적', '대_지번수'), ('09', '공장용지', '공장용지_면적', '공장용지_지번수'), ('10', '학교용지', '학교용지_면적', '학교용지_지번수'), ('11', '주차장', '주차장_면적', '주차장_지번수'), ('12', '주유소용지', '주유소용지_면적', '주유소용지_지번수'), ('13', '창고용지', '창고용지_면적', '창고용지_지번수'), ('14', '도로', '도로_면적', '도로_지번수'), ('15', '철도용지', '철도용지_면적', '철도용지_지번수'), ('16', '제방', '제방_면적', '제방_지번수'), ('17', '하천', '하천_면적', '하천_지번수'), ('18', '구거', '구거_면적', '구거_지번수'), ('19', '유지', '유지_면적', '유지_지번수'), ('20', '양어장', '양어장_면적', '양어장_지번수'), ('21', '수도용지', '수도용지_면적', '수도용지_지번수'), ('22', '공원', '공원_면적', '공원_지번수'), ('23', '체육용지', '체육용지_면적', '체육용지_지번수'), ('24', '유원지', '유원지_면적', '유원지_지번수'), ('25', '종교용지', '종교용지_면적', '종교용지_지번수'), ('26', '사적지', '사적지_면적', '사적지_지번수'), ('27', '묘지', '묘지_면적', '묘지_지번수'), ('28', '잡종지', '잡종지_면적', '잡종지_지번수')]
REGION_CODE_OVERRIDES = {('2016', '인천광역시', '남구'): ('28', '28170', '인천광역시', '남구'), ('2017', '인천광역시', '남구'): ('28', '28170', '인천광역시', '남구'), ('2016', '경상북도', '군위군'): ('47', '47720', '경상북도', '군위군'), ('2017', '경상북도', '군위군'): ('47', '47720', '경상북도', '군위군'), ('2018', '경상북도', '군위군'): ('47', '47720', '경상북도', '군위군'), ('2019', '경상북도', '군위군'): ('47', '47720', '경상북도', '군위군'), ('2020', '경상북도', '군위군'): ('47', '47720', '경상북도', '군위군'), ('2021', '경상북도', '군위군'): ('47', '47720', '경상북도', '군위군'), ('2022', '경상북도', '군위군'): ('47', '47720', '경상북도', '군위군')}
INSERT_COLUMNS = ['stdr_yr', 'ctpv_cd', 'ctpv_nm', 'sgg_cd', 'sgg_nm', 'land_ctg_cd', 'land_ctg_nm', 'land_area', 'lot_cnt']

@dataclass
class LoadStats:
    source_rows: int = 0
    insert_rows: int = 0
    skipped_rows: int = 0
    deduped_rows: int = 0
    missing_region_code_rows: int = 0
    invalid_numeric_values: int = 0

def blank_to_none(value: str | None) -> str | None:
    normalized = str(value or '').strip()
    if not normalized or normalized.lower() in {'null', 'none', 'nan'}:
        return None
    return normalized

def parse_decimal(value: str | None) -> tuple[Decimal | None, bool]:
    normalized = blank_to_none(value)
    if normalized is None or normalized in {'-', '.'}:
        return (None, False)
    try:
        return (Decimal(normalized.replace(',', '')), False)
    except InvalidOperation:
        return (None, True)

def parse_bigint(value: str | None) -> tuple[int | None, bool]:
    parsed, invalid = parse_decimal(value)
    if parsed is None:
        return (None, invalid)
    return (int(parsed), invalid)

def normalize_ctpv_name(value: str | None) -> str | None:
    normalized = blank_to_none(value)
    if normalized is None or normalized == '전국':
        return None
    return SIDO_ALIASES.get(normalized, normalized)

def normalize_sgg_name(ctpv_name: str | None, value: str | None) -> str | None:
    normalized = blank_to_none(value)
    if normalized is None or normalized in {'전국', '합계'}:
        return None
    normalized = normalized.replace('(계)', '').strip()
    if not normalized:
        return None
    if ctpv_name is not None:
        if normalized == ctpv_name:
            return None
        short_forms = {source for source, target in SIDO_ALIASES.items() if target == ctpv_name}
        if normalized in short_forms:
            return None
    normalized = re.sub('(?<=[가-힣]시)(?=[가-힣]+구$)', ' ', normalized)
    return normalized

def load_region_lookups(mapping_csv_path: Path) -> tuple[dict[str, str], dict[tuple[str, str], str], dict[tuple[str, str], str]]:
    ctpv_code_lookup: dict[str, str] = {}
    sgg_code_lookup: dict[tuple[str, str], str] = {}
    aggregate_sgg_code_lookup: dict[tuple[str, str], str] = {}
    with mapping_csv_path.open('r', encoding='utf-8-sig', newline='') as source:
        reader = csv.DictReader(source)
        for row in reader:
            admin_dong_code = str(row.get('행정동코드', '')).strip()
            ctpv_name = str(row.get('시도명', '')).strip()
            sgg_name = str(row.get('시군구명', '')).strip()
            if len(admin_dong_code) != 10 or not ctpv_name:
                continue
            ctpv_code_lookup.setdefault(ctpv_name, admin_dong_code[:2])
            if sgg_name:
                sgg_code_lookup.setdefault((ctpv_name, sgg_name), admin_dong_code[:5])
    for (ctpv_name, sgg_name), sgg_code in sgg_code_lookup.items():
        match = re.match('^(.+시) (.+구)$', sgg_name)
        if match:
            aggregate_sgg_code_lookup.setdefault((ctpv_name, match.group(1)), f'{sgg_code[:4]}0')
    return (ctpv_code_lookup, sgg_code_lookup, aggregate_sgg_code_lookup)

def build_records_for_row(row: dict[str, str], ctpv_code_lookup: dict[str, str], sgg_code_lookup: dict[tuple[str, str], str], aggregate_sgg_code_lookup: dict[tuple[str, str], str]) -> tuple[list[dict[str, object]], bool, int]:
    stdr_yr = blank_to_none(row.get('년'))
    src_ctpv_nm = blank_to_none(row.get('시도'))
    src_sgg_nm = blank_to_none(row.get('시군구'))
    if stdr_yr is None or src_ctpv_nm is None or src_sgg_nm is None or (not re.fullmatch('\\d{4}', stdr_yr)):
        return ([], False, 0)
    ctpv_nm = normalize_ctpv_name(src_ctpv_nm)
    sgg_nm = normalize_sgg_name(ctpv_nm, src_sgg_nm)
    ctpv_cd = None if ctpv_nm is None else ctpv_code_lookup.get(ctpv_nm)
    sgg_cd = None
    if ctpv_nm is not None and sgg_nm is not None:
        sgg_cd = sgg_code_lookup.get((ctpv_nm, sgg_nm))
        if sgg_cd is None:
            sgg_cd = aggregate_sgg_code_lookup.get((ctpv_nm, sgg_nm))
    override = REGION_CODE_OVERRIDES.get((stdr_yr, ctpv_nm or '', sgg_nm or ''))
    if override is not None:
        ctpv_cd, sgg_cd, ctpv_nm, sgg_nm = override
    is_nationwide = src_ctpv_nm == '전국' and src_sgg_nm == '전국'
    missing_region_code = not is_nationwide and (ctpv_nm is not None and ctpv_cd is None or (sgg_nm is not None and sgg_cd is None))
    base_record = {'stdr_yr': stdr_yr, 'ctpv_cd': ctpv_cd, 'ctpv_nm': ctpv_nm, 'sgg_cd': sgg_cd, 'sgg_nm': sgg_nm}
    records: list[dict[str, object]] = []
    invalid_numeric_count = 0
    for land_ctg_cd, land_ctg_nm, area_column, lot_column in LAND_CATEGORY_COLUMNS:
        land_area, invalid_area = parse_decimal(row.get(area_column))
        lot_cnt, invalid_lot = parse_bigint(row.get(lot_column))
        invalid_numeric_count += int(invalid_area) + int(invalid_lot)
        records.append({**base_record, 'land_ctg_cd': land_ctg_cd, 'land_ctg_nm': land_ctg_nm, 'land_area': land_area, 'lot_cnt': lot_cnt})
    return (records, missing_region_code, invalid_numeric_count)

def flush_batch(channel, table_name: str, batch: list[dict[str, object]]) -> int:
    count = channel.write_rows(table_name, INSERT_COLUMNS, batch, source_srid=None)
    return count

def build_dedupe_key(record: dict[str, object]) -> tuple[object, ...]:
    return tuple((record[column] for column in INSERT_COLUMNS))

def process_data(input_csv_path: Path, mapping_csv_path: Path, table_name: str, output, batch_size: int, dry_run: bool) -> LoadStats:
    ctpv_code_lookup, sgg_code_lookup, aggregate_sgg_code_lookup = load_region_lookups(mapping_csv_path)
    stats = LoadStats()
    batch: list[dict[str, object]] = []
    seen_record_keys: set[tuple[object, ...]] = set()
    channel = None if output is None else output.channel()
    try:
        with input_csv_path.open('r', encoding='utf-8-sig', newline='') as source:
            reader = csv.DictReader(source)
            for row in reader:
                stats.source_rows += 1
                records, missing_region_code, invalid_numeric_count = build_records_for_row(row, ctpv_code_lookup, sgg_code_lookup, aggregate_sgg_code_lookup)
                if not records:
                    stats.skipped_rows += 1
                    continue
                stats.missing_region_code_rows += int(missing_region_code)
                stats.invalid_numeric_values += invalid_numeric_count
                unique_records: list[dict[str, object]] = []
                for record in records:
                    dedupe_key = build_dedupe_key(record)
                    if dedupe_key in seen_record_keys:
                        stats.deduped_rows += 1
                        continue
                    seen_record_keys.add(dedupe_key)
                    unique_records.append(record)
                if dry_run:
                    stats.insert_rows += len(unique_records)
                    continue
                batch.extend(unique_records)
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
        if channel is not None:
            channel.close()
    return stats
