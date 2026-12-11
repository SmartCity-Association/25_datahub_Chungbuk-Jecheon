from __future__ import annotations
import argparse
import csv
import os
import re
import sys
from dataclasses import dataclass, fields
from decimal import Decimal, InvalidOperation
from pathlib import Path
PROJECT_ROOT = Path(__file__).resolve().parents[1]
SRC_DIR = PROJECT_ROOT / 'src'
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))
from cb.admin_dong_mapping import AdminDongMapper, effective_score, normalize_text
from cb.customLogger import get_logger
DEFAULT_INPUT_DIR = Path('output/등록외국인 지역별 현황')
DEFAULT_MAPPING_CSV = Path('행정동코드_법정동코드 매핑(말소코드포함).csv')
DEFAULT_TABLE_NAME = 'public.tn_rgst_frgnr_rgn_age_stat'
DEFAULT_BATCH_SIZE = 5000
LOGGER = get_logger(Path(__file__).stem, use_file=False)
INSERT_COLUMNS = ['stdr_yr', 'adstr_dong_cd', 'ctpv_nm', 'sg_nm', 'sgg_nm', 'emd_nm', 'gndr_se_cd', 'gndr_se_nm', 'rgst_frgnr_cnt']
TARGET_SHEETS = {'청주': '청주시', '충주시1': '충주시', '제천시1': '제천시', '보은군1': '보은군', '옥천군1': '옥천군', '영동군1': '영동군', '증평군1': '증평군', '진천군1': '진천군', '괴산군1': '괴산군', '음성군1': '음성군', '단양군1': '단양군'}
SOURCE_NAME_CORRECTIONS = {('청주시 흥덕구', '강세제2동'): '강서제2동'}

@dataclass
class LoadStats:
    source_files: int = 0
    source_rows: int = 0
    insert_rows: int = 0
    skipped_rows: int = 0
    exact_duplicate_rows: int = 0
    corrected_name_rows: int = 0
    missing_mapping_rows: int = 0
    invalid_numeric_values: int = 0

def cell_text(value: object) -> str:
    return '' if value is None else str(value).strip()

def parse_int(value: object) -> tuple[int | None, bool]:
    text = cell_text(value).replace(',', '')
    if not text:
        return (None, True)
    try:
        number = Decimal(text)
        if not number.is_finite() or number < 0 or number != number.to_integral_value():
            return (None, True)
        if number > 9223372036854775807:
            return (None, True)
        return (int(number), False)
    except InvalidOperation:
        return (None, True)

def read_target_sheets(path: Path):
    if path.suffix.lower() == '.xls':
        import xlrd
        workbook = xlrd.open_workbook(path, on_demand=True)
        close = workbook.release_resources
        names = workbook.sheet_names()

        def read_rows(name):
            sheet = workbook.sheet_by_name(name)
            return [sheet.row_values(i) for i in range(sheet.nrows)]
    elif path.suffix.lower() == '.xlsx':
        from openpyxl import load_workbook
        workbook = load_workbook(path, read_only=True, data_only=True)
        close = workbook.close
        names = workbook.sheetnames

        def read_rows(name):
            return list(workbook[name].iter_rows(values_only=True))
    else:
        raise ValueError(f'지원하지 않는 엑셀 형식: {path}')
    try:
        selected = {}
        for name in names:
            key = re.sub('[\\s.]', '', name)
            if key in TARGET_SHEETS:
                if key in selected:
                    raise ValueError(f'동일 대상 시트명 중복: {path.name} / {key}')
                selected[key] = name
        missing = TARGET_SHEETS.keys() - selected.keys()
        if missing:
            raise ValueError(f"필수 시군 시트 누락: {path.name} / {', '.join(sorted(missing))}")
        for key, city in TARGET_SHEETS.items():
            yield (selected[key], city, read_rows(selected[key]))
    finally:
        close()

def find_foreigner_total_header(rows) -> tuple[int, int, int]:
    for index, row in enumerate(rows[:20]):
        normalized = [re.sub('\\s+', '', cell_text(v)) for v in row]
        if '구분' not in normalized or '외국인' not in normalized or index + 1 >= len(rows):
            continue
        area_index = normalized.index('구분')
        start = normalized.index('외국인')
        end = next((i for i in range(start + 1, len(row)) if normalized[i]), len(row))
        subheader = rows[index + 1]
        for col in range(start, min(end, len(subheader))):
            if re.sub('\\s+', '', cell_text(subheader[col])) == '계':
                return (index + 2, area_index, col)
    raise ValueError('구분 / 외국인 / 계의 2단 헤더를 찾지 못했습니다.')

