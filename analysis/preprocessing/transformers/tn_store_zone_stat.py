from __future__ import annotations
import argparse
import csv
import os
import re
from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal, InvalidOperation
from pathlib import Path
DEFAULT_INPUT_DIR = Path('output/상권 정보/충청북도')
DEFAULT_TABLE_NAME = 'public.tn_store_zone_stat'
DEFAULT_BATCH_SIZE = 5000
INSERT_COLUMNS = ['ctgry_nm', 'induty_nm', 'opn_atmy_grp_cd', 'mng_no', 'lcpmt_date_raw', 'lcpmt_ymd', 'lcpmt_dt', 'clsbiz_date_raw', 'clsbiz_ymd', 'clsbiz_dt', 'sals_stts_nm', 'bplc_nm', 'dat_updt_se', 'dat_updt_pnt_raw', 'dat_updt_ts', 'road_nm_addr', 'dtl_sals_stts_nm', 'dtl_sals_stts_cd', 'sals_stts_cd', 'src_crd_x', 'src_crd_y', 'lotno_addr', 'last_mdfcn_pnt_raw', 'last_mdfcn_ts']

@dataclass
class LoadStats:
    source_files: int = 0
    source_rows: int = 0
    insert_rows: int = 0
    skipped_rows: int = 0
    invalid_date_values: int = 0
    invalid_numeric_values: int = 0
    medical_industry_rows: int = 0

def blank_to_none(value: object | None) -> str | None:
    normalized = str(value or '').strip()
    if not normalized or normalized.lower() in {'null', 'none', 'nan'}:
        return None
    return normalized

def parse_yyyymmdd(value: object | None) -> tuple[str | None, date | None, bool]:
    normalized = blank_to_none(value)
    if normalized is None:
        return (None, None, False)
    numeric = re.sub('\\D', '', normalized)
    if len(numeric) != 8:
        return (None, None, True)
    try:
        parsed = date(int(numeric[:4]), int(numeric[4:6]), int(numeric[6:8]))
    except ValueError:
        return (None, None, True)
    return (numeric, parsed, False)

def parse_timestamp(value: object | None) -> tuple[datetime | None, bool]:
    normalized = blank_to_none(value)
    if normalized is None:
        return (None, False)
    try:
        return (datetime.fromisoformat(normalized.replace('T', ' ')), False)
    except ValueError:
        return (None, True)

def parse_decimal(value: object | None) -> tuple[Decimal | None, bool]:
    normalized = blank_to_none(value)
    if normalized is None or normalized in {'-', '.'}:
        return (None, False)
    try:
        return (Decimal(normalized.replace(',', '')), False)
    except InvalidOperation:
        return (None, True)

def parse_file_category(path: Path) -> tuple[str, str]:
    stem = path.stem.strip()
    if '_' not in stem:
        return (stem, stem)
    ctgry_nm, induty_nm = stem.split('_', 1)
    return (ctgry_nm.strip(), induty_nm.strip())

def open_csv_reader(path: Path) -> tuple[csv.DictReader, object]:
    last_error: Exception | None = None
    for encoding in ('utf-8-sig', 'cp949', 'euc-kr'):
        try:
            source = path.open('r', encoding=encoding, newline='')
            source.read(1)
            source.seek(0)
            reader = csv.DictReader(source)
            if reader.fieldnames:
                return (reader, source)
            source.close()
        except Exception as exc:
            last_error = exc
    raise RuntimeError(f'CSV 파일을 읽을 수 없습니다: {path}') from last_error

