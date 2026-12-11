from __future__ import annotations
import argparse
import csv
import os
import re
import sys
from collections import Counter, defaultdict
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from pathlib import Path
from pyproj import Transformer
try:
    import pyogrio
    from pyogrio.raw import read as read_raw
except ImportError as exc:
    raise RuntimeError('pyogrio 패키지가 필요합니다. uv 환경에 pyogrio를 설치한 뒤 다시 실행하세요.') from exc
PROJECT_ROOT = Path(__file__).resolve().parents[1]
SRC_DIR = PROJECT_ROOT / 'src'
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))
from cb.customLogger import get_logger
from cb.current_db_admin_mapping import load_grid_admin_names
DEFAULT_INPUT_SHP = Path('data/생활인구 데이터/CB_50CELL_SHP/CB_50CELL_SHP.shp')
DEFAULT_TABLE_NAME = 'public.tn_adstr_dong_grid_stat'
DEFAULT_ADMIN_MAPPING_CSV = Path('행정동코드_법정동코드 매핑(말소코드포함).csv')
DEFAULT_CHUNK_SIZE = 50000
DEFAULT_BATCH_SIZE = 5000
DEFAULT_SOURCE_SRID = 5179
TARGET_SRID = 5179
WGS84_SRID = 4326
LOGGER = get_logger(Path(__file__).stem, use_file=False)
DATA_COLUMNS = ['src_adstr_dong_cd', 'adstr_dong_cd', 'adstr_dong_nm', 'grid_id', 'utm_k_x', 'utm_k_y', 'lon', 'lat', 'geom_wkb']
INSERT_COLUMNS = ['src_adstr_dong_cd', 'adstr_dong_cd', 'adstr_dong_nm', 'grid_id', 'utm_k_x', 'utm_k_y', 'lon', 'lat', 'geom']

@dataclass
class LoadStats:
    source_rows: int = 0
    insert_rows: int = 0
    skipped_rows: int = 0
    missing_region_mapping_rows: int = 0
    latest_region_mapping_rows: int = 0
    invalid_code_rows: int = 0
    invalid_numeric_rows: int = 0
    invalid_geometry_rows: int = 0

def blank_to_none(value: object) -> str | None:
    normalized = str(value or '').strip()
    if not normalized or normalized.lower() in {'nan', 'none', 'null'}:
        return None
    return normalized

def normalize_digits(value: object) -> str:
    return re.sub('\\D', '', str(value or ''))

def normalize_admin_code(value: object) -> str | None:
    normalized = normalize_digits(value)
    if len(normalized) == 8:
        return f'{normalized}00'
    if len(normalized) == 10:
        return normalized
    return None

def parse_decimal(value: object) -> Decimal | None:
    normalized = blank_to_none(value)
    if normalized is None:
        return None
    try:
        return Decimal(normalized.replace(',', ''))
    except (InvalidOperation, AttributeError):
        return None

@dataclass(frozen=True)
class RegionMapping:
    ctpv_cd: str
    sigun_cd: str | None
    sgg_cd: str | None
    ctpv_nm: str
    sigun_nm: str | None
    sgg_nm: str | None
    emd_nm: str | None
    mapped_admin_code: str

def split_sigun_sgg_name(ctpv_nm: str, raw_sgg_nm: str | None) -> tuple[str | None, str | None]:
    sgg_nm = blank_to_none(raw_sgg_nm)
    if sgg_nm is None or ctpv_nm == '세종특별자치시':
        return (None, None)
    if ctpv_nm.endswith('광역시') or ctpv_nm == '서울특별시':
        return (sgg_nm, sgg_nm)
    match = re.match('^(.+시)\\s+(.+구)$', sgg_nm)
    if match:
        return (match.group(1), sgg_nm)
    match = re.match('^(.+시)(.+구)$', sgg_nm)
    if match:
        return (match.group(1), sgg_nm)
    return (sgg_nm, sgg_nm)

def derive_sigun_sgg_codes(admin_code: str, sigun_nm: str | None, sgg_nm: str | None) -> tuple[str | None, str | None]:
    if admin_code.startswith('36') and (not sigun_nm) and (not sgg_nm):
        return (None, None)
    if sigun_nm and sgg_nm and (sigun_nm != sgg_nm):
        return (f'{admin_code[:4]}0', admin_code[:5])
    if sigun_nm:
        return (admin_code[:5], admin_code[:5])
    if sgg_nm:
        return (None, admin_code[:5])
    return (None, None)

