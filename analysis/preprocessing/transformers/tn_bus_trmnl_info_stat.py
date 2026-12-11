from __future__ import annotations
import argparse
import csv
import os
import sys
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from pathlib import Path
PROJECT_ROOT = Path(__file__).resolve().parents[1]
SRC_DIR = PROJECT_ROOT / 'src'
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))
from cb.admin_dong_mapping import AdminDongMapper
DEFAULT_INPUT_CSV = Path('output/터미널 정보/충청북도 시외버스터미널 정보_좌표 매핑.csv')
DEFAULT_MAPPING_CSV = Path('행정동코드_법정동코드 매핑.csv')
DEFAULT_TABLE_NAME = 'public.tn_bus_trmnl_info_stat'
DEFAULT_BATCH_SIZE = 1000
ADDRESS_REPLACEMENTS = {'보운군': '보은군'}
INSERT_COLUMNS = ['bus_trmnl_nm', 'bus_trmnl_addr', 'lat', 'lon', 'adstr_dong_cd', 'stdg_dong_cd', 'ctpv_nm', 'sgg_nm', 'emd_nm']

@dataclass
class LoadStats:
    source_rows: int = 0
    target_rows: int = 0
    duplicate_rows: int = 0
    skipped_rows: int = 0
    missing_mapping_rows: int = 0
    invalid_numeric_values: int = 0
    inserted_rows: int = 0

def blank_to_none(value: object) -> str | None:
    normalized = str(value or '').strip()
    if not normalized or normalized.lower() in {'nan', 'none', 'null'}:
        return None
    return normalized

def parse_decimal(value: object) -> tuple[Decimal | None, bool]:
    normalized = blank_to_none(value)
    if normalized is None:
        return (None, False)
    try:
        return (Decimal(normalized.replace(',', '')), False)
    except InvalidOperation:
        return (None, True)

def read_csv_rows(path: Path):
    with path.open('r', encoding='utf-8-sig', newline='') as source:
        yield from csv.DictReader(source)

def transform_row(row: dict[str, str], mapper: AdminDongMapper) -> tuple[dict[str, object] | None, bool, int]:
    bus_trmnl_nm = blank_to_none(row.get('terminal_name'))
    bus_trmnl_addr = blank_to_none(row.get('terminal_addr'))
    lon, invalid_lon = parse_decimal(row.get('x'))
    lat, invalid_lat = parse_decimal(row.get('y'))
    invalid_numeric_count = int(invalid_lon) + int(invalid_lat)
    if not bus_trmnl_nm or not bus_trmnl_addr:
        return (None, False, invalid_numeric_count)
    normalized_addr = bus_trmnl_addr
    for source, target in ADDRESS_REPLACEMENTS.items():
        normalized_addr = normalized_addr.replace(source, target)
    mapping = mapper.choose({'addr': bus_trmnl_addr}, address_columns=('addr',), default_sido_name='충청북도')
    if mapping is None and normalized_addr != bus_trmnl_addr:
        mapping = mapper.choose({'addr': normalized_addr}, address_columns=('addr',), default_sido_name='충청북도')
    missing_mapping = mapping is None
    return ({'bus_trmnl_nm': bus_trmnl_nm, 'bus_trmnl_addr': bus_trmnl_addr, 'lat': lat, 'lon': lon, 'adstr_dong_cd': mapping.admin_dong_code if mapping else None, 'stdg_dong_cd': mapping.legal_dong_code if mapping else None, 'ctpv_nm': mapping.sido_name if mapping else None, 'sgg_nm': mapping.sigungu_name if mapping else None, 'emd_nm': mapping.eup_myeon_dong_name if mapping else None}, missing_mapping, invalid_numeric_count)

def flush_batch(channel, table_name: str, batch: list[dict[str, object]]) -> int:
    count = channel.write_rows(table_name, INSERT_COLUMNS, batch, source_srid=None)
    return count

def process_data(input_csv: Path, mapping_csv: Path, table_name: str, output, batch_size: int, dry_run: bool, truncate: bool) -> LoadStats:
    stats = LoadStats()
    mapper = AdminDongMapper.from_csv(mapping_csv, sido_name='충청북도')
    batch: list[dict[str, object]] = []
    seen_keys: set[tuple[str, str]] = set()
    channel = None if output is None else output.channel()
    try:
        if truncate and channel is not None:
            pass
        for row in read_csv_rows(input_csv):
            stats.source_rows += 1
            transformed, missing_mapping, invalid_numeric_count = transform_row(row, mapper)
            stats.invalid_numeric_values += invalid_numeric_count
            if transformed is None:
                stats.skipped_rows += 1
                continue
            key = (str(transformed['bus_trmnl_nm']), str(transformed['bus_trmnl_addr']))
            if key in seen_keys:
                stats.duplicate_rows += 1
                continue
            seen_keys.add(key)
            stats.target_rows += 1
            if missing_mapping:
                stats.missing_mapping_rows += 1
            batch.append(transformed)
            if len(batch) >= batch_size:
                if dry_run:
                    stats.inserted_rows += len(batch)
                else:
                    stats.inserted_rows += flush_batch(channel, table_name, batch)
                batch.clear()
        if batch:
            if dry_run:
                stats.inserted_rows += len(batch)
            else:
                stats.inserted_rows += flush_batch(channel, table_name, batch)
    except Exception:
        if output is not None:
            pass
        raise
    finally:
        if channel is not None:
            channel.close()
    return stats
