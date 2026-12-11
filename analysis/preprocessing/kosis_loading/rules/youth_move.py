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


TARGET_ITEMS = {
    "청년순이동률(19~34세)": "youth_nt_mvmn_rt",
    "청년순이동(19~34세)": "youth_nt_mvmn_cnt",
    "청년연앙인구(19~34세)": "youth_midyr_popltn",
}

INSERT_COLUMNS = [
    "sgg_cd",
    "ctpv_nm",
    "sgg_nm",
    "stdr_yr",
    "youth_nt_mvmn_rt",
    "youth_nt_mvmn_cnt",
    "youth_midyr_popltn",
]


def blank_to_none(value: object) -> str | None:
    normalized = str(value or "").strip()
    if not normalized or normalized.lower() in {"nan", "none", "null"}:
        return None
    return normalized


def parse_decimal(value: object) -> Decimal | None:
    normalized = str(value or "").replace(",", "").strip()
    if not normalized or normalized in {"-", "."}:
        return None
    try:
        return Decimal(normalized)
    except InvalidOperation:
        return None


def build_region_mapping(
    rows: list[dict[str, str]], admin_code_path: Path
) -> tuple[dict[str, tuple[str, str]], dict[str, str]]:
    admin_code_mapping = load_admin_dong_sgg_mapping(admin_code_path)
    return build_nationwide_kosis_sgg_mappings(rows, admin_code_mapping)


def transform_rows(
    rows: list[dict[str, str]],
    *,
    admin_code_path: Path,
) -> tuple[list[dict[str, Any]], int, int]:
    region_name_mapping, normalized_code_mapping = build_region_mapping(
        rows, admin_code_path
    )
    grouped: dict[tuple[str, str], dict[str, Any]] = {}
    skipped_rows = 0
    invalid_numeric_values = 0

    for row in rows:
        item_name = str(row.get("C2_NM", "")).strip()
        target_column = TARGET_ITEMS.get(item_name)
        if target_column is None:
            continue

        raw_sgg_cd = str(row.get("C1", "")).strip()
        stdr_yr = str(row.get("PRD_DE", "")).strip()
        if not raw_sgg_cd or len(stdr_yr) != 4:
            skipped_rows += 1
            continue

        sgg_cd = normalized_code_mapping.get(raw_sgg_cd, raw_sgg_cd).zfill(5)
        ctpv_nm, sgg_nm = region_name_mapping.get(raw_sgg_cd, ("", ""))
        if not ctpv_nm:
            skipped_rows += 1
            continue

        key = (sgg_cd, stdr_yr)
        if key not in grouped:
            grouped[key] = {
                "sgg_cd": sgg_cd,
                "ctpv_nm": ctpv_nm,
                "sgg_nm": sgg_nm or None,
                "stdr_yr": stdr_yr,
                "youth_nt_mvmn_rt": None,
                "youth_nt_mvmn_cnt": None,
                "youth_midyr_popltn": None,
            }

        parsed_value = parse_decimal(row.get("DT"))
        if parsed_value is None and blank_to_none(row.get("DT")) is not None:
            invalid_numeric_values += 1
        if parsed_value is None and grouped[key][target_column] is not None:
            continue
        grouped[key][target_column] = parsed_value

    return (
        sorted(
            grouped.values(), key=lambda record: (record["sgg_cd"], record["stdr_yr"])
        ),
        skipped_rows,
        invalid_numeric_values,
    )
