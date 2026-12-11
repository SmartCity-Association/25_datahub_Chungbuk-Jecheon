from __future__ import annotations
import argparse
import os
import sys
from collections import defaultdict
from dataclasses import dataclass
from decimal import Decimal
from pathlib import Path
from typing import Any
PROJECT_ROOT = Path(__file__).resolve().parents[1]
SRC_DIR = PROJECT_ROOT / 'src'
DB_INSERT_DIR = PROJECT_ROOT / 'transformers'
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))
if str(DB_INSERT_DIR) not in sys.path:
    sys.path.insert(0, str(DB_INSERT_DIR))
import transformers.tn_prps_od_stat as prps_od
from cb.admin_dong_mapping import AdminDongMapper
from cb.customLogger import get_logger
DEFAULT_INPUT_DIR = Path('output/목적별 OD')
DEFAULT_MAPPING_CSV = Path('행정동코드_법정동코드 매핑(말소코드포함).csv')
DEFAULT_SGG_TABLE_NAME = 'public.tn_prps_od_sgg_stat'
DEFAULT_CB_DTL_TABLE_NAME = 'public.tn_prps_od_cb_dtl_stat'
DEFAULT_BATCH_SIZE = 10000
CHUNGBUK_CTPV_NM = '충청북도'
REPRESENTATIVE_REGION_NM = '대전세종충청권'
LOGGER = get_logger(Path(__file__).stem, use_file=False)
METROPOLITAN_CTPV_NAMES = {'서울특별시', '부산광역시', '대구광역시', '인천광역시', '광주광역시', '대전광역시', '울산광역시', '세종특별자치시'}
SGG_INSERT_COLUMNS = ['stdr_yr', 'rgn_nm', 'dptr_ctpv_cd', 'dptr_ctpv_nm', 'dptr_sg_cd', 'dptr_sg_nm', 'dptr_sgg_cd', 'dptr_sgg_nm', 'arvl_ctpv_cd', 'arvl_ctpv_nm', 'arvl_sg_cd', 'arvl_sg_nm', 'arvl_sgg_cd', 'arvl_sgg_nm', 'prps_nm', 'trvl_qty', 'src_file_fmt']
CB_DTL_INSERT_COLUMNS = ['stdr_yr', 'rgn_nm', 'cb_od_se_nm', 'dptr_ctpv_cd', 'dptr_ctpv_nm', 'dptr_sg_cd', 'dptr_sg_nm', 'dptr_sgg_cd', 'dptr_sgg_nm', 'dptr_adstr_dong_cd', 'dptr_adstr_dong_nm', 'arvl_ctpv_cd', 'arvl_ctpv_nm', 'arvl_sg_cd', 'arvl_sg_nm', 'arvl_sgg_cd', 'arvl_sgg_nm', 'arvl_adstr_dong_cd', 'arvl_adstr_dong_nm', 'prps_nm', 'trvl_qty', 'src_file_fmt']

@dataclass
class LoadStats:
    source_files: int = 0
    source_rows: int = 0
    skipped_rows: int = 0
    invalid_zone_rows: int = 0
    short_row_rows: int = 0
    missing_zone_rows: int = 0
    invalid_numeric_values: int = 0
    unsupported_files: int = 0
    sgg_rows: int = 0
    cb_detail_rows: int = 0
    cb_internal_rows: int = 0
    cb_outflow_rows: int = 0
    cb_inflow_rows: int = 0

def add_stats(target: LoadStats, source: prps_od.LoadStats) -> None:
    target.source_files += source.source_files
    target.source_rows += source.source_rows
    target.skipped_rows += source.skipped_rows
    target.invalid_zone_rows += source.invalid_zone_rows
    target.short_row_rows += source.short_row_rows
    target.missing_zone_rows += source.missing_zone_rows
    target.invalid_numeric_values += source.invalid_numeric_values
    target.unsupported_files += source.unsupported_files

