from __future__ import annotations
import argparse
import os
from pathlib import Path
import pandas as pd
DEFAULT_INPUT_XLSX = Path('output/한국표준산업분류(11차) 매핑표.xlsx')
DEFAULT_SHEET_NAME = '별첨2.한국표준산업분류(11차) 매핑표'
DEFAULT_TABLE_NAME = 'public.tn_induty_ksic_map_stat'
DEFAULT_BATCH_SIZE = 1000
KSIC_CL_NO = 11
SOURCE_COLUMN_MAP = {'ry_l_cd': 'induty_lclas_cd', 'ry_l_nm': 'induty_lclas_nm', 'ry_m_cd': 'induty_mlsfc_cd', 'ry_m_nm': 'induty_mlsfc_nm', 'ry_s_cd': 'induty_sclas_cd', 'ry_s_nm': 'induty_sclas_nm', '11차 대분류 코드': 'ksic_lclas_cd', '11차 대분류': 'ksic_lclas_nm', '11차 중분류 코드': 'ksic_mlsfc_cd', '11차 중분류': 'ksic_mlsfc_nm', '11차 소분류 코드': 'ksic_sclas_cd', '11차 소분류': 'ksic_sclas_nm'}
INSERT_COLUMNS = ['induty_lclas_cd', 'induty_lclas_nm', 'induty_mlsfc_cd', 'induty_mlsfc_nm', 'induty_sclas_cd', 'induty_sclas_nm', 'ksic_cl_no', 'ksic_lclas_cd', 'ksic_lclas_nm', 'ksic_mlsfc_cd', 'ksic_mlsfc_nm', 'ksic_sclas_cd', 'ksic_sclas_nm']

def blank_to_none(value: object) -> str | None:
    normalized = str(value or '').strip()
    if not normalized or normalized.lower() in {'nan', 'none', 'null'}:
        return None
    return normalized

def read_rows(input_xlsx: Path, sheet_name: str) -> list[dict[str, str | None]]:
    df = pd.read_excel(input_xlsx, sheet_name=sheet_name, dtype=str)
    missing_columns = [column for column in SOURCE_COLUMN_MAP if column not in df.columns]
    if missing_columns:
        raise RuntimeError(f"필수 컬럼이 없습니다: {', '.join(missing_columns)}")
    rows: list[dict[str, str | None]] = []
    for source_row in df.to_dict(orient='records'):
        row = {target_column: blank_to_none(source_row.get(source_column)) for source_column, target_column in SOURCE_COLUMN_MAP.items()}
        row['ksic_cl_no'] = KSIC_CL_NO
        if all((row[column] is None for column in SOURCE_COLUMN_MAP.values())):
            continue
        rows.append(row)
    return rows

def flush_batch(channel, table_name: str, batch: list[dict[str, str | None]]) -> int:
    count = channel.write_rows(table_name, INSERT_COLUMNS, batch, source_srid=None)
    return count

def process_data(input_xlsx: Path, sheet_name: str, table_name: str, output, batch_size: int, dry_run: bool, truncate: bool) -> tuple[int, int]:
    rows = read_rows(input_xlsx, sheet_name)
    if dry_run:
        return (len(rows), len(rows))
    loaded_rows = 0
    with output.channel() as channel:
        if truncate:
            pass
        for idx in range(0, len(rows), batch_size):
            batch = rows[idx:idx + batch_size]
            loaded_rows += flush_batch(channel, table_name, batch)
    return (len(rows), loaded_rows)
