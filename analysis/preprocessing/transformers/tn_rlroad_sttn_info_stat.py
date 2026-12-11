from __future__ import annotations
import argparse
import csv
import os
from decimal import Decimal, InvalidOperation
from pathlib import Path
DEFAULT_INPUT_CSV = Path('output/철도역 정보/한국철도공사_역 위치 정보_20240401_법정동매핑.csv')
DEFAULT_TABLE_NAME = 'public.tn_rlroad_sttn_info_stat'
DEFAULT_BATCH_SIZE = 1000
INSERT_COLUMNS = ['rgn_hdqrtr_nm', 'rail_sttn_nm', 'lat', 'lon', 'entr_cnt', 'ctpv_nm', 'sgg_nm', 'emd_nm', 'stdg_dong_cd', 'stdg_dong_nm', 'adstr_dong_cd', 'adstr_dong_nm']

def blank_to_none(value: object) -> str | None:
    normalized = str(value or '').strip()
    if not normalized or normalized.lower() in {'nan', 'none', 'null'}:
        return None
    return normalized

def parse_decimal(value: object) -> Decimal | None:
    normalized = blank_to_none(value)
    if normalized is None:
        return None
    try:
        return Decimal(normalized.replace(',', ''))
    except InvalidOperation:
        return None

def parse_int(value: object) -> int | None:
    normalized = blank_to_none(value)
    if normalized is None:
        return None
    try:
        return int(Decimal(normalized.replace(',', '')))
    except InvalidOperation:
        return None

def read_csv_rows(path: Path):
    with path.open('r', encoding='utf-8-sig', newline='') as source:
        yield from csv.DictReader(source)

def transform_row(row: dict[str, str]) -> dict[str, object] | None:
    rail_sttn_nm = blank_to_none(row.get('역명'))
    lat = parse_decimal(row.get('위도'))
    lon = parse_decimal(row.get('경도'))
    if not rail_sttn_nm or lat is None or lon is None:
        return None
    return {'rgn_hdqrtr_nm': blank_to_none(row.get('지역본부')), 'rail_sttn_nm': rail_sttn_nm, 'lat': lat, 'lon': lon, 'entr_cnt': parse_int(row.get('출입구 개수')), 'ctpv_nm': blank_to_none(row.get('ctpv_nm')), 'sgg_nm': blank_to_none(row.get('sgg_nm')), 'emd_nm': blank_to_none(row.get('emd_nm')), 'stdg_dong_cd': blank_to_none(row.get('stdg_dong_cd')), 'stdg_dong_nm': blank_to_none(row.get('stdg_dong_nm')), 'adstr_dong_cd': blank_to_none(row.get('adstr_dong_cd')), 'adstr_dong_nm': blank_to_none(row.get('adstr_dong_nm'))}

def flush_batch(channel, table_name: str, batch: list[dict[str, object]]) -> int:
    count = channel.write_rows(table_name, INSERT_COLUMNS, batch, source_srid=None)
    return count

def process_data(input_csv: Path, table_name: str, output, batch_size: int, dry_run: bool, truncate: bool) -> tuple[int, int, int]:
    total_rows = loaded_rows = skipped_rows = 0
    batch: list[dict[str, object]] = []
    channel = None if output is None else output.channel()
    try:
        if truncate and channel is not None:
            pass
        for row in read_csv_rows(input_csv):
            total_rows += 1
            transformed = transform_row(row)
            if transformed is None:
                skipped_rows += 1
                continue
            batch.append(transformed)
            if len(batch) >= batch_size:
                if dry_run:
                    loaded_rows += len(batch)
                else:
                    loaded_rows += flush_batch(channel, table_name, batch)
                batch.clear()
        if batch:
            if dry_run:
                loaded_rows += len(batch)
            else:
                loaded_rows += flush_batch(channel, table_name, batch)
    except Exception:
        if output is not None:
            pass
        raise
    finally:
        if channel is not None:
            channel.close()
    return (total_rows, loaded_rows, skipped_rows)
