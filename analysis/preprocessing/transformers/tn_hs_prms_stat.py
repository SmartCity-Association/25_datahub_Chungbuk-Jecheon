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
DEFAULT_INPUT_CSV = Path('output/주택인허가정보/충청북도 주택인허가 정보.csv')
DEFAULT_MAPPING_CSV = Path('행정동코드_법정동코드 매핑.csv')
DEFAULT_RETIRED_MAPPING_CSV = Path('행정동코드_법정동코드 매핑(말소코드포함).csv')
DEFAULT_TABLE_NAME = 'public.tn_hs_prms_stat'
DEFAULT_BATCH_SIZE = 5000
DATE_SOURCE_TO_COLUMNS = {'demolStrtDay': ('demol_strt_day_raw', 'demol_strt_ymd', 'demol_strt_dt'), 'demolEndDay': ('demol_end_day_raw', 'demol_end_ymd', 'demol_end_dt'), 'demolExtngDay': ('demol_extng_day_raw', 'demol_extng_ymd', 'demol_extng_dt'), 'apprvDay': ('apprv_day_raw', 'prms_ymd', 'prms_dt'), 'stcnsSchedDay': ('stcns_sched_day_raw', 'stcns_sched_ymd', 'stcns_sched_dt'), 'stcnsDay': ('stcns_day_raw', 'stcns_ymd', 'stcns_dt'), 'useInsptSchedDay': ('use_inspt_sched_day_raw', 'use_inspt_sched_ymd', 'use_inspt_sched_dt'), 'useInsptDay': ('use_inspt_day_raw', 'use_inspt_ymd', 'use_inspt_dt'), 'crtnDay': ('crtn_day_raw', 'crtn_ymd', 'crtn_dt')}
INSERT_COLUMNS = ['hs_prms_pk', 'src_admin_cd', 'src_admin_nm', 'adstr_dong_cd', 'ctpv_nm', 'sgg_nm', 'emd_nm', 'stdg_dong_cd', 'plat_plc', 'bld_nm', 'plat_gb_cd', 'splot_nm', 'block', 'lot', 'hs_purps_cd', 'hs_purps_nm', 'hs_strct_cd', 'hs_strct_nm', 'main_bld_cnt', 'tot_ar', 'tot_hhld_cnt', 'demol_extng_gb_cd', 'demol_extng_gb_nm', 'demol_strt_day_raw', 'demol_strt_ymd', 'demol_strt_dt', 'demol_end_day_raw', 'demol_end_ymd', 'demol_end_dt', 'demol_extng_day_raw', 'demol_extng_ymd', 'demol_extng_dt', 'apprv_day_raw', 'prms_ymd', 'prms_dt', 'stcns_sched_day_raw', 'stcns_sched_ymd', 'stcns_sched_dt', 'stcns_day_raw', 'stcns_ymd', 'stcns_dt', 'use_inspt_sched_day_raw', 'use_inspt_sched_ymd', 'use_inspt_sched_dt', 'use_inspt_day_raw', 'use_inspt_ymd', 'use_inspt_dt', 'crtn_day_raw', 'crtn_ymd', 'crtn_dt']

@dataclass
class LoadStats:
    total_rows: int = 0
    inserted_rows: int = 0
    skipped_rows: int = 0
    missing_mapping_rows: int = 0
    ambiguous_mapping_rows: int = 0
    latest_mapping_rows: int = 0
    invalid_date_values: int = 0

def blank_to_none(value: str | None) -> str | None:
    value = str(value or '').strip()
    return value or None

def zfill_digits(value: str | None, length: int) -> str:
    normalized = str(value or '').strip()
    if not normalized:
        return ''
    return normalized.zfill(length)

def parse_int_or_zero(value: str | None) -> int:
    normalized = str(value or '').replace(',', '').strip()
    if not normalized:
        return 0
    return int(float(normalized))

def parse_decimal_or_zero(value: str | None) -> str:
    normalized = str(value or '').replace(',', '').strip()
    if not normalized:
        return '0'
    return str(float(normalized)) if '.' in normalized else normalized

def parse_yyyymmdd(value: str | None) -> tuple[str | None, date | None, bool]:
    normalized = str(value or '').strip()
    if not normalized:
        return (None, None, False)
    normalized = normalized.split('.')[0]
    if not re.fullmatch('\\d{8}', normalized):
        return (None, None, True)
    try:
        parsed_date = date(int(normalized[:4]), int(normalized[4:6]), int(normalized[6:8]))
    except ValueError:
        return (None, None, True)
    return (normalized, parsed_date, False)

