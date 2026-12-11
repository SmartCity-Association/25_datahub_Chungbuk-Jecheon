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
DEFAULT_DATA_DIR = Path('output/아파트 매매 실거래가 자료')
DEFAULT_MAPPING_CSV = Path('행정동코드_법정동코드 매핑.csv')
DEFAULT_TABLE_NAME = 'public.tn_apt_actl_deal_stat'
DEFAULT_BATCH_SIZE = 5000
INSERT_COLUMNS = ['adstr_dong_cd', 'ctpv_nm', 'sg_nm', 'sgg_nm', 'emd_nm', 'stdg_dong_cd', 'sgg_cd', 'emd_cd', 'bldst_se_cd', 'mno', 'sno', 'jibun', 'road_nm', 'road_nm_sgg_cd', 'road_nm_cd', 'road_nm_sn', 'road_undgrnd_cd', 'road_bldg_mno', 'road_bldg_sno', 'apt_danji_seq_no', 'apt_danji_nm', 'apt_dong_nm', 'bld_yr', 'flr_no', 'exclu_use_ar', 'cntrt_ymd', 'cntrt_dt', 'cntrt_yr', 'cntrt_mm', 'cntrt_dd', 'deal_amt', 'deal_type', 'cncl_yn', 'cncl_ymd', 'rltr_sgg_nm', 'rg_ymd', 'sler_se_nm', 'byr_se_nm', 'land_lshld_yn']

@dataclass
class LoadStats:
    total_rows: int = 0
    inserted_rows: int = 0
    skipped_rows: int = 0
    missing_mapping_rows: int = 0
    ambiguous_mapping_rows: int = 0

def blank_to_none(value: str | None) -> str | None:
    value = str(value or '').strip()
    return value or None

def normalize_numeric_text(value: str | None) -> str:
    return str(value or '').replace(',', '').strip()

def zfill_digits(value: str | None, length: int) -> str:
    normalized = normalize_numeric_text(value)
    if not normalized:
        return ''
    return normalized.zfill(length)

def parse_int(value: str | None) -> int:
    normalized = normalize_numeric_text(value)
    if not normalized:
        raise ValueError('정수 값이 비어 있습니다.')
    return int(normalized)

def parse_decimal_text(value: str | None) -> str:
    normalized = normalize_numeric_text(value)
    if not normalized:
        raise ValueError('숫자 값이 비어 있습니다.')
    return normalized

def build_yyyymmdd(year: str, month: str, day: str) -> str:
    yyyy = zfill_digits(year, 4)
    mm = zfill_digits(month, 2)
    dd = zfill_digits(day, 2)
    if not re.fullmatch('\\d{8}', f'{yyyy}{mm}{dd}'):
        raise ValueError(f'잘못된 날짜입니다: {year}-{month}-{day}')
    return f'{yyyy}{mm}{dd}'

def parse_yyyymmdd_to_date(value: str) -> date:
    return date(int(value[:4]), int(value[4:6]), int(value[6:8]))

def parse_short_date(value: str | None) -> str | None:
    normalized = str(value or '').strip()
    if not normalized:
        return None
    match = re.fullmatch('(\\d{2})\\.(\\d{2})\\.(\\d{2})', normalized)
    if not match:
        raise ValueError(f'YY.MM.DD 형식이 아닙니다: {value}')
    year = int(match.group(1))
    full_year = 1900 + year if year >= 70 else 2000 + year
    return f'{full_year:04d}{int(match.group(2)):02d}{int(match.group(3)):02d}'

def normalize_cancel_yn(value: str | None) -> str:
    normalized = str(value or '').strip()
    return 'Y' if normalized in {'1', 'O', 'Y', '해제'} else 'N'

def normalize_land_leasehold_yn(value: str | None) -> str:
    normalized = str(value or '').strip()
    if normalized in {'Y', 'N'}:
        return normalized
    return 'N'

def split_sg_sgg_name(ctpv_nm: str | None, raw_sgg_nm: str | None) -> tuple[str | None, str | None]:
    sgg_nm = blank_to_none(raw_sgg_nm)
    if sgg_nm is None or ctpv_nm == '세종특별자치시':
        return (None, None)
    if ctpv_nm == '서울특별시' or str(ctpv_nm or '').endswith('광역시'):
        return (sgg_nm, sgg_nm)
    match = re.fullmatch('(.+시)\\s+(.+구)', sgg_nm)
    if match:
        return (match.group(1), sgg_nm)
    match = re.fullmatch('(.+시)(.+구)', sgg_nm)
    if match:
        return (match.group(1), sgg_nm)
    return (sgg_nm, sgg_nm)

def iter_csv_paths(data_dir: Path) -> list[Path]:
    if not data_dir.exists():
        raise FileNotFoundError(f'데이터 디렉터리를 찾을 수 없습니다: {data_dir}')
    return sorted((path for path in data_dir.rglob('*.csv') if path.is_file()))

