from __future__ import annotations
import argparse
import json
import os
import re
import sys
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Any, Iterable, Iterator, Sequence
from openpyxl import load_workbook as load_openpyxl_workbook
from python_calamine import load_workbook as load_calamine_workbook
PROJECT_ROOT = Path(__file__).resolve().parents[1]
SRC_DIR = PROJECT_ROOT / 'src'
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))
from cb.admin_dong_mapping import AdminDongMapper, canonicalize_sido_name, is_effective, iter_normalized_name_variants, sort_by_effective_date
from cb.customLogger import get_logger
DEFAULT_INPUT_DIR = Path('output/목적별 OD')
DEFAULT_MAPPING_CSV = Path('행정동코드_법정동코드 매핑(말소코드포함).csv')
DEFAULT_TABLE_NAME = 'public.tn_prps_od_stat'
DEFAULT_CHECKPOINT_FILE = Path('output/목적별 OD/.tn_prps_od_stat_checkpoint.json')
DEFAULT_BATCH_SIZE = 10000
LOGGER = get_logger(Path(__file__).stem, use_file=False)
CHUNGBUK_CTPV_NM = '충청북도'
CODE_PREFIX_ALIASES = {'42': '51', '45': '52'}
REGION_KEYWORDS = {'수도권': '수도권', '부산울산권': '부산울산권', '부산·울산권': '부산울산권', '대구광역권': '대구광역권', '대전세종충청권': '대전세종충청권', '대전·세종·충청권': '대전세종충청권', '대전충청권': '대전세종충청권', '대전충청': '대전세종충청권', '광주광역권': '광주광역권', '제주권': '제주권'}
INSERT_COLUMNS = ['stdr_yr', 'rgn_nm', 'dptr_ctpv_cd', 'dptr_ctpv_nm', 'dptr_sg_cd', 'dptr_sg_nm', 'dptr_sgg_cd', 'dptr_sgg_nm', 'dptr_adstr_dong_cd', 'dptr_adstr_dong_nm', 'arvl_ctpv_cd', 'arvl_ctpv_nm', 'arvl_sg_cd', 'arvl_sg_nm', 'arvl_sgg_cd', 'arvl_sgg_nm', 'arvl_adstr_dong_cd', 'arvl_adstr_dong_nm', 'prps_nm', 'trvl_qty', 'src_file_fmt']

@dataclass(frozen=True)
class AreaInfo:
    zone_no: int
    ctpv_cd: str | None
    ctpv_nm: str | None
    sg_cd: str | None
    sg_nm: str | None
    sgg_cd: str | None
    sgg_nm: str | None
    adstr_dong_cd: str | None
    adstr_dong_nm: str | None

@dataclass
class LoadStats:
    source_files: int = 0
    source_rows: int = 0
    insert_rows: int = 0
    skipped_rows: int = 0
    invalid_zone_rows: int = 0
    short_row_rows: int = 0
    missing_zone_rows: int = 0
    invalid_numeric_values: int = 0
    unsupported_files: int = 0

@dataclass(frozen=True)
class SourcePosition:
    unit_id: str
    unit_label: str
    row_no: int

def blank_to_none(value: object) -> str | None:
    normalized = str(value or '').strip()
    if not normalized or normalized.lower() in {'nan', 'none', 'null'}:
        return None
    return normalized

def normalize_text(value: object) -> str | None:
    normalized = blank_to_none(value)
    if normalized is None:
        return None
    return re.sub('\\s+', ' ', normalized)

def normalize_int(value: object) -> int | None:
    normalized = blank_to_none(value)
    if normalized is None:
        return None
    try:
        return int(float(normalized.replace(',', '')))
    except ValueError:
        return None

def normalize_code(value: object, width: int) -> str | None:
    normalized = blank_to_none(value)
    if normalized is None:
        return None
    if re.fullmatch('[0-9]+\\.0+', normalized):
        normalized = normalized.split('.', 1)[0]
    normalized = re.sub('\\D', '', normalized)
    if not normalized:
        return None
    return normalized.zfill(width)

def normalize_area_code_prefix(code: str | None) -> str | None:
    if not code or len(code) < 2:
        return code
    replacement = CODE_PREFIX_ALIASES.get(code[:2])
    if replacement is None:
        return code
    return replacement + code[2:]

def normalize_admin_area_code(value: object) -> str | None:
    normalized = blank_to_none(value)
    if normalized is None:
        return None
    if re.fullmatch('[0-9]+\\.0+', normalized):
        normalized = normalized.split('.', 1)[0]
    normalized = re.sub('\\D', '', normalized)
    if len(normalized) == 5:
        return normalize_area_code_prefix(normalized)
    if len(normalized) == 8:
        normalized = f'{normalized}00'
    if len(normalized) != 10:
        return None
    return normalize_area_code_prefix(normalized)