def latest_name_candidates(value: str | None) -> list[str]:
    normalized = str(value or '').strip()
    if not normalized:
        return []
    candidates = [normalized]
    if normalized.endswith('면'):
        candidates.append(f'{normalized[:-1]}읍')
    elif normalized.endswith('읍'):
        candidates.append(f'{normalized[:-1]}면')
    return list(dict.fromkeys(candidates))

def choose_latest_equivalent_mapping(mapper: AdminDongMapper, retired_mapping):
    area_mappings = mapper.mappings_by_area.get((retired_mapping.sido_name, retired_mapping.sigungu_name), [])
    eup_candidates = latest_name_candidates(retired_mapping.eup_myeon_dong_name)
    dong_candidates = latest_name_candidates(retired_mapping.dong_ri_name)
    if retired_mapping.dong_ri_name == retired_mapping.eup_myeon_dong_name:
        dong_candidates.extend(eup_candidates)
        dong_candidates = list(dict.fromkeys(dong_candidates))
    candidates = [mapping for mapping in area_mappings if mapping.eup_myeon_dong_name in eup_candidates and mapping.dong_ri_name in dong_candidates]
    if not candidates:
        candidates = [mapping for mapping in area_mappings if mapping.dong_ri_name in dong_candidates]
    if not candidates:
        return None

    def sort_key(mapping) -> tuple[int, int, int, str]:
        eup_rank = eup_candidates.index(mapping.eup_myeon_dong_name) if mapping.eup_myeon_dong_name in eup_candidates else 999
        dong_rank = dong_candidates.index(mapping.dong_ri_name) if mapping.dong_ri_name in dong_candidates else 999
        return (eup_rank, dong_rank, len(mapping.eup_myeon_dong_name), mapping.admin_dong_code)
    return sorted(candidates, key=sort_key)[0]

def choose_admin_mapping(mapper: AdminDongMapper, retired_mapper: AdminDongMapper, stdg_dong_cd: str, admin_name: str | None):
    admin_mapping, is_ambiguous = mapper.choose_by_legal_code(stdg_dong_cd, disambiguation_text=admin_name, match_mode='contains')
    if admin_mapping:
        return (admin_mapping, is_ambiguous, False)
    retired_mapping, _retired_ambiguous = retired_mapper.choose_by_legal_code(stdg_dong_cd, disambiguation_text=admin_name, match_mode='contains')
    if not retired_mapping:
        return (None, False, False)
    latest_mapping = choose_latest_equivalent_mapping(mapper, retired_mapping)
    if latest_mapping:
        return (latest_mapping, False, True)
    return (retired_mapping, False, True)