def target_excel_files(input_dir: Path, input_file: Path | None) -> list[Path]:
    if input_file is not None:
        return [input_file]
    return sorted((path for path in input_dir.iterdir() if path.suffix.lower() in {'.xls', '.xlsx'} and (not path.name.startswith('~$'))))

def extract_year(path: Path) -> str:
    match = re.search('(?<![0-9])(20[0-9]{2})(?![0-9])', path.name)
    if not match:
        raise RuntimeError(f'파일명에서 기준연도를 찾지 못했습니다: {path.name}')
    return match.group(1)

def split_sg_sgg_name(ctpv_nm: str | None, raw_sgg_nm: str | None) -> tuple[str | None, str | None]:
    if not ctpv_nm or not raw_sgg_nm:
        return (None, None)
    if ctpv_nm == '세종특별자치시':
        return (None, None)
    if ctpv_nm == '서울특별시' or ctpv_nm.endswith('광역시'):
        return (raw_sgg_nm, raw_sgg_nm)
    match = re.fullmatch('(.+시)\\s+(.+구)', raw_sgg_nm)
    if match:
        return (match.group(1), match.group(2))
    match = re.fullmatch('(.+시)(.+구)', raw_sgg_nm)
    if match:
        return (match.group(1), match.group(2))
    return (raw_sgg_nm, raw_sgg_nm)

def normalize_admin_name(value: str) -> str:
    return normalize_text(re.sub('제(?=[0-9]+동)', '', value))

def choose_admin_dong_by_name(mapper, ctpv_nm, sgg_nm, emd_nm, reference_ymd):
    candidates = [mapping for mapping in mapper.mappings_by_area.get((ctpv_nm, sgg_nm), []) if normalize_admin_name(mapping.eup_myeon_dong_name) == normalize_admin_name(emd_nm)]
    if not candidates:
        return None
    best_score = max((effective_score(m, reference_ymd) for m in candidates))
    candidates = [m for m in candidates if effective_score(m, reference_ymd) == best_score]
    if len({m.admin_dong_code for m in candidates}) != 1:
        raise ValueError(f'행정동코드 후보 중복: {ctpv_nm} {sgg_nm} {emd_nm}')
    return candidates[0]

def transform_file(path: Path, mapper: AdminDongMapper, failed_mapping_rows: list[dict[str, object]] | None=None) -> tuple[list[dict[str, object]], LoadStats]:
    stats = LoadStats(source_files=1)
    year = extract_year(path)
    if int(year) < 2017:
        raise ValueError(f'2017년 이후 파일만 지원합니다: {path.name}')
    records = {}
    for sheet_name, city, source_rows in read_target_sheets(path):
        start, area_col, count_col = find_foreigner_total_header(source_rows)
        district = None
        sheet_count = 0
        for row_no, source in enumerate(source_rows[start:], start=start + 1):
            name = re.sub('\\s+', '', cell_text(source[area_col])) if len(source) > area_col else ''
            name = re.sub('(?<=[읍면동])\\d+\\)$', '', name)
            value = source[count_col] if len(source) > count_col else None
            if not name and (not cell_text(value)):
                continue
            if not cell_text(value) and (not re.fullmatch('[가-힣0-9·.]+[읍면동]', name)):
                continue
            stats.source_rows += 1
            if name in {city, '계', '합계', '총계'}:
                stats.skipped_rows += 1
                continue
            if city == '청주시' and name in {'상당구', '서원구', '흥덕구', '청원구'}:
                district = name
                stats.skipped_rows += 1
                continue
            if not re.fullmatch('[가-힣0-9·.]+[읍면동]', name):
                raise ValueError(f'예상하지 못한 지역 행: {path.name} / {sheet_name} / {row_no}행: {name}')
            if city == '청주시' and district is None:
                raise ValueError(f'청주시 구 구분 누락: {sheet_name} / {row_no}행')
            raw_sgg = f'{city} {district}' if district else city
            corrected = SOURCE_NAME_CORRECTIONS.get((raw_sgg, name), name)
            if corrected != name:
                stats.corrected_name_rows += 1
                LOGGER.warning(f'원천 명칭 보정: {path.name} / {sheet_name} / {row_no}행: {name} -> {corrected}')
            count, invalid = parse_int(value)
            if invalid:
                stats.invalid_numeric_values += 1
                raise ValueError(f'외국인 계 값 오류: {path.name} / {sheet_name} / {row_no}행: {value!r}')
            mapping = choose_admin_dong_by_name(mapper, '충청북도', raw_sgg, corrected, f'{year}1231')
            if mapping is None:
                stats.missing_mapping_rows += 1
                LOGGER.error(f'행정동 매핑 누락: {path.name} / {sheet_name} / {row_no}행: {raw_sgg} {name}')
                if failed_mapping_rows is not None:
                    failed_mapping_rows.append({'src_file_nm': path.name, 'sheet_nm': sheet_name, 'row_no': row_no, 'stdr_yr': year, 'src_sgg_nm': raw_sgg, 'src_emd_nm': name})
                continue
            sg_nm, sgg_nm = split_sg_sgg_name('충청북도', raw_sgg)
            record = {'stdr_yr': year, 'adstr_dong_cd': mapping.admin_dong_code, 'ctpv_nm': '충청북도', 'sg_nm': sg_nm, 'sgg_nm': sgg_nm, 'emd_nm': mapping.eup_myeon_dong_name, 'gndr_se_cd': 'T', 'gndr_se_nm': '총계', 'rgst_frgnr_cnt': count}
            key = mapping.admin_dong_code
            if key in records:
                if record != records[key]:
                    raise ValueError(f'동일 연도/행정동의 외국인 수 충돌: {path.name} / {sheet_name} / {row_no}행')
                stats.exact_duplicate_rows += 1
                continue
            records[key] = record
            sheet_count += 1
        if not sheet_count:
            raise ValueError(f'적재 가능한 읍면동이 없는 시트: {path.name} / {sheet_name}')
        LOGGER.info(f'시트 변환 완료: {path.name} / {sheet_name.strip()} / {sheet_count:,}행')
    stats.insert_rows = len(records)
    return (list(records.values()), stats)