def parse_decimal(value: object) -> tuple[Decimal | None, int]:
    normalized = blank_to_none(value)
    if normalized is None:
        return (None, 0)
    normalized = normalized.replace(',', '')
    if normalized.startswith('.'):
        normalized = f'0{normalized}'
    try:
        return (Decimal(normalized), 0)
    except InvalidOperation:
        return (None, 1)

def sum_decimal_values(values: Sequence[object]) -> tuple[Decimal | None, int]:
    total = Decimal('0')
    invalid_count = 0
    has_value = False
    for value in values:
        parsed, invalid = parse_decimal(value)
        invalid_count += invalid
        if parsed is not None:
            total += parsed
            has_value = True
    return (total if has_value else None, invalid_count)

def parse_target_years(folder_name: str) -> set[str]:
    return set(re.findall('20[0-9]{2}', folder_name))

def normalize_year(value: object) -> str | None:
    normalized = blank_to_none(value)
    if normalized is None:
        return None
    match = re.search('20[0-9]{2}', normalized)
    return match.group(0) if match else None

def detect_region_name(path: Path) -> str:
    text = str(path)
    for keyword, region_name in REGION_KEYWORDS.items():
        if keyword in text:
            return region_name
    return '기타'

def detect_file_format(path: Path) -> str:
    suffix = path.suffix.lower()
    if suffix == '.xlsx':
        return 'XLSX'
    if suffix == '.xlsb':
        return 'XLSB'
    if suffix == '.out':
        return 'OUT'
    return suffix.lstrip('.').upper()

def source_unit_id(path: Path, sheet_or_year: str) -> str:
    try:
        source_path = path.resolve().relative_to(PROJECT_ROOT.resolve())
    except ValueError:
        source_path = path.resolve()
    return f'{source_path.as_posix()}::{sheet_or_year}'

def load_checkpoint(path: Path, resume: bool) -> dict[str, Any]:
    if not resume or not path.exists():
        return {'unit_offsets': {}, 'completed_units': []}
    with path.open('r', encoding='utf-8') as source:
        data = json.load(source)
    data.setdefault('unit_offsets', {})
    data.setdefault('completed_units', [])
    LOGGER.info(f'체크포인트를 읽었습니다: {path}')
    return data

