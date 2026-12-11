from __future__ import annotations
import argparse
import csv
import os
import re
import sys
from collections import defaultdict
from pathlib import Path
PROJECT_ROOT = Path(__file__).resolve().parents[1]
SRC_DIR = PROJECT_ROOT / 'src'
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))
from cb.customLogger import get_logger
from transformers.tn_adstr_brth_reg_stat import LoadStats, build_legal_mapping, merge_stats, parse_int, parse_region, split_sg_sgg_name, registration_sgg_name, derive_sg_sgg_codes, build_ctpv_cd, normalize_emd_nm
DEFAULT_INPUT_DIR = Path('output/주민등록기준 사망말소')
DEFAULT_MAPPING_CSV = Path('행정동코드_법정동코드 매핑(말소코드포함).csv')
DEFAULT_TABLE_NAME = 'public.tn_adstr_dth_del_stat'
DEFAULT_BATCH_SIZE = 5000
LOGGER = get_logger(Path(__file__).stem, use_file=False)
INSERT_COLUMNS = ['adstr_dong_cd', 'ctpv_cd', 'ctpv_nm', 'sg_cd', 'sg_nm', 'sgg_cd', 'sgg_nm', 'emd_nm', 'src_emd_nm', 'stdr_yr', 'stdr_mm', 'male_dth_del_cnt', 'female_dth_del_cnt', 'dth_del_cnt']
MONTH_COLUMN_PATTERN = re.compile('^(?P<year>[0-9]{4})년(?P<month>[0-9]{2})월_(?P<item>.+)$')

def build_month_columns(header: list[str]) -> dict[tuple[str, str], dict[str, str]]:
    result: dict[tuple[str, str], dict[str, str]] = defaultdict(dict)
    for column in header[1:]:
        match = MONTH_COLUMN_PATTERN.match(column)
        if not match:
            continue
        key = (match.group('year'), match.group('month'))
        item = match.group('item')
        if item == '남자인구수':
            result[key]['male_dth_del_cnt'] = column
        elif item == '여자인구수':
            result[key]['female_dth_del_cnt'] = column
        elif item == '계':
            result[key]['dth_del_cnt'] = column
    return dict(sorted(result.items()))

def transform_file(path: Path, mapping_csv: Path) -> tuple[list[dict[str, object]], LoadStats]:
    stats = LoadStats(file_count=1)
    reference_ymd_match = re.search('([0-9]{4})', path.name)
    if not reference_ymd_match:
        raise ValueError(f'파일명에서 기준연도를 찾을 수 없습니다: {path}')
    reference_ymd = f'{reference_ymd_match.group(1)}1231'
    legal_mapping_by_admin_code = build_legal_mapping(mapping_csv, reference_ymd)
    rows: list[dict[str, object]] = []
    from etl.sources import text_stream
    with text_stream(path) as source:
        reader = csv.DictReader(source)
        if reader.fieldnames is None:
            return (rows, stats)
        month_columns = build_month_columns(reader.fieldnames)
        for source_row in reader:
            stats.source_rows += 1
            admin_code, src_ctpv_nm, src_sgg_nm, src_emd_nm = parse_region(source_row.get('행정구역'))
            if admin_code is None:
                stats.skipped_rows += 1
                stats.missing_region_rows += 1
                continue
            mapping = legal_mapping_by_admin_code.get(admin_code)
            if mapping is None:
                stats.missing_mapping_rows += 1
            elif mapping.ambiguous:
                stats.ambiguous_legal_rows += 1
            fallback_sg_nm, fallback_sgg_nm = split_sg_sgg_name(src_ctpv_nm, src_sgg_nm)
            fallback_sg_cd, fallback_sgg_cd = derive_sg_sgg_codes(admin_code, fallback_sg_nm, fallback_sgg_nm)
            ctpv_cd = mapping.ctpv_cd if mapping and mapping.ctpv_cd else build_ctpv_cd(admin_code)
            ctpv_nm = mapping.ctpv_nm if mapping and mapping.ctpv_nm else src_ctpv_nm
            sg_cd = mapping.sg_cd if mapping and mapping.sg_cd else fallback_sg_cd
            sg_nm = mapping.sg_nm if mapping and mapping.sg_nm else fallback_sg_nm
            sgg_cd = mapping.sgg_cd if mapping and mapping.sgg_cd else fallback_sgg_cd
            sgg_nm = mapping.sgg_nm if mapping and mapping.sgg_nm else fallback_sgg_nm
            emd_nm = mapping.emd_nm if mapping and mapping.emd_nm else normalize_emd_nm(admin_code, src_emd_nm)
            for (stdr_yr, stdr_mm), columns in month_columns.items():
                male_count, invalid_male = parse_int(source_row.get(columns.get('male_dth_del_cnt', '')))
                female_count, invalid_female = parse_int(source_row.get(columns.get('female_dth_del_cnt', '')))
                total_count, invalid_total = parse_int(source_row.get(columns.get('dth_del_cnt', '')))
                stats.invalid_numeric_values += int(invalid_male) + int(invalid_female) + int(invalid_total)
                rows.append({'adstr_dong_cd': admin_code, 'ctpv_cd': ctpv_cd, 'ctpv_nm': ctpv_nm, 'sg_cd': sg_cd, 'sg_nm': sg_nm, 'sgg_cd': sgg_cd, 'sgg_nm': registration_sgg_name(sg_nm, sgg_nm), 'emd_nm': emd_nm, 'src_emd_nm': src_emd_nm, 'stdr_yr': stdr_yr, 'stdr_mm': stdr_mm, 'male_dth_del_cnt': male_count, 'female_dth_del_cnt': female_count, 'dth_del_cnt': total_count})
                stats.insert_rows += 1
    return (rows, stats)

def flush_batch(channel, table_name: str, batch: list[dict[str, object]]) -> int:
    count = channel.write_rows(table_name, INSERT_COLUMNS, batch, source_srid=None)
    return count

def process_data(input_dir: Path, mapping_csv: Path, table_name: str, output, batch_size: int, dry_run: bool, truncate: bool) -> LoadStats:
    files = sorted(input_dir.glob('*.csv'))
    if not files:
        raise FileNotFoundError(f'적재할 CSV 파일이 없습니다: {input_dir}')
    total_stats = LoadStats()
    batch: list[dict[str, object]] = []
    channel = None if output is None else output.channel()
    try:
        if channel is not None and truncate:
            LOGGER.info(f'테이블 비우기 시작: {table_name}')
            LOGGER.info(f'테이블 비우기 완료: {table_name}')
        for index, path in enumerate(files, start=1):
            LOGGER.info(f'파일 처리 시작 {index}/{len(files)}: {path.name}')
            rows, stats = transform_file(path, mapping_csv)
            merge_stats(total_stats, stats)
            LOGGER.info(f'파일 변환 완료: {path.name} 원천 {stats.source_rows:,}행, 적재 대상 {len(rows):,}행')
            if dry_run:
                continue
            for row in rows:
                batch.append(row)
                if len(batch) >= batch_size:
                    flush_batch(channel, table_name, batch)
                    batch.clear()
        if not dry_run and batch:
            flush_batch(channel, table_name, batch)
    except Exception:
        if output is not None and (not output.closed):
            pass
        LOGGER.exception('적재 중 오류가 발생하여 트랜잭션을 롤백했습니다.')
        raise
    finally:
        if channel is not None:
            channel.close()
    return total_stats
