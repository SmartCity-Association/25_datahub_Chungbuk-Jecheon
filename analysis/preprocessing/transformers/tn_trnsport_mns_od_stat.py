from __future__ import annotations
import argparse
import os
import re
import sys
from dataclasses import dataclass
from decimal import Decimal
from pathlib import Path
from typing import Iterator
from openpyxl import load_workbook as load_openpyxl_workbook
from python_calamine import load_workbook as load_calamine_workbook
PROJECT_ROOT = Path(__file__).resolve().parents[1]
SRC_DIR = PROJECT_ROOT / 'src'
SCRIPT_DIR = Path(__file__).resolve().parent
for path in (SRC_DIR, SCRIPT_DIR):
    if str(path) not in sys.path:
        sys.path.insert(0, str(path))
from cb.admin_dong_mapping import AdminDongMapper
from cb.customLogger import get_logger
from transformers.tn_prps_od_stat import AreaInfo, blank_to_none, detect_file_format, detect_region_name, find_origin_dest_columns, normalize_int, normalize_year, parse_decimal, parse_target_years, read_zone_map_from_xlsx
DEFAULT_INPUT_DIR = Path('output/수단별 OD')
DEFAULT_MAPPING_CSV = Path('행정동코드_법정동코드 매핑(말소코드포함).csv')
DEFAULT_TABLE_NAME = 'public.tn_trnsport_mns_od_stat'
DEFAULT_BATCH_SIZE = 10000
LOGGER = get_logger(Path(__file__).stem, use_file=False)
INSERT_COLUMNS = ['stdr_yr', 'rgn_nm', 'dptr_ctpv_cd', 'dptr_ctpv_nm', 'dptr_sg_cd', 'dptr_sg_nm', 'dptr_sgg_cd', 'dptr_sgg_nm', 'dptr_adstr_dong_cd', 'dptr_adstr_dong_nm', 'arvl_ctpv_cd', 'arvl_ctpv_nm', 'arvl_sg_cd', 'arvl_sg_nm', 'arvl_sgg_cd', 'arvl_sgg_nm', 'arvl_adstr_dong_cd', 'arvl_adstr_dong_nm', 'trnsport_mns_nm', 'trvl_qty', 'src_file_fmt']

@dataclass
class LoadStats:
    source_files: int = 0
    source_rows: int = 0
    insert_rows: int = 0
    skipped_rows: int = 0
    missing_zone_rows: int = 0
    invalid_numeric_values: int = 0
    unsupported_files: int = 0

def discover_packages(input_dir: Path) -> list[Path]:
    return sorted((path for path in input_dir.glob('*년/*') if path.is_dir() and (path / '4. OD').exists()))

def select_source_files(package_dir: Path, target_years: set[str], format_filter: str) -> list[Path]:
    od_dir = package_dir / '4. OD'
    files = sorted((path for path in od_dir.iterdir() if path.is_file() and (not path.name.startswith('~$'))))
    selected: list[Path] = []
    for path in files:
        suffix = path.suffix.lower()
        if suffix not in {'.xlsx', '.xlsb'}:
            continue
        if format_filter != 'all' and suffix.lstrip('.').lower() != format_filter.lower():
            continue
        projection_match = re.search('(20[0-9]{2})_(20[0-9]{2})', path.name)
        if projection_match and projection_match.group(2) not in target_years:
            continue
        base_year_match = re.search('(20[0-9]{2})_기준연도', path.name)
        if base_year_match and base_year_match.group(1) not in target_years:
            continue
        selected.append(path)
    return selected

def target_sheet_names(path: Path, target_years: set[str]) -> list[str]:
    suffix = path.suffix.lower()
    names: list[str] = []
    if suffix == '.xlsx':
        workbook = load_openpyxl_workbook(path, read_only=True, data_only=True)
        try:
            for worksheet in workbook.worksheets:
                year = normalize_year(worksheet.title)
                if year in target_years:
                    names.append(worksheet.title)
        finally:
            workbook.close()
    elif suffix == '.xlsb':
        workbook = load_calamine_workbook(path)
        for metadata in workbook.sheets_metadata:
            year = normalize_year(metadata.name)
            if year in target_years:
                names.append(metadata.name)
    return names

