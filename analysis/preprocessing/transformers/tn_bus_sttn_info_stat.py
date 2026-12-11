from __future__ import annotations
import argparse
import csv
import os
from decimal import Decimal, InvalidOperation
from pathlib import Path
DEFAULT_INPUT_CSV = Path('output/버스정류소 정보/충청북도 버스정류소 정보_행정동매핑.csv')
DEFAULT_TABLE_NAME = 'public.tn_bus_sttn_info_stat'
DEFAULT_BATCH_SIZE = 5000
INSERT_COLUMNS = ['city_cd', 'city_nm', 'bus_sttn_id', 'bus_sttn_nm', 'bus_sttn_no', 'lat', 'lon', 'ctpv_nm', 'sgg_nm', 'emd_nm', 'bnd_adm_cd']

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

def read_csv_rows(path: Path):
    with path.open('r', encoding='utf-8-sig', newline='') as source:
        yield from csv.DictReader(source)

def transform_row(row: dict[str, str]) -> dict[str, object] | None:
    city_cd = blank_to_none(row.get('citycode'))
    bus_sttn_id = blank_to_none(row.get('nodeid'))
    lat = parse_decimal(row.get('gpslati'))
    lon = parse_decimal(row.get('gpslong'))
    if not city_cd or not bus_sttn_id or lat is None or (lon is None):
        return None
    return {'city_cd': city_cd, 'city_nm': blank_to_none(row.get('cityname')), 'bus_sttn_id': bus_sttn_id, 'bus_sttn_nm': blank_to_none(row.get('nodenm')), 'bus_sttn_no': blank_to_none(row.get('nodeno')), 'lat': lat, 'lon': lon, 'ctpv_nm': blank_to_none(row.get('sd_nm')), 'sgg_nm': blank_to_none(row.get('sgg_nm')), 'emd_nm': blank_to_none(row.get('emd_nm')), 'bnd_adm_cd': blank_to_none(row.get('bnd_adm_cd'))}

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