def load_region_mappings(mapping_csv_path: Path) -> dict[str, RegionMapping]:
    rows_by_admin_code: dict[str, list[dict[str, str]]] = defaultdict(list)
    with mapping_csv_path.open('r', encoding='utf-8-sig', newline='') as source:
        reader = csv.DictReader(source)
        for row in reader:
            admin_code = normalize_digits(row.get('행정동코드'))
            legal_code = normalize_digits(row.get('법정동코드'))
            ctpv_nm = blank_to_none(row.get('시도명'))
            if len(admin_code) != 10 or len(legal_code) != 10 or ctpv_nm is None:
                continue
            rows_by_admin_code[admin_code].append({'admin_code': admin_code, 'legal_code': legal_code, 'ctpv_nm': ctpv_nm, 'sgg_nm': blank_to_none(row.get('시군구명')) or '', 'emd_nm': blank_to_none(row.get('읍면동명')) or blank_to_none(row.get('동리명')) or '', 'locality_nm': blank_to_none(row.get('동리명')) or blank_to_none(row.get('읍면동명')) or '', 'created_ymd': normalize_digits(row.get('생성일자')), 'retired_ymd': normalize_digits(row.get('말소일자'))})
    active_codes = {admin_code for admin_code, rows in rows_by_admin_code.items() if any((not row['retired_ymd'] for row in rows))}
    active_codes_by_legal: dict[str, set[str]] = defaultdict(set)
    active_codes_by_locality: dict[tuple[str, str, str], set[str]] = defaultdict(set)
    for admin_code in active_codes:
        for row in rows_by_admin_code[admin_code]:
            if not row['retired_ymd']:
                active_codes_by_legal[row['legal_code']].add(admin_code)
                locality_key = (row['ctpv_nm'], row['sgg_nm'], row['locality_nm'])
                active_codes_by_locality[locality_key].add(admin_code)
    result: dict[str, RegionMapping] = {}
    for source_admin_code, source_rows in rows_by_admin_code.items():
        mapped_admin_code = source_admin_code
        if source_admin_code not in active_codes:
            candidate_counts: Counter[str] = Counter()
            for legal_code in {row['legal_code'] for row in source_rows}:
                candidate_counts.update(active_codes_by_legal.get(legal_code, set()))
            for row in source_rows:
                locality_key = (row['ctpv_nm'], row['sgg_nm'], row['locality_nm'])
                candidate_counts.update(active_codes_by_locality.get(locality_key, set()))
            if candidate_counts:
                mapped_admin_code = min(candidate_counts, key=lambda code: (-candidate_counts[code], code))
        mapped_rows = rows_by_admin_code[mapped_admin_code]
        representative = max(mapped_rows, key=lambda row: (not bool(row['retired_ymd']), row['created_ymd'], row['legal_code'] == mapped_admin_code))
        ctpv_nm = representative['ctpv_nm']
        sigun_nm, sgg_nm = split_sigun_sgg_name(ctpv_nm, representative['sgg_nm'])
        sigun_cd, sgg_cd = derive_sigun_sgg_codes(mapped_admin_code, sigun_nm, sgg_nm)
        result[source_admin_code] = RegionMapping(ctpv_cd=mapped_admin_code[:2], sigun_cd=sigun_cd, sgg_cd=sgg_cd, ctpv_nm=ctpv_nm, sigun_nm=sigun_nm, sgg_nm=sgg_nm, emd_nm=blank_to_none(representative['emd_nm']), mapped_admin_code=mapped_admin_code)
    return result

def resolve_admin_name(code: str, source_name: object, region_mappings: dict[str, RegionMapping], approved_names: dict[str, str | None] | None=None) -> str | None:
    if approved_names is not None and code in approved_names:
        return approved_names[code]
    region = region_mappings.get(code)
    return blank_to_none(source_name) or (region.emd_nm if region else None)

def get_feature_count(shp_path: Path) -> int:
    info = pyogrio.read_info(shp_path, encoding='UTF-8')
    feature_count = info.get('features')
    if feature_count is None:
        feature_count = info.get('feature_count')
    if feature_count is None:
        raise RuntimeError(f'feature 수를 확인할 수 없습니다: {shp_path}')
    return int(feature_count)

def iter_chunks(shp_path: Path, chunk_size: int, source_srid: int):
    feature_count = get_feature_count(shp_path)
    for offset in range(0, feature_count, chunk_size):
        meta, _fids, geometries, data = read_raw(shp_path, skip_features=offset, max_features=chunk_size, encoding='UTF-8', force_2d=True)
        crs = str(meta.get('crs') or '').upper()
        if crs and crs != f'EPSG:{source_srid}':
            LOGGER.info(f'원천 좌표계를 EPSG:{source_srid}로 처리합니다: {crs}')
        fields = [str(field) for field in meta['fields']]
        row_count = len(geometries)
        rows = [{field: data[column_idx][row_idx] for column_idx, field in enumerate(fields)} for row_idx in range(row_count)]
        yield (offset, rows, list(geometries))