def is_chungbuk(record: dict[str, Any], prefix: str) -> bool:
    return record.get(f'{prefix}_ctpv_nm') == CHUNGBUK_CTPV_NM or record.get(f'{prefix}_ctpv_cd') == '43'

def classify_chungbuk_od(record: dict[str, Any]) -> str | None:
    dptr_cb = is_chungbuk(record, 'dptr')
    arvl_cb = is_chungbuk(record, 'arvl')
    if dptr_cb and arvl_cb:
        return '충북내부'
    if dptr_cb:
        return '충북유출'
    if arvl_cb:
        return '충북유입'
    return None

def sgg_group_area(record: dict[str, Any], prefix: str) -> tuple[Any, ...]:
    ctpv_cd = record.get(f'{prefix}_ctpv_cd')
    ctpv_nm = record.get(f'{prefix}_ctpv_nm')
    sg_cd = record.get(f'{prefix}_sg_cd')
    sg_nm = record.get(f'{prefix}_sg_nm')
    sgg_cd = record.get(f'{prefix}_sgg_cd')
    sgg_nm = record.get(f'{prefix}_sgg_nm')
    return (ctpv_cd, ctpv_nm, sg_cd, sg_nm, sgg_cd, sgg_nm)

def build_raw_sgg_name(ctpv_nm: str | None, sg_nm: str | None, sgg_nm: str | None) -> str | None:
    if not ctpv_nm:
        return sgg_nm
    if ctpv_nm == '세종특별자치시':
        return sgg_nm
    if sg_nm and sgg_nm and (sg_nm != sgg_nm):
        return f'{sg_nm} {sgg_nm}'
    return sgg_nm or sg_nm

def should_rebuild_area(record: dict[str, Any], prefix: str) -> bool:
    ctpv_nm = record.get(f'{prefix}_ctpv_nm')
    adstr_dong_nm = record.get(f'{prefix}_adstr_dong_nm')
    return bool(ctpv_nm and (not record.get(f'{prefix}_ctpv_cd') or (record.get(f'{prefix}_sg_nm') and (not record.get(f'{prefix}_sg_cd'))) or (record.get(f'{prefix}_sgg_nm') and (not record.get(f'{prefix}_sgg_cd'))) or (adstr_dong_nm and (not record.get(f'{prefix}_adstr_dong_cd')))))

def rebuild_area(record: dict[str, Any], prefix: str, mapper: AdminDongMapper) -> None:
    if not should_rebuild_area(record, prefix):
        return
    raw_sgg_nm = build_raw_sgg_name(record.get(f'{prefix}_ctpv_nm'), record.get(f'{prefix}_sg_nm'), record.get(f'{prefix}_sgg_nm'))
    reference_ymd = f"{record.get('stdr_yr')}0101" if record.get('stdr_yr') else None
    info = prps_od.build_area_info(0, record.get(f'{prefix}_ctpv_nm'), raw_sgg_nm, record.get(f'{prefix}_adstr_dong_nm'), mapper, admin_code=record.get(f'{prefix}_adstr_dong_cd') or record.get(f'{prefix}_sgg_cd'), reference_ymd=reference_ymd)
    record[f'{prefix}_ctpv_cd'] = record.get(f'{prefix}_ctpv_cd') or info.ctpv_cd
    record[f'{prefix}_ctpv_nm'] = record.get(f'{prefix}_ctpv_nm') or info.ctpv_nm
    record[f'{prefix}_sg_cd'] = record.get(f'{prefix}_sg_cd') or info.sg_cd
    record[f'{prefix}_sg_nm'] = record.get(f'{prefix}_sg_nm') or info.sg_nm
    record[f'{prefix}_sgg_cd'] = record.get(f'{prefix}_sgg_cd') or info.sgg_cd
    record[f'{prefix}_sgg_nm'] = record.get(f'{prefix}_sgg_nm') or info.sgg_nm
    record[f'{prefix}_adstr_dong_cd'] = record.get(f'{prefix}_adstr_dong_cd') or info.adstr_dong_cd
    record[f'{prefix}_adstr_dong_nm'] = record.get(f'{prefix}_adstr_dong_nm') or info.adstr_dong_nm

