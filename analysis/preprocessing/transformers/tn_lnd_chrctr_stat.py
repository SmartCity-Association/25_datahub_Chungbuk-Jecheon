from __future__ import annotations
import argparse
import os
import re
import sys
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Any
import pandas as pd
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
DEFAULT_INPUT_DIR = Path('output/토지특성정보')
DEFAULT_TABLE_NAME = 'public.tn_lnd_chrctr_stat'
DEFAULT_CHUNK_SIZE = 10000
DEFAULT_BATCH_SIZE = 2000
SOURCE_SRID = 5186
WGS84_SRID = 4326
LOGGER = get_logger(Path(__file__).stem, use_file=False)
SHP_NAME_PATTERN = re.compile('AL_D194_(?P<sgg_cd>[0-9]{5})_[0-9]{8}\\.shp$', re.IGNORECASE)
DATA_COLUMNS = ['sgg_cd', 'sgg_nm', 'fig_id', 'pnu', 'stdg_dong_cd', 'stdg_dong_nm', 'ldgr_se_cd', 'ldgr_se_nm', 'lotno', 'lotno_lndcgr_sign', 'stdr_yr', 'stdr_mm', 'lndcgr_cd', 'lndcgr_nm', 'lnd_area', 'use_rgn_cd_1', 'use_rgn_nm_1', 'use_rgn_cd_2', 'use_rgn_nm_2', 'lnd_use_stts_cd', 'lnd_use_stts_nm', 'tpgrph_hght_cd', 'tpgrph_hght_nm', 'tpgrph_frm_cd', 'tpgrph_frm_nm', 'road_side_cd', 'road_side_nm', 'pblnd_prc', 'data_stdr_pnt_raw', 'data_stdr_dt', 'geom_5186_wkb']
INSERT_COLUMNS = ['sgg_cd', 'sgg_nm', 'fig_id', 'pnu', 'stdg_dong_cd', 'stdg_dong_nm', 'ldgr_se_cd', 'ldgr_se_nm', 'lotno', 'lotno_lndcgr_sign', 'stdr_yr', 'stdr_mm', 'lndcgr_cd', 'lndcgr_nm', 'lnd_area', 'use_rgn_cd_1', 'use_rgn_nm_1', 'use_rgn_cd_2', 'use_rgn_nm_2', 'lnd_use_stts_cd', 'lnd_use_stts_nm', 'tpgrph_hght_cd', 'tpgrph_hght_nm', 'tpgrph_frm_cd', 'tpgrph_frm_nm', 'road_side_cd', 'road_side_nm', 'pblnd_prc', 'data_stdr_pnt_raw', 'data_stdr_dt', 'lon', 'lat', 'geom_5186', 'geom_4326']

@dataclass
class LoadStats:
    source_rows: int = 0
    insert_rows: int = 0
    skipped_rows: int = 0
    invalid_required_rows: int = 0
    invalid_numeric_values: int = 0
    invalid_datetime_values: int = 0
    invalid_geometry_rows: int = 0

def blank_to_none(value: Any) -> str | None:
    if value is None or pd.isna(value):
        return None
    normalized = str(value).strip()
    if not normalized or normalized.lower() in {'nan', 'none', 'null', '<na>'}:
        return None
    return normalized

def normalize_code(value: Any, *, width: int | None=None) -> str | None:
    normalized = blank_to_none(value)
    if normalized is None:
        return None
    if re.fullmatch('[0-9]+\\.0+', normalized):
        normalized = normalized.split('.', 1)[0]
    normalized = normalized.replace(' ', '')
    if width is not None and normalized.isdigit():
        normalized = normalized.zfill(width)
    return normalized

def to_decimal(value: Any) -> tuple[Decimal | None, int]:
    normalized = blank_to_none(value)
    if normalized is None:
        return (None, 0)
    try:
        return (Decimal(normalized.replace(',', '')), 0)
    except (InvalidOperation, AttributeError):
        return (None, 1)

def parse_datetime(value: Any) -> tuple[str | None, object | None, int]:
    raw = blank_to_none(value)
    if raw is None:
        return (None, None, 0)
    parsed = pd.to_datetime(raw, errors='coerce')
    if pd.isna(parsed):
        return (raw, None, 1)
    return (raw, parsed.to_pydatetime(), 0)