def find_transport_mode_columns(header: list[str], origin_col: int, dest_col: int) -> list[tuple[int, str]]:
    columns: list[tuple[int, str]] = []
    for idx, name in enumerate(header):
        normalized = blank_to_none(name)
        if idx in {origin_col, dest_col} or normalized is None:
            continue
        columns.append((idx, normalized))
    return columns

def make_record(stdr_yr: str, region_name: str, origin: AreaInfo, dest: AreaInfo, transport_mode_name: str, trvl_qty: Decimal | None, src_file_fmt: str) -> dict[str, object]:
    return {'stdr_yr': stdr_yr, 'rgn_nm': region_name, 'dptr_ctpv_cd': origin.ctpv_cd, 'dptr_ctpv_nm': origin.ctpv_nm, 'dptr_sg_cd': origin.sg_cd, 'dptr_sg_nm': origin.sg_nm, 'dptr_sgg_cd': origin.sgg_cd, 'dptr_sgg_nm': origin.sgg_nm, 'dptr_adstr_dong_cd': origin.adstr_dong_cd, 'dptr_adstr_dong_nm': origin.adstr_dong_nm, 'arvl_ctpv_cd': dest.ctpv_cd, 'arvl_ctpv_nm': dest.ctpv_nm, 'arvl_sg_cd': dest.sg_cd, 'arvl_sg_nm': dest.sg_nm, 'arvl_sgg_cd': dest.sgg_cd, 'arvl_sgg_nm': dest.sgg_nm, 'arvl_adstr_dong_cd': dest.adstr_dong_cd, 'arvl_adstr_dong_nm': dest.adstr_dong_nm, 'trnsport_mns_nm': transport_mode_name, 'trvl_qty': trvl_qty, 'src_file_fmt': src_file_fmt}

def yield_long_records(row: tuple[object, ...] | list[object], stdr_yr: str, region_name: str, zone_map: dict[int, AreaInfo], origin_col: int, dest_col: int, mode_columns: list[tuple[int, str]], src_file_fmt: str) -> Iterator[tuple[dict[str, object] | None, LoadStats]]:
    row_stats = LoadStats(source_rows=1)
    origin_zone = normalize_int(row[origin_col] if origin_col < len(row) else None)
    dest_zone = normalize_int(row[dest_col] if dest_col < len(row) else None)
    if origin_zone is None or dest_zone is None:
        row_stats.skipped_rows += 1
        yield (None, row_stats)
        return
    origin = zone_map.get(origin_zone)
    dest = zone_map.get(dest_zone)
    if origin is None or dest is None:
        row_stats.skipped_rows += 1
        row_stats.missing_zone_rows += 1
        yield (None, row_stats)
        return
    records: list[dict[str, object]] = []
    for mode_col, mode_name in mode_columns:
        trvl_qty, invalid_count = parse_decimal(row[mode_col] if mode_col < len(row) else None)
        row_stats.invalid_numeric_values += invalid_count
        records.append(make_record(stdr_yr, region_name, origin, dest, mode_name, trvl_qty, src_file_fmt))
    if not records:
        row_stats.skipped_rows += 1
        yield (None, row_stats)
        return
    yield (records[0], row_stats)
    for record in records[1:]:
        yield (record, LoadStats())