def rebuild_record_areas(record: dict[str, Any], mapper: AdminDongMapper) -> dict[str, Any]:
    rebuilt = record.copy()
    rebuild_area(rebuilt, 'dptr', mapper)
    rebuild_area(rebuilt, 'arvl', mapper)
    return rebuilt

def sgg_group_name(record: dict[str, Any], prefix: str) -> tuple[Any, ...]:
    return (record.get(f'{prefix}_ctpv_nm') or record.get(f'{prefix}_ctpv_cd'), record.get(f'{prefix}_sg_nm') or '', record.get(f'{prefix}_sgg_nm') or record.get(f'{prefix}_sg_cd') or record.get(f'{prefix}_ctpv_cd'))

def sgg_group_key(record: dict[str, Any]) -> tuple[Any, ...]:
    return (record.get('stdr_yr'), sgg_group_name(record, 'dptr'), sgg_group_name(record, 'arvl'), record.get('prps_nm') or '총목적')

def add_sgg_aggregate(target: dict[tuple[Any, ...], dict[str, Any]], record: dict[str, Any]) -> None:
    key = sgg_group_key(record)
    if key not in target:
        dptr = sgg_group_area(record, 'dptr')
        arvl = sgg_group_area(record, 'arvl')
        target[key] = {'stdr_yr': record.get('stdr_yr'), 'rgn_nm': REPRESENTATIVE_REGION_NM, 'dptr_ctpv_cd': dptr[0], 'dptr_ctpv_nm': dptr[1], 'dptr_sg_cd': dptr[2], 'dptr_sg_nm': dptr[3], 'dptr_sgg_cd': dptr[4], 'dptr_sgg_nm': dptr[5], 'arvl_ctpv_cd': arvl[0], 'arvl_ctpv_nm': arvl[1], 'arvl_sg_cd': arvl[2], 'arvl_sg_nm': arvl[3], 'arvl_sgg_cd': arvl[4], 'arvl_sgg_nm': arvl[5], 'prps_nm': record.get('prps_nm') or '총목적', 'trvl_qty': Decimal('0'), 'src_file_fmt': record.get('src_file_fmt')}
    aggregate = target[key]
    trvl_qty = record.get('trvl_qty')
    if trvl_qty is not None:
        aggregate['trvl_qty'] += trvl_qty
    if aggregate['src_file_fmt'] != record.get('src_file_fmt'):
        aggregate['src_file_fmt'] = 'MIXED'

def make_cb_detail_record(record: dict[str, Any], cb_od_se_nm: str) -> dict[str, Any]:
    dptr = sgg_group_area(record, 'dptr')
    arvl = sgg_group_area(record, 'arvl')
    return {'stdr_yr': record.get('stdr_yr'), 'rgn_nm': REPRESENTATIVE_REGION_NM, 'cb_od_se_nm': cb_od_se_nm, 'dptr_ctpv_cd': dptr[0], 'dptr_ctpv_nm': dptr[1], 'dptr_sg_cd': dptr[2], 'dptr_sg_nm': dptr[3], 'dptr_sgg_cd': dptr[4], 'dptr_sgg_nm': dptr[5], 'dptr_adstr_dong_cd': record.get('dptr_adstr_dong_cd'), 'dptr_adstr_dong_nm': record.get('dptr_adstr_dong_nm'), 'arvl_ctpv_cd': arvl[0], 'arvl_ctpv_nm': arvl[1], 'arvl_sg_cd': arvl[2], 'arvl_sg_nm': arvl[3], 'arvl_sgg_cd': arvl[4], 'arvl_sgg_nm': arvl[5], 'arvl_adstr_dong_cd': record.get('arvl_adstr_dong_cd'), 'arvl_adstr_dong_nm': record.get('arvl_adstr_dong_nm'), 'prps_nm': record.get('prps_nm') or '총목적', 'trvl_qty': record.get('trvl_qty'), 'src_file_fmt': record.get('src_file_fmt')}