def parse_sgg_info(shp_path: Path) -> tuple[str, str]:
    match = SHP_NAME_PATTERN.match(shp_path.name)
    if not match:
        raise RuntimeError(f'SHP 파일명에서 시군구코드를 확인할 수 없습니다: {shp_path.name}')
    sgg_cd = match.group('sgg_cd')
    sgg_nm = shp_path.parent.name.rsplit('_', 1)[0]
    return (sgg_cd, sgg_nm)

def discover_shp_files(input_dir: Path) -> list[Path]:
    if not input_dir.exists():
        raise FileNotFoundError(f'입력 경로를 찾을 수 없습니다: {input_dir}')
    shp_files = sorted((path for path in input_dir.glob('*_20260520/AL_D194_*_20260520.shp') if path.is_file()))
    if not shp_files:
        raise FileNotFoundError(f'토지특성정보 SHP 파일을 찾을 수 없습니다: {input_dir}')
    return shp_files

def get_feature_count(shp_path: Path) -> int:
    info = pyogrio.read_info(shp_path, encoding='cp949')
    feature_count = info.get('features')
    if feature_count is None:
        feature_count = info.get('feature_count')
    if feature_count is None:
        raise RuntimeError(f'feature 수를 확인할 수 없습니다: {shp_path}')
    return int(feature_count)

def validate_required(row: dict[str, object]) -> bool:
    pnu = row.get('pnu')
    stdg_dong_cd = row.get('stdg_dong_cd')
    sgg_cd = row.get('sgg_cd')
    if not all([pnu, stdg_dong_cd, sgg_cd]):
        return False
    return bool(re.fullmatch('[0-9]{19}', str(pnu))) and bool(re.fullmatch('[0-9]{10}', str(stdg_dong_cd))) and bool(re.fullmatch('[0-9]{5}', str(sgg_cd)))

def transform_chunk(rows: list[dict[str, object]], geometries: list[bytes | None], sgg_cd: str, sgg_nm: str) -> tuple[list[dict[str, object]], LoadStats]:
    stats = LoadStats(source_rows=len(rows))
    if not rows:
        return ([], stats)
    records: list[dict[str, object]] = []
    for row, geom_5186 in zip(rows, geometries, strict=True):
        if not geom_5186:
            stats.skipped_rows += 1
            stats.invalid_geometry_rows += 1
            continue
        lnd_area, invalid_area = to_decimal(row.get('A12'))
        pblnd_prc, invalid_pblnd_prc = to_decimal(row.get('A25'))
        data_stdr_pnt_raw, data_stdr_dt, invalid_datetime = parse_datetime(row.get('A26'))
        stats.invalid_numeric_values += invalid_area + invalid_pblnd_prc
        stats.invalid_datetime_values += invalid_datetime
        transformed = {'sgg_cd': sgg_cd, 'sgg_nm': sgg_nm, 'fig_id': normalize_code(row.get('A0')), 'pnu': normalize_code(row.get('A1'), width=19), 'stdg_dong_cd': normalize_code(row.get('A2'), width=10), 'stdg_dong_nm': blank_to_none(row.get('A3')), 'ldgr_se_cd': normalize_code(row.get('A4')), 'ldgr_se_nm': blank_to_none(row.get('A5')), 'lotno': blank_to_none(row.get('A6')), 'lotno_lndcgr_sign': normalize_code(row.get('A7')), 'stdr_yr': normalize_code(row.get('A8'), width=4), 'stdr_mm': normalize_code(row.get('A9'), width=2), 'lndcgr_cd': normalize_code(row.get('A10')), 'lndcgr_nm': blank_to_none(row.get('A11')), 'lnd_area': lnd_area, 'use_rgn_cd_1': normalize_code(row.get('A13')), 'use_rgn_nm_1': blank_to_none(row.get('A14')), 'use_rgn_cd_2': normalize_code(row.get('A15')), 'use_rgn_nm_2': blank_to_none(row.get('A16')), 'lnd_use_stts_cd': normalize_code(row.get('A17')), 'lnd_use_stts_nm': blank_to_none(row.get('A18')), 'tpgrph_hght_cd': normalize_code(row.get('A19')), 'tpgrph_hght_nm': blank_to_none(row.get('A20')), 'tpgrph_frm_cd': normalize_code(row.get('A21')), 'tpgrph_frm_nm': blank_to_none(row.get('A22')), 'road_side_cd': normalize_code(row.get('A23')), 'road_side_nm': blank_to_none(row.get('A24')), 'pblnd_prc': pblnd_prc, 'data_stdr_pnt_raw': data_stdr_pnt_raw, 'data_stdr_dt': data_stdr_dt, 'geom_5186_wkb': geom_5186.hex()}
        if not validate_required(transformed):
            stats.skipped_rows += 1
            stats.invalid_required_rows += 1
            continue
        records.append(transformed)
    return (records, stats)