def parse_xlsx_records(path: Path, sheet_name: str, stdr_yr: str, region_name: str, zone_map: dict[int, AreaInfo], max_source_rows: int | None) -> Iterator[tuple[dict[str, object] | None, LoadStats]]:
    workbook = load_openpyxl_workbook(path, read_only=True, data_only=True)
    try:
        worksheet = workbook[sheet_name]
        header = [str(value).strip() if value is not None else '' for value in next(worksheet.iter_rows(min_row=1, max_row=1, values_only=True))]
        origin_col, dest_col = find_origin_dest_columns(header)
        if origin_col is None or dest_col is None:
            raise RuntimeError(f'OD 시트 헤더를 해석할 수 없습니다: {path} / {sheet_name} / {header}')
        mode_columns = find_transport_mode_columns(header, origin_col, dest_col)
        if not mode_columns:
            raise RuntimeError(f'수단 컬럼을 찾지 못했습니다: {path} / {sheet_name} / {header}')
        for row_no, row in enumerate(worksheet.iter_rows(min_row=2, values_only=True), start=1):
            if max_source_rows is not None and row_no > max_source_rows:
                break
            yield from yield_long_records(row, stdr_yr, region_name, zone_map, origin_col, dest_col, mode_columns, 'XLSX')
    finally:
        workbook.close()

def parse_xlsb_records(path: Path, sheet_name: str, stdr_yr: str, region_name: str, zone_map: dict[int, AreaInfo], max_source_rows: int | None) -> Iterator[tuple[dict[str, object] | None, LoadStats]]:
    workbook = load_calamine_workbook(path)
    sheet = workbook.get_sheet_by_name(sheet_name)
    rows = sheet.to_python(skip_empty_area=False)
    if not rows:
        return
    header = [str(value).strip() if value is not None else '' for value in rows[0]]
    origin_col, dest_col = find_origin_dest_columns(header)
    if origin_col is None or dest_col is None:
        raise RuntimeError(f'OD 시트 헤더를 해석할 수 없습니다: {path} / {sheet_name} / {header}')
    mode_columns = find_transport_mode_columns(header, origin_col, dest_col)
    if not mode_columns:
        raise RuntimeError(f'수단 컬럼을 찾지 못했습니다: {path} / {sheet_name} / {header}')
    for row_no, row in enumerate(rows[1:], start=1):
        if max_source_rows is not None and row_no > max_source_rows:
            break
        yield from yield_long_records(row, stdr_yr, region_name, zone_map, origin_col, dest_col, mode_columns, 'XLSB')

def add_stats(target: LoadStats, source: LoadStats) -> None:
    target.source_files += source.source_files
    target.source_rows += source.source_rows
    target.skipped_rows += source.skipped_rows
    target.missing_zone_rows += source.missing_zone_rows
    target.invalid_numeric_values += source.invalid_numeric_values
    target.unsupported_files += source.unsupported_files

def area_identity(area: AreaInfo) -> tuple[str | None, ...]:
    return (area.ctpv_cd, area.ctpv_nm, area.sg_cd, area.sg_nm, area.sgg_cd, area.sgg_nm, area.adstr_dong_cd, area.adstr_dong_nm)

def validate_zone_map(zone_map: dict[int, AreaInfo], package_dir: Path) -> None:
    if not zone_map:
        raise RuntimeError(f'존체계 매핑을 찾지 못했습니다: {package_dir}')
    zones_by_identity: dict[tuple[str | None, ...], list[int]] = {}
    missing_admin_codes: list[tuple[int, str]] = []
    for zone_no, area in zone_map.items():
        zones_by_identity.setdefault(area_identity(area), []).append(zone_no)
        if area.adstr_dong_nm and (not area.adstr_dong_cd):
            missing_admin_codes.append((zone_no, area.adstr_dong_nm))
    duplicate_identities = {identity: zone_numbers for identity, zone_numbers in zones_by_identity.items() if len(zone_numbers) > 1}
    if duplicate_identities:
        sample = list(duplicate_identities.items())[:10]
        raise RuntimeError(f'서로 다른 존이 동일한 행정구역으로 합쳐졌습니다: {package_dir} / {len(duplicate_identities):,}개 지역 / 예시={sample}')
    if missing_admin_codes:
        raise RuntimeError(f'행정동명은 있으나 행정동코드가 매핑되지 않은 존이 있습니다: {package_dir} / {len(missing_admin_codes):,}개 / 예시={missing_admin_codes[:10]}')
    admin_zone_count = sum((1 for area in zone_map.values() if area.adstr_dong_cd is not None))
    LOGGER.info(f'존체계 검증 완료: 전체 {len(zone_map):,}개, 행정동 존 {admin_zone_count:,}개, 시군구 존 {len(zone_map) - admin_zone_count:,}개')

