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


INSERT_COLUMNS = [
    "sgg_cd",
    "ctpv_nm",
    "sgg_nm",
    "stdr_yr",
    "gndr",
    "dcsd_cnt",
    "mrtrt",
    "age_std_mrtrt",
]

DCSD_CNT_ITEM_NAME = "사망자수"

MRTRT_ITEM_NAME = "사망률"

AGE_STD_MRTRT_ITEM_NAME = "연령표준화 사망률"

LOCAL_NAME_ALIASES = {
    ("경상남도", "통합창원시"): ("경상남도", "창원시"),
}

RAW_CODE_OVERRIDES = {
    "31051": ("41192", ("경기도", "부천시 원미구")),
    "31052": ("41194", ("경기도", "부천시 소사구")),
    "31053": ("41196", ("경기도", "부천시 오정구")),
    "37011": ("47111", ("경상북도", "포항시 남구")),
    "37012": ("47113", ("경상북도", "포항시 북구")),
    "38110": ("48120", ("경상남도", "창원시")),
}


def blank_to_none(value: str | None) -> str | None:
    normalized = str(value or "").strip()
    return normalized or None


def parse_gender(value: str | None) -> str | None:
    normalized = blank_to_none(value)
    if normalized == "남자":
        return "M"
    if normalized == "여자":
        return "F"
    if normalized == "계":
        return "T"
    return None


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


def supplement_sgg_mapping(
    effective_admin_code_mapping: dict[str, tuple[str, str]],
    normalized_code_mapping: dict[str, str],
    admin_code_mapping: dict[str, tuple[str, str]],
) -> tuple[dict[str, tuple[str, str]], dict[str, str]]:
    reverse_admin_code_mapping = {
        names: code for code, names in admin_code_mapping.items()
    }

    for raw_code, names in list(effective_admin_code_mapping.items()):
        if raw_code in RAW_CODE_OVERRIDES:
            override_code, override_names = RAW_CODE_OVERRIDES[raw_code]
            effective_admin_code_mapping[raw_code] = override_names
            normalized_code_mapping[raw_code] = override_code
            continue

        if names in LOCAL_NAME_ALIASES:
            alias_names = LOCAL_NAME_ALIASES[names]
            alias_code = reverse_admin_code_mapping.get(alias_names)
            if alias_code:
                effective_admin_code_mapping[raw_code] = alias_names
                normalized_code_mapping[raw_code] = alias_code
                continue

        if names in reverse_admin_code_mapping:
            continue

        ctpv_nm, sgg_nm = names
        candidates = [
            (code, admin_names)
            for code, admin_names in admin_code_mapping.items()
            if admin_names[0] == ctpv_nm
            and (admin_names[1] == sgg_nm or admin_names[1].endswith(f" {sgg_nm}"))
        ]
        if len(candidates) == 1:
            code, admin_names = candidates[0]
            effective_admin_code_mapping[raw_code] = admin_names
            normalized_code_mapping[raw_code] = code

    return effective_admin_code_mapping, normalized_code_mapping


def build_sgg_mapping(
    rows: list[dict[str, str]],
) -> tuple[dict[str, tuple[str, str]], dict[str, str]]:
    mapping_source_rows = [
        {
            **row,
            "C1": str(row.get("C2", "")).strip(),
            "C1_NM": str(row.get("C2_NM", "")).strip(),
        }
        for row in rows
    ]
    admin_code_mapping = load_admin_code_mapping(ADMIN_CODE_PATH, 5)
    effective_admin_code_mapping, normalized_code_mapping = (
        build_nationwide_kosis_sgg_mappings(
            mapping_source_rows,
            admin_code_mapping,
        )
    )
    return supplement_sgg_mapping(
        effective_admin_code_mapping,
        normalized_code_mapping,
        admin_code_mapping,
    )


def normalize_sgg_code(raw_code: str, normalized_code_mapping: dict[str, str]) -> str:
    normalized = normalized_code_mapping.get(raw_code, raw_code)
    return (
        normalized.zfill(5)
        if normalized.isdigit() and len(normalized) < 5
        else normalized
    )


def set_metric_value(row: dict[str, object], column: str, value: object) -> None:
    if value is not None or row[column] is None:
        row[column] = value


def transform_rows(
    source_rows: list[dict[str, str]],
    effective_admin_code_mapping: dict[str, tuple[str, str]],
    normalized_code_mapping: dict[str, str],
) -> tuple[list[dict[str, object]], int, int]:
    rows_by_key: dict[tuple[str, str, str], dict[str, object]] = {}
    skipped_rows = 0
    invalid_numeric_count = 0

    for source_row in source_rows:
        raw_code = str(source_row.get("C2", "")).strip()
        stdr_yr = str(source_row.get("PRD_DE", "")).strip()
        gndr = parse_gender(source_row.get("C3_NM"))
        item_name = str(source_row.get("ITM_NM", "")).strip()
        names = effective_admin_code_mapping.get(raw_code)
        sgg_cd = normalize_sgg_code(raw_code, normalized_code_mapping)

        if len(sgg_cd) != 5 or len(stdr_yr) != 4 or gndr is None or names is None:
            skipped_rows += 1
            continue

        ctpv_nm, sgg_nm = names
        key = (sgg_cd, stdr_yr, gndr)
        row = rows_by_key.setdefault(
            key,
            {
                "sgg_cd": sgg_cd,
                "ctpv_nm": ctpv_nm,
                "sgg_nm": blank_to_none(sgg_nm),
                "stdr_yr": stdr_yr,
                "gndr": gndr,
                "dcsd_cnt": None,
                "mrtrt": None,
                "age_std_mrtrt": None,
            },
        )
        row["ctpv_nm"] = ctpv_nm
        row["sgg_nm"] = blank_to_none(sgg_nm)

        raw_value = source_row.get("DT")
        if item_name == DCSD_CNT_ITEM_NAME:
            parsed_value = parse_int(raw_value)
            if parsed_value is None and blank_to_none(raw_value) not in {
                None,
                "-",
                ".",
            }:
                invalid_numeric_count += 1
            set_metric_value(row, "dcsd_cnt", parsed_value)
        elif item_name == MRTRT_ITEM_NAME:
            parsed_value = parse_decimal(raw_value)
            if parsed_value is None and blank_to_none(raw_value) not in {
                None,
                "-",
                ".",
            }:
                invalid_numeric_count += 1
            set_metric_value(row, "mrtrt", parsed_value)
        elif item_name == AGE_STD_MRTRT_ITEM_NAME:
            parsed_value = parse_decimal(raw_value)
            if parsed_value is None and blank_to_none(raw_value) not in {
                None,
                "-",
                ".",
            }:
                invalid_numeric_count += 1
            set_metric_value(row, "age_std_mrtrt", parsed_value)
        else:
            skipped_rows += 1

    return list(rows_by_key.values()), skipped_rows, invalid_numeric_count