def transform_row(row: dict[str, str], path: Path, medical_industry_names: dict[str, str] | None=None) -> tuple[dict[str, object] | None, int, int]:
    ctgry_nm, induty_nm = parse_file_category(path)
    mng_no = blank_to_none(row.get('관리번호'))
    if not mng_no:
        return (None, 0, 0)
    if medical_industry_names is not None:
        induty_nm = medical_industry_names.get(mng_no, induty_nm)
    lcpmt_ymd, lcpmt_dt, invalid_lcpmt = parse_yyyymmdd(row.get('인허가일자'))
    clsbiz_ymd, clsbiz_dt, invalid_clsbiz = parse_yyyymmdd(row.get('폐업일자'))
    dat_updt_ts, invalid_dat_updt = parse_timestamp(row.get('데이터갱신시점'))
    last_mdfcn_ts, invalid_last_mdfcn = parse_timestamp(row.get('최종수정시점'))
    src_crd_x, invalid_src_x = parse_decimal(row.get('좌표정보(X)'))
    src_crd_y, invalid_src_y = parse_decimal(row.get('좌표정보(Y)'))
    transformed = {'ctgry_nm': ctgry_nm, 'induty_nm': induty_nm, 'opn_atmy_grp_cd': blank_to_none(row.get('개방자치단체코드')), 'mng_no': mng_no, 'lcpmt_date_raw': blank_to_none(row.get('인허가일자')), 'lcpmt_ymd': lcpmt_ymd, 'lcpmt_dt': lcpmt_dt, 'clsbiz_date_raw': blank_to_none(row.get('폐업일자')), 'clsbiz_ymd': clsbiz_ymd, 'clsbiz_dt': clsbiz_dt, 'sals_stts_nm': blank_to_none(row.get('영업상태명')), 'bplc_nm': blank_to_none(row.get('사업장명')), 'dat_updt_se': blank_to_none(row.get('데이터갱신구분')), 'dat_updt_pnt_raw': blank_to_none(row.get('데이터갱신시점')), 'dat_updt_ts': dat_updt_ts, 'road_nm_addr': blank_to_none(row.get('도로명주소')), 'dtl_sals_stts_nm': blank_to_none(row.get('상세영업상태명')), 'dtl_sals_stts_cd': blank_to_none(row.get('상세영업상태코드')), 'sals_stts_cd': blank_to_none(row.get('영업상태코드')), 'src_crd_x': src_crd_x, 'src_crd_y': src_crd_y, 'lotno_addr': blank_to_none(row.get('지번주소')), 'last_mdfcn_pnt_raw': blank_to_none(row.get('최종수정시점')), 'last_mdfcn_ts': last_mdfcn_ts}
    invalid_date_count = int(invalid_lcpmt) + int(invalid_clsbiz) + int(invalid_dat_updt) + int(invalid_last_mdfcn)
    invalid_numeric_count = int(invalid_src_x) + int(invalid_src_y)
    return (transformed, invalid_date_count, invalid_numeric_count)

def flush_batch(channel, table_name: str, batch: list[dict[str, object]]) -> int:
    count = channel.write_rows(table_name, INSERT_COLUMNS, batch, source_srid=None)
    return count

def iter_input_files(input_dir: Path) -> list[Path]:
    files = sorted(input_dir.glob('*.csv'))
    if not files:
        raise FileNotFoundError(f'CSV 파일을 찾을 수 없습니다: {input_dir}')
    return files

def load_medical_industry_names(channel, files: list[Path]) -> dict[str, str]:
    return channel.medical_industry_names(files)

def process_data(input_dir: Path, table_name: str, output, batch_size: int, dry_run: bool, truncate: bool) -> LoadStats:
    files = iter_input_files(input_dir)
    stats = LoadStats(source_files=len(files))
    channel = None if output is None else output.channel()
    batch: list[dict[str, object]] = []
    try:
        medical_industry_names = None if dry_run else load_medical_industry_names(channel, files)
        if medical_industry_names is not None:
            print(f'의료 세부업종 매핑: {len(medical_industry_names):,}개 관리번호')
        if not dry_run and truncate:
            pass
        for file_index, path in enumerate(files, start=1):
            print(f'파일 처리 시작 {file_index}/{len(files)}: {path.name}')
            reader, source = open_csv_reader(path)
            file_rows = 0
            try:
                for row in reader:
                    stats.source_rows += 1
                    file_rows += 1
                    transformed, invalid_date_count, invalid_numeric_count = transform_row(row, path, medical_industry_names)
                    stats.invalid_date_values += invalid_date_count
                    stats.invalid_numeric_values += invalid_numeric_count
                    if transformed is None:
                        stats.skipped_rows += 1
                        continue
                    if medical_industry_names is not None and transformed['mng_no'] in medical_industry_names:
                        stats.medical_industry_rows += 1
                    if dry_run:
                        stats.insert_rows += 1
                        continue
                    batch.append(transformed)
                    if len(batch) >= batch_size:
                        stats.insert_rows += flush_batch(channel, table_name, batch)
                        batch.clear()
            finally:
                source.close()
            print(f'파일 처리 완료: {path.name} 원천 {file_rows:,}행')
        if not dry_run and batch:
            stats.insert_rows += flush_batch(channel, table_name, batch)
            batch.clear()
    except Exception:
        if output is not None:
            pass
        raise
    finally:
        if channel is not None:
            channel.close()
    return stats