def flush_batch(channel, table_name: str, columns: list[str], batch: list[dict[str, Any]]) -> int:
    count = channel.write_rows(table_name, columns, batch, source_srid=None)
    batch.clear()
    return count

def representative_packages(input_dir: Path) -> list[Path]:
    return [package for package in prps_od.discover_packages(input_dir) if prps_od.detect_region_name(package) == REPRESENTATIVE_REGION_NM]

def process_data(*, input_dir: Path, mapping_csv: Path, sgg_table_name: str, cb_detail_table_name: str, output, batch_size: int, dry_run: bool, truncate: bool, target_years: set[str] | None, max_source_rows: int | None,region_baseline=None) -> LoadStats:
    mapper = AdminDongMapper.from_csv(mapping_csv, include_retired=True)
    stats = LoadStats()
    sgg_aggregates: dict[tuple[Any, ...], dict[str, Any]] = {}
    cb_batch: list[dict[str, Any]] = []
    channel = None if output is None else output.channel()
    try:
        if channel is not None and truncate:
            LOGGER.info(f'테이블 비우기 시작: {sgg_table_name}, {cb_detail_table_name}')
            LOGGER.info('테이블 비우기 완료')
        packages = representative_packages(input_dir)
        LOGGER.info(f'대전세종충청권 패키지 {len(packages):,}개를 처리합니다.')
        for package_dir in packages:
            LOGGER.info(f'패키지 처리 시작: {package_dir}')
            checkpoint = {'unit_offsets': {}, 'completed_units': []}
            for record, row_stats, _position in prps_od.iter_package_records(package_dir, mapper, format_filter='all', target_year_filter=target_years, max_source_rows=max_source_rows, checkpoint=checkpoint, resume=False,region_baseline=region_baseline):
                add_stats(stats, row_stats)
                if record is None:
                    continue
                if region_baseline is None:
                    record = rebuild_record_areas(record, mapper)
                add_sgg_aggregate(sgg_aggregates, record)
                cb_od_se_nm = classify_chungbuk_od(record)
                if cb_od_se_nm is None:
                    continue
                stats.cb_detail_rows += 1
                if cb_od_se_nm == '충북내부':
                    stats.cb_internal_rows += 1
                elif cb_od_se_nm == '충북유출':
                    stats.cb_outflow_rows += 1
                elif cb_od_se_nm == '충북유입':
                    stats.cb_inflow_rows += 1
                if dry_run:
                    continue
                cb_batch.append(make_cb_detail_record(record, cb_od_se_nm))
                if len(cb_batch) >= batch_size:
                    stats.cb_detail_rows += 0
                    flush_batch(channel, cb_detail_table_name, CB_DTL_INSERT_COLUMNS, cb_batch)
                    LOGGER.info(f'충북 상세 배치 적재 완료: 누적 {stats.cb_detail_rows:,}행')
        stats.sgg_rows = len(sgg_aggregates)
        if not dry_run:
            flush_batch(channel, cb_detail_table_name, CB_DTL_INSERT_COLUMNS, cb_batch)
            LOGGER.info(f'충북 상세 적재 완료: {stats.cb_detail_rows:,}행')
            sgg_rows = list(sgg_aggregates.values())
            for idx in range(0, len(sgg_rows), batch_size):
                batch = sgg_rows[idx:idx + batch_size]
                flush_batch(channel, sgg_table_name, SGG_INSERT_COLUMNS, batch)
                LOGGER.info(f'시군구 집계 배치 적재 완료: 누적 {min(idx + batch_size, len(sgg_rows)):,}행')
    except Exception:
        if output is not None and (not output.closed):
            pass
        LOGGER.exception('적재 중 오류가 발생하여 트랜잭션을 롤백했습니다.')
        raise
    finally:
        if channel is not None:
            channel.close()
    return stats