def transform_row(row: dict[str, str], csv_path: Path, mapper: AdminDongMapper, *, ambiguous_policy: str) -> tuple[dict[str, object] | None, str | None]:
    sgg_cd = zfill_digits(row.get('sggCd'), 5)
    emd_cd = zfill_digits(row.get('umdCd'), 5)
    stdg_dong_cd = f'{sgg_cd}{emd_cd}'
    admin_mapping, is_ambiguous = mapper.choose_by_legal_code(stdg_dong_cd, disambiguation_text=row.get('umdNm', ''), match_mode='exact')
    if admin_mapping is None:
        return (None, 'missing_mapping')
    if is_ambiguous and ambiguous_policy == 'skip':
        return (None, 'ambiguous_mapping')
    if is_ambiguous and ambiguous_policy == 'fail':
        raise RuntimeError(f"행정동 매핑이 1:N 입니다: 법정동코드={stdg_dong_cd}, umdNm={row.get('umdNm', '')}")
    cntrt_ymd = build_yyyymmdd(str(row.get('dealYear', '')), str(row.get('dealMonth', '')), str(row.get('dealDay', '')))
    road_nm_sgg_cd = zfill_digits(row.get('roadNmSggCd'), 5)
    road_nm_cd = f"{road_nm_sgg_cd}{zfill_digits(row.get('roadNmCd'), 7)}"
    sg_nm, sgg_nm = split_sg_sgg_name(admin_mapping.sido_name, admin_mapping.sigungu_name)
    transformed = {'adstr_dong_cd': admin_mapping.admin_dong_code, 'ctpv_nm': admin_mapping.sido_name, 'sg_nm': sg_nm, 'sgg_nm': sgg_nm, 'emd_nm': admin_mapping.eup_myeon_dong_name, 'stdg_dong_cd': stdg_dong_cd, 'sgg_cd': sgg_cd, 'emd_cd': emd_cd, 'bldst_se_cd': str(row.get('landCd', '')).strip(), 'mno': parse_int(row.get('bonbun')), 'sno': parse_int(row.get('bubun')), 'jibun': str(row.get('jibun', '')).strip(), 'road_nm': str(row.get('roadNm', '')).strip(), 'road_nm_sgg_cd': road_nm_sgg_cd, 'road_nm_cd': road_nm_cd, 'road_nm_sn': zfill_digits(row.get('roadNmSeq'), 2), 'road_undgrnd_cd': blank_to_none(row.get('roadNmbCd')), 'road_bldg_mno': parse_int(row.get('roadNmBonbun')), 'road_bldg_sno': parse_int(row.get('roadNmBubun')), 'apt_danji_seq_no': str(row.get('aptSeq', '')).strip(), 'apt_danji_nm': str(row.get('aptNm', '')).strip(), 'apt_dong_nm': blank_to_none(row.get('aptDong')), 'bld_yr': zfill_digits(row.get('buildYear'), 4), 'flr_no': parse_int(row.get('floor')), 'exclu_use_ar': parse_decimal_text(row.get('excluUseAr')), 'cntrt_ymd': cntrt_ymd, 'cntrt_dt': parse_yyyymmdd_to_date(cntrt_ymd), 'cntrt_yr': cntrt_ymd[:4], 'cntrt_mm': cntrt_ymd[4:6], 'cntrt_dd': cntrt_ymd[6:8], 'deal_amt': parse_int(row.get('dealAmount')), 'deal_type': blank_to_none(row.get('dealingGbn')), 'cncl_yn': normalize_cancel_yn(row.get('cdealType')), 'cncl_ymd': parse_short_date(row.get('cdealDay')), 'rltr_sgg_nm': blank_to_none(row.get('estateAgentSggNm')), 'rg_ymd': parse_short_date(row.get('rgstDate')), 'sler_se_nm': blank_to_none(row.get('slerGbn')), 'byr_se_nm': blank_to_none(row.get('buyerGbn')), 'land_lshld_yn': normalize_land_leasehold_yn(row.get('landLeaseholdGbn'))}
    return (transformed, 'ambiguous_mapping' if is_ambiguous else None)

def flush_batch(channel, table_name: str, batch: list[dict[str, object]]) -> int:
    count = channel.write_rows(table_name, INSERT_COLUMNS, batch, source_srid=None)
    return count

def process_data(*, data_dir: Path, mapping_csv_path: Path, table_name: str, output, batch_size: int, sido_name: str, ambiguous_policy: str, dry_run: bool) -> LoadStats:
    mapper = AdminDongMapper.from_csv(mapping_csv_path, sido_name=sido_name)
    ambiguous_codes = {legal_code for legal_code, mappings in mapper.mappings_by_legal_code.items() if len({mapping.admin_dong_code for mapping in mappings}) > 1}
    csv_paths = iter_csv_paths(data_dir)
    stats = LoadStats()
    batch: list[dict[str, object]] = []
    print(f'CSV 파일 {len(csv_paths):,}개를 처리합니다.')
    print(f'행정동 매핑 {len(mapper.mappings_by_legal_code):,}건을 읽었습니다. 1:N 법정동코드 {len(ambiguous_codes):,}건.')
    channel = None if output is None else output.channel()
    try:
        for csv_path in csv_paths:
            with csv_path.open('r', encoding='utf-8-sig', newline='') as source:
                reader = csv.DictReader(source)
                for row in reader:
                    stats.total_rows += 1
                    transformed, warning = transform_row(row, csv_path, mapper, ambiguous_policy=ambiguous_policy)
                    if warning == 'missing_mapping':
                        stats.missing_mapping_rows += 1
                    elif warning == 'ambiguous_mapping':
                        stats.ambiguous_mapping_rows += 1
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