def save_checkpoint(path: Path, checkpoint: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    checkpoint['updated_at'] = datetime.now().isoformat(timespec='seconds')
    temp_path = path.with_suffix(path.suffix + '.tmp')
    with temp_path.open('w', encoding='utf-8') as target:
        json.dump(checkpoint, target, ensure_ascii=False, indent=2, sort_keys=True)
    temp_path.replace(path)

def reset_checkpoint(path: Path) -> None:
    if path.exists():
        path.unlink()
        LOGGER.info(f'체크포인트를 삭제했습니다: {path}')

def checkpoint_offset(checkpoint: dict[str, Any], unit_id: str) -> int:
    value = checkpoint.get('unit_offsets', {}).get(unit_id, 0)
    try:
        return int(value)
    except (TypeError, ValueError):
        return 0

def is_completed_unit(checkpoint: dict[str, Any], unit_id: str) -> bool:
    return unit_id in set(checkpoint.get('completed_units', []))

def update_checkpoint_offset(checkpoint: dict[str, Any], position: SourcePosition) -> None:
    checkpoint.setdefault('unit_offsets', {})[position.unit_id] = max(checkpoint_offset(checkpoint, position.unit_id), position.row_no)

def mark_checkpoint_completed(checkpoint: dict[str, Any], unit_id: str) -> None:
    completed_units = checkpoint.setdefault('completed_units', [])
    if unit_id not in completed_units:
        completed_units.append(unit_id)

def split_sgg_name(ctpv_nm: str | None, sgg_nm: str | None) -> tuple[str | None, str | None]:
    if not ctpv_nm or not sgg_nm:
        return (None, None)
    ctpv_nm = canonicalize_sido_name(ctpv_nm)
    sgg_nm = sgg_nm.strip()
    if ctpv_nm == '세종특별자치시':
        return (None, None)
    if ctpv_nm.endswith('광역시') or ctpv_nm == '서울특별시':
        return (sgg_nm or None, sgg_nm or None)
    match = re.match('^(.+시)\\s+(.+구)$', sgg_nm)
    if match:
        return (match.group(1), sgg_nm)
    match = re.match('^(.+시)(.+구)$', sgg_nm)
    if match:
        return (match.group(1), f'{match.group(1)} {match.group(2)}')
    return (sgg_nm or None, sgg_nm or None)

def derive_codes(area_cd: str | None, ctpv_nm: str | None, sg_nm: str | None, sgg_nm: str | None) -> tuple[str | None, str | None, str | None]:
    if not area_cd or not re.fullmatch('[0-9]{5}|[0-9]{10}', area_cd):
        if ctpv_nm == '세종특별자치시':
            return ('36', None, None)
        return (None, None, None)
    ctpv_cd = area_cd[:2]
    base_sgg_cd = area_cd[:5]
    if ctpv_nm == '세종특별자치시':
        return (ctpv_cd, None, None)
    if sg_nm and sgg_nm and (sg_nm != sgg_nm):
        return (ctpv_cd, f'{area_cd[:4]}0', base_sgg_cd)
    if sg_nm and sgg_nm and (sg_nm == sgg_nm):
        return (ctpv_cd, base_sgg_cd, base_sgg_cd)
    if sg_nm and (not sgg_nm):
        return (ctpv_cd, base_sgg_cd, None)
    if not sg_nm and sgg_nm:
        return (ctpv_cd, None, base_sgg_cd)
    return (ctpv_cd, None, base_sgg_cd)

def is_sgg_level_code(code: str | None) -> bool:
    return bool(code and (re.fullmatch('[0-9]{5}', code) or (re.fullmatch('[0-9]{10}', code) and code.endswith('00000'))))

def compact_area_name(value: str | None) -> str:
    return re.sub('\\s+', '', value or '')

def choose_by_admin_dong_name(mapper: AdminDongMapper, ctpv_nm: str | None, raw_sgg_nm: str | None, emd_nm: str | None, reference_ymd: str | None):
    if not ctpv_nm or not emd_nm:
        return None
    ctpv_nm = canonicalize_sido_name(ctpv_nm)
    raw_sgg_nm = normalize_text(raw_sgg_nm)
    emd_nm = normalize_text(emd_nm)
    emd_name_variants = set(iter_normalized_name_variants(emd_nm))
    emd_name_variants.add(emd_nm)
    if ctpv_nm == '세종특별자치시':
        candidates = [mapping for mapping in mapper.mappings_by_admin_code.values() if mapping.sido_name == ctpv_nm and emd_name_variants.intersection(iter_normalized_name_variants(mapping.eup_myeon_dong_name))]
        if not candidates:
            return None
        deduped = {mapping.admin_dong_code: mapping for mapping in candidates}
        effective_candidates = [mapping for mapping in deduped.values() if is_effective(mapping, reference_ymd)]
        return sort_by_effective_date(effective_candidates or list(deduped.values()), reference_ymd)[0]
    area_keys = [(ctpv_nm, raw_sgg_nm)]
    sg_nm, sgg_nm = split_sgg_name(ctpv_nm, raw_sgg_nm)
    if sg_nm and sgg_nm and (sg_nm != sgg_nm):
        area_keys.append((ctpv_nm, f'{sg_nm} {sgg_nm}'))
    candidates = []
    for key in area_keys:
        mappings = mapper.mappings_by_area.get(key, [])
        if not mappings:
            compact_key = compact_area_name(key[1])
            mappings = [mapping for (sido_name, sigungu_name), area_mappings in mapper.mappings_by_area.items() if sido_name == key[0] and compact_area_name(sigungu_name) == compact_key for mapping in area_mappings]
        candidates.extend((mapping for mapping in mappings if emd_name_variants.intersection(iter_normalized_name_variants(mapping.eup_myeon_dong_name))))
    if not candidates:
        return None
    deduped = {(mapping.admin_dong_code, mapping.legal_dong_code): mapping for mapping in candidates}
    return sort_by_effective_date(list(deduped.values()), reference_ymd)[0]

def choose_sgg_code_by_name(mapper: AdminDongMapper, ctpv_nm: str | None, raw_sgg_nm: str | None, reference_ymd: str | None) -> str | None:
    if not ctpv_nm or not raw_sgg_nm:
        return None
    ctpv_nm = canonicalize_sido_name(ctpv_nm)
    raw_sgg_nm = normalize_text(raw_sgg_nm)
    area_keys = [(ctpv_nm, raw_sgg_nm)]
    sg_nm, sgg_nm = split_sgg_name(ctpv_nm, raw_sgg_nm)
    if sg_nm and sgg_nm and (sg_nm != sgg_nm):
        area_keys.append((ctpv_nm, f'{sg_nm} {sgg_nm}'))
    candidates = []
    for key in area_keys:
        mappings = mapper.mappings_by_area.get(key, [])
        if not mappings:
            compact_key = compact_area_name(key[1])
            mappings = [mapping for (sido_name, sigungu_name), area_mappings in mapper.mappings_by_area.items() if sido_name == key[0] and compact_area_name(sigungu_name) == compact_key for mapping in area_mappings]
        candidates.extend(mappings)
    if not candidates:
        return None
    selected = sort_by_effective_date(candidates, reference_ymd)[0]
    return normalize_area_code_prefix(selected.admin_dong_code[:5])

def build_area_info(zone_no: int, ctpv_nm: str | None, raw_sgg_nm: str | None, emd_nm: str | None, mapper: AdminDongMapper, *, admin_code: object=None, reference_ymd: str | None=None) -> AreaInfo:
    raw_sgg_nm = normalize_text(raw_sgg_nm)
    ctpv_nm = canonicalize_sido_name(normalize_text(ctpv_nm))
    emd_nm = normalize_text(emd_nm)
    sg_nm, sgg_nm = split_sgg_name(ctpv_nm, raw_sgg_nm)
    area_cd = normalize_admin_area_code(admin_code)
    adstr_dong_cd = None if is_sgg_level_code(area_cd) else area_cd
    if adstr_dong_cd:
        mapping = mapper.choose({'admin_code': adstr_dong_cd}, admin_code_columns=('admin_code',), reference_ymd=reference_ymd)
        if not mapping:
            mapping = mapper.mappings_by_admin_code.get(adstr_dong_cd)
        if mapping:
            adstr_dong_cd = mapping.admin_dong_code
            ctpv_nm = mapping.sido_name or ctpv_nm
            mapped_sg_nm, mapped_sgg_nm = split_sgg_name(mapping.sido_name, mapping.sigungu_name)
            sg_nm = mapped_sg_nm
            sgg_nm = mapped_sgg_nm
            emd_nm = mapping.eup_myeon_dong_name or emd_nm
    if not adstr_dong_cd and (not is_sgg_level_code(area_cd)):
        mapping = choose_by_admin_dong_name(mapper, ctpv_nm, raw_sgg_nm, emd_nm, reference_ymd)
        if mapping:
            adstr_dong_cd = mapping.admin_dong_code
            ctpv_nm = mapping.sido_name or ctpv_nm
            mapped_sg_nm, mapped_sgg_nm = split_sgg_name(mapping.sido_name, mapping.sigungu_name)
            sg_nm = mapped_sg_nm
            sgg_nm = mapped_sgg_nm
            emd_nm = mapping.eup_myeon_dong_name or emd_nm
    if not area_cd and (not adstr_dong_cd):
        area_cd = choose_sgg_code_by_name(mapper, ctpv_nm, raw_sgg_nm, reference_ymd)
    ctpv_cd, sg_cd, sgg_cd = derive_codes(area_cd or adstr_dong_cd, ctpv_nm, sg_nm, sgg_nm)
    return AreaInfo(zone_no=zone_no, ctpv_cd=ctpv_cd, ctpv_nm=ctpv_nm, sg_cd=sg_cd, sg_nm=sg_nm, sgg_cd=sgg_cd, sgg_nm=sgg_nm, adstr_dong_cd=adstr_dong_cd, adstr_dong_nm=emd_nm)

def match_region_sheet(sheet_name: str, region_name: str) -> bool:
    if region_name == '수도권':
        return '수도' in sheet_name or sheet_name.startswith('Sheet') or '존체계' in sheet_name
    if region_name == '부산울산권':
        return '부산' in sheet_name or '울산' in sheet_name
    if region_name == '대구광역권':
        return '대구' in sheet_name
    if region_name == '대전세종충청권':
        return '대전' in sheet_name or '충청' in sheet_name
    if region_name == '광주광역권':
        return '광주' in sheet_name
    if region_name == '제주권':
        return '제주' in sheet_name or '존코드' in sheet_name
    return True

def find_header_row(rows: list[tuple[object, ...]]) -> tuple[int, list[str]] | None:
    for idx, row in enumerate(rows):
        header = [str(value).strip() if value is not None else '' for value in row]
        if '시도' in header and '시군구' in header:
            return (idx, header)
    return None

def find_zone_column(header: list[str]) -> int | None:
    priority_names = ['권역 존체계_읍면동', '대전충청세종권존체계', '대전충청권존체계', '대구광역권존체계', '부산울산권존체계', '광주광역권존체계', '제주권존체계', '존코드', '존번호', 'TAZ']
    for name in priority_names:
        if name in header:
            return header.index(name)
    for idx, name in enumerate(header):
        if ('존체계' in name or name == 'TAZ') and '전국' not in name and ('지역간' not in name):
            return idx
    return None

def find_admin_code_column(header: list[str]) -> int | None:
    for idx, name in enumerate(header):
        if '행정기관코드' in name or '행정동코드' in name or name == '10code':
            return idx
    return None

def read_zone_map_from_xlsx(path: Path, region_name: str, mapper: AdminDongMapper, reference_ymd: str | None, region_baseline=None) -> dict[int, AreaInfo]:
    def area(zone_no,province,district,emd,**kwargs):
        if region_baseline:
            values=region_baseline.od_area(zone_no,province,district,emd,**kwargs)
            if values is not None:
                return AreaInfo(zone_no,*values)
        info=build_area_info(zone_no,province,district,emd,mapper,**kwargs)
        if region_baseline:
            hierarchy=region_baseline.od_hierarchy(province,district,kwargs.get('reference_ymd'))
            if hierarchy is not None:
                return AreaInfo(zone_no,*hierarchy,info.adstr_dong_cd,info.adstr_dong_nm)
        return info
    workbook = load_openpyxl_workbook(path, read_only=True, data_only=True)
    zone_map: dict[int, AreaInfo] = {}
    try:
        for worksheet in workbook.worksheets:
            sample_rows = list(worksheet.iter_rows(min_row=1, max_row=min(10, worksheet.max_row), values_only=True))
            header_info = find_header_row(sample_rows)
            if header_info is None and region_name == '수도권' and (worksheet.title == 'Sheet2'):
                for row in worksheet.iter_rows(min_row=2, values_only=True):
                    zone_no = normalize_int(row[5] if len(row) > 5 else None)
                    if zone_no is None:
                        continue
                    zone_map[zone_no] = area(zone_no, row[2] if len(row) > 2 else None, row[3] if len(row) > 3 else None, row[4] if len(row) > 4 else None, admin_code=row[6] if len(row) > 6 else None, reference_ymd=reference_ymd)
                continue
            if header_info is None:
                continue
            if len(workbook.worksheets) > 1 and (not match_region_sheet(worksheet.title, region_name)):
                continue
            header_row_idx, header = header_info
            zone_col = find_zone_column(header)
            if zone_col is None:
                continue
            sido_col = header.index('시도')
            sgg_col = header.index('시군구')
            emd_col = None
            for candidate in ('행정동', '행정구역명'):
                if candidate in header:
                    emd_col = header.index(candidate)
                    break
            admin_col = find_admin_code_column(header)
            for row in worksheet.iter_rows(min_row=header_row_idx + 2, values_only=True):
                zone_no = normalize_int(row[zone_col] if zone_col < len(row) else None)
                if zone_no is None:
                    continue
                zone_map[zone_no] = area(zone_no, row[sido_col] if sido_col < len(row) else None, row[sgg_col] if sgg_col < len(row) else None, row[emd_col] if emd_col is not None and emd_col < len(row) else None, admin_code=row[admin_col] if admin_col is not None and admin_col < len(row) else None, reference_ymd=reference_ymd)
    finally:
        workbook.close()
    return zone_map

def discover_packages(input_dir: Path) -> list[Path]:
    return sorted((path for path in input_dir.glob('*년/*') if path.is_dir() and (path / '4. OD').exists()))

def select_source_files(package_dir: Path, target_years: set[str], format_filter: str) -> list[Path]:
    od_dir = package_dir / '4. OD'
    files = sorted((path for path in od_dir.iterdir() if path.is_file() and (not path.name.startswith('~$'))))
    selected: list[Path] = []
    for path in files:
        suffix = path.suffix.lower()
        if format_filter != 'all' and suffix.lstrip('.').lower() != format_filter.lower():
            if not (format_filter.lower() == 'out' and suffix == '.out'):
                continue
        if suffix == '.xlsx':
            if '주수단' in path.name:
                continue
            projection_match = re.search('(20[0-9]{2})_(20[0-9]{2})', path.name)
            if projection_match and projection_match.group(2) not in target_years:
                continue
            base_year_match = re.search('(20[0-9]{2})_기준연도', path.name)
            if base_year_match and base_year_match.group(1) not in target_years:
                continue
            selected.append(path)
        elif suffix == '.xlsb':
            selected.append(path)
        elif suffix == '.out':
            if not re.fullmatch('ODTRIP[0-9]{2}_F\\.OUT', path.name, flags=re.IGNORECASE):
                continue
            file_year = f"20{re.search('ODTRIP([0-9]{2})_F', path.name, flags=re.IGNORECASE).group(1)}"
            if file_year in target_years:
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

def find_total_column(header: list[str]) -> int | None:
    for name in ('총목적', '합계'):
        if name in header:
            return header.index(name)
    return None

def find_origin_dest_columns(header: list[str]) -> tuple[int | None, int | None]:
    origin_col = None
    dest_col = None
    for name in ('출발존', '출발'):
        if name in header:
            origin_col = header.index(name)
            break
    for name in ('도착존', '도착'):
        if name in header:
            dest_col = header.index(name)
            break
    return (origin_col, dest_col)

def make_record(stdr_yr: str, region_name: str, origin: AreaInfo, dest: AreaInfo, trvl_qty: Decimal | None, src_file_fmt: str) -> dict[str, object]:
    return {'stdr_yr': stdr_yr, 'rgn_nm': region_name, 'dptr_ctpv_cd': origin.ctpv_cd, 'dptr_ctpv_nm': origin.ctpv_nm, 'dptr_sg_cd': origin.sg_cd, 'dptr_sg_nm': origin.sg_nm, 'dptr_sgg_cd': origin.sgg_cd, 'dptr_sgg_nm': origin.sgg_nm, 'dptr_adstr_dong_cd': origin.adstr_dong_cd, 'dptr_adstr_dong_nm': origin.adstr_dong_nm, 'arvl_ctpv_cd': dest.ctpv_cd, 'arvl_ctpv_nm': dest.ctpv_nm, 'arvl_sg_cd': dest.sg_cd, 'arvl_sg_nm': dest.sg_nm, 'arvl_sgg_cd': dest.sgg_cd, 'arvl_sgg_nm': dest.sgg_nm, 'arvl_adstr_dong_cd': dest.adstr_dong_cd, 'arvl_adstr_dong_nm': dest.adstr_dong_nm, 'prps_nm': '총목적', 'trvl_qty': trvl_qty, 'src_file_fmt': src_file_fmt}

def parse_xlsx_records(path: Path, sheet_name: str, stdr_yr: str, region_name: str, zone_map: dict[int, AreaInfo], max_source_rows: int | None, unit_id: str, skip_until_row: int) -> Iterator[tuple[dict[str, object] | None, LoadStats, SourcePosition | None]]:
    workbook = load_openpyxl_workbook(path, read_only=True, data_only=True)
    try:
        worksheet = workbook[sheet_name]
        header = [str(value).strip() if value is not None else '' for value in next(worksheet.iter_rows(min_row=1, max_row=1, values_only=True))]
        origin_col, dest_col = find_origin_dest_columns(header)
        total_col = find_total_column(header)
        if origin_col is None or dest_col is None or total_col is None:
            raise RuntimeError(f'OD 시트 헤더를 해석할 수 없습니다: {path} / {sheet_name} / {header}')
        for row_no, row in enumerate(worksheet.iter_rows(min_row=2, values_only=True), start=1):
            if row_no <= skip_until_row:
                continue
            if max_source_rows is not None and row_no > max_source_rows:
                break
            position = SourcePosition(unit_id, f'{path} / {sheet_name}', row_no)
            row_stats = LoadStats(source_rows=1)
            origin_zone = normalize_int(row[origin_col] if origin_col < len(row) else None)
            dest_zone = normalize_int(row[dest_col] if dest_col < len(row) else None)
            if origin_zone is None or dest_zone is None:
                row_stats.skipped_rows += 1
                row_stats.invalid_zone_rows += 1
                yield (None, row_stats, position)
                continue
            origin = zone_map.get(origin_zone)
            dest = zone_map.get(dest_zone)
            if origin is None or dest is None:
                row_stats.skipped_rows += 1
                row_stats.missing_zone_rows += 1
                yield (None, row_stats, position)
                continue
            trvl_qty, invalid_count = parse_decimal(row[total_col] if total_col < len(row) else None)
            row_stats.invalid_numeric_values += invalid_count
            yield (make_record(stdr_yr, region_name, origin, dest, trvl_qty, 'XLSX'), row_stats, position)
    finally:
        workbook.close()

def parse_xlsb_records(path: Path, sheet_name: str, stdr_yr: str, region_name: str, zone_map: dict[int, AreaInfo], max_source_rows: int | None, unit_id: str, skip_until_row: int) -> Iterator[tuple[dict[str, object] | None, LoadStats, SourcePosition | None]]:
    workbook = load_calamine_workbook(path)
    sheet = workbook.get_sheet_by_name(sheet_name)
    rows = sheet.to_python(skip_empty_area=False)
    if not rows:
        return
    header = [str(value).strip() if value is not None else '' for value in rows[0]]
    origin_col, dest_col = find_origin_dest_columns(header)
    total_col = find_total_column(header)
    if origin_col is None or dest_col is None or total_col is None:
        raise RuntimeError(f'OD 시트 헤더를 해석할 수 없습니다: {path} / {sheet_name} / {header}')
    for row_no, row in enumerate(rows[1:], start=1):
        if row_no <= skip_until_row:
            continue
        if max_source_rows is not None and row_no > max_source_rows:
            break
        position = SourcePosition(unit_id, f'{path} / {sheet_name}', row_no)
        row_stats = LoadStats(source_rows=1)
        origin_zone = normalize_int(row[origin_col] if origin_col < len(row) else None)
        dest_zone = normalize_int(row[dest_col] if dest_col < len(row) else None)
        if origin_zone is None or dest_zone is None:
            row_stats.skipped_rows += 1
            row_stats.invalid_zone_rows += 1
            yield (None, row_stats, position)
            continue
        origin = zone_map.get(origin_zone)
        dest = zone_map.get(dest_zone)
        if origin is None or dest is None:
            row_stats.skipped_rows += 1
            row_stats.missing_zone_rows += 1
            yield (None, row_stats, position)
            continue
        trvl_qty, invalid_count = parse_decimal(row[total_col] if total_col < len(row) else None)
        row_stats.invalid_numeric_values += invalid_count
        yield (make_record(stdr_yr, region_name, origin, dest, trvl_qty, 'XLSB'), row_stats, position)

def parse_out_line(line: str) -> list[str]:
    return line.replace(',', ' ').split()

def parse_out_records(path: Path, stdr_yr: str, region_name: str, zone_map: dict[int, AreaInfo], max_source_rows: int | None, unit_id: str, skip_until_row: int) -> Iterator[tuple[dict[str, object] | None, LoadStats, SourcePosition | None]]:
    with path.open('r', encoding='utf-8', errors='replace') as source:
        for row_no, line in enumerate(source, start=1):
            if row_no <= skip_until_row:
                continue
            if max_source_rows is not None and row_no > max_source_rows:
                break
            position = SourcePosition(unit_id, str(path), row_no)
            row_stats = LoadStats(source_rows=1)
            values = parse_out_line(line)
            if len(values) < 9:
                row_stats.skipped_rows += 1
                row_stats.short_row_rows += 1
                yield (None, row_stats, position)
                continue
            if len(values) >= 14:
                origin_zone = normalize_int(values[0])
                dest_zone = normalize_int(values[3])
                numeric_values = values[6:]
            else:
                origin_zone = normalize_int(values[0])
                dest_zone = normalize_int(values[2])
                numeric_values = values[4:]
            origin = zone_map.get(origin_zone or -1)
            dest = zone_map.get(dest_zone or -1)
            if origin_zone is None or dest_zone is None:
                row_stats.skipped_rows += 1
                row_stats.invalid_zone_rows += 1
                yield (None, row_stats, position)
                continue
            if origin is None or dest is None:
                row_stats.skipped_rows += 1
                row_stats.missing_zone_rows += 1
                yield (None, row_stats, position)
                continue
            trvl_qty, invalid_count = sum_decimal_values(numeric_values)
            row_stats.invalid_numeric_values += invalid_count
            yield (make_record(stdr_yr, region_name, origin, dest, trvl_qty, 'OUT'), row_stats, position)

def add_stats(target: LoadStats, source: LoadStats) -> None:
    target.source_files += source.source_files
    target.source_rows += source.source_rows
    target.skipped_rows += source.skipped_rows
    target.invalid_zone_rows += source.invalid_zone_rows
    target.short_row_rows += source.short_row_rows
    target.missing_zone_rows += source.missing_zone_rows
    target.invalid_numeric_values += source.invalid_numeric_values
    target.unsupported_files += source.unsupported_files

def log_unit_stats(unit_label: str | None, stats: LoadStats) -> None:
    if unit_label is None or stats.source_rows == 0:
        return
    LOGGER.info(f'dry-run 단위 요약: {unit_label} / 원천 {stats.source_rows:,}행, 적재 예정 {stats.insert_rows:,}행, 스킵 {stats.skipped_rows:,}행 (출도착존 비정상 {stats.invalid_zone_rows:,}, OUT 짧은 행 {stats.short_row_rows:,}, 존체계 매핑 누락 {stats.missing_zone_rows:,}, 비표준 숫자 {stats.invalid_numeric_values:,})')

def flush_batch(channel, table_name: str, batch: list[dict[str, object]]) -> int:
    count = channel.write_rows(table_name, INSERT_COLUMNS, batch, source_srid=None)
    return count

def iter_package_records(package_dir: Path, mapper: AdminDongMapper, *, format_filter: str, target_year_filter: set[str] | None, max_source_rows: int | None, checkpoint: dict[str, Any], resume: bool,region_baseline=None) -> Iterator[tuple[dict[str, object] | None, LoadStats, SourcePosition | None]]:
    folder_years = parse_target_years(package_dir.parent.name)
    if target_year_filter:
        folder_years = folder_years & target_year_filter
    if not folder_years:
        return
    region_name = detect_region_name(package_dir)
    reference_ymd = f'{min(folder_years)}0101'
    zone_files = sorted((path for path in (package_dir / '1. 존체계').glob('*.xlsx') if not path.name.startswith('~$')))
    zone_map: dict[int, AreaInfo] = {}
    if zone_files and region_baseline is None:
        zone_map = read_zone_map_from_xlsx(zone_files[0], region_name, mapper, reference_ymd,region_baseline)
    dated_zone_maps={}
    def zones_for_year(year):
        if region_baseline is None or not zone_files:
            return zone_map
        if year not in dated_zone_maps:
            dated_zone_maps[year]=read_zone_map_from_xlsx(zone_files[0],region_name,mapper,year+'0101',region_baseline)
        return dated_zone_maps[year]
    if not zone_map:
        LOGGER.info(f'존체계 매핑을 찾지 못했습니다: {package_dir}')
    for source_file in select_source_files(package_dir, folder_years, format_filter):
        fmt = detect_file_format(source_file)
        file_stats = LoadStats(source_files=1)
        yield (None, file_stats, None)
        LOGGER.info(f'원천 파일 처리 시작: {source_file}')
        if fmt in {'XLSX', 'XLSB'}:
            sheets = target_sheet_names(source_file, folder_years)
            if not sheets:
                LOGGER.info(f'대상연도 시트를 찾지 못해 건너뜁니다: {source_file}')
                continue
            for sheet_name in sheets:
                stdr_yr = normalize_year(sheet_name)
                if stdr_yr is None:
                    continue
                unit_id = source_unit_id(source_file, sheet_name)
                if resume and is_completed_unit(checkpoint, unit_id):
                    LOGGER.info(f'체크포인트 완료 단위를 건너뜁니다: {source_file} / {sheet_name}')
                    continue
                skip_until_row = checkpoint_offset(checkpoint, unit_id) if resume else 0
                if skip_until_row:
                    LOGGER.info(f'체크포인트 이후부터 재개합니다: {source_file} / {sheet_name} / {skip_until_row:,}행 이후')
                parser = parse_xlsx_records if fmt == 'XLSX' else parse_xlsb_records
                for record, row_stats, position in parser(source_file, sheet_name, stdr_yr, region_name, zones_for_year(stdr_yr), max_source_rows, unit_id, skip_until_row):
                    yield (record, row_stats, position)
        elif fmt == 'OUT':
            stdr_yr_match = re.search('ODTRIP([0-9]{2})_F', source_file.name, flags=re.IGNORECASE)
            if not stdr_yr_match:
                continue
            stdr_yr = f'20{stdr_yr_match.group(1)}'
            unit_id = source_unit_id(source_file, stdr_yr)
            if resume and is_completed_unit(checkpoint, unit_id):
                LOGGER.info(f'체크포인트 완료 단위를 건너뜁니다: {source_file}')
                continue
            skip_until_row = checkpoint_offset(checkpoint, unit_id) if resume else 0
            if skip_until_row:
                LOGGER.info(f'체크포인트 이후부터 재개합니다: {source_file} / {skip_until_row:,}행 이후')
            for record, row_stats, position in parse_out_records(source_file, stdr_yr, region_name, zones_for_year(stdr_yr), max_source_rows, unit_id, skip_until_row):
                yield (record, row_stats, position)
        else:
            yield (None, LoadStats(unsupported_files=1), None)

def process_data(input_dir: Path, mapping_csv: Path, table_name: str, output, batch_size: int, dry_run: bool, truncate: bool, format_filter: str, target_years: set[str] | None, max_source_rows: int | None, checkpoint_file: Path, resume: bool, reset_checkpoint_flag: bool) -> LoadStats:
    mapper = AdminDongMapper.from_csv(mapping_csv, include_retired=True)
    packages = discover_packages(input_dir)
    stats = LoadStats()
    batch: list[dict[str, object]] = []
    channel = None if output is None else output.channel()
    checkpoint = load_checkpoint(checkpoint_file, resume)
    current_unit_id: str | None = None
    current_unit_label: str | None = None
    current_unit_stats = LoadStats()
    pending_batch_position: SourcePosition | None = None

    def flush_current_batch() -> None:
        nonlocal pending_batch_position
        if dry_run or not batch:
            return
        stats.insert_rows += flush_batch(channel, table_name, batch)
        if pending_batch_position is not None:
            update_checkpoint_offset(checkpoint, pending_batch_position)
            save_checkpoint(checkpoint_file, checkpoint)
        LOGGER.info(f'배치 적재 완료: 누적 {stats.insert_rows:,}행')
        batch.clear()
        pending_batch_position = None

    def mark_current_unit_completed() -> None:
        if dry_run or current_unit_id is None:
            return
        mark_checkpoint_completed(checkpoint, current_unit_id)
        save_checkpoint(checkpoint_file, checkpoint)
        LOGGER.info(f'체크포인트 단위 완료: {current_unit_label or current_unit_id}')

    def finish_current_unit_for_dry_run() -> None:
        nonlocal current_unit_stats
        if not dry_run:
            return
        log_unit_stats(current_unit_label, current_unit_stats)
        current_unit_stats = LoadStats()
    try:
        if not dry_run and (reset_checkpoint_flag or truncate):
            reset_checkpoint(checkpoint_file)
            checkpoint = {'unit_offsets': {}, 'completed_units': []}
        if channel is not None and truncate:
            LOGGER.info(f'테이블 비우기 시작: {table_name}')
            LOGGER.info(f'테이블 비우기 완료: {table_name}')
        for package_dir in packages:
            LOGGER.info(f'패키지 처리 시작: {package_dir}')
            for record, row_stats, position in iter_package_records(package_dir, mapper, format_filter=format_filter, target_year_filter=target_years, max_source_rows=max_source_rows, checkpoint=checkpoint, resume=resume):
                add_stats(stats, row_stats)
                if position is not None and position.unit_id != current_unit_id:
                    flush_current_batch()
                    mark_current_unit_completed()
                    finish_current_unit_for_dry_run()
                    current_unit_id = position.unit_id
                    current_unit_label = position.unit_label
                if dry_run and position is not None:
                    add_stats(current_unit_stats, row_stats)
                if record is None:
                    continue
                if dry_run:
                    stats.insert_rows += 1
                    current_unit_stats.insert_rows += 1
                    continue
                batch.append(record)
                pending_batch_position = position
                if len(batch) >= batch_size:
                    flush_current_batch()
        flush_current_batch()
        mark_current_unit_completed()
        finish_current_unit_for_dry_run()
    except Exception:
        if output is not None and (not output.closed):
            pass
        LOGGER.exception('적재 중 오류가 발생하여 트랜잭션을 롤백했습니다.')
        raise
    finally:
        if channel is not None:
            channel.close()
    return stats
