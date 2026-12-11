from __future__ import annotations
import argparse
import csv
import os
import re
import sys
from dataclasses import dataclass
from datetime import date
from pathlib import Path
PROJECT_ROOT = Path(__file__).resolve().parents[1]
SRC_DIR = PROJECT_ROOT / 'src'
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))
from cb.admin_dong_mapping import AdminDongMapper
from cb.current_db_admin_mapping import ApprovedAdminMapping, load_approved_mappings, source_key
from cb.juso_address import build_optional_juso_converter, choose_with_juso_fallback
DEFAULT_INPUT_CSV = Path('output/전국 대학 및 전문대학/전국_대학_및_전문대학_정보.csv')
DEFAULT_MAPPING_CSV = Path('행정동코드_법정동코드 매핑(말소코드포함).csv')
DEFAULT_TABLE_NAME = 'public.tn_univ_lctn_stat'
DEFAULT_BATCH_SIZE = 5000
DATE_SOURCE_TO_COLUMNS = {'fndnYmd': ('fndn_date_raw', 'fndn_ymd', 'fndn_dt'), 'crtrYmd': ('data_ref_date_raw', 'data_ref_ymd', 'data_ref_dt')}
INSERT_COLUMNS = ['adstr_dong_cd', 'ctpv_nm', 'sgg_nm', 'emd_nm', 'stdg_dong_cd', 'instt_cd', 'instt_nm', 'schl_nm', 'schl_eng_nm', 'mainbranch_nm', 'univ_se_nm', 'schl_se_nm', 'fndn_frm_se_nm', 'src_ctpv_cd', 'src_ctpv_nm', 'road_nm_addr', 'lotno_addr', 'road_nm_zip', 'lctn_zip', 'hmpg_url', 'rprs_telno', 'rprs_fxno', 'fndn_date_raw', 'fndn_ymd', 'fndn_dt', 'stdr_yr', 'data_ref_date_raw', 'data_ref_ymd', 'data_ref_dt']

@dataclass
class LoadStats:
    total_rows: int = 0
    loaded_rows: int = 0
    skipped_rows: int = 0
    missing_mapping_rows: int = 0
    invalid_date_values: int = 0

def blank_to_none(value: str | None) -> str | None:
    normalized = str(value or '').strip()
    return normalized or None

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

def transform_row(row: dict[str, str], mapper: AdminDongMapper, address_converter, approved_mappings: dict[str, ApprovedAdminMapping] | None=None) -> tuple[dict[str, object] | None, bool, int]:
    schl_nm = blank_to_none(row.get('schlNm'))
    if not schl_nm:
        return (None, False, 0)
    reference_ymd = parse_yyyymmdd(row.get('crtrYmd'))[0]
    src_ctpv_nm = blank_to_none(row.get('ctpvNm'))
    approved = (approved_mappings or {}).get(source_key('tn_univ_lctn_stat', row))
    mapping = approved if approved is not None else choose_with_juso_fallback(mapper=mapper, row=row, address_columns=('lctnLotnoAddr', 'lctnRoadNmAddr'), juso_converter=address_converter, juso_source_columns=('lctnRoadNmAddr',), reference_ymd=reference_ymd, default_sido_name=src_ctpv_nm)
    transformed: dict[str, object] = {'adstr_dong_cd': None if mapping is None else mapping.admin_dong_code, 'ctpv_nm': None if mapping is None else mapping.sido_name, 'sgg_nm': None if mapping is None else mapping.sigungu_name, 'emd_nm': None if mapping is None else mapping.eup_myeon_dong_name, 'stdg_dong_cd': None if mapping is None else mapping.legal_dong_code, 'instt_cd': blank_to_none(row.get('insttCode')), 'instt_nm': blank_to_none(row.get('insttNm')), 'schl_nm': schl_nm, 'schl_eng_nm': blank_to_none(row.get('schlEngNm')), 'mainbranch_nm': blank_to_none(row.get('mainbranchNm')), 'univ_se_nm': blank_to_none(row.get('univSeNm')), 'schl_se_nm': blank_to_none(row.get('schlSeNm')), 'fndn_frm_se_nm': blank_to_none(row.get('fndnFormSeNm')), 'src_ctpv_cd': blank_to_none(row.get('ctpvCd')), 'src_ctpv_nm': src_ctpv_nm, 'road_nm_addr': blank_to_none(row.get('lctnRoadNmAddr')), 'lotno_addr': blank_to_none(row.get('lctnLotnoAddr')), 'road_nm_zip': blank_to_none(row.get('strNmZip')), 'lctn_zip': blank_to_none(row.get('lctnZip')), 'hmpg_url': blank_to_none(row.get('hmpgAddr')), 'rprs_telno': blank_to_none(row.get('rprsTelNo')), 'rprs_fxno': blank_to_none(row.get('rprsFxno')), 'stdr_yr': blank_to_none(row.get('crtrYr'))}
    invalid_date_count = 0
    for source_column, (raw_column, ymd_column, dt_column) in DATE_SOURCE_TO_COLUMNS.items():
        raw_value = blank_to_none(row.get(source_column))
        ymd, parsed_date, is_invalid = parse_yyyymmdd(raw_value)
        transformed[raw_column] = raw_value
        transformed[ymd_column] = ymd
        transformed[dt_column] = parsed_date
        invalid_date_count += int(is_invalid)
    return (transformed, mapping is None or mapping.admin_dong_code is None, invalid_date_count)

def flush_batch(channel, table_name: str, batch: list[dict[str, object]]) -> int:
    count = channel.write_rows(table_name, INSERT_COLUMNS, batch, source_srid=None)
    return count

def process_data(*, input_csv_path: Path, mapping_csv_path: Path, table_name: str, output, batch_size: int, dry_run: bool) -> LoadStats:
    mapper = AdminDongMapper.from_csv(mapping_csv_path, include_retired=True)
    approved_mappings = load_approved_mappings('tn_univ_lctn_stat')
    stats = LoadStats()
    batch: list[dict[str, object]] = []
    channel = None if output is None else output.channel()
    address_converter = build_optional_juso_converter()
    try:
        with input_csv_path.open('r', encoding='utf-8-sig', newline='') as source:
            reader = csv.DictReader(source)
            for row in reader:
                stats.total_rows += 1
                transformed, missing_mapping, invalid_date_count = transform_row(row, mapper, address_converter, approved_mappings)
                stats.invalid_date_values += invalid_date_count
                if transformed is None:
                    stats.skipped_rows += 1
                    continue
                stats.missing_mapping_rows += int(missing_mapping)
                if dry_run:
                    stats.loaded_rows += 1
                    continue
                batch.append(transformed)
                if len(batch) >= batch_size:
                    stats.loaded_rows += flush_batch(channel, table_name, batch)
                    batch.clear()
        if not dry_run and batch:
            stats.loaded_rows += flush_batch(channel, table_name, batch)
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