def add_stats(target: LoadStats, source: LoadStats) -> None:
    target.source_rows += source.source_rows
    target.skipped_rows += source.skipped_rows
    target.invalid_required_rows += source.invalid_required_rows
    target.invalid_numeric_values += source.invalid_numeric_values
    target.invalid_datetime_values += source.invalid_datetime_values
    target.invalid_geometry_rows += source.invalid_geometry_rows

def flush_batch(channel, table_name: str, batch: list[dict[str, object]]) -> int:
    count = channel.write_rows(table_name, INSERT_COLUMNS, batch, source_srid=None)
    return count

def iter_chunks(shp_path: Path, chunk_size: int):
    feature_count = get_feature_count(shp_path)
    for offset in range(0, feature_count, chunk_size):
        meta, _fids, geometries, data = read_raw(shp_path, skip_features=offset, max_features=chunk_size, encoding='cp949', force_2d=True)
        crs = str(meta.get('crs') or '').upper()
        if crs and crs != f'EPSG:{SOURCE_SRID}':
            LOGGER.info(f'원천 좌표계를 EPSG:{SOURCE_SRID}로 처리합니다: {crs}')
        fields = [str(field) for field in meta['fields']]
        row_count = len(geometries)
        rows = [{field: data[column_idx][row_idx] for column_idx, field in enumerate(fields)} for row_idx in range(row_count)]
        yield (offset, rows, list(geometries))

def process_data(shp_files: list[Path], table_name: str, output, chunk_size: int, batch_size: int, dry_run: bool, truncate: bool) -> LoadStats:
    stats = LoadStats()
    batch: list[dict[str, object]] = []
    channel = None if output is None else output.channel()
    try:
        if channel is not None and truncate:
            LOGGER.info(f'테이블 비우기 시작: {table_name}')
            LOGGER.info(f'테이블 비우기 완료: {table_name}')
        for file_no, shp_path in enumerate(shp_files, start=1):
            sgg_cd, sgg_nm = parse_sgg_info(shp_path)
            feature_count = get_feature_count(shp_path)
            LOGGER.info(f'SHP 처리 시작 ({file_no}/{len(shp_files)}): {shp_path} / {feature_count:,}건')
            file_insert_rows = 0
            for offset, rows, geometries in iter_chunks(shp_path, chunk_size):
                records, chunk_stats = transform_chunk(rows, geometries, sgg_cd, sgg_nm)
                add_stats(stats, chunk_stats)
                if dry_run:
                    stats.insert_rows += len(records)
                    file_insert_rows += len(records)
                else:
                    batch.extend(records)
                    while len(batch) >= batch_size:
                        target_batch = batch[:batch_size]
                        stats.insert_rows += flush_batch(channel, table_name, target_batch)
                        file_insert_rows += len(target_batch)
                        del batch[:batch_size]
                        LOGGER.info(f'배치 적재 완료: 누적 {stats.insert_rows:,}행')
                LOGGER.info(f'청크 처리 완료: {shp_path.name} offset={offset:,}, 원천 누적 {stats.source_rows:,}행, 적재 누적 {stats.insert_rows:,}행')
            if not dry_run and batch:
                stats.insert_rows += flush_batch(channel, table_name, batch)
                file_insert_rows += len(batch)
                batch.clear()
                LOGGER.info(f'파일 잔여 배치 적재 완료: 누적 {stats.insert_rows:,}행')
            LOGGER.info(f'SHP 처리 완료: {shp_path.name} / 적재 {file_insert_rows:,}행')
    except Exception:
        if output is not None and (not output.closed):
            pass
        LOGGER.exception('적재 중 오류가 발생하여 트랜잭션을 롤백했습니다.')
        raise
    finally:
        if channel is not None:
            channel.close()
    return stats