def flush_batch(channel, table_name: str, batch: list[dict[str, object]]) -> int:
    count = channel.write_rows(table_name, INSERT_COLUMNS, batch, source_srid=None)
    return count

def iter_package_records(package_dir: Path, mapper: AdminDongMapper, *, format_filter: str, target_year_filter: set[str] | None, max_source_rows: int | None) -> Iterator[tuple[dict[str, object] | None, LoadStats]]:
    folder_years = parse_target_years(package_dir.parent.name)
    if target_year_filter:
        folder_years = folder_years & target_year_filter
    if not folder_years:
        return
    region_name = detect_region_name(package_dir)
    reference_ymd = f'{min(folder_years)}0101'
    zone_files = sorted((path for path in (package_dir / '1. 존체계').glob('*.xlsx') if not path.name.startswith('~$')))
    zone_map: dict[int, AreaInfo] = {}
    if zone_files:
        zone_map = read_zone_map_from_xlsx(zone_files[0], region_name, mapper, reference_ymd)
    validate_zone_map(zone_map, package_dir)
    for source_file in select_source_files(package_dir, folder_years, format_filter):
        fmt = detect_file_format(source_file)
        if fmt not in {'XLSX', 'XLSB'}:
            yield (None, LoadStats(unsupported_files=1))
            continue
        yield (None, LoadStats(source_files=1))
        LOGGER.info(f'원천 파일 처리 시작: {source_file}')
        sheets = target_sheet_names(source_file, folder_years)
        if not sheets:
            LOGGER.info(f'대상연도 시트를 찾지 못해 건너뜁니다: {source_file}')
            continue
        parser = parse_xlsx_records if fmt == 'XLSX' else parse_xlsb_records
        for sheet_name in sheets:
            stdr_yr = normalize_year(sheet_name)
            if stdr_yr is None:
                continue
            LOGGER.info(f'시트 처리 시작: {source_file.name} / {sheet_name}')
            for record, row_stats in parser(source_file, sheet_name, stdr_yr, region_name, zone_map, max_source_rows):
                yield (record, row_stats)

def process_data(input_dir: Path, mapping_csv: Path, table_name: str, output, batch_size: int, dry_run: bool, truncate: bool, format_filter: str, target_years: set[str] | None, max_source_rows: int | None) -> LoadStats:
    mapper = AdminDongMapper.from_csv(mapping_csv, include_retired=True)
    packages = discover_packages(input_dir)
    stats = LoadStats()
    batch: list[dict[str, object]] = []
    channel = None if output is None else output.channel()
    try:
        if channel is not None and truncate:
            LOGGER.info(f'테이블 비우기 시작: {table_name}')
            LOGGER.info(f'테이블 비우기 완료: {table_name}')
        for package_dir in packages:
            LOGGER.info(f'패키지 처리 시작: {package_dir}')
            for record, row_stats in iter_package_records(package_dir, mapper, format_filter=format_filter, target_year_filter=target_years, max_source_rows=max_source_rows):
                add_stats(stats, row_stats)
                if record is None:
                    continue
                if dry_run:
                    stats.insert_rows += 1
                    continue
                batch.append(record)
                if len(batch) >= batch_size:
                    stats.insert_rows += flush_batch(channel, table_name, batch)
                    LOGGER.info(f'배치 적재 완료: 누적 {stats.insert_rows:,}행')
                    batch.clear()
        if not dry_run and batch:
            stats.insert_rows += flush_batch(channel, table_name, batch)
            LOGGER.info(f'마지막 배치 적재 완료: 누적 {stats.insert_rows:,}행')
    except Exception:
        if output is not None and (not output.closed):
            pass
        LOGGER.exception('적재 중 오류가 발생하여 트랜잭션을 롤백했습니다.')
        raise
    finally:
        if channel is not None:
            channel.close()
    return stats