def transform_row(row: dict[str, object], geom_wkb: bytes | None, *, region_mappings: dict[str, RegionMapping], coord_transformer: Transformer, approved_names: dict[str, str | None] | None=None) -> tuple[dict[str, object] | None, LoadStats]:
    stats = LoadStats(source_rows=1)
    sou_adm_rgn_cd = normalize_admin_code(row.get('ADMDONG_CD'))
    if sou_adm_rgn_cd is None or not sou_adm_rgn_cd.endswith('00'):
        stats.skipped_rows = 1
        stats.invalid_code_rows = 1
        return (None, stats)
    grid_id = blank_to_none(row.get('ID'))
    utmk_xcrd = parse_decimal(row.get('UTM_X'))
    utmk_ycrd = parse_decimal(row.get('UTM_Y'))
    if grid_id is None or not geom_wkb:
        stats.skipped_rows = 1
        stats.invalid_geometry_rows = int(not geom_wkb)
        return (None, stats)
    if utmk_xcrd is None or utmk_ycrd is None:
        stats.skipped_rows = 1
        stats.invalid_numeric_rows = 1
        return (None, stats)
    lot_float, lat_float = coord_transformer.transform(float(utmk_xcrd), float(utmk_ycrd))
    region = region_mappings.get(sou_adm_rgn_cd)
    if region is None:
        stats.missing_region_mapping_rows = 1
    elif region.mapped_admin_code != sou_adm_rgn_cd:
        stats.latest_region_mapping_rows = 1
    return ({'src_adstr_dong_cd': sou_adm_rgn_cd[:8], 'adstr_dong_cd': sou_adm_rgn_cd, 'adstr_dong_nm': resolve_admin_name(sou_adm_rgn_cd, row.get('ADMDONG_NM'), region_mappings, approved_names), 'grid_id': grid_id, 'utm_k_x': utmk_xcrd, 'utm_k_y': utmk_ycrd, 'lon': round(lot_float, 8), 'lat': round(lat_float, 8), 'geom_wkb': geom_wkb.hex()}, stats)

def flush_batch(channel, table_name: str, batch: list[dict[str, object]], source_srid: int) -> int:
    count = channel.write_rows(table_name, INSERT_COLUMNS, batch, source_srid=source_srid)
    return count

def add_stats(target: LoadStats, source: LoadStats) -> None:
    target.source_rows += source.source_rows
    target.skipped_rows += source.skipped_rows
    target.missing_region_mapping_rows += source.missing_region_mapping_rows
    target.latest_region_mapping_rows += source.latest_region_mapping_rows
    target.invalid_code_rows += source.invalid_code_rows
    target.invalid_numeric_rows += source.invalid_numeric_rows
    target.invalid_geometry_rows += source.invalid_geometry_rows

def process_data(input_shp: Path, admin_mapping_csv: Path, table_name: str, output, chunk_size: int, batch_size: int, source_srid: int, dry_run: bool, truncate: bool, max_rows: int | None) -> LoadStats:
    stats = LoadStats()
    region_mappings = load_region_mappings(admin_mapping_csv)
    approved_names = load_grid_admin_names()
    feature_count = get_feature_count(input_shp)
    coord_transformer = Transformer.from_crs(source_srid, WGS84_SRID, always_xy=True)
    LOGGER.info(f'입력 SHP: {input_shp}')
    LOGGER.info(f'원천 좌표계: EPSG:{source_srid}')
    LOGGER.info(f'원천 feature 수: {feature_count:,}')
    LOGGER.info(f'행정구역 매핑 수: {len(region_mappings):,}')
    batch: list[dict[str, object]] = []
    channel = None if output is None else output.channel()
    try:
        if truncate and channel is not None:
            LOGGER.info(f'테이블 비우기 시작: {table_name}')
            LOGGER.info(f'테이블 비우기 완료: {table_name}')
        processed_rows = 0
        for offset, rows, geometries in iter_chunks(input_shp, chunk_size, source_srid):
            LOGGER.info(f'청크 처리 시작: offset={offset:,}, rows={len(rows):,}')
            for row, geom_wkb in zip(rows, geometries, strict=True):
                if max_rows is not None and processed_rows >= max_rows:
                    break
                processed_rows += 1
                transformed, row_stats = transform_row(row, geom_wkb, region_mappings=region_mappings, approved_names=approved_names, coord_transformer=coord_transformer)
                add_stats(stats, row_stats)
                if transformed is None:
                    continue
                if dry_run:
                    stats.insert_rows += 1
                    continue
                batch.append(transformed)
                if len(batch) >= batch_size:
                    stats.insert_rows += flush_batch(channel, table_name, batch, source_srid)
                    LOGGER.info(f'적재 진행: {stats.insert_rows:,}행')
                    batch.clear()
            if max_rows is not None and processed_rows >= max_rows:
                break
        if not dry_run and batch:
            stats.insert_rows += flush_batch(channel, table_name, batch, source_srid)
            LOGGER.info(f'마지막 배치 적재 완료: {stats.insert_rows:,}행')
    except Exception:
        if output is not None and (not output.closed):
            pass
        LOGGER.exception('적재 중 오류가 발생하여 트랜잭션을 롤백했습니다.')
        raise
    finally:
        if channel is not None:
            channel.close()
    return stats