def transform_row(row: dict[str, str], mapper: AdminDongMapper, retired_mapper: AdminDongMapper, *, ambiguous_policy: str) -> tuple[dict[str, object] | None, str | None, int]:
    sigungu_cd = zfill_digits(row.get('sigunguCd'), 5)
    bjdong_cd = zfill_digits(row.get('bjdongCd'), 5)
    stdg_dong_cd = f'{sigungu_cd}{bjdong_cd}'
    admin_mapping, is_ambiguous, is_latest_mapping = choose_admin_mapping(mapper, retired_mapper, stdg_dong_cd, row.get('adminName', ''))
    warning = None
    if admin_mapping:
        if is_ambiguous and ambiguous_policy == 'skip':
            return (None, 'ambiguous_mapping', 0)
        if is_ambiguous and ambiguous_policy == 'fail':
            raise RuntimeError(f"행정동 매핑이 1:N 입니다: 법정동코드={stdg_dong_cd}, adminName={row.get('adminName', '')}")
        adstr_dong_cd = admin_mapping.admin_dong_code
        ctpv_nm = admin_mapping.sido_name
        sgg_nm = admin_mapping.sigungu_name
        emd_nm = admin_mapping.eup_myeon_dong_name
        warning = 'latest_mapping' if is_latest_mapping else 'ambiguous_mapping' if is_ambiguous else None
    else:
        adstr_dong_cd = None
        ctpv_nm = None
        sgg_nm = None
        emd_nm = None
        warning = 'missing_mapping'
    transformed: dict[str, object] = {'hs_prms_pk': str(row.get('mgmHsrgstPk', '')).strip(), 'src_admin_cd': blank_to_none(zfill_digits(row.get('adminCode'), 10)), 'src_admin_nm': blank_to_none(row.get('adminName')), 'adstr_dong_cd': adstr_dong_cd, 'ctpv_nm': ctpv_nm, 'sgg_nm': sgg_nm, 'emd_nm': emd_nm, 'stdg_dong_cd': stdg_dong_cd, 'plat_plc': blank_to_none(row.get('platPlc')), 'bld_nm': blank_to_none(row.get('bldNm')), 'plat_gb_cd': blank_to_none(row.get('platGbCd')), 'splot_nm': blank_to_none(row.get('splotNm')), 'block': blank_to_none(row.get('block')), 'lot': blank_to_none(row.get('lot')), 'hs_purps_cd': blank_to_none(row.get('purpsCd')), 'hs_purps_nm': blank_to_none(row.get('purpsCdNm')), 'hs_strct_cd': blank_to_none(row.get('strctCd')), 'hs_strct_nm': blank_to_none(row.get('strctCdNm')), 'main_bld_cnt': parse_int_or_zero(row.get('mainBldCnt')), 'tot_ar': parse_decimal_or_zero(row.get('totArea')), 'tot_hhld_cnt': parse_int_or_zero(row.get('totHhldCnt')), 'demol_extng_gb_cd': blank_to_none(row.get('demolExtngGbCd')), 'demol_extng_gb_nm': blank_to_none(row.get('demolExtngGbCdNm'))}
    invalid_date_count = 0
    for source_column, (raw_column, ymd_column, dt_column) in DATE_SOURCE_TO_COLUMNS.items():
        raw_value = blank_to_none(row.get(source_column))
        ymd, parsed_date, is_invalid = parse_yyyymmdd(raw_value)
        transformed[raw_column] = raw_value
        transformed[ymd_column] = ymd
        transformed[dt_column] = parsed_date
        invalid_date_count += int(is_invalid)
    if not transformed['hs_prms_pk']:
        return (None, 'missing_pk', invalid_date_count)
    return (transformed, warning, invalid_date_count)

def flush_batch(channel, table_name: str, batch: list[dict[str, object]]) -> int:
    count = channel.write_rows(table_name, INSERT_COLUMNS, batch, source_srid=None)
    return count

def process_data(*, input_csv_path: Path, mapping_csv_path: Path, retired_mapping_csv_path: Path, table_name: str, output, batch_size: int, sido_name: str, ambiguous_policy: str, dry_run: bool) -> LoadStats:
    mapper = AdminDongMapper.from_csv(mapping_csv_path, sido_name=sido_name)
    retired_mapper = AdminDongMapper.from_csv(retired_mapping_csv_path, sido_name=sido_name, include_retired=True)
    stats = LoadStats()
    batch: list[dict[str, object]] = []
    channel = None if output is None else output.channel()
    print(f'행정동 매핑 {len(mapper.mappings_by_legal_code):,}건을 읽었습니다.')
    print(f'말소코드포함 행정동 매핑 {len(retired_mapper.mappings_by_legal_code):,}건을 읽었습니다.')
    try:
        with input_csv_path.open('r', encoding='utf-8-sig', newline='') as source:
            reader = csv.DictReader(source)
            for row in reader:
                stats.total_rows += 1
                transformed, warning, invalid_date_count = transform_row(row, mapper, retired_mapper, ambiguous_policy=ambiguous_policy)
                stats.invalid_date_values += invalid_date_count
                if warning == 'missing_mapping':
                    stats.missing_mapping_rows += 1
                elif warning == 'ambiguous_mapping':
                    stats.ambiguous_mapping_rows += 1
                elif warning == 'latest_mapping':
                    stats.latest_mapping_rows += 1
                if transformed is None:
                    stats.skipped_rows += 1
                    continue
                if dry_run:
                    stats.inserted_rows += 1
                    continue
                batch.append(transformed)
                if len(batch) >= batch_size:
                    stats.inserted_rows += flush_batch(channel, table_name, batch)
                    batch.clear()
        if not dry_run and batch:
            stats.inserted_rows += flush_batch(channel, table_name, batch)
            batch.clear()
    except Exception:
        if output is not None:
            pass
        raise
    finally:
        if channel is not None:
            channel.close()
    return stats