def merge_stats(total: LoadStats, current: LoadStats) -> None:
    for field in fields(LoadStats):
        setattr(total, field.name, getattr(total, field.name) + getattr(current, field.name))

def flush_batch(channel, table_name: str, batch: list[dict[str, object]]) -> int:
    count = channel.write_rows(table_name, INSERT_COLUMNS, batch, source_srid=None)
    return count

def process_data(input_dir: Path, input_file: Path | None, mapping_csv: Path, table_name: str, output, batch_size: int, dry_run: bool, truncate: bool, failed_mapping_output_csv: Path | None) -> LoadStats:
    if batch_size <= 0:
        raise ValueError('--batch-size는 1 이상이어야 합니다.')
    if not re.fullmatch('[a-z_][a-z0-9_]*(?:\\.[a-z_][a-z0-9_]*)?', table_name):
        raise ValueError('테이블명은 영문 소문자/숫자/밑줄 및 선택적 스키마명으로 지정하세요.')
    files = target_excel_files(input_dir, input_file)
    if not files:
        raise FileNotFoundError(f'적재할 엑셀 파일이 없습니다: {input_dir}')
    years = [extract_year(path) for path in files]
    if len(years) != len(set(years)):
        raise ValueError('같은 연도 파일이 여러 개입니다. --input-file로 사용할 파일을 지정하세요.')
    mapper = AdminDongMapper.from_csv(mapping_csv, sido_name='충청북도', include_retired=True)
    total_stats = LoadStats()
    failed_mapping_rows = []
    records = []
    for index, path in enumerate(files, start=1):
        LOGGER.info(f'파일 처리 시작 {index}/{len(files)}: {path.name}')
        rows, stats = transform_file(path, mapper, failed_mapping_rows)
        records.extend(rows)
        merge_stats(total_stats, stats)
        LOGGER.info(f'파일 변환 완료: {path.name} 원천 {stats.source_rows:,}행, 적재 대상 {len(rows):,}행')
    if failed_mapping_output_csv is not None:
        failed_mapping_output_csv.parent.mkdir(parents=True, exist_ok=True)
        with failed_mapping_output_csv.open('w', encoding='utf-8-sig', newline='') as target:
            writer = csv.DictWriter(target, fieldnames=['src_file_nm', 'sheet_nm', 'row_no', 'stdr_yr', 'src_sgg_nm', 'src_emd_nm'])
            writer.writeheader()
            writer.writerows(failed_mapping_rows)
    if failed_mapping_rows:
        raise ValueError(f'행정동 매핑 누락 {len(failed_mapping_rows)}행: 적재하지 않았습니다. 로그/누락 목록을 확인하세요.')
    if dry_run:
        return total_stats
    if output is None:
        raise ValueError('DB 연결이 필요합니다.')
    channel = output.channel()
    try:
        if truncate:
            pass
        for offset in range(0, len(records), batch_size):
            flush_batch(channel, table_name, records[offset:offset + batch_size])
    except Exception:
        if not output.closed:
            pass
        LOGGER.exception('적재 중 오류가 발생하여 트랜잭션을 롤백했습니다.')
        raise
    finally:
        channel.close()
    return total_stats
