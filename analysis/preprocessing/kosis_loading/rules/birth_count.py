from __future__ import annotations

from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Any
import re
from .reference import (
    ADMIN_CODE_PATH,
    ADMIN_DONG_CODE_PATH,
    CHUNGBUK_FISCAL_INDEPENDENCE_CODE_NAME_MAP,
    build_nationwide_kosis_sgg_mappings,
    load_admin_code_mapping,
    load_admin_dong_sgg_mapping,
)


INSERT_COLUMNS = ["sgg_cd", "ctpv_nm", "sgg_nm", "stdr_yr", "brth_cnt", "tot_fert_rt"]

BRTH_CNT_ITEM_NAME = "출생아수"

TOT_FERT_RT_ITEM_NAME = "합계출산율"

EXCLUDED_RAW_CODES = {
    # KOSIS contains Cheongju city totals together with district rows.
    # Keep district-level rows because this table is standardized at 시군구 level.
    "33040",
}

RAW_CODE_OVERRIDES = {
    "33041": ("43111", "충청북도", "청주시 상당구"),
    "33042": ("43112", "충청북도", "청주시 서원구"),
    "33043": ("43113", "충청북도", "청주시 흥덕구"),
    "33044": ("43114", "충청북도", "청주시 청원구"),
}


def blank_to_none(value: str | None) -> str | None:
    normalized = str(value or "").strip()
    return normalized or None


def parse_int(value: str | None) -> int | None:
    normalized = str(value or "").replace(",", "").strip()
    if not normalized or normalized in {"-", "."}:
        return None
    try:
        return int(Decimal(normalized))
    except (InvalidOperation, ValueError):
        return None


def parse_decimal(value: str | None) -> Decimal | None:
    normalized = str(value or "").replace(",", "").strip()
    if not normalized or normalized in {"-", "."}:
        return None
    try:
        return Decimal(normalized)
    except InvalidOperation:
        return None


def build_sgg_mapping(
    rows: list[dict[str, str]],
) -> tuple[dict[str, tuple[str, str]], dict[str, str]]:
    admin_code_mapping = load_admin_code_mapping(ADMIN_CODE_PATH, 5)
    return build_nationwide_kosis_sgg_mappings(rows, admin_code_mapping)


def normalize_sgg_code(raw_code: str, normalized_code_mapping: dict[str, str]) -> str:
    normalized = normalized_code_mapping.get(raw_code, raw_code)
    return (
        normalized.zfill(5)
        if normalized.isdigit() and len(normalized) < 5
        else normalized
    )


def transform_rows(
    source_rows: list[dict[str, str]],
    effective_admin_code_mapping: dict[str, tuple[str, str]],
    normalized_code_mapping: dict[str, str],
) -> tuple[list[dict[str, object]], int, int]:
    rows_by_key: dict[tuple[str, str], dict[str, object]] = {}
    skipped_rows = 0
    invalid_numeric_count = 0

    for source_row in source_rows:
        raw_code = str(source_row.get("C1", "")).strip()
        stdr_yr = str(source_row.get("PRD_DE", "")).strip()
        item_name = str(source_row.get("ITM_NM", "")).strip()
        if raw_code in EXCLUDED_RAW_CODES:
            continue
        names = effective_admin_code_mapping.get(raw_code)
        override = RAW_CODE_OVERRIDES.get(raw_code)
        if override is not None:
            sgg_cd, ctpv_nm, sgg_nm = override
            names = (ctpv_nm, sgg_nm)
        else:
            sgg_cd = normalize_sgg_code(raw_code, normalized_code_mapping)

        if len(sgg_cd) != 5 or len(stdr_yr) != 4 or names is None:
            skipped_rows += 1
            continue

        raw_value = source_row.get("DT")
        if item_name == BRTH_CNT_ITEM_NAME:
            parsed_value = parse_int(raw_value)
            if parsed_value is None and blank_to_none(raw_value) not in {
                None,
                "-",
                ".",
            }:
                invalid_numeric_count += 1
            if parsed_value is None:
                continue
            value_column = "brth_cnt"
        elif item_name == TOT_FERT_RT_ITEM_NAME:
            parsed_value = parse_decimal(raw_value)
            if parsed_value is None and blank_to_none(raw_value) not in {
                None,
                "-",
                ".",
            }:
                invalid_numeric_count += 1
            if parsed_value is None:
                continue
            value_column = "tot_fert_rt"
        else:
            skipped_rows += 1
            continue

        ctpv_nm, sgg_nm = names
        key = (sgg_cd, stdr_yr)
        row = rows_by_key.setdefault(
            key,
            {
                "sgg_cd": sgg_cd,
                "ctpv_nm": ctpv_nm,
                "sgg_nm": blank_to_none(sgg_nm),
                "stdr_yr": stdr_yr,
                "brth_cnt": None,
                "tot_fert_rt": None,
            },
        )
        row["ctpv_nm"] = ctpv_nm
        row["sgg_nm"] = blank_to_none(sgg_nm)
        row[value_column] = parsed_value

    return list(rows_by_key.values()), skipped_rows, invalid_numeric_count
